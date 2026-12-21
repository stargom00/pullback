"""책 스윙(S1·S2) + 눌림 거래량 ½ 이하 — 사전등록 docs/book_mock_dry.md (조건 변경 금지).

원래 과거 검증 스크립트(2026-12-21_book_mock_backtest.py)의 함수를 그대로 불러 쓴다(사본 없음).
실행: python3 scripts/measurements/2026-12-21_book_mock_dry_backtest.py   (KR 종가 확정 20:10 KST 뒤)
결과: scripts/measurements/2026-12-21_book_mock_dry_backtest.json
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
DRY_X = 0.5       # 책 "기준봉 거래량의 최대 ½ 이하"
Z_NEED = 1.96     # 가설 2개 Bonferroni(한쪽 0.025)


def _base_mod():
    spec = importlib.util.spec_from_file_location("bookbt", os.path.join(HERE, "2026-12-21_book_mock_backtest.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def dry_ok(V, base_date, end_k):
    """V = {"i": {날짜: k}, "v": [거래량]} · 눌림 구간 = 기준봉 다음 봉 ~ end_k(포함). 빈 구간이면 False."""
    i0 = V["i"].get(base_date)
    if i0 is None or end_k is None:
        return False
    seg = V["v"][i0 + 1:end_k + 1]
    return bool(seg) and max(seg) <= V["v"][i0] * DRY_X


def install_gate(bm, vols, counter):
    """bm._open_pos 앞에 눌림 거래량 조건을 끼운다 — S1 주문(type buy)은 주문 낸 날까지, S2 지정가는 체결 전날까지. LT(target None)는 그대로."""
    orig = bm._open_pos

    def gated(acct, w, day, px_raw):
        if w.get("target") is not None:
            V = vols[w["code"]]
            end_k = V["i"].get(w["made"]) if w.get("type") == "buy" else (V["i"][day] - 1 if day in V["i"] else None)
            if not dry_ok(V, w["base_date"], end_k):
                counter[w.get("type") == "buy" and "S1" or "S2"] += 1
                acct["done"].append(f"{w['code']}|{w['base_date']}")   # 구간은 늘기만 해서 다시 채워지지 않는다
                return "dry_fail"
        return orig(acct, w, day, px_raw)

    bm._open_pos = gated
    bm.MISS_LABEL["dry_fail"] = "눌림 거래량이 기준봉 절반 넘음"
    return orig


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
    bm.S1_STOP = "foot"   # v5.479에서 S1 기본이 몸통 절반으로 바뀜 — 이 측정은 실행 당시 규칙(발바닥)으로 재현
    idx = naver_kr.fetch_index_history("KOSDAQ", days=B.DAYS)
    bench = {str(i.date()): float(x) for i, x in idx["Close"].items()}
    cal = [d for d in sorted(bench) if d >= B.START]
    cal = [d for d in cal if d <= max(r[-1][0] for r in rows.values())]
    cands, bars, vols, n_sig = {}, {}, {}, 0
    for t, rr in rows.items():
        code = t.split(".")[0]
        rr5 = [r for r in rr if min(r[1:5]) > 0]          # make_bars와 같은 봉만
        bars[code] = bm.make_bars([r[:5] for r in rr5])
        vols[code] = {"i": {r[0]: k for k, r in enumerate(rr5)}, "v": [r[5] for r in rr5]}
        o, h, l, c, v = (np.array([r[k] for r in rr], float) for k in range(1, 6))
        for i, b in B.swing_signals(o, h, l, c, v).items():
            d = rr[i][0]
            if d < B.START:
                continue
            base = {"date": rr[b["j"]][0], **{k: b[k] for k in b if k != "j"}}
            cands.setdefault(d, {"swing": [], "long": []})["swing"].append({"code": code, "name": targets[t], "base": base})
            n_sig += 1
    random.seed(20261221)
    pool = sorted(t for t in rows if len(rows[t]) >= 650)
    sample = sorted(random.sample(pool, B.CHECK_N))
    bad = {t: B.crosscheck(rows[t]) for t in sample}
    if any(bad.values()):
        raise SystemExit(f"[중단] 벡터 신호 ≠ check(): { {t: b for t, b in bad.items() if b} }")
    out = {"run_window": why, "stamp": harness.run_stamp({t: raw[t] for t in rows}), "universe": len(targets), "fetch_fail": len(fail),
           "dirty_excluded": len(dirty), "used": len(rows), "crosscheck": {"n": len(sample), "bad": 0}, "period": [cal[0], cal[-1]],
           "swing_signals": n_sig, "dry_x": DRY_X, "z_need": Z_NEED}
    defaults = (bm.MAX_POS, bm.STOCK_FRAC)
    # 비교용(측정만): 조건 없는 같은 규칙
    st_plain = B.run_engine(bm, cal, bars, cands, bench, True)
    bm.MAX_POS, bm.STOCK_FRAC = defaults
    counter = {"S1": 0, "S2": 0}
    install_gate(bm, vols, counter)
    st_u = B.run_engine(bm, cal, bars, cands, bench, True)
    filtered_u = dict(counter)
    bm.MAX_POS, bm.STOCK_FRAC = defaults
    st_a = B.run_engine(bm, cal, bars, cands, bench, False)
    out["judge"], out["plain"], out["open_left"], out["account"] = {}, {}, {}, {}
    for key in ("S1", "S2"):
        tr = st_u["accounts"][key]["closed"]
        B.N_NEED[key] = 100
        out["judge"][key] = B.judge(key, tr)
        out["plain"][key] = B.stats(st_plain["accounts"][key]["closed"])
        out["open_left"][key] = len(st_u["accounts"][key]["pos"])
        s = bm.summary(st_a, key)
        out["account"][key] = {k: s[k] for k in ("ret_pct", "mdd_pct", "bench_pct", "closed", "win_pct", "missed")}
    out["filtered_bases"] = filtered_u
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(HERE, "2026-12-21_book_mock_dry_backtest.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
