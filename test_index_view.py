"""v5.546 지수 화면 — 사용자 2026-12-30 "홈에서 지수먼저보기가 안열려"."""
import json
import os
import subprocess

import pandas as pd
import pytest

import index_view as iv
import leaders as ld
import routine as rt
import study

ROOT = os.path.dirname(os.path.abspath(__file__))
HTML = open(os.path.join(ROOT, "static", "jisu.html"), encoding="utf-8").read()


def _df(n=300, last=None):
    c = [100 + i * 0.1 for i in range(n)]
    if last:
        c[-1] = last
    return pd.DataFrame({"Open": c, "High": [x + 1 for x in c], "Low": [x - 1 for x in c], "Close": c, "Volume": 1.0}, index=pd.bdate_range("2025-01-01", periods=n))


def _node(expr):
    blk = HTML[HTML.index("// ── 순수 함수("):HTML.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-"], input=blk + "\nconsole.log(JSON.stringify(" + expr + "))", capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_view_matches_market_block():
    df = _df(last=90)
    day = str(df.index[-1])[:10]
    v = iv.view("코스피", df, day, True)
    assert {k: v[k] for k in ld.market_block("코스피", df)} == ld.market_block("코스피", df)
    assert v["live"] and not iv.view("코스피", df, day, False)["live"] and not iv.view("코스피", df, "2030-01-01", True)["live"]
    assert v["chg_pct"] == pytest.approx((90 / df["Close"].iloc[-2] - 1) * 100, abs=.01)
    assert len(v["bars"]) == iv.BARS and v["bars"][-1][5] == pytest.approx(v["ma20"], abs=.02) and v["bars"][-1][6] == pytest.approx(v["ma50"], abs=.02)
    p = iv.page([v, iv.view("코스닥", None, day, True)])
    assert p["verdict"].startswith("쉬기") and p["rows"][1]["error"] and p["live"] and iv.page([{"name": "x", "error": "e"}])["verdict"] is None


def test_page_shows_index_and_errors():
    v = iv.view("코스피", _df(last=90), "x", False)
    h = _node(f"[cardHtml({json.dumps(v)},0), cardHtml({{name:'코스닥',error:'못 받음'}},1), sumHtml({{verdict:null}}), pct(0.001,1)]")
    assert "20일선" in h[0] and h[0].count("아래") == 2 and "−" in h[0] and 'id="ch0"' in h[0]
    assert "못 받음" in h[1] and "ch1" not in h[1] and "못 받았어요" in h[2] and h[3] == '<b class="">0.0%</b>'


def test_task_and_lesson_open_the_index_page():
    import app
    paths = {getattr(r, "path", "") for r in app.app.routes}
    assert {"/jisu", "/api/jisu"} <= paths
    idx = next(t for b in rt.blocks("2026-12-30", True) for t in b["tasks"] if t["id"] == "idx")
    assert idx["href"] == "/jisu" and "지수" in idx["short"]
    assert '"/jisu"' in open(os.path.join(ROOT, "study.py"), encoding="utf-8").read() and study.LESSONS
