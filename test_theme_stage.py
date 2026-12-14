"""v5.431 테마 단계 — theme_stage.stage/curve + 화면 순수 함수(node) + 실데이터 판(leaders 픽스처)."""
import gzip
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import theme_stage as ts

HERE = os.path.dirname(os.path.abspath(__file__))


def _b(r5, r20, r60, a20):
    return {"ret5": r5, "ret20": r20, "ret60": r60, "above20": a20}


def test_stage_rules():
    assert ts.stage(_b(0.05, 0.45, 0.6, 0.9)) == "과열"
    assert ts.stage(_b(0.05, 0.20, 0.3, 0.9)) == "상승 중"
    assert ts.stage(_b(-0.01, 0.20, 0.3, 0.5)) == "꺾임"
    assert ts.stage(_b(0.04, 0.05, -0.05, 0.7)) == "막 출발"
    assert ts.stage(_b(0.04, 0.05, 0.15, 0.7)) == "바닥·횡보"      # 60일에 이미 오름 → 막 출발 아님
    assert ts.stage(_b(0.04, 0.05, -0.05, 0.5)) == "바닥·횡보"     # 20일선 위 종목이 적음
    assert ts.stage(_b(-0.03, -0.08, -0.2, 0.2)) == "하락"
    assert ts.stage(_b(0.0, 0.0, 0.0, 0.5)) == "바닥·횡보"
    assert ts.stage(_b(None, 0.1, 0.1, 0.5)) is None


def test_real_snapshot_all_staged():
    snap = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "leaders_20261127.json.gz"), "rt", encoding="utf-8"))
    got = [ts.stage(b) for b in snap["baskets"] if b.get("rank")]
    assert got and all(g in ts.ORDER for g in got)
    robot = next(b for b in snap["baskets"] if b["name"] == "로봇")
    assert ts.stage(robot) == "상승 중"          # 5일 +19.7% · 20일 +12.6%


def test_curve():
    idx = pd.date_range("2026-01-01", periods=80, freq="B")
    up = pd.DataFrame({"Close": [100 * 1.01 ** i for i in range(80)]}, index=idx)
    flat = pd.DataFrame({"Close": [50.0] * 80}, index=idx)
    c = ts.curve([up, up, flat])
    assert len(c) == 60 and abs(c[-1] - 100 * 1.01 ** 60) < 0.2      # 중앙값 = 오르는 종목
    assert ts.curve([up, flat]) == [] and ts.curve([up, up, None, flat.tail(30)]) == []


def test_page_js_and_route():
    import app
    assert "/stage" in {getattr(r, "path", None) for r in app.app.routes}
    src = open(os.path.join(HERE, "static", "stage.html"), encoding="utf-8").read()
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    bs = [{"name": "a", "stage": "막 출발", "ret5": 0.03}, {"name": "b", "stage": "막 출발", "ret5": 0.08}, {"name": "c", "stage": None}, {"name": "d", "stage": "하락", "ret5": -0.1}]
    r = subprocess.run(["node", "-e", blk + f"\nconst g=groupStages({json.dumps(bs)},['막 출발','하락']);console.log(JSON.stringify([g['막 출발'].map(x=>x.name),g['하락'].length]))"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [["b", "a"], 1]
