"""v5.407 전체 메뉴 /hub — 링크가 전부 살아 있는지(스캐너 탭 해시는 index.html의 실제 탭 이름·하위 페이지로, 페이지 링크는 실제 라우트로).
사보타주 확인(2026-12-02, 전부 FAIL 확인 후 원복): 탭 이름 오타 / 저점일지 하위 페이지 오타 / /hub 라우트 제거 / 헤더 메뉴 버튼 제거 / 하위 페이지 메뉴 링크 제거."""
import pytest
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
    """v5.410: 페이지마다 링크 줄 대신 공통 아래 탭(static/ui.js) 한 줄. 스캐너 머리 띠 '⌂ 홈' 2곳."""
    assert IDX.count('href="/hub"') == 2 and IDX.count("⌂ 홈") == 2
    for f in ("index", "track", "leaders", "compare", "company", "hub"):
        src = open(os.path.join(ROOT, "static", f"{f}.html"), encoding="utf-8").read()
        assert src.count('<script src="/static/ui.js?v=') == 1, f
        assert 'class="back"' not in src, f
    ui = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    for href in ("'/hub'", "'/company'", "'/track'", "'/diary'"):
        assert ui.count(href) >= 1, href
    assert HUB.count("claude.ai/artifact/") == 4 and HUB.count("<tr>") >= 15
    assert open(os.path.join(ROOT, "static", "manifest.json"), encoding="utf-8").read().count('"start_url": "/hub"') == 1


def test_home_tiles_v5460():
    """v5.460 홈 위 타일 — 서버 응답을 글로 바꾸는 순수 함수를 node로 실행. 묶음 다섯 개와 /market 링크."""
    import json
    import shutil
    import subprocess
    import pytest
    for lab in ("<h2>시장</h2>", "<h2>내 것</h2>", "<h2>루틴</h2>"):
        assert HUB.count(lab) == 1, lab
    assert HUB.count('href="/market') >= 6 and "tab=돈의흐름" not in HUB and HUB.count('id="more"') == 1
    for u in ("'/api/leaders'", "'/api/theme-money'", "'/api/fib-pullback'", "'/api/watch-list'"):
        assert HUB.count(u) >= 1, u
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = HUB[HUB.index("// ── 순수 함수("):HUB.index("// ── 순수 함수 끝")]
    calls = {
        "m1": 'tileMarket({snapshot:{day:"2026-12-16",verdict:"공격 가능 — 지수가 50일선 위",baskets:[{name:"반도체"},{name:"로봇"},{name:"조선"}]}})',
        "m2": 'tileMarket({snapshot:{day:"2026-12-16",verdict:"쉬기 — 지수가 50일선 아래",baskets:[]}})', "m3": "tileMarket({snapshot:null})",
        "t1": 'tileTheme({ignite:{day:[{nth:1,name:"가"},{nth:3,name:"나"}]},now:{ignite:[]}})',
        "t2": 'tileTheme({ignite:{day:[{nth:1,name:"가"}]},now:{ignite:[{nth:2,name:"다"}]}})', "t3": "tileTheme({ignite:{day:[]},now:null})",
        "f1": 'tileFib({snapshot:{day:"2026-12-16",rows:[{name:"A",today:["start"]},{name:"B",today:[]},{name:"C",today:[0.5]}]}})', "f2": "tileFib({snapshot:null})",
        "w1": 'tileWatch([{name:"x"},{name:"y"},{name:"z"}])', "w2": "tileWatch([])",
    }
    js = blk + "\nconsole.log(JSON.stringify({" + ",".join(f"{k}:{v}" for k, v in calls.items()) + "}));"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["m1"] == {"v": "공격 가능", "s": "12-16 · 반도체 · 로봇", "hot": True} and o["m2"]["v"] == "쉬기" and o["m2"]["hot"] is False and o["m3"]["v"] == "판 없음"
    assert o["t1"] == {"v": "첫 신호 1 · 이어짐 1", "s": "가 · 나", "hot": True} and o["t2"] == {"v": "첫 신호 0 · 이어짐 1", "s": "지금 · 다", "hot": False}
    assert o["t3"]["v"] == "신호 없음" and o["f1"] == {"v": "3종목 · 오늘 2", "s": "A · C", "hot": True} and o["f2"]["v"] == "기록 없음"
    assert o["w1"] == {"v": "3종목", "s": "x · y", "hot": False} and o["w2"]["v"] == "아직 없어"


