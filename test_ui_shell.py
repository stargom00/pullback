"""v5.410 화면 정리 — 관찰 종목 한 목록(/api/watch-list) · 공통 아래 탭(ui.js) · 종목 페이지 한눈 요약.

사용자 2026-12-03 "간결하고 한눈에 보기쉽게 … 아이폰 화면처럼 … 서로 연결" → 설계 확인 "좋아 해봐. 한꺼번에 다 바꿔."
사보타주(PYTHONDONTWRITEBYTECODE=1, FAIL 확인 후 원복) — SABOTAGE.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess

import pytest

import app

ROOT = os.path.dirname(os.path.abspath(__file__))


class _Req:
    def __init__(self, body):
        self._b = body

    async def json(self):
        return self._b


def _call(fn, body=None):
    r = asyncio.run(fn(_Req(body)) if body is not None else fn())
    return r.status_code, json.loads(r.body)


@pytest.fixture
def wl(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "WATCH_LIST_PATH", str(tmp_path / "watch_list.json"))
    return tmp_path


def test_watch_list_upsert_memo_remove(wl):
    assert _call(app.watch_list_get) == (200, {"ok": True, "items": []})
    c, j = _call(app.watch_list_upsert, {"ticker": "195990.KQ", "name": "에이비프로바이오", "memo": "20일선", "price_at_add": "1234"})
    assert c == 200 and j["created"] and j["item"]["ticker"] == "195990" and j["item"]["price_at_add"] == 1234.0
    c, j = _call(app.watch_list_upsert, {"ticker": "195990", "memo": "  60일선 눌림 "})
    assert not j["created"] and j["item"]["memo"] == "60일선 눌림" and j["item"]["name"] == "에이비프로바이오" and j["count"] == 1
    c, j = _call(app.watch_list_upsert, {"ticker": "195990", "name": "에이비"})     # memo 키 없으면 메모 그대로
    assert j["item"]["memo"] == "60일선 눌림"
    _call(app.watch_list_upsert, {"ticker": "nvda", "name": "엔비디아"})
    assert [x["ticker"] for x in _call(app.watch_list_get)[1]["items"]] == ["195990", "NVDA"]
    assert _call(app.watch_list_remove, {"ticker": "195990.KQ"})[1]["count"] == 1
    assert _call(app.watch_list_remove, {"ticker": "195990"})[0] == 404


def test_watch_list_rejects_bad_ticker(wl):
    for bad in ("", "삼성전자", "12345", "../x"):
        assert _call(app.watch_list_upsert, {"ticker": bad})[0] == 400, bad


def test_watch_list_auth_paths():
    assert "/api/watch-list" in app._BOT_READ_EXACT_PATHS
    assert app._is_bot_read_path("GET", "/api/watch-list")
    for p in ("/api/watch-list/upsert", "/api/watch-list/remove"):
        assert app._is_token_writable_path("POST", p)
        assert not app._is_token_writable_path("GET", p)
    assert not app._is_token_writable_path("POST", "/api/watch-list")      # 배열 전체 저장 경로 없음
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/api/watch-list", "/api/watch-list/upsert", "/api/watch-list/remove", "/hub"} <= paths


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_ui_krcode():
    src = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    js = _fn(src, "krCode") + "console.log(JSON.stringify(" + json.dumps([
        "https://www.tradingview.com/chart/?symbol=KRX:277810", "https://www.tradingview.com/chart/?symbol=KRX%3A0013v0",
        "https://www.tradingview.com/chart/?symbol=NVDA", "/company?q=277810"]) + ".map(krCode)))"
    out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert out == ["277810", "0013V0", None, None]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_company_summary_status_and_actions():
    src = open(os.path.join(ROOT, "static", "company.html"), encoding="utf-8").read()
    pre = ("const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'})[c]);"
           + "".join(_fn(src, n) for n in ("tvName", "fmtPct", "fmtNum", "per", "srShort", "statusOf", "zoneShort", "earnShort", "leadRank", "summaryHTML")))
    ev = lambda **k: {"date": "2026-12-01", "kind": "돌파", "lo": 1, "hi": 2, "ref_date": "2026-11-01", "ratio": 0.3, "vol_ok": False,
                      "days_ago": 2, "holding": True, **k}
    sr = {"events": [ev()], "inside": [], "resistance": [{"lo": 631000, "hi": 638000, "dist_pct": 13.1}],
          "support": [{"lo": 473000, "hi": 549000, "dist_pct": -1.6}]}
    j = {"name": "레인보우로보틱스", "code": "277810", "ticker": "277810.KQ", "price": {"close": 558000, "sr": sr},
         "risks": [{"ok": False}, {"ok": True}], "industry": {"name": "기계", "chg": 1.2}, "earnings": {}}
    snap = {"baskets": [{"name": "로봇", "rank": 1, "rows": [{"ticker": "277810.KQ"}]}, {"name": "x", "rank": 2, "rows": []}]}
    cases = [j, {**j, "price": {**j["price"], "sr": {**sr, "events": [ev(vol_ok=True)]}}},
             {**j, "price": {**j["price"], "sr": {**sr, "events": [ev(kind="이탈", days_ago=0)]}}},
             {**j, "price": {**j["price"], "sr": {**sr, "events": []}}}]
    js = pre + f"const S={json.dumps(snap)};console.log(JSON.stringify({json.dumps(cases)}.map(x=>[statusOf(x),summaryHTML(x,leadRank(S,x.code))])))"
    out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert out[0][0] == {"cls": "warn", "text": "돌파 2일 전 · 거래량 약함 · 유지 중"}
    assert out[1][0] == {"cls": "up", "text": "돌파 2일 전 · 거래량 충분 · 유지 중"}
    assert out[2][0] == {"cls": "dn", "text": "이탈 오늘 · 거래량 약함 · 며칠 더 봐야 함"}
    assert out[3][0]["text"] == "최근 5일 돌파·이탈 없음"
    h = out[0][1]
    assert "631,000~638,000" in h and "(+13%)" in h and "473,000~549,000" in h and "(-2%)" in h
    assert "로봇 · 주도 1위/2" in h and '<span class="dn">1개</span>' in h
    assert "/track?add=277810&name=" in h and "/diary?add=277810\"" in h and 'id="wbtn"' in h


# v5.411 스캐너(index) 설명 접기 — 사용자 "스캐너 탭 안의 긴 설명 글 … 바꿔줘"
HELP_LONG = [  # ⓘ를 켜야 보이는 긴 설명(원문 보존)
    "슈퍼대장은 되돌림을 기다리지 않고 즉시 진입하는 탭입니다",
    "유동성 필터 적용 후에도 무작위 대조군 대비",
    "유동성 매칭 대조군 재측정에서 상승 우위는",
    "기초지수 5일 등락</b>이 마이너스",
    "정적 rank는 테마 매핑 생성 시",
    "이 탭에서 판정에 쓰는 항목",
    "저점 히트 종가(기준가) 대비 +${pct}% 도달을 추적해요",
    "유형 = ABC A 판정",
    "<b>무효선</b> — 기준일부터",
    "주봉 히트는 매주, 월봉 히트는 매월",
    "자동 판정은 서버가 그 종목만 조회해",
    "게이트 상태는 개별 신호의 EV를",
    "매매 기록의 보유 종목(추가·종료·수정이 바로 반영)",
]
SHORT_VISIBLE = [  # 접혀도 보이는 한 줄 — 경고는 남긴다
    "⚠️ 즉시 진입 탭 · 손절폭 넓음(중앙 10%) → 포지션 작게",
    "⚠️ 진입 신호 아님 — 후보 발굴 참고용",
    "⚠️ 진입 신호로는 미검증 — 후보 발굴 참고용",
    "🔻 인버스 = 지수 하락 베팅 · 강도 점수 높을수록 하락 국면",
    "기준가 대비 <b>+${pct}%</b> 도달 추적",
    "<b>관심 신호 학습용 · 측정 결론 아님.</b> 기한: 다음 거래일 09:00 KST",
]


def _help_spans(src):
    """class에 help가 붙은 요소의 본문(중첩 태그 깊이로 닫는 태그까지)."""
    import re
    out = []
    for m in re.finditer(r'<(span|div|ul|p)\s+class="([^"]*)"[^>]*>', src):
        if "help" not in m.group(2).split():
            continue
        tag, depth, k = m.group(1), 1, m.end()
        while depth and k < len(src):
            o, c = src.find("<" + tag, k), src.find("</" + tag + ">", k)
            if c < 0:
                break
            if 0 <= o < c:
                depth, k = depth + 1, o + 1
            else:
                depth, k = depth - 1, c + 1
        out.append(src[m.start():k])
    return out


def test_index_help_folding():
    src = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
    assert "\n<body data-ui-help>\n" in src
    spans = _help_spans(src)
    for t in HELP_LONG:
        assert any(t in h for h in spans), t
    for t in SHORT_VISIBLE:
        assert src.count(t) == 1, t
        assert not any(t in h for h in spans), t
    js = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    assert "document.getElementById('hdrStrip')" in js and "#themeToggle" in js


def test_index_help_toggle_browser():
    pw = pytest.importorskip("playwright.sync_api")
    html = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
    i, j = html.index('<div class="hdr-strip" id="hdrStrip">'), html.index("</div>", html.index('id="themeToggle"')) + 6
    page_html = ("<!doctype html><html><head></head><body data-ui-help>" + html[i:j]
                 + '<div class="surge-warn">⚠️ 짧게<span class="help">긴 설명</span></div></body></html>')
    try:
        with pw.sync_playwright() as p:
            b = p.chromium.launch()
    except Exception as e:  # 브라우저 없음 = 도구 부재
        pytest.skip(str(e))
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content(page_html)
        pg.add_script_tag(path=os.path.join(ROOT, "static", "ui.js"))  # 주석 속 </script> 때문에 인라인 금지
        btn = pg.locator("#hdrStrip .ui-help-btn")
        assert btn.count() == 1
        assert pg.evaluate("document.querySelector('#hdrStrip .ui-help-btn').nextElementSibling.id") == "themeToggle"
        assert not pg.locator(".help").is_visible()
        btn.click()
        assert pg.locator(".help").is_visible()
        b.close()


# v5.412 — 사용자 2026-12-03 "새로만든 버튼 동작 잘하는지 다 확인해" 점검에서 나온 버그 3건
def _const_line(src, name):
    i = src.index(f"const {name} = ")
    return src[i:src.index(";", i) + 1]


def test_tab_hash_label_ignores_badge_browser():
    """홈 화면 링크 #tab=급등·#tab=돈의흐름이 홈으로 떨어지던 버그 — 버튼 안 배지 글자가 탭 이름에 붙었다."""
    pw = pytest.importorskip("playwright.sync_api")
    src = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
    js = "\n".join([_const_line(src, "LPT_PAGES"), _const_line(src, "ABC_GRADE_VIEWS"),
                    _fn(src, "_tabSubPages"), _fn(src, "tabHashParse"), _fn(src, "_tabHashTabs")])
    dom = ('<button data-mode="surge_observe">급등<span class="exp-tag">2주 실험</span></button>'
           '<button data-mode="moneyflow">돈의흐름<span> ●</span></button>'
           '<button data-mode="lowpoint_track">저점일지</button>')
    try:
        with pw.sync_playwright() as p:
            p.chromium.launch().close()
    except Exception as e:
        pytest.skip(str(e))
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.set_content("<body>" + dom + "</body>")
        pg.add_script_tag(content=js + "\nwindow.__r = h => JSON.stringify(tabHashParse(h, _tabHashTabs()));")
        got = {h: json.loads(pg.evaluate(f"__r({json.dumps(h)})")) for h in
               ["#tab=급등", "#tab=돈의흐름", "#tab=저점일지&page=관찰", "#tab=저점일지&page=순위"]}
        b.close()
    assert got["#tab=급등"] == {"mode": "surge_observe", "page": None}
    assert got["#tab=돈의흐름"] == {"mode": "moneyflow", "page": None}
    assert got["#tab=저점일지&page=관찰"] == {"mode": "lowpoint_track", "page": "watch"}
    assert got["#tab=저점일지&page=순위"] == {"mode": "lowpoint_track", "page": "rank"}


