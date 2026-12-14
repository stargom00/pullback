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
    main, more = HUB.split('<div class="panel" id="more">')
    assert main.count('href="/plan"') == 1
    assert main.count('class="ic"') == 10                     # 매일 6(기준봉 포함) + 연습·기록 3 + 쉬는 메뉴 버튼
    for stopped in ("tab=종가베팅", "tab=돌파\"", "tab=US눌림목", "tab=저점일지", "/compare"):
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


def test_js_top_sectors_real():
    snap = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "leaders_20261127.json.gz"), "rt", encoding="utf-8"))
    t = _node("topSectors(%s,3)" % json.dumps({"baskets": [{k: b.get(k) for k in ("rank", "name", "ret5", "leaders")} for b in snap["baskets"]]}))
    assert len(t) == 3 and t[0]["name"] == "로봇" and t[0]["leaders"][0] == {"name": "디케이티", "code": "290550"}
