#!/usr/bin/env python
"""Quota-aware live end-to-end run: scrape each reference article, analyse it with Gemini, score it against
tests/fixtures/golden/*.json.

Each article normally costs one Gemini request: GeminiVGCAnalyzer.analyze_article (text only, never
analyze_article_with_images) calls _generate_standard once, and the analyzer is built with
max_overload_retries=0, so the primary model is never retried. If the primary is overloaded (503), each fallback
model (Config.DEFAULT_FALLBACK_MODELS or GEMINI_FALLBACK_MODELS) is tried once, so one article can cost up to
1 + the number of fallbacks. Every generate_content request, fallbacks included, is counted, and --budget caps
those attempts, not articles. Each analysed article reports its attempts and the model that answered.

The run stops at the first quota/rate-limit error (APILimitError "quota_exceeded" / "rate_limit", or any 429;
the analyzer never falls back on those), and when an article is still overloaded after every fallback, then
prints what was done and what was skipped.

The key is read from GEMINI_API_KEY only. For the run, every log record, every stdout/stderr write and the
report are scrubbed of it, including SDK errors the analyzer logs itself.

    python scripts/live_e2e.py --dry-scrape            # scrape + preview, no Gemini, no key
    python scripts/live_e2e.py --budget 2 --out report.json
"""

import argparse
import json
import logging
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _reference import REFERENCE_URLS, ROOT, load_scraper, utf8_stdio  # noqa: E402

GOLDEN_DIR = ROOT / "tests" / "fixtures" / "golden"
STATS = ("HP", "Attack", "Defense", "Special Attack", "Special Defense", "Speed")
SP_LIMITS = (32, 66)  # Champions Stat Points: per stat, total (src/core/schema.py SPREAD_LIMITS["SP"])


# ---------------------------------------------------------------- scoring (pure)

def _species_key(name) -> str:
    """Base species for matching: "Mega Raichu Y", "Raichu-Mega-Y" and "Raichu" all give "raichu"."""
    s = re.sub(r"\s+", " ", str(name or "")).strip().lower()
    mega = re.match(r"^mega (.+?)(?: ([xyz]))?$", s)
    return mega.group(1) if mega else re.sub(r"-mega(?:-[xyz])?$", "", s)


def _is_champions(game) -> bool:
    return "champions" in str(game or "").lower()  # same rule as core.schema.is_champions


def _spread(mon: dict) -> dict:
    spread = mon.get("ev_spread") if isinstance(mon.get("ev_spread"), dict) else {}
    try:
        return {k: int(spread.get(k) or 0) for k in STATS}
    except (TypeError, ValueError):
        return {}


_BLANK = {"", "not specified", "none", "unknown", "unknown pokemon", "-"}


