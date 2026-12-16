"""사전등록 docs/theme_fib_pullback.md 의 정의를 손으로 만든 종가 열로 고정한다(측정 실행 전 — 실데이터 결과는 보지 않음)."""
import importlib.util
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("fib", os.path.join(ROOT, "scripts", "measurements", "2026-12-16_theme_fib_pullback.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

FLAT = [100.0] * 70


def series(tail, vol_base=1000.0, vol_run=10000.0):
    c = np.array(FLAT + tail, dtype=float)
    v = np.array([vol_base] * len(FLAT) + [vol_run] * len(tail), dtype=float)
    return c, v


def test_peak_and_pullback_depth_again():
    # 100 → 200(꼭지) → 150(0.5 되돌림) → 210(전고점 넘음)
    c, v = series([120, 150, 180, 200, 180, 160, 150, 170, 190, 210, 215])
    evs = m.events(c, v)
    assert len(evs) == 1
    e = evs[0]
    l0 = e["legs"][0]
    assert e["s"] == 69 and c[l0["peak"]] == 200 and c[l0["conf"]] == 160            # 200 − 0.25×100 = 175 이하로 처음 닫은 날 = 160
    assert l0["out"] == "again" and c[l0["low"]] == 150 and l0["depth"] == pytest.approx(0.5) and c[l0["end"]] == 210
    assert m.zone(l0["depth"]) == "0.5 부근" and l0["gain"] == pytest.approx(1.0)
    t = l0["touches"]
    assert set(t) == {"0.382", "0.5"}                                                 # 0.618(138.2)·0.786엔 안 닿음
    assert t["0.382"]["entry"] == 160 and t["0.382"]["r"] == pytest.approx((210 - 160) / 60)
    assert t["0.5"]["entry"] == 150 and t["0.5"]["r"] == pytest.approx((210 - 150) / 50)
    assert len(e["legs"]) == 2 and e["legs"][1]["out"] == "peak_open" and e["legs"][1]["start"] == l0["low"]   # 다음 상승은 눌림 저점에서 시작, 꼭지 미정


def test_broke_start_and_touch_skip():
    # 100 → 200 → 시작(100) 아래로: 이탈
    c, v = series([130, 160, 200, 170, 140, 120, 105, 95, 90])
    l0 = m.events(c, v)[0]["legs"][0]
    assert l0["out"] == "broke" and c[l0["end"]] == 95 and l0["depth"] > 1.0 and m.zone(l0["depth"]) == "이탈"
    t = l0["touches"]
    assert t["0.5"]["entry"] == 140 and t["0.5"]["r"] == pytest.approx((95 - 140) / 40)          # 이탈한 날 종가에 판다
    assert t["0.786"]["entry"] == 120 and t["0.786"]["r"] == pytest.approx((95 - 120) / 20)
    # 한 번에 시작 아래로 떨어지면 닿은 날 = 이탈한 날 — 살 수 없으니 뺀다
    c2, v2 = series([130, 160, 200, 180, 90])
    t2 = m.events(c2, v2)[0]["legs"][0]["touches"]
    assert t2["0.5"] == {"i": len(c2) - 1, "skip": True} and "0.382" in t2 and t2["0.382"].get("skip")


def test_three_legs_chain_and_no_double_count():
    # 1파 100→200, 눌림 150, 3파 →300, 눌림 240(= (300−240)/(300−150) 0.4), 5파 →400, 그 뒤 150(3번째 시작 240) 아래로
    tail = [150, 200, 170, 150, 210, 260, 300, 262, 240, 310, 360, 400, 350, 300, 230]
    c, v = series(tail)
    evs = m.events(c, v)
    assert len(evs) == 1
    legs = evs[0]["legs"]
    assert [l["out"] for l in legs] == ["again", "again", "broke"] and [c[l["peak"]] for l in legs] == [200, 300, 400]
    assert [c[l["start"]] for l in legs] == [100, 150, 240]
    assert legs[1]["depth"] == pytest.approx(0.4) and m.zone(0.4) == "얕음"
    assert evs[0]["end"] == len(c) - 1                                                  # 흐름이 끝난 뒤에야 다음 사건을 찾는다


def test_event_gates():
    assert m.events(*series([110, 120, 130, 140, 149, 120, 110])) == []                 # +50% 미만
    # 거래대금 = 종가×거래량: 첫 조건일(종가 150) 하루 평균이 앞 60일(100×1000)의 3배 = 거래량 2,000부터
    assert m.events(*series([150, 200, 170, 150, 210], vol_run=2000.0))[0]["t"] == 70
    assert m.events(*series([150, 200, 170, 150, 210], vol_run=1999.0))[0]["t"] == 71   # 첫날은 2.9985배로 모자라고, 둘째 날까지의 평균(175×1999)으로 채운다
    assert m.events(*series([150, 200, 170, 150, 210], vol_run=1700.0)) == []           # 둘째 날까지도 3배 미만(2.975배) — 그 뒤는 되돌림이 나와 깨끗한 상승이 아니다
    # s~t 사이에 25% 되돌림이 있으면 깨끗한 첫 상승이 아니다: 100→140→128(0.3 되돌림)→160
    c, v = series([140, 128, 160, 175, 150, 181])
    evs = m.events(c, v)
    assert all(e["s"] != 69 for e in evs)
    # 앞 60거래일이 없으면 사건이 아니다
    c = np.array([100.0] * 30 + [150, 200, 170, 150, 210]); v = np.array([1000.0] * 30 + [10000.0] * 5)
    assert m.events(c, v) == []
    # 꼭지가 아직 확정 안 된 진행 중인 상승은 사건으로 안 센다
    assert m.events(*series([130, 160, 200, 210, 220])) == []


def test_open_pullback_is_censored():
    c, v = series([130, 160, 200, 170, 160, 165])
    l0 = m.events(c, v)[0]["legs"][0]
    assert l0["out"] == "open" and l0["touches"]["0.382"]["r"] is None
    s = m.summarize([{"ticker": "a", "month": "2024-01", "year": 2024, "legs": [l0]}])
    assert s["events"] == 1 and s["first_resolved"] == 0 and s["first_open"] == 1 and s["again_pct"] is None and s["touch"]["0.5"]["n"] == 0


def _ev(depth, out="again", month="2024-01", r05=None, gain=1.0, n_conf=1, ticker="a"):
    t = {} if r05 is None else {"0.5": {"i": 1, "entry": 1.0, "r": r05}}
    legs = [{"out": out, "depth": depth, "touches": t, "gain": gain, "conf": 5}] + [{"out": "again", "depth": 0.3, "touches": {}, "gain": 0.5, "conf": 9}] * (n_conf - 1)
    return {"ticker": ticker, "month": month, "year": int(month[:4]), "legs": legs}


def test_summarize_zones_h1_and_touch():
    evs = [_ev(0.30), _ev(0.50, r05=1.0), _ev(0.60, r05=0.5, month="2024-02"), _ev(0.90, r05=0.2, month="2024-02"), _ev(1.0, r05=0.1, month="2024-03"),
           _ev(1.3, out="broke", r05=-1.2, month="2024-03"), _ev(0.5, out="open")]
    s = m.summarize(evs)
    assert s["events"] == 7 and s["first_resolved"] == 6 and s["first_open"] == 1 and s["again_n"] == 5 and s["again_pct"] == pytest.approx(83.3)
    assert {k: z["n"] for k, z in s["zones"].items()} == {"얕음": 1, "0.5 부근": 1, "0.618 부근": 1, "깊음": 2}      # 깊이 1.0으로 버틴 것도 깊음
    assert s["zones"]["0.5 부근"]["density"] == pytest.approx(0.2 / 0.10) and s["h1"]["share"] == pytest.approx(0.4) and s["h1"]["p0"] == pytest.approx(0.3067, abs=1e-4)
    t = s["touch"]["0.5"]
    assert t["n"] == 5 and t["r_mean"] == pytest.approx(0.12) and t["again_pct"] == 80.0
    # 월 묶음 z: 달별 합 [1.0, 0.7, -1.1] → 0.6 / sqrt(1 + 0.49 + 1.21)
    assert t["z"] == pytest.approx(round(0.6 / (1 + 0.49 + 1.21) ** 0.5, 2))
    months = {"2024-01": [0, 1], "2024-02": [1, 0], "2024-03": [0]}
    x = [sum(v) - m.H1_P0 * len(v) for v in months.values()]
    assert s["h1"]["z"] == pytest.approx(round(sum(x) / sum(a * a for a in x) ** 0.5, 2))
    s3 = m.summarize([_ev(0.5, n_conf=3), _ev(0.5, n_conf=2), _ev(0.5), _ev(0.5)])
    assert s3["legs"]["ge2_pct"] == 50.0 and s3["legs"]["ge3_pct"] == 25.0 and s3["legs"]["dist"] == {"1": 2, "2": 1, "3": 1}


def test_leaders():
    evs = [_ev(0.5, gain=1.0, ticker="a"), _ev(0.5, gain=2.0, ticker="b"), _ev(0.5, gain=0.6, ticker="c"), _ev(0.5, gain=5.0, ticker="d"), _ev(0.5, gain=0.7, ticker="e")]
    pos = {"a": 100, "b": 105, "c": 110, "d": 300, "e": 100}
    themes = {"a": {1}, "b": {1, 2}, "c": {2}, "d": {1}, "e": {9}}
    m.mark_leaders(evs, themes, lambda e: pos[e["ticker"]])
    by = {e["ticker"]: (e["peers"], e["leader"]) for e in evs}
    assert by["b"] == (3, True) and by["a"] == (2, False) and by["c"] == (2, False)      # b는 a·c와 테마를 같이 하고 ±10일 안 — 3건 중 최대
    assert by["d"] == (1, False) and by["e"] == (1, False)                               # 날짜가 멀거나 테마가 다르면 묶이지 않는다


def test_verdict_needs_all_three():
    def S(share, z, n, r, rz, rn):
        return {"h1": {"share": share, "z": z, "n": n}, "touch": {"0.5": {"r_mean": r, "z": rz, "n": rn}}}
    ok = m.verdict(S(0.40, 3.0, 500, 0.2, 2.5, 300), S(0.39, 1.0, 200, 0.1, 1.0, 100), S(0.41, 1.0, 300, 0.3, 1.0, 200))
    assert ok["H1"] == "채택" and ok["H2"] == "채택"
    assert m.verdict(S(0.40, 2.2, 500, 0.2, 2.5, 300), S(0.39, 1, 200, 0.1, 1, 100), S(0.41, 1, 300, 0.3, 1, 200))["H1"] == "기각"       # z 부족
    assert m.verdict(S(0.40, 3.0, 99, 0.2, 2.5, 300), S(0.39, 1, 200, 0.1, 1, 100), S(0.41, 1, 300, 0.3, 1, 200))["H1"] == "기각"        # n 부족
    assert m.verdict(S(0.40, 3.0, 500, 0.2, 2.5, 300), S(0.29, 1, 200, -0.1, 1, 100), S(0.41, 1, 300, 0.3, 1, 200)) == \
        {"H1": "기각", "H2": "기각", "H1_half_same": False, "H2_half_same": False, "z_need": 2.24, "n_need": 100}                        # 반분 방향이 다르다


def test_constants_match_registration():
    doc = open(os.path.join(ROOT, "docs", "theme_fib_pullback.md"), encoding="utf-8").read()
    assert (m.LOOK, m.GAIN, m.RET, m.BASE, m.VAL_X) == (20, 1.5, 0.25, 60, 3.0) and m.TOUCH == (0.382, 0.5, 0.618, 0.786)
    assert m.ZONES == (("얕음", 0.25, 0.45), ("0.5 부근", 0.45, 0.55), ("0.618 부근", 0.55, 0.68), ("깊음", 0.68, 1.0))
    assert (m.Z_NEED, m.N_NEED, m.PEER_BARS, m.PEER_MIN, m.DAYS) == (2.24, 100, 10, 3, 3300)
    for s in ("× 1.5", "25% 되돌림", "60거래일 평균의 3배", "[0.45, 0.55)", "[0.55, 0.68)", "0.3067", "z ≥ 2.24", "±10거래일"):
        assert s in doc, s
