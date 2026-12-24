"""더 나은 방법 찾기 1차 — 사전등록 docs/method_search_2026-12-25.md (조건 변경 금지). evidence_gate가 받아 둔 일봉(/tmp/evgate_raw.pkl)을 쓴다."""
import importlib.util
import json
import math
import os
import pickle
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOPN, VAL_MIN, PX_MIN, BUY, SELL, Z_NEED, CAP_MIN = 20, 50e8, 1000, 0.002, 0.0045, 2.24, 1000


def tz(x):
    x = np.asarray(x, float)
    return float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x))))


def judge_m(ex, months):
    ex = np.asarray(ex)
    a = np.array([m <= "2022-12" for m in months])
    s = {"months": len(ex), "ex_mean_pct": round(ex.mean() * 100, 3), "z": round(tz(ex), 2), "a": round(ex[a].mean() * 100, 3), "b": round(ex[~a].mean() * 100, 3)}
    s["verdict"] = "채택" if s["ex_mean_pct"] > 0 and s["z"] >= Z_NEED and s["a"] > 0 and s["b"] > 0 else "기각"
    return s


def perf(r):
    r = np.asarray(r, float)
    e = np.cumprod(1 + r)
    dd = (e / np.maximum.accumulate(np.concatenate([[1], e]))[1:] - 1).min()
    m = r.mean()
    return {"total_pct": round((e[-1] - 1) * 100, 1), "cagr_pct": round((e[-1] ** (12 / len(r)) - 1) * 100, 2), "month_mean_pct": round(m * 100, 3), "month_median_pct": round(float(np.median(r)) * 100, 3),
            "loss_months_pct": round(float((r < 0).mean()) * 100, 1), "worst_month_pct": round(r.min() * 100, 1), "mdd_pct": round(dd * 100, 1), "need_eok_for_30m": round(0.3 / m, 1) if m > 0 else None}


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    why = harness.check_run_window(["kr"])
    sp = importlib.util.spec_from_file_location("eg", os.path.join(HERE, "2026-12-25_evidence_gate.py"))
    eg = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(eg)
    fib = eg._load("2026-12-16_theme_fib_pullback")
    targets, raw = pickle.load(open("/tmp/evgate_raw.pkl", "rb"))
    pages, _ = naver_kr.fetch_market_pages()
    cap = {}
    for m, s in pages:
        v = str(s.get("marketValue") or "").replace(",", "")
        if s.get("itemCode") and v.replace(".", "").isdigit():
            cap[f"{s['itemCode']}.{'KS' if m == 'KOSPI' else 'KQ'}"] = float(v)      # 억 원
    if cap.get("005930.KS", 0) < 1e6:
        raise SystemExit(f"[중단] 시총 단위 이상: 삼성전자 {cap.get('005930.KS')}")
    c1, O, C, V = [], {}, {}, {}
    for t, d in raw.items():
        if d is None:
            continue
        d = d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]
        if len(d) < 90:
            continue
        O[t], C[t], V[t] = d["Open"].astype(float), d["Close"].astype(float), (d["Close"] * d["Volume"]).astype(float)
        o, h, l, c, v = (d[k].values.astype(float) for k in ("Open", "High", "Low", "Close", "Volume"))
        for e in fib.events(c, v):
            leg = e["legs"][0]
            if leg["out"] == "peak_open" or leg.get("conf") is None:
                continue
            x = eg.f5_trade(o, h, l, c, leg, c[leg["start"]])
            if not x or x["x"] is None or c[x["i"]] * v[x["i"]] < eg.MIN_VAL or cap.get(t, 0) * c[x["i"]] / c[-1] < CAP_MIN:
                continue
            c1.append({"month": str(d.index[x["b"]])[:7], "ret": x["ret"], "r": x["r"]})
    out = {"run_window": why, "stamp": harness.run_stamp(), "C1": eg.judge(c1, "ret"), "C1_r": eg.stat(c1, "r")}
    etf = naver_kr.fetch_history("069500.KS", days=3600)
    etf = etf[(etf["Open"] > 0) & (etf["Close"] > 0)]
    cal = etf.index
    O, C, V = pd.DataFrame(O).reindex(cal), pd.DataFrame(C).reindex(cal), pd.DataFrame(V).reindex(cal)
    bars = C.notna().cumsum()
    Cf = C.ffill(limit=10)
    val20 = V.fillna(0).rolling(20).mean()
    mom = Cf.shift(21) / Cf.shift(252) - 1
    near = Cf / Cf.rolling(250, min_periods=200).max()
    Of = O.bfill(limit=10)                         # 그날 거래가 없으면 다음 거래 시가(10일 안)
    ma = etf["Close"].rolling(200).mean()
    pos = pd.Series(range(len(cal)), index=cal)
    ends = [g.index[-1] for _, g in pos.groupby(cal.strftime("%Y-%m"))]
    ends = [d for d in ends if "2019-01" <= d.strftime("%Y-%m") <= "2026-11"] + [cal[-1]]
    R = {k: [] for k in ("C2", "C3", "C2f", "C3f", "base", "C4", "hold")}
    months, prev, nsel = [], {k: {} for k in ("C2", "C3", "C2f", "C3f")}, []
    for a, b in zip(ends, ends[1:]):
        i, last = pos[a] + 1, b == cal[-1]
        j = pos[b] if last else pos[b] + 1
        if j <= i:
            continue
        ok = (val20.loc[a] >= VAL_MIN) & (Cf.loc[a] >= PX_MIN) & (bars.loc[a] >= 260)
        elig = ok[ok].index
        p1 = Cf.iloc[j] if last else Of.iloc[j].fillna(Cf.iloc[j])
        ret = (p1 / Of.iloc[i] - 1)[elig]
        ret = ret.where(ret.notna(), (Cf.iloc[j] / Of.iloc[i] - 1)[elig])
        ret = ret.dropna()
        up = etf["Close"][a] > ma[a]
        s2 = list(mom.loc[a, ret.index].dropna().sort_values(ascending=False).index[:TOPN])
        s3 = list(pd.DataFrame({"n": near.loc[a, ret.index], "v": val20.loc[a, ret.index]}).dropna().sort_values(["n", "v"], ascending=False).index[:TOPN])
        for k, sel in (("C2", s2), ("C3", s3), ("C2f", s2 if up else []), ("C3f", s3 if up else [])):
            w = {t: 1 / TOPN for t in sel}
            buy = sum(max(0, w.get(t, 0) - prev[k].get(t, 0)) for t in set(w) | set(prev[k]))
            sell = sum(max(0, prev[k].get(t, 0) - w.get(t, 0)) for t in set(w) | set(prev[k]))
            R[k].append(float(sum(ret[t] for t in sel) / TOPN) - buy * BUY - sell * SELL)
            prev[k] = w
        R["base"].append(float(ret.mean()))
        e = float((etf["Close"].iloc[j] if last else etf["Open"].iloc[j]) / etf["Open"].iloc[i] - 1)
        R["hold"].append(e)
        R["C4"].append(e if up else 0.0)
        months.append(cal[i].strftime("%Y-%m"))
        nsel.append(len(ret))
    if len(months) < 90 or min(nsel) < 100:
        raise SystemExit(f"[중단] 달 {len(months)} · 대상 최소 {min(nsel)}")
    chg = 0.0
    ups = [x != 0 for x in R["C4"]]
    for i, u in enumerate(ups):                    # 들고 나는 비용
        if u != (ups[i - 1] if i else False):
            R["C4"][i] -= BUY if u else SELL - 0.0020     # ETF는 증권거래세 없음 — 매도 0.25%
    sub = lambda a, b: [x - y for x, y in zip(R[a], R[b])]
    out.update({"months": [months[0], months[-1], len(months)], "eligible": [min(nsel), int(np.median(nsel)), max(nsel)],
                "C2": judge_m(sub("C2", "base"), months), "C3": judge_m(sub("C3", "base"), months), "C4": judge_m(sub("C4", "hold"), months), "perf": {k: perf(v) for k, v in R.items()},
                "monthly": {"months": months, **{k: [round(x * 100, 2) for x in v] for k, v in R.items()}}})
    json.dump(out, open(os.path.join(HERE, "2026-12-25_method_search.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "monthly"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
