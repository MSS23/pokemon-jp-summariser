"""Sample articles for the home page quick-fill buttons.

Same URLs in the same order as REFERENCE_CASES in scripts/_reference.py (the smoke-scrape set, fetched 30 Nov 2026,
tests/fixtures/sites/SOURCES.md); tests/test_share.py fails if the two lists drift. Titles are short English
descriptions of each page's own <title>.
"""

SAMPLE_ARTICLES = [
    {"title": "Psyspam Violence — Global Challenge I, 131st (liberty-note)",
     "url": "https://liberty-note.com/2026/10/06/gc2027-1-131th/", "site": "liberty-note", "game": "champions"},
    {"title": "Politoed + Swampert + Gengar rain — LAIC 2027 winner (Hatena)",
     "url": "https://soprano3yuiui.hatenablog.com/entry/2026/11/27/191059", "site": "hatena", "game": "champions"},
    {"title": "Espathra + Mega Raichu Y — Reg M-C doubles (note)",
     "url": "https://note.com/bellbird63/n/ne2ad76a9686d", "site": "note", "game": "champions"},
    {"title": "Empoleon + Mega Salamence — Reg M-C (yakkun)",
     "url": "https://yakkun.com/bbs/party/n8774", "site": "yakkun", "game": "champions"},
    {"title": "Last Violet — Terastal Climax, 252nd (note)",
     "url": "https://note.com/aoniovgc_2023/n/n8175ba307c8d", "site": "note", "game": "sv"},
]
