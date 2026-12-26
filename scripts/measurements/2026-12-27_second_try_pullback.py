"""하락 추세선 이탈 뒤 1차 상승의 눌림(A)·두 번째 시도(B) — 사전등록 docs/second_try_pullback.md (조건 변경 금지)."""
import glob
import json
import math
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FIVE = {"004170", "086520", "222800", "150900", "003670"}
PEAK_W, DEEP, DOWN_W, BASE_W, MIN_W, SKIP_W, RISE = 260, 0.45, 52, 10, 156, 13, 1.5
D1, D2, PULL_B, VOL_B, MA_B, HOLD, MIN_VAL = 0.382, 0.786, 0.15, 2.0, 224, 52, 10e8
SLIP, COST, Z_NEED, N_NEED, SPLIT = 0.002, 0.0025, 2.24, 100, "2019"


def weekly(d):
    d = d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]
    x = d.assign(val=d["Close"] * d["Volume"], day=d.index, n=1)
    return x.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum", "val": "sum", "day": "first", "n": "sum"}).dropna(subset=["Close"])


def shape(h, l, c, t):
    """주 t까지만 본 모양 → dict | None(많이·오래 빠진 종목이 아님)."""
    if t + 1 < MIN_W:
        return None
    s = max(0, t - PEAK_W + 1)
    p = s + int(np.argmax(h[s:t + 1]))
    if t - p < DOWN_W:
        return None
    b = p + 1 + int(np.argmin(l[p + 1:t + 1]))
    if l[b] > h[p] * DEEP or b - p < DOWN_W:
        return None
    r = {"p": p, "b": b, "peak": h[p], "low": l[b], "esc": None, "h1": None}
    j = np.arange(p + SKIP_W, b + 1)
    lh = np.log(h)
    k = float(np.max((lh[j] - lh[p]) / (j - p)))
    q = np.arange(b + 1, t + 1)
    r["slope"], r["line"] = k, math.exp(lh[p] + k * (t - p))
    up = q[np.log(c[q]) > lh[p] + k * (q - p)]
    if len(up):
        r["esc"] = int(up[0])
        r["h1"] = b + 1 + int(np.argmax(h[b + 1:t + 1]))
    return r


def sig_a(o, h, l, c, t, r):
    if r["esc"] is None or t - r["b"] < BASE_W or r["h1"] < r["esc"] or r["h1"] >= t:
        return None
    H, L = h[r["h1"]], r["low"]
    if H < L * RISE:
        return None
    a = slice(r["h1"] + 1, t + 1)
    pl = float(l[a].min())
    if (H - pl) / (H - L) < D1 or c[a].min() < H - D2 * (H - L):
        return None
    return pl if c[t] > o[t] and c[t] > c[t - 1] and c[t] < H else None


def sig_b(h, l, c, v, ma, t, r):
    if r["esc"] is None or t - r["b"] < BASE_W or t - r["b"] < 3 or not ma[t] > 0 or t < 20:
        return None
    k = r["b"] + 1 + int(np.argmax(h[r["b"] + 1:t]))
    if k < r["esc"] or k >= t - 1 or h[k] < r["low"] * RISE:
        return None
    pl = float(l[k + 1:t].min())
    if pl > h[k] * (1 - PULL_B):
        return None
    return pl if c[t] > h[k] and c[t] > ma[t] and v[t] >= VOL_B * v[t - 20:t].mean() else None


def trade(w, t, stop, bench, dead):
    """→ 결과 dict | None(52주가 안 지남)."""
    o, h, l, c = (w[k].values for k in ("Open", "High", "Low", "Close"))
    i, n = t + 1, len(c)
    if i >= n or (i + HOLD >= n and not dead):
        return None
    px = o[i] * (1 + SLIP)

    def out(e):
        return (o[e], str(w["day"].iloc[e])[:10]) if e < n else (c[-1], str(w["day"].iloc[-1])[:10])
    end = min(i + HOLD, n)
    e = end
    if stop is not None:
        e = next((k + 1 for k in range(i, end) if c[k] < stop), end)
    sell, sd = out(e)
    hs, hd = out(end)
    d0 = str(w["day"].iloc[i])[:10]
    dbl = next((k for k in range(i, end) if h[k] >= px * 2), None)
    dn = next((k for k in range(i, end) if l[k] <= px * 0.7), None)
    r = {"day": d0, "ret": (sell * (1 - COST) / px - 1) * 100, "hold": (hs * (1 - COST) / px - 1) * 100, "dbl": dbl is not None,
         "dn_first": dn is not None and (dbl is None or dn <= dbl), "weeks": e - i, "delisted": bool(dead and end == n and i + HOLD >= n)}
    if bench is not None:
        r["ex"] = r["ret"] - (bench_at(bench, sd) / bench_at(bench, d0) - 1) * 100
    return r


