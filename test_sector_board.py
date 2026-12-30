"""v5.543 섹터 한 표 — 달력·주도 섹터 판과 같은 순서인지, 화면(node), 옛 주소."""
import json
import os
import shutil
import subprocess

import pytest

import app
import leaders
import sector_board as sb
import theme_calendar as tc

ROOT = os.path.dirname(os.path.abspath(__file__))
M = lambda i, *t: {"id": i, "name": i, "members": [{"ticker": x, "name": x} for x in t]}      # noqa: E731
BASK = [M("에스", "a", "b", "c", "d"), M("태양", "b", "c", "e", "f", "g"), M("소프트", "h", "i", "j"), M("한종목", "k", "l")]
NV = [{**M("nv_1", "m", "n", "o"), "name": "지능형로봇"}]
Q = {**{t: (100.0, 1.0) for t in "abcdefghijklmno"}, "a": (900, 29.9), "b": (500, 25), "c": (300, 12), "e": (200, 11), "k": (100, 15), "l": (10, 30), "m": (900, 30), "n": (100, 12)}
SNAP = {"day": "d", "baskets": [{"id": "소프트", "rank": 1, "ret5": .01, "ret20": .31, "ret60": .18, "stage": "상승 중", "lead_days": 3, "leaders": []}, {"id": "에스", "rank": 2, "ret5": .01, "ret20": .06, "ret60": -.14, "stage": None, "leaders": []}]}


def _board(cal="make", snap=SNAP):
    cal = tc.day_record(BASK + NV, Q, {}) if cal == "make" else cal
    return cal, sb.board(BASK, Q, cal, [{"id": "태양", "mult": 4.4, "value_eok": 9, "chg_med": 4}], snap, None, {})


def test_same_order_as_calendar_and_leaders():
    cal, v = _board()
    assert v["today"] == [s["name"] for s in cal["sectors"]] == ["에스", "지능형로봇"]
    r = {x["id"]: x for x in v["rows"]}
    assert r["태양"]["dup"] == "에스" and r["태양"]["rank_today"] == 3 and r["태양"]["mult"] == 4.4                    # 달력에서 겹쳐 빠진 섹터도 표에는 있고 이유가 붙는다
    assert r["nv_1"]["own"] is False and r["nv_1"]["ret20"] is None and r["한종목"]["n_hot"] == 1                        # 50억이 안 되는 종목은 안 센다
    assert v["steady"] == ["소프트", "에스"] and v["both"] == ["에스"] and r["소프트"]["lead_days"] == 3
    assert sorted(x["rank_today"] for x in v["rows"]) == [1, 2, 3, 4, 5]


def test_missing_sources_do_not_break():
    _, v = _board(None, None)
    assert v["steady"] == [] == v["both"] and len(v["rows"]) == 4 and v["rows"][0]["id"] == "에스"
    assert leaders.LEAD_TOP == sb.N_BOTH and tc.N_SECTOR == sb.N_HEAD


def test_routes():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/sectors", "/pullback", "/market", "/api/sector-board"} <= paths and "/api/sector-board" in app._BOT_READ_EXACT_PATHS
    ui = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    import re
    for p in set(re.findall(r"\['(/[a-z0-9]+)(?:#[a-z]+)?', '", ui[ui.index("const GROUPS"):ui.index("function groupOf")])):
        assert p in paths, p


def _node(src, expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    r = subprocess.run(["node", "-"], input=src + f"\nconsole.log(JSON.stringify({expr}))", capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-400:]
    return json.loads(r.stdout)


def test_screen_and_old_address():
    s = open(os.path.join(ROOT, "static", "sectors.html"), encoding="utf-8").read()
    blk = s[s.index("// ── 순수 함수"):s.index("// ── 순수 함수 끝")]
    _, v = _board()
    j = json.dumps({**v, "day": "2026-12-29", "live": False, "flow_day": "2026-12-29", "market": [], "verdict": None}, ensure_ascii=False)
    t, f, d, h = _node(blk, f"(j=>[tableHtml(j,'today',null),tableHtml(j,'flow',null),tableHtml(j,'today','태양'),sumHtml(j)])({j})")
    assert t.index("에스") < t.index("태양") and t.count("data-id=") == 5 and "네이버 테마" in t
    assert f.count("data-id=") == 2 and f.index("소프트") < f.index("에스") and "강세 3일째" in f
    assert "와 겹쳐서 달력에는 에스" in d and "4.4배" in d and "계속 강한 곳" in h and "둘 다" in h
    m = open(os.path.join(ROOT, "static", "market.html"), encoding="utf-8").read()
    assert _node(m[m.index("function go("):m.index("location.replace")], "['#calendar','#pullback','#leaders','','#x'].map(go)") == ["/calendar", "/pullback", "/leaders", "/sectors", "/sectors"]


def test_group_tabs():
    ui = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    blk = ui[ui.index("  const GROUPS"):ui.index("  function groupBar(")]
    o = _node(blk, "[groupOf('/drill')[0],groupOf('/hub'),groupOf('/'),groupOn(groupOf('/screen'),'/screen','#tmr'),groupOn(groupOf('/screen'),'/screen','#swing'),groupOn(groupOf('/top30'),'/top30','')]")
    assert o == ["연습", None, None, "/screen#tmr", "/screen", "/top30"]
