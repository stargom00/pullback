"""측정 스크립트 2026-12-14_sector_run_length — 합성 자료로 정의(점수·새 진입·결과값)를 고정. 실행 결과는 보지 않는다."""
import importlib.util
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
_s = importlib.util.spec_from_file_location("srl", os.path.join(HERE, "scripts", "measurements", "2026-12-14_sector_run_length.py"))
srl = importlib.util.module_from_spec(_s)
_s.loader.exec_module(srl)


def _world(n=400, sectors=12, per=4, hot=0, start=200, length=30):
    """섹터 12개 × 종목 4개, 전부 제자리. hot 섹터만 start일부터 length일 동안 하루 +1% → 그 뒤 제자리."""
    idx = pd.date_range("2024-01-01", periods=n, freq="B")
    rng = np.random.default_rng(0)
    C, baskets = {}, []
    for s in range(sectors):
        mem = []
        for k in range(per):
            r = rng.normal(0, 0.001, n) - 0.0005 * s            # 섹터 번호가 클수록 조금씩 약함(순위가 안 흔들리게)
            if s == hot:
                r[start:start + length] += 0.01
            C[f"{s}_{k}"] = 100 * np.cumprod(1 + r)
            mem.append({"ticker": f"{s}_{k}"})
        baskets.append({"id": f"s{s}", "members": mem})
    return pd.DataFrame(C, index=idx), baskets


def test_events_and_outcomes():
    C, baskets = _world(hot=11)              # 가장 약한 섹터가 200일째부터 오른다
    score, I = srl.sector_frames(C, baskets)
    evs, top = srl.events(score)
    mine = [t for c, t in evs if c == "s11"]
    assert len(mine) == 1 and 200 < mine[0] <= 215          # 며칠 오른 뒤 상위 5에 처음 든다
    o = srl.outcome(I["s11"].values, top["s11"].values, mine[0])
    left = 230 - mine[0]                                      # 남은 상승 일수
    assert abs(o["peak60"] - (1.0045 ** left - 1)) < 0.03   # 하루 +1% − 섹터 11의 기본 −0.55% and abs(o["peak_day"] - left) <= 6
    v = I["s11"].values
    assert abs(o["pre20"] - (v[mine[0]] / v[mine[0] - 20] - 1)) < 1e-12 and o["streak"] >= left and o["fwd60"] <= o["peak60"] + 1e-9
    assert srl.outcome(I["s11"].values, top["s11"].values, len(C) - 10) is None   # 뒤 60봉이 없으면 뺀다


def test_score_matches_leaders_percentile():
    import leaders as ld
    C, baskets = _world(n=120)
    score, _ = srl.sector_frames(C, baskets)
    t = 110
    bs = []
    for b in baskets:
        tk = [m["ticker"] for m in b["members"]]
        c = C[tk].iloc[:t + 1]
        bs.append({"id": b["id"], "n_px": len(tk), "ret5": float((c.iloc[-1] / c.iloc[-6] - 1).median()), "ret20": float((c.iloc[-1] / c.iloc[-21] - 1).median()),
                   "above50": float((c.iloc[-1] > c.iloc[-50:].mean()).mean()), "top20": None})
    ranked = ld.rank_baskets(bs)
    for b in ranked:
        assert abs(b["score"] / 100 - float(score[b["id"]].iloc[t])) < 0.001, b["id"]


def test_analyze_shapes():
    C, baskets = _world(hot=11)
    res = srl.analyze(C, baskets)
    assert res["n_events"] >= 1 and res["h1"]["verdict"] == "판단 불가" and res["baseline"]["n"] > 1000