def bench_at(b, day):
    ds, ps = b
    return ps[min(int(np.searchsorted(ds, day)), len(ps) - 1)]


def scan(args):
    code, d, bench, dead = args
    w = weekly(d)
    if len(w) < MIN_W + 2:
        return code, [], []
    o, h, l, c, v, val, nd = (w[k].values.astype(float) for k in ("Open", "High", "Low", "Close", "Volume", "val", "n"))
    ma = pd.Series(c).rolling(MA_B).mean().values
    sigs, deep, seen = [], [], {"A": set(), "B": set()}
    for t in range(MIN_W - 1, len(c)):
        r = shape(h, l, c, t)
        if not r:
            continue
        ok = val[t] / nd[t] >= MIN_VAL
        if ok:
            deep.append(t)
        for kind, pl in (("A", sig_a(o, h, l, c, t, r)), ("B", sig_b(h, l, c, v, ma, t, r))):
            if pl is None or r["b"] in seen[kind]:
                continue
            seen[kind].add(r["b"])
            if ok:
                sigs.append((kind, t, pl))
    st = [t for _, t, _ in sigs]
    wk = [str(x)[:10] for x in w.index]
    rows = []
    for kind, t, pl in sigs:
        x = trade(w, t, pl, bench, dead)
        if x:
            rows.append({"code": code, "kind": kind, "week": wk[t], **x})
    ctl = []
    for t in deep:
        if not any(0 <= t - s <= 52 for s in st):
            x = trade(w, t, None, None, dead)
            if x:
                ctl.append((wk[t], x["hold"], x["dbl"], x["dn_first"]))
    return code, rows, ctl


def half(day):
    return day[:4] + ("H1" if day[5:7] <= "06" else "H2")


def stat(rows, k):
    v = np.array([r[k] for r in rows if r.get(k) is not None], float)
    if not len(v):
        return {"n": 0}
    g = {}
    for r in rows:
        if r.get(k) is not None:
            g[half(r["day"])] = g.get(half(r["day"]), 0) + r[k]
    s = math.sqrt(sum(x * x for x in g.values()))
    return {"n": len(v), "mean": round(float(v.mean()), 2), "median": round(float(np.median(v)), 2), "win": round(float((v > 0).mean() * 100), 1), "z": round(sum(g.values()) / s, 2) if s else 0}


def judge(rows, k):
    a, x, y = stat(rows, k), stat([r for r in rows if r["day"] < SPLIT], k), stat([r for r in rows if r["day"] >= SPLIT], k)
    ok = a["n"] >= N_NEED and x["n"] and y["n"] and a["mean"] > 0 and a["z"] >= Z_NEED and x["mean"] > 0 and y["mean"] > 0
    return {"pass": bool(ok), "all": a, "~2018": x, "2019~": y}


