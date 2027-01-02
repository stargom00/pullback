"""덜 흔들리는 종목 20개 월 교체 — 사전등록 docs/low_vol_monthly.md (조건 변경 금지). 실행: python3 … [--selftest | --fetch]"""
import json
import math
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOPN, VOL_N, VAL_MIN, PX_MIN, BARS, JUMP = 20, 252, 50e8, 1000, 260, 0.40
BUY, SELL, Z_NEED, N_NEED, SPLIT = 0.002, 0.0045, 1.96, 100, "2019-01"
FIRST, LAST = "2010-05", "2026-10"          # 신호 달(월말)
RAW = "/tmp/low_vol_raw.pkl"


def load():
    import naver_kr
    import scalp_screen as ss
    if os.path.exists(RAW):
        return pickle.load(open(RAW, "rb"))
    pages, st = naver_kr.fetch_market_pages()
    names = {s["itemCode"]: str(s["stockName"]) for _, s in pages if s.get("itemCode") and ss.is_target(s) and "스팩" not in str(s["stockName"])}
    if len(names) < 1500:
        raise SystemExit(f"[중단] 상장 {len(names)}개 {st}")

    def one(c):
        for _ in range(3):
            try:
                d = naver_kr._fetch_sise_history(c, 6520)
                if d is not None and len(d):
                    return c, d[["Open", "High", "Low", "Close", "Volume"]].astype(float)
            except Exception:
                pass
        return c, None
    with ThreadPoolExecutor(12) as ex:
        raw = dict(ex.map(one, sorted(set(names) | {"069500"})))
    pickle.dump((names, raw), open(RAW, "wb"))
    return names, raw


def panel(raw, cal):
    O, C, V = {}, {}, {}
    for t, d in raw.items():
        d = d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]
        if len(d) < BARS:
            continue
        O[t], C[t], V[t] = d["Open"], d["Close"], d["Close"] * d["Volume"]
    return tuple(pd.DataFrame(x).reindex(cal) for x in (O, C, V))


def choose(C, V, i):
    """거래일 위치 i의 종가까지만 보고 → (대상 종목, 종목별 1년 일간 수익률 표준편차). 미래 봉은 읽지 않는다."""
    c, v = C.iloc[max(0, i - 400):i + 1], V.iloc[i - 19:i + 1]
    val = v.fillna(0).mean()
    n = C.iloc[:i + 1].notna().sum()
    ok = (val >= VAL_MIN) & (c.iloc[-1] >= PX_MIN) & (n >= BARS)          # 신호일에 거래가 있는 종목만(정지 중이면 NaN → 제외)
    sd = {}
    for t in ok[ok].index:
        x = c[t].dropna().values[-(VOL_N + 1):]
        r = x[1:] / x[:-1] - 1
        if len(r) >= VOL_N and np.abs(r).max() <= JUMP:
            sd[t] = float(r.std(ddof=1))
    return pd.Series(sd, dtype=float)


def hold_ret(O, C, t, i, j):
    """i일 시가 매수 → j일 시가 매도. 산 날 거래가 없으면 None(못 삼). 판 날 거래가 없으면 그 뒤 첫 시가, 끝까지 없으면 마지막 종가."""
    a = O[t].iat[i]
    if not a > 0:
        return None
    nx = O[t].iloc[j:].dropna()
    b = nx.iloc[0] if len(nx) else C[t].dropna().iloc[-1]
    return float(b / a - 1)


def run(O, C, V, etf, first, last):
    cal = C.index
    ym = cal.strftime("%Y-%m")
    ends = [int(np.where(ym == m)[0][-1]) for m in sorted(set(ym)) if first <= m <= last]
    rows, prev, picks = [], {"low": {}, "high": {}}, []
    for e in ends:
        nxt = sorted(set(ym[e + 1:]))
        i, j = e + 1, int(np.where(ym == nxt[1])[0][0])                   # 다음 달 첫 거래일 시가 → 다다음 달 첫 거래일 시가
        sd = choose(C, V, e).sort_values(kind="stable")
        if len(sd) < 100:
            raise SystemExit(f"[중단] {cal[e]:%Y-%m-%d} 대상 {len(sd)}")
        all_r = {t: hold_ret(O, C, t, i, j) for t in sd.index}
        row = {"month": ym[i], "elig": len(sd), "etf": float(etf.iat[j] / etf.iat[i] - 1), "base": float(np.mean([x for x in all_r.values() if x is not None]))}
        for k, sel in (("low", list(sd.index[:TOPN])), ("high", list(sd.index[-TOPN:]))):
            w = {t: 1 / TOPN for t in sel if all_r[t] is not None}
            ks = set(w) | set(prev[k])
            buy = sum(max(0, w.get(t, 0) - prev[k].get(t, 0)) for t in ks)
            sell = sum(max(0, prev[k].get(t, 0) - w.get(t, 0)) for t in ks)
            row[k] = sum(all_r[t] for t in w) / TOPN - buy * BUY - sell * SELL
            row[k + "_turn"] = buy
            prev[k] = w
        picks.append((ym[i], list(sd.index[:TOPN])))
        rows.append(row)
    return rows, picks


