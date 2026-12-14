"""v5.429 기준봉 — keybar.find(실데이터: 이수스페셜티 2026-12-08 픽스처 등) + board + 화면 순수 함수(node)."""
import gzip
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import keybar as kb

HERE = os.path.dirname(os.path.abspath(__file__))


def _mk(n=40, spike_at=None, pct=0.15, volx=5.0, base=10000.0, vol=1_000_000):
    bars = [[f"d{i:02d}", base, base * 1.01, base * 0.99, base, vol] for i in range(n)]
    if spike_at is not None:
        c = base * (1 + pct)
        bars[spike_at] = [f"d{spike_at:02d}", base, c * 1.02, base * 0.99, c, vol * volx]
    return bars


def test_find_and_positions():
    b = _mk(spike_at=30)
    for i in range(31, 40):
        b[i][1] = b[i][4] = 11200.0; b[i][2] = 11300.0; b[i][3] = 11100.0
    k = kb.find(b)
    assert k["date"] == "d30" and k["pct"] == 15.0 and k["vol_x"] == 5.0 and k["days"] == 9 and k["value_eok"] == 575
    assert k["pos"] == "윗절반" and k["pull_vol"] == 0.2
    for last, pos in ((12000, "고가 위"), (10500, "아랫절반"), (9800, "저가 이탈")):
        b[-1][4] = last
        assert kb.find(b)["pos"] == pos
    assert kb.find(_mk()) is None
    assert kb.find(_mk(spike_at=30, pct=0.09)) is None            # +10% 미만
    assert kb.find(_mk(spike_at=30, volx=2.9)) is None            # 거래량 3배 미만
    assert kb.find(_mk(spike_at=30, vol=100_000)) is None         # 거래대금 200억 미만(57억)
    assert kb.find(_mk(n=60, spike_at=30)) is None                # 20거래일보다 오래됨


def test_real_fixture_has_keybar():
    d = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "ma120_break_20261208.json.gz"), "rt", encoding="utf-8"))
    hits = {}
    for t, rows in d.items():
        bars = [[str(i)[:10], o, h, l, c, v] for i, o, h, l, c, v in zip(rows["index"], rows["Open"], rows["High"], rows["Low"], rows["Close"], rows["Volume"])]
        if bars:
            k = kb.find(bars)
            if k:
                hits[t] = k
    assert hits, "실데이터 픽스처에서 기준봉이 하나도 안 잡힘"
    for k in hits.values():
        assert k["pct"] >= 10 and k["vol_x"] >= 3 and k["value_eok"] >= 200 and k["low"] <= k["mid"] <= k["high"]


def test_board_dedup():
    df = pd.DataFrame([b[1:] for b in _mk(spike_at=30)], columns=["Open", "High", "Low", "Close", "Volume"],
                      index=pd.date_range("2026-10-01", periods=40, freq="B"))
    ranked = [{"rank": 2, "name": "B", "rows": [{"ticker": "1.KS", "name": "가"}]}, {"rank": 1, "name": "A", "rows": [{"ticker": "1.KS", "name": "가"}, {"ticker": "2.KS"}]},
              {"rank": None, "name": "C", "rows": [{"ticker": "1.KS"}]}]
    out = kb.board(ranked, {"1.KS": df, "2.KS": None})
    assert len(out) == 1 and out[0]["sector"] == "A" and out[0]["sector_rank"] == 1 and out[0]["date"] == "2026-11-12"


def test_page_and_js():
    import app
    assert "/keybar" in {getattr(r, "path", None) for r in app.app.routes}
    src = open(os.path.join(HERE, "static", "keybar.html"), encoding="utf-8").read()
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    rows = [{"sector_rank": 7, "days": 1, "pos": "고가 위"}, {"sector_rank": 1, "days": 5, "pos": "윗절반"}, {"sector_rank": 1, "days": 2, "pos": "저가 이탈"}]
    r = subprocess.run(["node", "-e", blk + f"\nconsole.log(JSON.stringify([pick({json.dumps(rows)},true,true).length,pick({json.dumps(rows)},false,false).map(x=>x.days)]))"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [1, [2, 5, 1]]
