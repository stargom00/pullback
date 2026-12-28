"""매집봉 뒤 조용한 날 종가 매수 — 사전등록 docs/jongga_quiet_day.md (조건 변경 금지)."""
import importlib.util
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LOOK, UP, VMULT, VAL, NEAR, SHRINK, LO, HI = 5, .10, 5.0, 50e8, 1.05, .5, -.05, .03
SLIP, COST, TARGET, LIMIT, CTL_VAL = .002, .0025, 1.05, 1.31, 10e8
FROM, TO, SPLIT, Z_NEED, N_NEED = "2012-01-01", "2026-12-23", "2020", 2.24, 100


def clean(d):
    return d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]


def signals(d):
    """봉마다 신호 여부 — 그 봉까지의 값만 쓴다."""
    o, c, v = (d[k].values.astype(float) for k in ("Open", "Close", "Volume"))
    n = len(c)
    sig = np.zeros(n, bool)
    if n < 31:
        return sig
    ma = pd.Series(c).rolling(5).mean().values
    avg = pd.Series(v).rolling(20).mean().shift(1).values
    ret = np.r_[np.nan, c[1:] / c[:-1] - 1]
    with np.errstate(invalid="ignore"):
        big = (ret >= UP) & (c > o) & (v >= VMULT * avg) & (c * v >= VAL)
        day = (ma > np.r_[np.nan, ma[:-1]]) & (c >= ma) & (c <= ma * NEAR) & (ret >= LO) & (ret <= HI)
    for i in np.flatnonzero(day):
        if i < 30:
            continue
        k = [j for j in range(i - LOOK, i) if big[j]]
        sig[i] = bool(k) and v[i] <= SHRINK * max(v[j] for j in k)
    return sig


def exits(d):
    """봉마다 (S, O, 시가매수 S, 닿음, 다음 봉이 정상) — 비용 포함 수익 %, 마지막 봉은 nan."""
    o, h, c = (d[k].values.astype(float) for k in ("Open", "High", "Close"))
    no, nh, nc = (np.r_[x[1:], np.nan] for x in (o, h, c))

    def rule(base, buy):
        t = base * TARGET
        half = np.where(no >= t, no, np.where(nh >= t, t, nc))
        return ((half + nc) / 2 * (1 - COST) / (buy * (1 + SLIP)) - 1) * 100
    return rule(c, c), (no * (1 - COST) / (c * (1 + SLIP)) - 1) * 100, rule(no, no), nh >= c * TARGET, nh <= c * LIMIT


def stat(rows, k):
    x = np.array([r[k] for r in rows if r.get(k) is not None], float)
    if not len(x):
        return {"n": 0}
    g = {}
    for r in rows:
        if r.get(k) is not None:
            g[r["day"][:7]] = g.get(r["day"][:7], 0) + r[k]
    s = math.sqrt(sum(a * a for a in g.values()))
    return {"n": len(x), "mean": round(float(x.mean()), 3), "median": round(float(np.median(x)), 3), "win": round(float((x > 0).mean() * 100), 1), "z": round(sum(g.values()) / s, 2) if s else 0}


def judge(rows, k):
    a, p, q = stat(rows, k), stat([r for r in rows if r["day"] < SPLIT], k), stat([r for r in rows if r["day"] >= SPLIT], k)
    ok = a["n"] >= N_NEED and p["n"] and q["n"] and a["mean"] > 0 and a["z"] >= Z_NEED and p["mean"] > 0 and q["mean"] > 0
    return {"pass": bool(ok), "all": a, "~2019": p, "2020~": q}


def main():
    sys.path[:0] = [ROOT, HERE]
    import harness
    why = harness.check_run_window(["kr"])
    sp = importlib.util.spec_from_file_location("st", os.path.join(HERE, "2026-12-27_second_try_pullback.py"))
    st = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(st)
    names, gone, src, raw = st.load()
    f1, f2 = sum(raw[c] is None for c in names), sum(raw[c] is None for c in gone)
    if f1 > .05 * len(names) or f2 > .5 * len(gone):
        raise SystemExit("[중단] 시세 실패가 많음")
    k = clean(raw["069500"])
    kd = {str(i)[:10]: (cl, no, nc) for i, cl, no, nc in zip(k.index, k.Close, np.r_[k.Open.values[1:], np.nan], np.r_[k.Close.values[1:], np.nan])}
    rows, csum, bad = [], {}, 0
    for code in list(names) + list(gone):
        if raw[code] is None:
            continue
        d = clean(raw[code])
        if len(d) < 32:
            continue
        sig, (s, op, late, hit, ok) = signals(d), exits(d)
        days = [str(x)[:10] for x in d.index]
        val = d.Close.values * d.Volume.values
        for i in range(30, len(d) - 1):
            if not FROM <= days[i] <= TO:
                continue
            if not ok[i]:
                bad += int(sig[i])
                continue
            if sig[i]:
                rows.append({"code": code, "name": names.get(code) or gone[code][0], "day": days[i], "S": s[i], "O": op[i], "late": late[i], "hit": bool(hit[i]), "val": val[i], "gone": code in gone})
            elif val[i] >= CTL_VAL:
                q = csum.setdefault(days[i], [0, 0., 0.])
                q[0] += 1; q[1] += s[i]; q[2] += op[i]
    if len(rows) < N_NEED:
        raise SystemExit(f"[중단] 신호 {len(rows)}")
    for r in rows:
        x, q = kd.get(r["day"]), csum.get(r["day"])
        r["S_ex"], r["O_ex"] = (r["S"] - (x[2] / x[0] - 1) * 100, r["O"] - (x[1] / x[0] - 1) * 100) if x else (None, None)
        r["S_ctl"], r["O_ctl"] = (r["S"] - q[1] / q[0], r["O"] - q[2] / q[0]) if q and q[0] >= 20 else (None, None)
        r["S_O"] = r["S"] - r["O"]
    out = {"run_window": why, "stamp": harness.run_stamp({c + ".KS": raw[c] for c in names if raw[c] is not None}), "listed": len(names), "gone": len(gone), "fail": [f1, f2], "delist_src": src, "limit_dropped": bad, "gone_rows": sum(r["gone"] for r in rows)}
    for h in "SO":
        J = {n: judge(rows, n) for n in (h, h + "_ex", h + "_ctl")}
        out[h] = {"verdict": "채택" if all(x["pass"] for x in J.values()) else "기각", **J}
    yr = {}
    for r in rows:
        yr.setdefault(r["day"][:4], []).append((r["S"], r["O"]))
    out["only"] = {"hit5": round(100 * float(np.mean([r["hit"] for r in rows])), 1), "S_minus_O": stat(rows, "S_O"), "S_val10": stat([r for r in rows if r["val"] >= CTL_VAL], "S"), "late_open_buy": stat(rows, "late"),
                   "year": {y: [len(v), round(float(np.mean([a for a, _ in v])), 2), round(float(np.mean([b for _, b in v])), 2)] for y, v in sorted(yr.items())}}
    json.dump({**out, "rows": rows}, open(os.path.join(HERE, "2026-12-28_jongga_quiet_day.json"), "w"), ensure_ascii=False, default=float)
    print(json.dumps(out, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
