"""Offline extraction tests over real Japanese team-report pages saved in tests/fixtures/sites (see SOURCES.md)."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import core.scraper as scraper_mod
from core.scraper import ArticleScraper, _site_for
from utils.utils import SAFE_HOOKS

SITES = Path(__file__).parent / "fixtures" / "sites"

# file -> (source URL, substrings that must survive, site chrome that must not)
CASES = {
    "libertynote_champions_mc_psyspam.html": (
        "https://liberty-note.com/2026/10/06/gc2027-1-131th/",
        ["イエッサン", "グレンアルマ", "メタグロス", "特性 | サイコメイカー",
         "実数値(能力ポイント) | H177(32)-A75-B128↑(32)-C115-D127(2)-S94↓"],
        ["目次", "カテゴリー"],
    ),
    "libertynote_sv_crescendo30.html": (
        "https://liberty-note.com/2025/10/18/terastal-crescendo-30th/",
        ["ミライドン", "カバルドン", "テラスタイプ | フェアリー",
         "実数値(努力値) | H177(12)-A×↓-B120-C186(244)-D135-S205↑(252)"],
        ["目次", "カテゴリー"],
    ),
    "hatenablog_champions_mb_mukuhawk.html": (
        "https://yutoriru.hatenablog.com/entry/2026/08/03",
        ["ムクホーク", "キュウコン", "@ムクホークナイト いかく → あまのじゃく", "ようき H21 A13 S32↑"],
        ["関連記事"],
    ),
    "hatenablog_champions_ma_froslass.html": (
        "https://rshinshin.hatenablog.com/entry/2026/06/18/102229",
        ["メガユキメノコ", "ガブリアス", "ルガルガン", "特性「かたいつめ」"],
        ["この広告は、90日以上更新していないブログに表示しています。", "関連記事"],
    ),
    "hatenablog_sv_regi_s40.html": (
        "https://takiapoke.hatenablog.com/entry/2026/04/02/012135",
        ["黒馬", "イーユイ", "先発:エルフ+黒馬", "特化EFブエナ電テラ迅雷を75%耐え"],
        [],
    ),
    "fc2_champions_ma_abomasnow.html": (
        "https://ethnicsake.blog.fc2.com/blog-entry-543.html",
        ["ユキノオー", "ガオガエン", "ヤレユータン", "実数値:202-183-111-90-111-80", "能力ポイント:H32 B1 C32 D1"],
        ["Tweet", "CM:", "TB:", "カテゴリ:"],
    ),
    "livedoor_sv_s39.html": (
        "http://blog.livedoor.jp/kuru_pokemon/archives/34088491.html",
        ["グラードン", "ハバタクカミ", "黒バド", "最終121位 レート1947"],
        ["カテゴリなしの他の記事", "記事の評価"],
    ),
    "yakkun_champions_mc_empoleon.html": (
        "https://yakkun.com/bbs/party/n8774",
        ["エンペルト メガボーマンダ ブリジュラス ゴリランダー メガバンギラス イダイトウ♂",
         "エンペルト @ヨプのみ (ひかえめ) かちき", "HP:32 / 特攻:19 / 素早:15", "実数値:191-95-108-165-121-95",
         "ラスターカノン れいとうビーム ハイドロカノン てだすけ", "メガボーマンダ @ボーマンダナイト (おくびょう) スカイスキン"],
        ["この構築を使わせてもらってマスター行けました", "コメントを投稿", "この構築をツイートする"],
    ),
    "notecom_api_ne2ad76a9686d.json": (
        "https://note.com/bellbird63/n/ne2ad76a9686d",
        ["疾風迅雷クエスYチュウ", "ブリジュラス", "メガライチュウY", "チームID:7T6PB29L6C",
         "B:ようきオオニューラのインファイト耐え"],
        [],
    ),
    "notecom_api_nf3b906cd1173.json": (
        "https://note.com/safe_quince5476/n/nf3b906cd1173",
        ["ドブ白馬グラードン", "バドレックス", "→ オーガポンの性格をいじっぱりからようきに変更"],
        [],
    ),
}
# Chrome found in the saved pages' sidebars/footers, plus replacement chars and utf-8-read-as-cp932 mojibake.
CHROME = ["最新記事", "読者になる", "コメントフォーム", "アーカイブ", "スポンサーリンク", "プロフィール", "�", "縺", "Ã"]


def test_every_fixture_has_a_case():
    assert {p.name for p in SITES.iterdir() if p.suffix in (".html", ".json")} == set(CASES)


def _fake_response(path: Path, url: str, content_type: str = "text/html"):
    return SimpleNamespace(content=path.read_bytes(), url=url, headers={"Content-Type": content_type},
                           encoding=None, apparent_encoding="utf-8")


def _extract(name: str) -> str:
    url = CASES[name][0]
    path = SITES / name
    if path.suffix == ".json":
        api = SimpleNamespace(json=lambda: json.loads(path.read_text(encoding="utf-8")), raise_for_status=lambda: None)
        with mock.patch("core.scraper.requests.get", return_value=api) as get:
            text = ArticleScraper()._scrape_note_com_api(url)
        assert get.call_args.args[0] == f"https://note.com/api/v3/notes/{url.rsplit('/', 1)[-1]}"
        assert get.call_args.kwargs["hooks"] is SAFE_HOOKS
        return text
    return ArticleScraper()._process_response_content(_fake_response(path, url))


@pytest.mark.parametrize("name", sorted(CASES))
def test_fixture_extraction(name):
    _, must, must_not = CASES[name]
    text = _extract(name)
    assert text and 1_500 < len(text) < 50_000
    assert text.count("\n") >= 30  # headings, paragraphs and rows stay on their own lines
    for needle in must:
        assert needle in text, needle
    for needle in must_not + CHROME:
        assert needle not in text, needle


def test_yakkun_euc_jp_decodes_without_charset_header():
    text = _extract("yakkun_champions_mc_empoleon.html")
    assert "エンペルト" in text and "ボーマンダ" in text


def test_http_charset_wins_and_shift_jis_means_cp932():
    body = "<html><body><p>①メガガルーラ</p></body></html>".encode("cp932")
    resp = SimpleNamespace(content=body, headers={"Content-Type": "text/html; charset=Shift_JIS"}, apparent_encoding=None)
    assert "①メガガルーラ" in ArticleScraper()._decode_html(resp)


def test_meta_charset_used_when_header_is_silent_or_latin1():
    body = '<meta charset="EUC-JP"><p>ボーマンダ</p>'.encode("euc-jp")
    for headers in ({}, {"Content-Type": "text/html; charset=ISO-8859-1"}):
        resp = SimpleNamespace(content=body, headers=headers, apparent_encoding=None)
        assert "ボーマンダ" in ArticleScraper()._decode_html(resp)


def test_table_rows_keep_label_value_pairs():
    from bs4 import BeautifulSoup
    soup = BeautifulSoup("<div><h3>イエッサン</h3><table><tr><th>持ち物</th><td>ゴツゴツ<br>メット</td></tr>"
                         "<tr><td>技</td><td><a>サイコキネシス</a>/<a>てだすけ</a></td></tr></table>"
                         "<p>本文<a class='keyword'>キーワード</a>続き</p></div>", "html.parser")
    assert ArticleScraper()._html_to_text(soup.div) == (
        "イエッサン\n持ち物 | ゴツゴツ メット\n技 | サイコキネシス/てだすけ\n本文キーワード続き")


@pytest.mark.parametrize("url, site", [
    ("https://note.com/user/n/nabc", "note"),
    ("https://liberty-note.com/2026/10/06/x/", "liberty-note"),
    ("https://evil.com/?u=note.com/user/n/nabc", None),
    ("https://notnote.com/user/n/nabc", None),
    ("https://foo.hatenablog.jp/entry/1", "hatena"),
    ("https://foo.hateblo.jp/entry/1", "hatena"),
    ("https://foo.hatenadiary.com/entry/1", "hatena"),
    ("https://ethnicsake.blog.fc2.com/blog-entry-1.html", "fc2"),
    ("http://blog.livedoor.jp/u/archives/1.html", "livedoor"),
    ("https://yakkun.com/bbs/party/n1", "yakkun"),
    ("https://ameblo.jp/u/entry-1.html", "ameblo"),
    ("https://u.seesaa.net/article/1.html", "seesaa"),
])
def test_routing_by_hostname(url, site):
    assert _site_for(url) == site


def test_liberty_note_does_not_get_note_strategies():
    s = ArticleScraper()
    assert s._select_strategies("https://liberty-note.com/x/")[0] == s._scrape_with_standard_headers
    assert s._select_strategies("https://note.com/u/n/nabc")[0] == s._scrape_with_session_retry


def test_note_api_only_for_real_note_hosts(monkeypatch):
    monkeypatch.setattr(scraper_mod, "assert_public_url", lambda url: None)
    s = ArticleScraper()
    s.validate_url = lambda url: True
    s._scrape_note_com_api = mock.Mock(return_value="note body " * 10)
    s._select_strategies = lambda url: [lambda u: "generic body " * 10]

    assert s.scrape_article("https://evil.com/?u=note.com/user/n/nabc").startswith("generic")
    s._scrape_note_com_api.assert_not_called()
    assert s.scrape_article("https://note.com/user/n/nabc").startswith("note body")
