"""v5.407 전체 메뉴 /hub — 링크가 전부 살아 있는지(스캐너 탭 해시는 index.html의 실제 탭 이름·하위 페이지로, 페이지 링크는 실제 라우트로).
사보타주 확인(2026-12-02, 전부 FAIL 확인 후 원복): 탭 이름 오타 / 저점일지 하위 페이지 오타 / /hub 라우트 제거 / 헤더 메뉴 버튼 제거 / 하위 페이지 메뉴 링크 제거."""
import os
import re
from urllib.parse import parse_qs, unquote

import app

ROOT = os.path.dirname(os.path.abspath(__file__))
HUB = open(os.path.join(ROOT, "static", "hub.html"), encoding="utf-8").read()
IDX = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()


def _tabs():
    out = {}
    for m, label in re.findall(r'<button class="tab[^"]*" data-mode="([a-z_]+)"[^>]*>([^<]+)<', IDX):
        out.setdefault(m, label.strip())
    return out


def _lpt_pages():
    m = re.search(r"const LPT_PAGES = (\[.*?\]);", IDX)
    return [lab for _, lab in re.findall(r"\['([a-z]+)', '([^']+)'\]", m.group(1))]


def test_tab_links_resolve():
    tabs, pages = _tabs(), _lpt_pages()
    links = re.findall(r'href="/#([^"]+)"', HUB)
    assert len(links) >= 15
    for h in links:
        q = parse_qs(unquote(h))
        t = q["tab"][0]
        mode = next((m for m, lab in tabs.items() if t in (m, lab)), None)
        assert mode, f"탭 없음: {t}"
        if "page" in q:
            assert mode == "lowpoint_track" and q["page"][0] in pages, f"하위 페이지 없음: {h}"


def test_page_links_are_routes():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    for p in set(re.findall(r'href="(/[a-z]+)"', HUB)):
        assert p in paths, p
    assert {"/hub", "/company", "/leaders", "/compare", "/track"} <= paths


def test_menu_links_everywhere():
    assert IDX.count('href="/hub"') == 2                       # 헤더 띠 + 섹터 머리줄
    for f in ("track", "leaders", "compare", "company"):
        assert open(os.path.join(ROOT, "static", f"{f}.html"), encoding="utf-8").read().count('href="/hub"') == 1, f
    assert HUB.count("claude.ai/artifact/") == 4 and HUB.count("<tr>") >= 20
