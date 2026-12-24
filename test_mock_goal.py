"""v5.502 모의투자 목표판 — 숫자가 결과 파일과 같은지, API, mock.html 순수 함수(node)."""
import asyncio
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import app
import mock_goal as mg

HERE = os.path.dirname(os.path.abspath(__file__))
J = lambda n: json.load(open(os.path.join(HERE, "scripts", "measurements", n), encoding="utf-8"))


def test_evidence_matches_results():
    g, b, m = J("2026-12-25_evidence_gate.json"), J("2026-12-21_book_mock_backtest.json"), J("2026-12-25_method_search.json")
    p = g["plspo_same_events"]
    assert f"{p['n']:,}건" in mg.EVIDENCE["P"]["text"] and f"{p['mean']:.2f}%" in mg.EVIDENCE["P"]["text"] and mg.EVIDENCE["P"]["status"] == "fail"
    for k in ("S1", "S2", "LT"):
        s = b["judge"][k]
        assert s["verdict"] == "기각" and mg.EVIDENCE[k] == {"status": "fail", "text": f"{s['all']['n']:,}건 평균 {s['all']['mean']:.2f}%"}, k
    for x in mg.METHODS:
        q = m["perf"][x["key"]]
        assert (x["month"], x["mdd"]) == (q["month_mean_pct"], q["mdd_pct"]), x
        assert x["key"] == "hold" or m[x["key"]]["verdict"] == "기각"
    import book_mock
    import mock_invest
    assert set(mg.EVIDENCE) == set(book_mock.ACCOUNTS) | set(mock_invest.ACCOUNTS)          # 새 계좌는 증거 줄 없이 못 만든다


def test_api_and_bench(monkeypatch):
    idx = pd.to_datetime(["2026-12-16", "2026-12-17", "2026-12-24"])
    df = pd.DataFrame({"Open": 1.0, "High": 200.0, "Low": 1.0, "Close": [90.0, 100.0, 103.0], "Volume": 1.0}, index=idx)
    monkeypatch.setattr(app, "_mock_goal_cache", {"key": None, "bench": None})
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda *a, **k: None)
    assert json.loads(asyncio.run(app.mock_goal_api()).body)["bench"] is None and app._mock_goal_cache["key"] is None    # 실패는 캐시 안 함
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda *a, **k: df.copy())
    j = json.loads(asyncio.run(app.mock_goal_api()).body)
    assert j["goal"] == 30_000_000 and j["bench"]["ret_pct"] == 3.0 and j["bench"]["start"] == "2026-12-17"
    assert mg.bench([("2026-12-18", 1)]) is None


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_goal_js():
    s = open(os.path.join(HERE, "static", "mock.html"), encoding="utf-8").read()
    blk = s[s.index("// ── 순수 함수("):s.index("// ── 순수 함수 끝")]
    js = blk + "\nconsole.log(JSON.stringify([needKrw(3e7,1),needKrw(3e7,0),monthsTo(1e7,0,3,1e9),monthsTo(0,0,3,1e9),monthsTo(2e9,0,1,1e9),monthsTo(0,1e6,0,3e6),spanText(27),spanText(0),spanText(null),eokT(1.875e9),goalHTML(3e7,1e7,0),evBadge({status:'fail'})]))"
    o = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert o[0] == 3e9 and o[1] is None and o[2] == 156 and o[3] is None and o[4] == 0 and o[5] == 3
    assert o[6:10] == ["2년 3개월", "지금 가능", "100년 넘게", "18.8억"] and "13년" in o[10] and "18.8억" in o[10] and "연습" in o[11] and "기각" in o[11]