def test_index_hashchange_and_add_order():
    """① 스캐너를 연 채 아래 탭 '일지'(같은 페이지 해시만 바뀜)가 무반응이던 버그 — hashchange를 듣는다.
    ② 종목 페이지 '+ 일지'(첫 로드 &add=)가 안 열리던 버그 — 탭 복원(replaceState로 해시 덮어씀)보다 먼저 읽는다."""
    src = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
    i = src.index("window.addEventListener('hashchange', () => {\n  if (!restoreTabFromHash())")
    body = src[i:src.index("});", i)]
    assert "lpSetView(r.page)" in body and "openJournalFromHash()" in body
    cap = src.index("const _ADD_AT_LOAD = ")
    first_restore = src.index("if (!restoreTabFromHash()) applyTabViewState();")
    assert cap < first_restore
    assert src.count("openJournalFromHash(_ADD_AT_LOAD);") == 1
    assert "const a = given || " in _fn(src, "openJournalFromHash")


SABOTAGE = """
1. upsert에서 .KS/.KQ 접미사 정규화 제거         → test_watch_list_upsert_memo_remove FAIL
2. memo 키 없어도 메모를 비움                     → test_watch_list_upsert_memo_remove FAIL
3. remove/upsert를 토큰 쓰기 집합에서 뺌          → test_watch_list_auth_paths FAIL
4. krCode 정규식에서 %3A 제거                     → test_ui_krcode FAIL
5. statusOf 돌파 up 조건에서 vol_ok 빼기          → test_company_summary_status_and_actions FAIL
6. 저점 관찰 무효선 정의 목록에서 help 클래스 빼기 → test_index_help_folding FAIL
7. ui.js에서 #hdrStrip 앵커 빼기(.top만)          → test_index_help_toggle_browser FAIL
8. _tabHashTabs를 전체 textContent로 되돌리기       → test_tab_hash_label_ignores_badge_browser FAIL
9. _ADD_AT_LOAD를 restoreTabFromHash 뒤로 옮기기   → test_index_hashchange_and_add_order FAIL
"""