def load():
    import naver_kr
    import scalp_screen as ss
    cache = "/tmp/second_try_raw.pkl"
    if os.path.exists(cache):
        return pickle.load(open(cache, "rb"))
    pages, st = naver_kr.fetch_market_pages()
    names = {s["itemCode"]: str(s["stockName"]) for _, s in pages if s.get("itemCode") and ss.is_target(s) and "스팩" not in str(s["stockName"])}
    if len(names) < 1500:
        raise SystemExit(f"[중단] 상장 {len(names)}개 {st}")
    f = sorted(glob.glob("/tmp/fdrc/data/listing/delisting/*.csv"))[-1]
    x = pd.read_csv(f, dtype=str, encoding="utf-8-sig")
    x = x[x.Market.isin(["KOSPI", "KOSDAQ"]) & (x.SecuGroup == "주권") & (x.DelistingDate >= "2012-01-01") & ~x.Name.str.contains("스팩|기업인수목적") & x.Symbol.str.endswith("0")]
    allc = {s["itemCode"] for _, s in pages if s.get("itemCode")}
    gone = {r.Symbol: (r.Name, r.DelistingDate, r.Reason) for r in x.itertuples() if r.Symbol not in allc}

    def one(c):
        for _ in range(3):
            try:
                d = naver_kr._fetch_sise_history(c, 6500)
                if d is not None and len(d):
                    return c, d[["Open", "High", "Low", "Close", "Volume"]].astype(float)
            except Exception:
                pass
        return c, None
    with ThreadPoolExecutor(12) as ex:
        raw = dict(ex.map(one, sorted(set(names) | set(gone) | {"069500"})))
    pickle.dump((names, gone, os.path.basename(f), raw), open(cache, "wb"))
    return names, gone, os.path.basename(f), raw


def main():
    sys.path[:0] = [ROOT, HERE]
    import harness
    why = harness.check_run_window(["kr"])
    names, gone, src, raw = load()
    f1, f2 = sum(raw[c] is None for c in names), sum(raw[c] is None for c in gone)
    print("상장", len(names), "실패", f1, "| 폐지", len(gone), "실패", f2, src, flush=True)
    if f1 > 0.05 * len(names) or f2 > 0.5 * len(gone):
        raise SystemExit("[중단] 시세 실패가 많음")
    k = raw["069500"]
    k = k[k.Open > 0]
    bench = ([str(i)[:10] for i in k.index], k.Open.values)
    bench = (np.array(bench[0]), bench[1])
    jobs = [(c, raw[c], bench, c in gone) for c in list(names) + list(gone) if raw[c] is not None and c not in FIVE]
    rows, ctl = [], {}
    with ProcessPoolExecutor(2) as ex:
        for c, a, b in ex.map(scan, jobs, chunksize=20):
            rows += a
            for wk, hd, db, dn in b:
                ctl.setdefault(wk, []).append((hd, db, dn))
    if len(rows) < N_NEED or not ctl:
        raise SystemExit(f"[중단] 신호 {len(rows)}")
    for r in rows:
        g = ctl.get(r["week"], [])
        r["ctl"] = r["hold"] - float(np.mean([x[0] for x in g])) if len(g) >= 5 else None
        r["ctl_dbl"] = float(np.mean([x[1] for x in g])) if len(g) >= 5 else None
        r["ctl_dn"] = float(np.mean([x[2] for x in g])) if len(g) >= 5 else None
        r["name"] = names.get(r["code"]) or gone[r["code"]][0]
    out = {"run_window": why, "stamp": harness.run_stamp({c + ".KS": raw[c] for c in names if raw[c] is not None}), "listed": len(names), "gone": len(gone), "fail": [f1, f2], "delist_src": src}
    for kind in "AB":
        R = [r for r in rows if r["kind"] == kind]
        J = {n: judge(R, n) for n in ("ret", "ex", "ctl")}
        q = [r for r in R if r["ctl_dbl"] is not None]
        yr = {}
        for r in R:
            yr.setdefault(r["day"][:4], []).append(r["ret"])
        m = lambda v: round(100 * float(np.mean(v)), 1) if len(v) else None
        out[kind] = {"verdict": "채택" if all(x["pass"] for x in J.values()) else "기각", **J, "dbl": m([r["dbl"] for r in q]), "dbl_ctl": m([r["ctl_dbl"] for r in q]),
                     "dn30_first": m([r["dn_first"] for r in q]), "dn30_first_ctl": m([r["ctl_dn"] for r in q]), "delisted": sum(r["delisted"] for r in R), "gone_codes": sum(r["code"] in gone for r in R),
                     "weeks_median": float(np.median([r["weeks"] for r in R])) if R else None, "year": {y: [len(v), round(float(np.mean(v)), 1)] for y, v in sorted(yr.items())}}
    json.dump({**out, "rows": rows}, open(os.path.join(HERE, "2026-12-27_second_try_pullback.json"), "w"), ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