def test_market_page_v5460():
    import json
    import shutil
    import subprocess
    import pytest
    src = open(os.path.join(ROOT, "static", "market.html"), encoding="utf-8").read()
    for k in ("calendar", "top30", "money", "leaders", "auction"):
        assert src.count(f'data-src="/{k}?embed=1"') == 1, k
    assert src.count('<script src="/static/ui.js?v=') == 1 and src.count("'/api/fib-pullback'") == 1
    ui = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    assert ui.count("get('embed') === '1'") == 1 and ui.count("else tabbar();") == 1
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    row = {"ticker": "443670.KQ", "name": "가<b>", "mine": True, "leg": 1, "today": ["start", 0.5], "stage": "눌림", "start": 10000, "start_date": "2026-11-23",
           "peak": 23710, "peak_date": "2026-12-08", "gain_pct": 137.1, "close": 17000, "days": 5, "vol_keep_pct": 85, "depth": 0.489, "deepest": 0.5,
           "levels": {"0.382": 18473, "0.5": 16855, "0.618": 15237}}
    js = ("const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'})[c]);const TABS=['calendar','top30','money','pullback','leaders','auction'];\n" + blk
          + f"\nconsole.log(JSON.stringify([tabOf('#pullback'),tabOf('#없는것'),tabOf(''),evText('start'),evText(0.5,{{'0.5':52.8}}),evText('broke'),"
          f"rowHtml({json.dumps(row, ensure_ascii=False)},{{'0.5':52.8}}),rowHtml({json.dumps({**row, 'stage': '무효', 'today': ['broke']}, ensure_ascii=False)},{{}}),listHtml([],{{}},'없어'),waveText({{wave_prev_pct:73,wave_top_eok:1088}}),waveText({{wave_prev_pct:140,wave_top_eok:null}}),waveText({{}}),"
          "[0.2,0.382,0.49,0.5,0.618,0.95].map(d=>[zone(d).k,zone(d).label]),"
          "sumHtml([{stage:'눌림',depth:0.1},{stage:'눌림',depth:0.55},{stage:'눌림',depth:0.9},{stage:'무효',depth:0.2}]),"
          f"rowHtml({json.dumps({**row, 'depth': 0.9, 'deepest': 0.9}, ensure_ascii=False)},{{}}),rowHtml({json.dumps({**row, 'depth': 0.1, 'deepest': 0.1}, ensure_ascii=False)},{{}}),"
          f"rowHtml({json.dumps({**row, 'stage': '다시 감', 'today': ['again'], 'depth': -0.07}, ensure_ascii=False)},{{}}),"
          f"rowHtml({json.dumps({**row, 'leg': 2}, ensure_ascii=False)},{{'0.5':52.8}})]));")
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o[:6] == ["pullback", "calendar", "calendar", "눌림 시작", "0.5 닿음 · 과거 52.8%", "무효(시작점 이탈)"]
    assert "가&lt;b&gt;" in o[6] and "내 종목" in o[6] and "1번째 눌림" in o[6] and 'left:48.9%' in o[6] and 'class="c m" style="left:50%">0.5<b>16,855</b>' in o[6] and "거래대금 상승 때의 <b>85%</b>" in o[6]
    # v5.464 눈에 들어오게 — 구간 색 막대 + "지금 가격" 꼬리표 + 깊이 알약(깊이 0.489 = 0.382 지남 구간)
    assert 'class="dp z2">깊이 0.49 · 0.382 지남' in o[6] and o[6].count('class="sg ') == 4 and o[6].count(' cur"') == 1 and 'class="sg z2 cur"' in o[6]
    assert "지금 17,000" in o[6] and "가장 깊었던 곳 <b>0.50</b>" in o[6] and 'class="deep" style="left:50.0%"' in o[6]
    assert "과거 52.8%" in o[6] and "0.5 닿음" in o[17] and "과거" not in o[17]      # v5.494 비율은 첫 눌림만 잰 값
    assert "meter" not in o[7] and 'class="tag bad"' in o[7] and "없어" in o[8]
    assert "meter" not in o[16] and 'class="dp' not in o[16] and 'class="tag good">전고점 돌파' in o[16]      # 다시 간 종목은 깊이 막대 없이 결과만
    assert "앞 파동 거래대금의 <b>73%</b>" in o[9] and "1,088억" in o[9] and 'class="low"' in o[9]   # v5.461 앞 파동보다 줄면 빨강
    assert "앞 파동 거래대금의 <b>140%</b>" in o[10] and 'class="low"' not in o[10] and "억" not in o[10] and o[11] == "" and "앞 파동" not in o[6]
    assert o[12] == [["z1", "얕음"], ["z2", "0.382 지남"], ["z2", "0.382 지남"], ["z3", "0.5 지남"], ["z4", "깊음"], ["z4", "깊음"]]      # 경계값은 지난 쪽
    assert o[13] == '<span class="z1">얕음 1</span><span class="z2">0.382~0.5 0</span><span class="z3">0.5~0.618 1</span><span class="z4">깊음 1</span>'   # 무효는 안 센다
    assert 'class="now" style="right:10.0%"' in o[14] and 'class="now" style="left:10.0%"' in o[15] and "translateX(-50%)" in o[6]   # 꼬리표가 화면 밖으로 안 나가게 끝에선 붙여 정렬


