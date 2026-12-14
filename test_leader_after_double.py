"""측정 스크립트 2026-12-14_leader_after_double — 사건·끝·성공 정의를 고정. 실행 결과는 보지 않는다.
실데이터: test_fixtures/track_doosan_034020_20261202.json.gz(두산에너빌리티 일봉 종가 — 2025년에 1년 최저의 2배를 넘긴 구간이 있다)."""
import gzip
import importlib.util
import json
import os

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("lad", os.path.join(HERE, "scripts", "measurements", "2026-12-14_leader_after_double.py"))
lad = importlib.util.module_from_spec(_s)
_s.loader.exec_module(lad)
BARS = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt", encoding="utf-8"))
X = np.array([b[4] for b in BARS], float)


def test_scan_real_events_obey_definition():
    evs = lad.scan(X)
    assert len(evs) >= 1                                              # 실데이터에서 사건이 실제로 나온다(0건이면 실패)
    prev_end = 0
    for e in evs:
        i = e["at"]
        lo = X[max(prev_end, i - lad.LOOK):i + 1].min()
        assert e["low"] == lo and X[i] >= 2 * lo and i >= lad.LOOK
        assert not any(X[j] >= 2 * X[max(prev_end, j - lad.LOOK):j + 1].min() for j in range(max(prev_end + 1, lad.LOOK), i))   # 그 전엔 조건을 만족한 날이 없다(처음 닿은 날)
        last = e["end"] if e["end"] is not None else len(X) - 1
        seg = X[i:last + 1]
        run = np.maximum.accumulate(seg)
        if e["end"] is not None:
            assert seg[-1] <= 0.7 * run[-1] and all(seg[k] > 0.7 * run[k] for k in range(len(seg) - 1))
        else:
            assert all(seg > 0.7 * run)
        assert e["peak_vs_low"] == pytest.approx(seg.max() / lo - 1) and e["peak_vs_p0"] == pytest.approx(seg.max() / X[i] - 1)
        assert X[e["peak_at"]] == seg.max() and 0 <= e["max_pullback"] < 0.3
        hit = np.flatnonzero(seg >= 1.5 * X[i])
        assert e["result"] == ("win" if len(hit) else "lose" if e["end"] is not None else "open")
        assert e["levels"] == {str(L): bool(seg.max() >= L * lo) for L in lad.LEVELS}
        prev_end = e["end"] if e["end"] is not None else len(X)


def test_scan_synthetic_paths():
    flat = [100.0] * 260
    up = flat + [150, 210, 260, 330, 300, 320, 400, 270]                 # 210에서 사건(2배), 330 → 고점 400 → 270(0.675배)에서 끝
    e = lad.scan(np.array(up))[0]
    assert e["at"] == 261 and e["p0"] == 210 and e["result"] == "win" and e["end"] == 267 and e["peak_vs_low"] == pytest.approx(3.0)
    assert e["levels"] == {"3": True, "4": True, "6": False, "10": False} and e["max_pullback"] == pytest.approx(1 - 300 / 330) and e["longest_under"] == 2
    down = flat + [210, 220, 150]                                        # 1.5배 전에 고점 −30%
    e = lad.scan(np.array(down))[0]
    assert e["result"] == "lose" and e["end"] == 262 and e["peak_vs_p0"] == pytest.approx(220 / 210 - 1)
    assert lad.scan(np.array(flat + [210, 220, 230]))[0]["result"] == "open"
    again = down + [150.0] * 10 + [290, 310]                             # 끝난 뒤 저점은 끝난 날 이후에서만: 150의 2배 = 300 → 310에서 새 사건
    ev = lad.scan(np.array(again))
    assert [x["at"] for x in ev] == [260, 274] and ev[1]["low"] == 150
    assert lad.scan(np.array(flat + [199.0] * 5)) == [] and lad.scan(np.array([1.0, 3.0] * 100)) == []   # 2배 미만 · 250봉 전


def test_sector_index_is_equal_amount_not_daily_median():
    idx = pd.date_range("2024-01-01", periods=6, freq="B")
    C = pd.DataFrame({"a": [100, 110, 110, 121, 121, 121], "b": [100, 100, 100, 100, 100, 100], "c": [np.nan, 50, 100, 100, np.nan, 100],
                      "d": [10, 10, 10, 10, 10, 20.0]}, index=idx)
    x = lad.sector_index(C, ["a", "b", "c", "d"])
    assert x[0] != x[0]                                                  # 첫날은 수익률이 없다
    assert x[1] == 1.0 and x[2] == pytest.approx(1 + (0 + 0 + 1.0 + 0) / 4)   # 하루 평균(중앙값이면 0%)
    assert x[4] == pytest.approx(x[3])                                    # 빈 날은 직전 종가 = 0%
    assert x[5] == pytest.approx(x[4] * (1 + 1.0 / 4))
    assert np.isnan(lad.sector_index(C, ["a", "b"])).all()                # 3종목 미만


def test_summarize_h1_rule():
    mk = lambda r, d: {"result": r, "date": d, "end": 1, "levels": {str(L): False for L in lad.LEVELS}, "peak_vs_low": 1.0, "peak_vs_p0": 0.1, "days_to_peak": 5,
                       "max_pullback": 0.1, "longest_under": 3}
    win40 = [mk("win", f"2020-01-{i:02d}") for i in range(1, 29)] + [mk("win", f"2021-01-{i:02d}") for i in range(1, 13)]
    assert lad.summarize(win40 + [mk("lose", "2019-01-01")] * 5, [1, 0])["h1"]["verdict"] == "채택"
    assert lad.summarize(win40[:20], [])["h1"]["verdict"] == "판단 불가"
    half = [mk("lose", f"2019-01-{i:02d}") for i in range(1, 21)] + win40[:20]
    h = lad.summarize(half + [mk("open", "2022-01-01")], [])["h1"]
    assert h["verdict"] == "기각" and h["n"] == 40 and h["open"] == 1 and h["p_first_half"] == 0 and h["p_second_half"] == 1
    h = lad.summarize([mk("lose", f"2019-01-{i:02d}") for i in range(1, 21)] + win40 + [mk("win", "2022-02-01")] * 20, [])["h1"]
    assert h["z"] >= lad.Z_NEED and h["p_first_half"] == 0.5 and h["verdict"] == "기각"       # 전체는 넘어도 앞 절반이 절반을 못 넘으면 기각
    src = open(os.path.join(HERE, "scripts", "measurements", "2026-12-14_leader_after_double.py"), encoding="utf-8").read()
    assert 'harness.check_run_window(["kr"])' in src and "harness.run_stamp()" in src