def test_name_links_go_to_chart_v5472():
    """사용자 2026-12-20 "차트랑 종목 이렇게 … 차트만 보고싶을때가 더 많은데" — 이름 링크 = 차트, 칩 = 종목 페이지(ui.js 한 곳)."""
    import json as _j, os as _o, shutil, subprocess
    import pytest
    src = open(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "static", "ui.js"), encoding="utf-8").read()
    assert src.count("nameLinks();") == 2                       # 처음 + 화면이 바뀔 때마다
    assert src.index("nameLinks();") < src.index("    chips();")  # 칩(TradingView 링크용)보다 먼저 — 바꾼 링크에 칩이 두 번 안 붙게
    if not shutil.which("node"):
        pytest.skip("node 없음")
    i = src.index("function coToChart("); j = src.index("{", i); d = 0
    for k in range(j, len(src)):
        d += (src[k] == "{") - (src[k] == "}")
        if d == 0:
            fn = src[i:k + 1]; break
    js = fn + """
console.log(JSON.stringify([coToChart('/company?q=053300','한국정보인증'), coToChart('/company?q=0013v0.KQ','삼진식품'),
  coToChart('/company?q=053300','종목'), coToChart('/company?q=053300','정보'), coToChart('/company?q=053300','종목 정보 ›'),
  coToChart('/company?q=%ED%95%9C','한'), coToChart('/company','x'), coToChart('/company?q=053300','  ')]))"""
    out = _j.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out[0] == {"code": "053300", "chart": "https://www.tradingview.com/chart/?symbol=KRX:053300"}
    assert out[1]["code"] == "0013V0"
    assert out[2:] == [None] * 6