def test_home_chart_first_v5467():
    """사용자 2026-12-17 "차트로 바로보고싶어. 아니면 누를때 선택지를만들어줘" — 검색 = 차트/정보 두 버튼."""
    import subprocess, json as _j, shutil
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "hub.html"), encoding="utf-8").read()
    assert src.count('onclick="goInfo()"') == 1 and src.count('class="sb pri"') == 1
    assert "@app.get(\"/api/resolve\")" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py"), encoding="utf-8").read()
    if not shutil.which("node"):
        pytest.skip("node 없음")
    def fn(name):
        i = src.index("function " + name + "("); j = src.index("{", i); d = 0
        for k in range(j, len(src)):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                return src[i:k + 1]
    js = fn("tvUrl") + fn("chartTarget") + """
console.log(JSON.stringify([chartTarget('053300'), chartTarget('0013V0'), chartTarget('tem'), chartTarget('한국정보인증'), chartTarget('  ')]))"""
    out = _j.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out[0] == {"url": "https://www.tradingview.com/chart/?symbol=KRX%3A053300"}
    assert out[1]["url"].endswith("KRX%3A0013V0") and out[2]["url"].endswith("symbol=TEM")
    assert out[3] == {"lookup": "한국정보인증"} and out[4] is None


def test_home_scene_v5483(monkeypatch):
    """v5.483 홈 그림 — 장 시간 단계(경계 분)·산등성이·바로가기 목적지·/api/home-day(휴장일·코스닥 실패)."""
    import json
    import shutil
    import subprocess
    from datetime import datetime
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = HUB[HUB.index("// ── 순수 함수("):HUB.index("// ── 순수 함수 끝")]
    js = blk + """
console.log(JSON.stringify({p:[0,539,540,929,930,1209,1210,1439].map(m=>phaseOf(m,true)).map(x=>[x.k,x.s,x.sky]),r:phaseOf(600,false).k,
 go:[100,600,1000,1300].flatMap(m=>phaseOf(m,true).go).concat(phaseOf(600,false).go).map(x=>x[0]),
 rg:ridge([10,20,15],100,5,45),none:[ridge(null,9,1,2),ridge([1],9,1,2)],flat:ridge([5,5],10,0,8),bd:[0,1,2].map(i=>band(i,3,100,200)),b1:band(0,1,100,200),pc:[idxPct(0.5),idxPct(-1.972),idxPct(0)]}))"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert [x[0] for x in o["p"]] == ["pre", "pre", "open", "open", "after", "after", "night", "night"] and o["r"] == "rest"
    assert o["p"][0][1:] == ["장 열리기까지 9시간", "night"] and o["p"][1][1:] == ["장 열리기까지 1분", "dawn"] and o["p"][2][1] == "마감까지 6시간 30분"
    assert o["rg"] == [[0, 45], [50, 5], [100, 25]] and o["none"] == [None, None] and o["flat"] == [[0, 8], [10, 8]]      # 높은 값이 위(y 작음)
    assert o["bd"][0][0] == 100 and round(o["bd"][2][1], 6) == 200 and o["bd"][0][0] < o["bd"][1][0] < o["bd"][2][0] and o["b1"] == [100, 200]
    assert o["pc"] == ["+0.50%", "−1.97%", "0.00%"]
    paths = {getattr(x, "path", None) for x in app.app.routes}
    scr = open(os.path.join(ROOT, "static", "screen.html"), encoding="utf-8").read()
    for u in o["go"]:
        p, _, h = u.partition("#")
        assert p in paths, u
        if p == "/screen":
            assert f'data-t="{h}"' in scr, u
        if p == "/":
            assert h.split("tab=")[1] in _tabs().values(), u
    # 서버: 휴장일(12-25)·평일, 코스닥 실패면 null이고 실패는 캐시하지 않는다
    import pandas as pd
    monkeypatch.setattr(app, "_home_day_cache", {})
    monkeypatch.setattr(app.yf, "Ticker", lambda s: (_ for _ in ()).throw(RuntimeError("야후 막힘")))
    monkeypatch.setattr(app.naver_kr, "fetch_index_history", lambda c, days=0: None)
    d = app._home_day_blocking(datetime(2026, 12, 25, 10, tzinfo=app.KST))
    assert d["trading"] is False and d["indices"] == []
    df = pd.DataFrame({"Close": [100.0 + i for i in range(80)]}, index=pd.date_range("2026-09-01", periods=80))
    monkeypatch.setattr(app.naver_kr, "fetch_index_history", lambda c, days=0: df)
    d = app._home_day_blocking(datetime(2026, 12, 22, 10, tzinfo=app.KST))
    assert d["trading"] is True and [x["key"] for x in d["indices"]] == ["kospi", "kosdaq"]      # 나스닥만 실패하면 그것만 빠진다
    assert all(len(x["closes"]) == 60 and x["last"] == 179.0 and x["chg_pct"] == 0.56 for x in d["indices"])
    monkeypatch.setattr(app, "_home_index_closes", lambda k: df if k == "nasdaq" else 1 / 0)
    assert [x["key"] for x in app._home_day_blocking(datetime(2026, 12, 22, 10, tzinfo=app.KST))["indices"]] == ["nasdaq", "kospi", "kosdaq"]
    assert "/api/home-day" in paths and HUB.count("'/api/home-day'") == 1