def _filled(value) -> str:
    """Result text, or empty when the model left the field blank."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return "" if text.lower() in _BLANK else text


def _same_text(got, expected) -> bool:
    return _filled(got).casefold() == _filled(expected).casefold()


def _spread_blank(mon: dict) -> bool:
    """True when the result has no usable spread, or every stat is 0 (the usual 'left out' shape)."""
    spread = _spread(mon)
    return not spread or not any(spread.values())


def _fact_gaps(result: dict, expected: dict) -> dict:
    """Omitted golden facts vs unsupported result claims. Does not feed `score`.

    Compared per golden Pokemon: name, item, ability, spread. A missing Pokemon is one omission;
    a Pokemon absent from the golden team is one unsupported claim. Golden nulls (unknown) are skipped,
    even if the result filled that field. A blank result field is omitted; a filled field that differs
    from the golden value is unsupported.
    """
    team = result.get("pokemon_team") or []
    by_species = {_species_key(m.get("name")): m for m in team}
    golden_keys = {_species_key(m["name"]) for m in expected["pokemon"]}
    omitted, unsupported = [], []

    def note(bucket, pokemon, field, **extra):
        bucket.append({"pokemon": pokemon, "field": field, **extra})

    for mon in expected["pokemon"]:
        name = mon["name"]
        got = by_species.get(_species_key(name))
        if got is None:
            note(omitted, name, "pokemon")
            continue
        if mon.get("item") is not None:
            item = got.get("held_item")
            if not _filled(item):
                note(omitted, name, "item")
            elif not _same_text(item, mon["item"]):
                note(unsupported, name, "item", expected=mon["item"], got=_filled(item))
        if mon.get("ability") is not None:
            ability = got.get("ability")
            if not _filled(ability):
                note(omitted, name, "ability")
            elif not _same_text(ability, mon["ability"]):
                note(unsupported, name, "ability", expected=mon["ability"], got=_filled(ability))
        if mon.get("spread") is not None:
            want = {k: mon["spread"][k] for k in STATS}
            if _spread_blank(got) and any(want.values()):
                note(omitted, name, "spread")
            elif _spread(got) != want:
                note(unsupported, name, "spread", expected=want, got=_spread(got))

    for mon in team:
        # A blank placeholder ("Not specified") is a missing name, already counted as an omission
        # when the golden Pokemon was not matched. It is not an invented Pokemon.
        if not _filled(mon.get("name")):
            continue
        if _species_key(mon.get("name")) not in golden_keys:
            note(unsupported, mon.get("name") or "", "pokemon")

    return {"omitted": len(omitted), "omitted_list": omitted,
            "unsupported": len(unsupported), "unsupported_list": unsupported}


def check_champions_paste(paste: str) -> dict:
    """Showdown paste rules for Champions: Level 50 on every set, Stat Points on the EVs: line, no Tera, no IVs."""
    blocks = [b for b in paste.split("\n\n") if b.strip() and not b.lstrip().startswith("===")]
    sp_ok = True  # a set with no spread has no EVs: line; missing spreads are the spread check's job
    for line in (ln for ln in paste.splitlines() if ln.startswith("EVs:")):
        values = [int(v) for v in re.findall(r"(\d+)\s+\w+", line[4:])]
        sp_ok &= bool(values) and max(values) <= SP_LIMITS[0] and sum(values) <= SP_LIMITS[1]
    return {
        "level_50": bool(blocks) and all("Level: 50" in b for b in blocks),
        "stat_points": sp_ok,
        "no_tera": "Tera Type:" not in paste,
        "no_ivs": "IVs:" not in paste,
    }


def score_analysis(result: dict, expected: dict) -> dict:
    """Score an analysis result against a golden file. Every check is a boolean; score is the share that passed.

    names: per golden Pokemon, order-insensitive, Mega forms match their base species (the golden file names the
    base species and puts the Mega Stone in item). spreads: six values, only where the golden spread is known.
    paste: Champions only, the app's own exporter (utils.utils.create_pokepaste) run on the result.
    omitted / unsupported: separate recall vs precision counts from name, item, ability and spread (see _fact_gaps).
    Those numbers sit beside score and do not change it.
    """
    team = result.get("pokemon_team") or []
    by_species = {_species_key(m.get("name")): m for m in team}
    names, spreads = {}, {}
    for mon in expected["pokemon"]:
        got = by_species.get(_species_key(mon["name"]))
        names[mon["name"]] = got is not None
        if mon.get("spread") is not None:
            spreads[mon["name"]] = got is not None and _spread(got) == {k: mon["spread"][k] for k in STATS}
    game = _is_champions(result.get("game")) == _is_champions(expected["game"])
    paste = None
    if _is_champions(expected["game"]):
        from utils.utils import create_pokepaste  # the exporter the app's download button uses
        paste = check_champions_paste(create_pokepaste(team))
    checks = [*names.values(), *spreads.values(), game, *(paste or {}).values()]
    return {"names": names, "spreads": spreads, "game": game, "paste": paste,
            "score": round(sum(checks) / len(checks), 3) if checks else 0.0,
            **_fact_gaps(result, expected)}


def load_golden(url: str):
    for path in sorted(GOLDEN_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("url") == url:
            return data
    return None


# ---------------------------------------------------------------- live run

def stop_reason(exc: Exception):
    """Why this error must end the whole run, or None to carry on with the next article."""
    kind = getattr(exc, "error_type", None)
    # "overloaded" only reaches here once the primary and every fallback model were overloaded: Google is down
    if kind in ("quota_exceeded", "rate_limit", "overloaded"):
        return kind
    text = f"{exc} {exc.__cause__ or ''}"
    if re.search(r"\b429\b|RESOURCE_EXHAUSTED", text):
        return "rate_limit (429)"
    return None


# ---------------------------------------------------------------- key redaction

class Redactor(logging.Filter):
    """Replaces the key with *** in log records, stream writes and (recursively) the report."""

    def __init__(self, secret: str):
        super().__init__()
        self.secret = secret

    def scrub(self, value):
        if isinstance(value, str):
            return value.replace(self.secret, "***")
        if isinstance(value, dict):
            return {self.scrub(k): self.scrub(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return type(value)(self.scrub(v) for v in value)
        return value

    def filter(self, record):
        # Render now (args may be exceptions that echo the key), then drop args so nothing re-renders them.
        record.msg, record.args = self.scrub(record.getMessage()), ()
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        record.exc_text = self.scrub(record.exc_text)
        record.stack_info = self.scrub(record.stack_info)
        return True


class _RedactingStream:
    # shortcut: a key split across two write() calls would pass; print and logging write whole lines.
    def __init__(self, stream, scrub):
        self._stream, self._scrub = stream, scrub

    def write(self, text):
        return self._stream.write(self._scrub(text))

    def __getattr__(self, name):
        return getattr(self._stream, name)


def _all_loggers():
    return [logging.getLogger()] + [lg for lg in logging.root.manager.loggerDict.values()
                                    if isinstance(lg, logging.Logger)]


def install_filters(redactor) -> None:
    """Filter every logger and handler that exists now: records that propagate to root only pass handler filters."""
    for lg in _all_loggers():
        for target in (lg, *lg.handlers):
            if redactor not in target.filters:
                target.addFilter(redactor)


_active = None  # the Redactor for the current run, so make_analyzer can cover loggers its imports create


@contextmanager
def redacting(secret):
    """For the run: filter all logging and wrap sys.stdout / sys.stderr. Yields scrub (identity without a key)."""
    global _active
    if not secret:
        yield lambda value: value
        return
    redactor = Redactor(secret)
    install_filters(redactor)
    streams = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = (_RedactingStream(s, redactor.scrub) for s in streams)
    _active = redactor
    try:
        yield redactor.scrub
    finally:
        _active = None
        sys.stdout, sys.stderr = streams
        for lg in _all_loggers():
            for target in (lg, *lg.handlers):
                target.removeFilter(redactor)


# ---------------------------------------------------------------- live run

def make_analyzer(api_key: str):
    from core.analyzer import GeminiVGCAnalyzer  # lazy: needs google.genai, which --dry-scrape never loads
    if _active:
        install_filters(_active)  # loggers / handlers that importing the analyzer (and streamlit) just created
    # No primary retry; fallbacks stay on (each one is a counted request)
    return GeminiVGCAnalyzer(api_key, max_overload_retries=0)


def count_attempts(analyzer, report: dict, budget: int) -> None:
    """Count every generate_content request in report["gemini_attempts"] and refuse any past the budget."""
    models = analyzer.client.models
    send = models.generate_content

    def counted(*args, **kwargs):
        if report["gemini_attempts"] >= budget:
            raise RuntimeError(f"live_e2e request budget of {budget} used")
        report["gemini_attempts"] += 1  # counted before the request: a failed one still uses quota
        return send(*args, **kwargs)

    models.generate_content = counted


def _preview(text: str, n: int = 80) -> str:
    return " ".join(text.split())[:n]


def run(urls, *, api_key, dry_scrape, budget, scraper, analyzer_factory=make_analyzer, out=print, err=None):
    """Returns (exit code, report). Exit 0 all good, 1 any failure or abort, 2 no key."""
    err = err or (lambda msg: print(msg, file=sys.stderr))
    if not dry_scrape and not api_key:
        err("GEMINI_API_KEY is not set. Export it (it is read from the environment only) or use --dry-scrape.")
        return 2, None
    with redacting(api_key) as scrub:
        code, report = _run(urls, api_key, dry_scrape, budget, scraper, analyzer_factory,
                            lambda msg: out(scrub(str(msg))))
        return code, scrub(report)


def _run(urls, api_key, dry_scrape, budget, scraper, analyzer_factory, out):
    report = {"dry_scrape": dry_scrape, "budget": budget, "gemini_attempts": 0, "articles": [], "skipped": [],
              "aborted": None}
    analyzer = None
    failed = False
    for url in urls:
        if report["aborted"]:
            report["skipped"].append({"url": url, "reason": f"run aborted: {report['aborted']}"})
            continue
        entry = {"url": url}
        report["articles"].append(entry)
        try:
            text = scraper.scrape_article(url) or ""
        except Exception as e:
            failed = True
            entry.update(status="scrape_failed", error=f"{type(e).__name__}: {e}")
            out(f"SCRAPE FAIL  {url}  {entry['error']}")
            continue
        entry["chars"] = len(text)
        out(f"scraped  {len(text):>6} chars  {url}  {_preview(text)}")
        if dry_scrape:
            entry["status"] = "scraped"
            continue
        if report["gemini_attempts"] >= budget:
            entry["status"] = "skipped"
            report["skipped"].append({"url": url, "reason": f"budget of {budget} Gemini requests used"})
            continue
        before = report["gemini_attempts"]
        try:
            if analyzer is None:
                analyzer = analyzer_factory(api_key)
                count_attempts(analyzer, report, budget)
            result = analyzer.analyze_article(text, url)
        except Exception as e:
            entry["gemini_attempts"] = report["gemini_attempts"] - before
            failed = True
            entry.update(status="gemini_failed", error=f"{type(e).__name__}: {e}")
            out(f"GEMINI FAIL  {url}  {entry['error']}")
            reason = stop_reason(e)
            if reason:
                report["aborted"] = reason
                out(f"ABORT: {reason}. No more Gemini requests this run.")
            continue
        golden = load_golden(url)
        entry.update(status="analysed", gemini_attempts=report["gemini_attempts"] - before,
                     gemini_model=result.get("gemini_model"),
                     gemini_used_fallback=bool(result.get("gemini_used_fallback")))
        entry["pokemon"] = [m.get("name") for m in result.get("pokemon_team") or []]
        model = f"{entry['gemini_model']}{' (fallback)' if entry['gemini_used_fallback'] else ''}"
        if golden:
            entry["score"] = score_analysis(result, golden)
            scored = entry["score"]
            out(f"analysed  score {scored['score']:.2f}  omitted {scored['omitted']}  "
                f"unsupported {scored['unsupported']}  {model}  {url}")
        else:
            out(f"analysed  (no golden file)  {model}  {url}")

    done = [a["url"] for a in report["articles"] if a.get("status") in ("analysed", "scraped")]
    out(f"done {len(done)}: {', '.join(done) or '-'}")
    out(f"skipped {len(report['skipped'])}: {', '.join(s['url'] for s in report['skipped']) or '-'}")
    out(f"Gemini requests (attempts): {report['gemini_attempts']}")
    return (1 if failed or report["aborted"] else 0), report


def main(argv=None, scraper=None, analyzer_factory=make_analyzer) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--urls", nargs="+", default=REFERENCE_URLS, help="URLs to run (default: the reference set)")
    parser.add_argument("--dry-scrape", action="store_true", help="scrape and preview only: no Gemini, no key")
    parser.add_argument("--budget", type=int, default=5, help="max Gemini requests, fallback attempts included (default 5: one per article when the "
                             "primary model answers)")
    parser.add_argument("--out", type=Path, help="write a JSON report here (never contains the key)")
    args = parser.parse_args(argv)
    utf8_stdio()
    api_key = None if args.dry_scrape else os.environ.get("GEMINI_API_KEY", "").strip() or None
    if not args.dry_scrape and not api_key:  # fail before scraping anything
        return run([], api_key=None, dry_scrape=False, budget=args.budget, scraper=None)[0]
    code, report = run(args.urls, api_key=api_key, dry_scrape=args.dry_scrape, budget=args.budget,
                       scraper=scraper or load_scraper(), analyzer_factory=analyzer_factory)
    if args.out and report is not None:  # run() already scrubbed the report
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main())
