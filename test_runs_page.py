"""v5.442 /runs — 측정 leader_after_double 결과 페이지. 화면 자료(static/leader_double.json)가 측정 결과 파일과 같은지 + 순수 함수(node)."""
import json
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
RES = json.load(open(os.path.join(HERE, "scripts", "measurements", "2026-12-14_leader_after_double.json"), encoding="utf-8"))
PAGE = json.load(open(os.path.join(HERE, "static", "leader_double.json"), encoding="utf-8"))


def test_page_data_equals_measurement():
    assert PAGE["sector"] == RES["sector"] and PAGE["stock"] == RES["stock"] and PAGE["as_of"] == RES["last_bar"]
    assert len(PAGE["events"]) == len(RES["sector_events"]) == RES["sector"]["n"] == 35
    for a, b in zip(PAGE["events"], RES["sector_events"]):
        assert all(a[k] == b[k] for k in a)
    assert [e["name"] for e in PAGE["stock_top"]] == [e["name"] for e in RES["stock_top"][:20]]
    assert sum(e["result"] == "win" for e in PAGE["events"]) == 22 and PAGE["sector"]["h1"]["verdict"] == "기각" == PAGE["stock"]["h1"]["verdict"]


def test_route_and_links():
    import app
    assert "/runs" in {getattr(r, "path", None) for r in app.app.routes}
    src = open(os.path.join(HERE, "static", "runs.html"), encoding="utf-8").read()
    assert src.count('<script src="/static/ui.js?v=') == 1 and "/static/leader_double.json" in src and "기각" in src
    for f in ("hub", "stage"):
        assert 'href="/runs"' in open(os.path.join(HERE, "static", f + ".html"), encoding="utf-8").read(), f


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "runs.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js():
    assert _node("[pc(11.4,1), pc(0.78,1), pc(-0.17), pc(0.629), pc(null)]") == ["+1,140%", "+78%", "-17%", "63%", "-"]
    assert _node("[resText('win'), resText('lose'), resText('open')]") == ["성공", "실패", "진행 중"]
    ev = json.dumps(PAGE["events"], ensure_ascii=False)
    assert _node(f"[pickEv({ev},'all').length, pickEv({ev},'win').length, pickEv({ev},'lose').length]") == [35, 22, 12]
    rows = _node(f"sumRows({json.dumps(PAGE['sector'], ensure_ascii=False)})")
    assert rows[0][1] == "63% · 46% · 20% · 11%" and rows[1][1].startswith("+78%") and rows[2][1] == "242거래일" and "기각" in rows[5][1] and "65%" in rows[5][1]
