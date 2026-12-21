"""책 스윙 공격(S1) 손절선 = max(몸통 절반 × 0.97, 발바닥) — 사전등록 docs/book_mock_half.md (조건 변경 금지).

원래 과거 검증 스크립트(2026-12-21_book_mock_backtest.py)의 함수를 그대로 불러 쓴다(사본 없음).
실행: python3 scripts/measurements/2026-12-22_book_mock_half_backtest.py   (KR 종가 확정 20:10 KST 뒤)
결과: scripts/measurements/2026-12-22_book_mock_half_backtest.json
"""
import importlib.util
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
Z_NEED = 1.645    # 가설 1개, 한쪽 0.05


def _base_mod():
    spec = importlib.util.spec_from_file_location("bookbt", os.path.join(HERE, "2026-12-21_book_mock_backtest.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    B = _base_mod()
    B.Z_NEED = Z_NEED
    import harness
    import naver_kr
    import scalp_screen as ss
    why = harness.check_run_window(["kr"])
    pages, pst = naver_kr.fetch_market_pages()
    targets = {}
    for market, s in pages:
        if s.get("itemCode") and ss.is_target(s):
            targets[f"{s['itemCode']}.{'KS' if market == 'KOSPI' else 'KQ'}"] = str(s["stockName"])
    if len(targets) < 1500:
        raise SystemExit(f"[중단] 대상 종목 {len(targets)}개 — 전 종목 목록을 제대로 못 받음({pst})")

    def one(t):
        try:
            df = naver_kr.fetch_history(t, days=B.DAYS)
            return t, df if df is not None and not df.empty else None
        except Exception:
            return t, None

    with ThreadPoolExecutor(8) as ex:
        raw = dict(ex.map(one, sorted(targets)))
    fail = sorted(t for t, d in raw.items() if d is None)
    if len(fail) > len(targets) * 0.05:
        raise SystemExit(f"[중단] 일봉 실패 {len(fail)}/{len(targets)}")
    rows, dirty = {}, []
    for t, df in raw.items():
        if df is None:
            continue
        cv = harness.CleanView(df)
        if cv.dirty:
            dirty.append(t)
            continue
        rows[t] = [(ts.strftime("%Y-%m-%d"), float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"]), float(r["Volume"]))
                   for ts, r in cv.full.iterrows()]
    import book_mock as bm
    idx = naver_kr.fetch_index_history("KOSDAQ", days=B.DAYS)
    bench = {str(i.date()): float(x) for i, x in idx["Close"].items()}
    cal = [d for d in sorted(bench) if d >= B.START]
    cal = [d for d in cal if d <= max(r[-1][0] for r in rows.values())]
    cands, bars, n_sig = {}, {}, 0
    for t, rr in rows.items():
        code = t.split(".")[0]
        bars[code] = bm.make_bars([r[:5] for r in rr])
        o, h, l, c, v = (np.array([r[k] for r in rr], float) for k in range(1, 6))
        for i, b in B.swing_signals(o, h, l, c, v).items():
            d = rr[i][0]
            if d < B.START:
                continue
            base = {"date": rr[b["j"]][0], **{k: b[k] for k in b if k != "j"}}
            cands.setdefault(d, {"swing": [], "long": []})["swing"].append({"code": code, "name": targets[t], "base": base})
            n_sig += 1
    random.seed(20261222)
    pool = sorted(t for t in rows if len(rows[t]) >= 650)
    sample = sorted(random.sample(pool, B.CHECK_N))
    bad = {t: B.crosscheck(rows[t]) for t in sample}
    if any(bad.values()):
        raise SystemExit(f"[중단] 벡터 신호 ≠ check(): { {t: b for t, b in bad.items() if b} }")
    out = {"run_window": why, "stamp": harness.run_stamp({t: raw[t] for t in rows}), "universe": len(targets), "fetch_fail": len(fail),
           "dirty_excluded": len(dirty), "used": len(rows), "crosscheck": {"n": len(sample), "bad": 0}, "period": [cal[0], cal[-1]],
           "swing_signals": n_sig, "z_need": Z_NEED}
    defaults = (bm.MAX_POS, bm.STOCK_FRAC)
    bm.S1_STOP = "foot"                                   # 비교용(측정만)
    st_foot = B.run_engine(bm, cal, bars, cands, bench, True)
    bm.MAX_POS, bm.STOCK_FRAC = defaults
    bm.S1_STOP = "half3"                                  # 판정용 — max(몸통 절반 × 0.97, 발바닥)
    st_u = B.run_engine(bm, cal, bars, cands, bench, True)
    bm.MAX_POS, bm.STOCK_FRAC = defaults
    st_a = B.run_engine(bm, cal, bars, cands, bench, False)
    tr = st_u["accounts"]["S1"]["closed"]
    out["judge"] = {"S1": B.judge("S1", tr)}
    out["foot"] = {"S1": B.stats(st_foot["accounts"]["S1"]["closed"])}
    out["open_left"] = {"S1": len(st_u["accounts"]["S1"]["pos"])}
    s = bm.summary(st_a, "S1")
    out["account"] = {"S1": {k: s[k] for k in ("ret_pct", "mdd_pct", "bench_pct", "closed", "win_pct", "missed")}}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(HERE, "2026-12-22_book_mock_half_backtest.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
