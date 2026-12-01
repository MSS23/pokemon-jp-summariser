"""Offline extraction tests over real Japanese team-report pages saved in tests/fixtures/sites (see SOURCES.md)."""

import io
import json
import socket
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
import requests

import core.scraper as scraper_mod
from core.scraper import ArticleScraper, _site_for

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
    "hatenablog_champions_soprano3yuiui.html": (
        "https://soprano3yuiui.hatenablog.com/entry/2026/11/27/191059",
        ["ゲンガナイト", "ラグラージナイト", "努力値: HP 32 / 特攻 2 / 特防 21 / 素早さ 11",
         "努力値: HP 1 / 攻撃 30 / 防御 6 / 素早さ 29", "実数値: 197-*-151-146-114-118", "チームID:N4BL4FBR4D"],
        ["関連記事", "引用をストック", "はてなブログ"],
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
    "notecom_api_n8175ba307c8d.json": (
        "https://note.com/aoniovgc_2023/n/n8175ba307c8d",
        ["Last Violet", "ハドロンエンジン こだわりスカーフ", "臆病 B4 C252 S252↑", "意地っ張り H28 A252↑ B92 D12 S124",
         "順位 252位 レート 1707.883"],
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
        with mock.patch("core.scraper.safe_request", return_value=api) as get:
            text = ArticleScraper()._scrape_note_com_api(url)
        assert get.call_args.args == ("GET", f"https://note.com/api/v3/notes/{url.rsplit('/', 1)[-1]}")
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


def test_yakkun_head_403_get_200_scrapes(monkeypatch):
    """yakkun.com answers HEAD with 403 but GET with 200. Mocked at the transport (DNS + pinned adapter), so the
    real safe_request and PinnedAdapter path runs: no HEAD gate in scrape_article, and validate_url falls back to a GET."""
    url = "https://yakkun.com/bbs/party/n8774"
    page = (SITES / "yakkun_champions_mc_empoleon.html").read_bytes()
    sent = []

    def fake_send(self, request, **kwargs):
        sent.append((request.method, getattr(request, "_pinned_ip", None), request.headers["Host"]))
        resp = requests.Response()
        resp.status_code = 403 if request.method == "HEAD" else 200
        resp._content = b"" if request.method == "HEAD" else page
        resp.raw = io.BytesIO(resp._content)  # lets a streamed response close
        resp.headers["Content-Type"] = "text/html"
        resp.url, resp.request = request.url, request
        return resp

    monkeypatch.setattr(socket, "getaddrinfo", lambda host, port, *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    # Replace the base transport only, so PinnedAdapter.send (pin check, Host header) still runs on top of it
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", fake_send)

    text = ArticleScraper().scrape_article(url)
    assert "エンペルト @ヨプのみ (ひかえめ) かちき" in text
    assert sent and all(m == "GET" for m, _, _ in sent)  # scrape_article sends no HEAD
    assert all(ip == "93.184.216.34" and host == "yakkun.com" for _, ip, host in sent)

    sent.clear()
    assert ArticleScraper().validate_url(url) is True
    assert [m for m, _, _ in sent] == ["HEAD", "GET"]


def test_all_strategies_failing_reports_http_status(monkeypatch):
    monkeypatch.setattr(scraper_mod, "assert_public_url", lambda url: None)
    s = ArticleScraper()
    err = requests.HTTPError("403 Client Error: Forbidden for url: https://example.com/x")
    s._select_strategies = lambda url: [mock.Mock(side_effect=err, __name__="strategy")]
    with pytest.raises(ValueError, match="403 Client Error"):
        s.scrape_article("https://example.com/x")
