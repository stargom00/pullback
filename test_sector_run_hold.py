"""측정 스크립트 2026-12-14_sector_run_hold — 수익 식(같은 금액으로 사서 들고 있기)을 고정. 실행 결과는 보지 않는다.
첫 측정(sector_run_length)이 합성 자료(종목이 같이 움직임)만 써서 '하루 중앙값 누적 ≠ 실제 수익' 결함을 못 잡았다 →
여기선 종목마다 따로 움직이고 한쪽으로 치우친 수익·늦은 상장(NaN)·거래정지(빈 날)를 넣는다."""
import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("srh", os.path.join(HERE, "scripts", "measurements", "2026-12-14_sector_run_hold.py"))
srh = importlib.util.module_from_spec(_s)
_s.loader.exec_module(srh)


def _world(n=420, sectors=12, per=6, seed=0):
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    rng = np.random.default_rng(seed)
    C, baskets = {}, []
    for s in range(sectors):
        mem = []
        for k in range(per):
            r = rng.standard_t(3, n) * 0.02 + np.where(rng.random(n) < 0.02, 0.15, 0.0)     # 꼬리 긴 수익 + 가끔 급등(오른쪽 치우침)
            c = 100 * np.cumprod(1 + np.clip(r, -0.3, 0.3))
            if k == 0:
                c[:150] = np.nan                                                             # 늦은 상장
            if k == 1:
                c[250:260] = np.nan                                                          # 거래정지(빈 날)
            C[f"{s}_{k}"] = c
            mem.append({"ticker": f"{s}_{k}"})
        baskets.append({"id": f"s{s}", "members": mem})
    return pd.DataFrame(C, index=idx), baskets


def test_hold_path_is_what_a_holder_earns():
    C, baskets = _world()
    valid = (C.shift(srh.MIN_BARS - 1).notna() & C.notna()).values
    Cf = C.ffill().values
    cols = list(range(6))
    for t in (120, 200, 255, 300):
        V, m = srh.hold_path(Cf, valid, cols, t, t + 60)
        names = [C.columns[c] for c in m]
        assert ("0_0" in names) == (t >= 150 + srh.MIN_BARS - 1) and ("0_1" in names) == (not (250 <= t < 260 or 310 <= t < 320))   # 빈 날, 그리고 60봉 전이 빈 날이면 값 없음(leaders.MIN_BARS와 같은 규칙)
        direct = np.mean([C[x].ffill().iloc[t + 20] / C[x].iloc[t] for x in names])          # 종목별 실제 수익의 평균
        assert V[0] == pytest.approx(1.0) and V[20] == pytest.approx(direct)
    assert srh.hold_path(Cf, valid, cols, 10, 70)[0] is None                                 # 61봉 전엔 살 종목이 없다


def test_not_the_defective_index():
    """첫 측정의 지수(하루 중앙값 누적)는 실제 보유 수익과 크게 다르다 — 새 식은 보유 수익과 같다."""
    C, baskets = _world(seed=3)
    _score, idx = srh.srl.sector_frames(C, baskets)
    valid = (C.shift(srh.MIN_BARS - 1).notna() & C.notna()).values
    Cf = C.ffill().values
    gaps = []
    for s in range(12):
        cols = [C.columns.get_loc(f"{s}_{k}") for k in range(6)]
        V, m = srh.hold_path(Cf, valid, cols, 200, 400)
        actual = np.mean([Cf[400, c] / Cf[200, c] for c in m])
        assert V[-1] == pytest.approx(actual)
        gaps.append(abs(idx[f"s{s}"].iloc[400] / idx[f"s{s}"].iloc[200] - actual))
    assert max(gaps) > 0.2                                                                    # 이 자료에서 옛 지수는 실제와 20%p 넘게 벌어진다(결함 재현)


def test_outcome_fields():
    C, baskets = _world(seed=5)
    valid = (C.shift(srh.MIN_BARS - 1).notna() & C.notna()).values
    Cf = C.ffill().values
    cols = list(range(6, 12))
    top = np.zeros(len(C), bool)
    top[200:203] = True
    o = srh.outcome(Cf, valid, cols, top, 200)
    V, m = srh.hold_path(Cf, valid, cols, 200, 280)
    assert o["streak"] == 3 and o["n_members"] == len(m) == 5                              # 1_0은 150일에 상장 → 200일엔 아직 61봉 전
    assert o["peak60"] == pytest.approx(V[1:61].max() - 1) and o["peak_day"] == int(np.argmax(V[1:61])) + 1
    assert o["fwd20"] == pytest.approx(V[20] - 1) and o["fwd60"] == pytest.approx(V[60] - 1)
    assert o["trough_before_peak"] == pytest.approx(V[1:o["peak_day"] + 1].min() - 1)
    assert o["after_peak20"] == pytest.approx(V[o["peak_day"] + 20] / V[o["peak_day"]] - 1)
    assert o["pre20"] == pytest.approx(np.mean([Cf[200, c] / Cf[180, c] for c in m]) - 1)
    assert srh.outcome(Cf, valid, cols, top, len(C) - 30) is None                              # 뒤 60봉이 없으면 뺀다


def test_analyze_runs_and_shares_event_definition():
    C, baskets = _world(seed=7)
    res = srh.analyze(C, baskets)
    score, _ = srh.srl.sector_frames(C, baskets)
    evs, _top = srh.srl.events(score)
    assert res["n_events"] == sum(1 for _c, t in evs if t + srh.HORIZON < len(C) and t >= srh.FRESH) > 0
    assert res["baseline"]["n"] > 0 and res["h1"]["verdict"] in ("채택", "기각", "판단 불가")
    src = open(os.path.join(HERE, "scripts", "measurements", "2026-12-14_sector_run_hold.py"), encoding="utf-8").read()
    assert "srl.sector_frames(C, baskets)" in src and "srl.events(score)" in src and 'harness.check_run_window(["kr"])' in src and "harness.run_stamp()" in src
