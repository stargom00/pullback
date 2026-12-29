"""v5.427 내 매매 계획 /plan — 라우트·링크·순수 함수(node), 홈 정리(쉬는 메뉴로 접힘)."""
import gzip
import json
import os
import re
import shutil
import subprocess

import pytest

import app

HERE = os.path.dirname(os.path.abspath(__file__))
PLAN = open(os.path.join(HERE, "static", "plan.html"), encoding="utf-8").read()
HUB = open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()


def test_route_and_links():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert "/plan" in paths
    for p in set(re.findall(r'href="(/[a-z]+)"', PLAN)):
        assert p in paths, p
    assert PLAN.count('<script src="/static/ui.js?v=') == 1


def test_hub_trimmed():
    """v5.527 — 쓰는 메뉴는 전부 첫 화면(사용자 2026-12-27 "숨어들어가면 내가 잘 안옇게돼"), 안 쓰는 스캐너 탭만 창 안."""
    main, more = HUB.split('<dialog id="more"')
    assert main.count('href="/plan"') == 1
    assert main.count('<a class="t" ') == 4 and main.count('class="tl"') == 12 and main.count('<div class="grp ') == 4
    grp = main.split('<div class="grp ')[1:]
    assert [g.count('class="tl"') for g in grp] == [3, 3, 3, 3]                      # v5.543 열둘
    ui = open(os.path.join(HERE, "static", "ui.js"), encoding="utf-8").read()
    for page in ("/pulls", "/pick", "/diary", "/track", "/watch", "/calendar", "/top30", "/money", "/leaders", "/stage", "/january", "/auction", "/keybar", "/board", "/company", "/screen", "/near", "/drill", "/lynch", "/replay", "/mock", "/chart"):
        assert len(re.findall(r'data-in="[^"]*(?<![a-z])%s(?![a-z0-9])[^"]*"' % page, main)) == 1, page      # 모든 화면은 홈 아이콘 하나에 속한다
    for inn in re.findall(r'class="tl" href="([^"]+)" data-in="([^"]+)"', main):
        ps = inn[1].split()
        assert ps[0] == inn[0]
        if len(ps) > 1 and inn[0] != "/chart":                                         # 합친 화면은 위쪽 탭(ui.js GROUPS)에 전부 있다 — /chart 안에는 회사 탭이 따로 있다
            blk = next(l for l in ui.splitlines() if l.strip().startswith("['") and f"['{inn[0]}'," in l)
            assert all(f"['{p}'" in blk for p in ps), inn
    for stopped in ("tab=종가베팅", "tab=돌파\"", "tab=US눌림목", "tab=저점일지"):
        assert stopped not in main and stopped in more, stopped


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = PLAN[PLAN.index("// ── 순수 함수("):PLAN.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_stage():
    one = {"result_r": 0.5, "checks": {"a": True, "b": True, "c": False}}
    assert _node("drillStage(%s)" % json.dumps([one] * 5 + [{"result_r": None}]))["need"] == 24
    s = _node("drillStage(%s)" % json.dumps([{"result_r": 0.5, "checks": {"a": True, "b": True, "c": True}}] * 30))
    assert s["stage"] == 2 and s["need"] == 0
    assert _node("drillStage(%s)" % json.dumps([{"result_r": -0.5, "checks": {"a": True}}] * 30))["stage"] == 1     # 합계 마이너스
    assert _node("drillStage(%s)" % json.dumps([{"result_r": 0.5, "checks": {"a": False, "b": True}}] * 30))["stage"] == 1   # 체크 50%


def test_js_stage_uses_latest_30():
    good, bad = {"result_r": 0.5, "checks": {"a": True}}, {"result_r": -5, "checks": {"a": False}}
    s = _node("drillStage(%s)" % json.dumps([bad] * 20 + [good] * 30))
    assert (s["all"], s["n"], s["stage"], s["sumR"]) == (50, 30, 2, 15)                     # 옛 20판은 시험에서 빠진다
    assert _node("drillStage(%s)" % json.dumps([good] * 40 + [bad] * 10))["stage"] == 1      # 최근이 나쁘면 못 넘는다
    one = _node("drillStage(%s)" % json.dumps([{"result_r": 10, "checks": {"a": True}}] + [{"result_r": -0.1, "checks": {"a": True}}] * 29))
    assert one["stage"] == 2 and one["sumR"] > 0 and one["noTop"] < 0                       # 한 판 덕분인 것은 숫자로 보인다
    assert _node("drillStage([])")["noTop"] is None
    assert "slice(-50)" not in PLAN


def test_js_top_sectors_real():
    snap = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "leaders_20261127.json.gz"), "rt", encoding="utf-8"))
    t = _node("topSectors(%s,3)" % json.dumps({"baskets": [{k: b.get(k) for k in ("rank", "name", "ret5", "leaders")} for b in snap["baskets"]]}))
    assert len(t) == 3 and t[0]["name"] == "로봇" and t[0]["leaders"][0] == {"name": "디케이티", "code": "290550"}


# ── v5.430 스캐너 첫 화면 ─────────────────────────────────────
IDX = open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()


def test_index_home_trimmed():
    assert IDX.count('id="homeLeadBox"') == 1 and IDX.count("loadHomeLeaders();") == 1
    assert IDX.count("_cal.user = (d.events || []).filter(e => e.source !== 'auto_converge');") == 1      # 빗각×기준선 자동 일정은 달력에서 뺌
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count('"source": "auto_converge"') >= 1      # 서버가 실제로 붙이는 표시와 같은 값(v5.430은 없는 필드를 봤다)
    panel = IDX[IDX.index('id="moreTabsPanel"'):]
    rest = panel[panel.index("쉬는 탭"):]
    for m in ("pullback", "abc", "newlisting", "lowpoint_floor", "themes", "lowpoint_track", "coin_journal"):
        b = f'<button class="tab" data-mode="{m}"'
        assert IDX.count(b) == 1 and b in rest, m


def test_index_home_leaders_rows():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    a = IDX.index("function homeLeadersRows(")
    fn = IDX[a:IDX.index("\nlet _homeLead", a)]
    snap = {"baskets": [{"rank": 2, "name": "B", "ret5": -0.01, "ret20": 0.1, "leaders": []}, {"rank": None, "name": "X"},
                        {"rank": 1, "name": "A", "ret5": 0.05, "ret20": 0.2, "lead_days": 3, "leaders": [{"ticker": "290550.KQ", "name": "디케이티"}]},
                        {"rank": 3, "name": "C", "ret5": 0.02, "ret20": -0.1}, {"rank": 4, "name": "D", "ret5": -0.02, "ret20": -0.1}]}
    r = subprocess.run(["node", "-e", fn + f"\nconsole.log(JSON.stringify(homeLeadersRows({json.dumps(snap)},5).map(x=>[x.name,x.flow,x.lead_days,x.leaders.map(l=>l.code)])))"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [["A", "오르는 중", 3, ["290550"]], ["B", "쉬는 중", 0, []], ["C", "되살아남", 0, []], ["D", "약함", 0, []]]