def tz(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def judge(x, months):
    x, a = np.asarray(x, float), np.array([m < SPLIT for m in months])
    s = {"n": len(x), "mean_pct": round(x.mean() * 100, 3), "z": round(tz(x), 2), "a": round(x[a].mean() * 100, 3), "b": round(x[~a].mean() * 100, 3)}
    s["pass"] = bool(len(x) >= N_NEED and s["mean_pct"] > 0 and s["z"] >= Z_NEED and s["a"] > 0 and s["b"] > 0)
    return s


def perf(r):
    r = np.asarray(r, float)
    e = np.cumprod(1 + r)
    dd = (e / np.maximum.accumulate(np.r_[1, e])[1:] - 1).min()
    return {"total_pct": round((e[-1] - 1) * 100, 1), "cagr_pct": round((e[-1] ** (12 / len(r)) - 1) * 100, 2), "month_mean_pct": round(r.mean() * 100, 3), "month_sd_pct": round(r.std(ddof=1) * 100, 2),
            "loss_months_pct": round(float((r < 0).mean()) * 100, 1), "worst_month_pct": round(r.min() * 100, 1), "mdd_pct": round(dd * 100, 1), "need_eok_for_30m": round(0.3 / r.mean(), 1) if r.mean() > 0 else None}


def selftest():
    rng = np.random.default_rng(1)
    cal = pd.bdate_range("2015-01-01", periods=420)
    n = 130
    r = rng.normal(0, 1, (420, n)) * (0.002 + 0.0003 * np.arange(n))
    C = pd.DataFrame(5000 * np.exp(np.cumsum(r, 0)), index=cal, columns=[f"{k:06d}" for k in range(n)])
    O, V = C.shift(1).fillna(5000), C * 0 + 1e10
    sd = choose(C, V, 300)
    C2 = C.copy()
    C2.iloc[301:] = 1.0
    pd.testing.assert_series_equal(sd, choose(C2, V, 300))                # 룩어헤드: 미래 봉을 망가뜨려도 같다
    pd.testing.assert_series_equal(sd, choose(C.iloc[:301], V.iloc[:301], 300))
    assert abs(sd["000000"] - C["000000"].iloc[48:301].pct_change().dropna().std()) < 1e-12 and sd["000000"] < sd["000129"]
    V2 = V.copy()
    V2["000000"] = 1e9
    assert "000000" not in choose(C, V2, 300)
    C3, O3 = C.copy(), O.copy()
    O3.iloc[330:335, 0] = np.nan
    assert abs(hold_ret(O3, C3, "000000", 310, 330) - (O.iat[335, 0] / O.iat[310, 0] - 1)) < 1e-12 and hold_ret(O3, C3, "000000", 331, 350) is None
    O3.iloc[330:, 0] = C3.iloc[330:, 0] = np.nan
    assert abs(hold_ret(O3, C3, "000000", 310, 330) - (C.iat[329, 0] / O.iat[310, 0] - 1)) < 1e-12
    ym = cal.strftime("%Y-%m")
    rows, picks = run(O, C, V, O["000050"], ym[300], ym[330])
    e = np.where(ym == ym[300])[0][-1]
    i, j = e + 1, np.where(ym == rows[1]["month"])[0][0]
    want = np.mean([O[t].iat[j] / O[t].iat[i] - 1 for t in picks[0][1]]) - BUY
    assert abs(rows[0]["low"] - want) < 1e-12 and rows[0]["month"] == ym[i] and rows[0]["low_turn"] == 1.0 or abs(rows[0]["low_turn"] - 1) < 1e-9
    print("selftest ok")


def main():
    sys.path[:0] = [ROOT, HERE]
    import harness
    why = harness.check_run_window(["kr"])
    names, raw = load()
    fail = [c for c in names if raw.get(c) is None]
    print("상장", len(names), "실패", len(fail), flush=True)
    if len(fail) > 0.05 * len(names) or raw.get("069500") is None:
        raise SystemExit("[중단] 시세 실패가 많음")
    if "--fetch" in sys.argv:
        return
    k = raw["069500"]
    k = k[(k["Open"] > 0) & (k["Volume"] > 0)]
    O, C, V = panel({c: raw[c] for c in names if raw[c] is not None}, k.index)
    rows, picks = run(O, C, V, k["Open"], FIRST, LAST)
    ms = [r["month"] for r in rows]
    g = lambda a: np.array([r[a] for r in rows])
    J = {"net": judge(g("low"), ms), "vs_kodex": judge(g("low") - g("etf"), ms), "vs_universe": judge(g("low") - g("base"), ms)}
    x, y = g("etf"), g("low")
    X = np.c_[np.ones(len(x)), x]
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    res = y - X @ b
    se = math.sqrt(res @ res / (len(y) - 2) * np.linalg.inv(X.T @ X)[0, 0])
    yr = {}
    for r in rows:
        yr.setdefault(r["month"][:4], []).append(r)
    cnt = {}
    for _, p in picks:
        for t in p:
            cnt[names[t]] = cnt.get(names[t], 0) + 1
    out = {"run_window": why, "stamp": harness.run_stamp({c + ".KS": d for c, d in raw.items() if d is not None}), "listed": len(names), "fail": len(fail), "months": [ms[0], ms[-1], len(ms)],
           "eligible": [int(g("elig").min()), int(np.median(g("elig"))), int(g("elig").max())], "verdict": "채택" if all(v["pass"] for v in J.values()) else "기각", **J,
           "perf": {n: perf(g(n)) for n in ("low", "high", "base", "etf")}, "perf_2019": {n: perf(g(n)[np.array(ms) >= SPLIT]) for n in ("low", "etf")},
           "beta": round(float(b[1]), 2), "alpha_month_pct": round(float(b[0]) * 100, 3), "alpha_z": round(float(b[0] / se), 2), "turn_month": round(float(g("low_turn").mean()), 3),
           "year": {a: {n: round((np.prod([1 + r[n] for r in v]) - 1) * 100, 1) for n in ("low", "etf", "base")} for a, v in sorted(yr.items())},
           "most_picked": sorted(cnt.items(), key=lambda z: -z[1])[:20], "last_picks": [names[t] for t in picks[-1][1]]}
    json.dump({**out, "monthly": rows}, open(os.path.splitext(os.path.abspath(__file__))[0] + ".json", "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
