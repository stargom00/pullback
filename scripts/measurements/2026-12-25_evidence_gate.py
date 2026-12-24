"""증거 문과 0.5 눌림 계좌 — 사전등록 docs/evidence_gate.md (조건 변경 금지).
실행: python3 scripts/measurements/2026-12-25_evidence_gate.py  → 같은 이름 .json"""
import importlib.util
import json
import math
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SLIP, COST, MIN_VAL, L = 0.002, 0.0025, 10e8, "0.5"
Z_NEED, N_NEED, SPLIT, SEED = 2.24, 100, "2023-01", 10_000_000
GATE_DD, GATE_N, GATE_T, OLD_DAYS, RUN_DAYS = -0.05, 15, -1.0, 60, 120
CAP, MAXPOS = 0.20, 10


def _load(name):
    sp = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def f5_trade(o, h, l, c, leg, start_px):
    """→ {i(신호), b(매수 idx), x(매도 idx|None), px, out, ret, r} 또는 None(안 삼)."""
    t = leg.get("touches", {}).get(L)
    if not t or t.get("skip") or t["i"] + 1 >= len(c):
        return None
    P, b = c[leg["peak"]], t["i"] + 1
    if o[b] <= start_px or o[b] >= P:
        return None
    px = o[b] * (1 + SLIP)
    k = next((k for k in range(b, len(c)) if c[k] > P or c[k] < start_px), None)
    if k is None or k + 1 >= len(c):
        return {"i": t["i"], "b": b, "x": None, "px": px, "stop": start_px}
    sell = o[k + 1] * (1 - COST)
    return {"i": t["i"], "b": b, "x": k + 1, "px": px, "stop": start_px, "sell": sell, "ret": (sell / px - 1) * 100, "r": (sell - px) / (px - start_px), "days": k + 1 - b}


def plspo_trade(o, h, l, c, leg, start_px):
    """지금 플스포 계좌 규칙의 산 몫 기준 수익률(%) — 끝나지 않았으면 None."""
    P = c[leg["peak"]]
    ts = sorted(t["i"] for k, t in leg.get("touches", {}).items() if k in ("0.382", "0.5", "0.618") and not t.get("skip"))
    if not ts:
        return None
    paid = got = sh = 0.0
    half = False
    k = ts[0] + 1
    while k < len(c):
        if not half:
            for i in ts:
                if i + 1 == k and start_px < o[k] < P:
                    q = 1 / (o[k] * (1 + SLIP))
                    paid, sh = paid + 1, sh + q
        if sh > 0:
            if not half and h[k] >= P and k > ts[0] + 1:
                q = sh / 2
                got, sh, half = got + q * max(o[k], P) * (1 - COST), sh - q, True
            ma5 = c[max(0, k - 4):k + 1].mean()
            if c[k] < start_px or (half and c[k] < ma5):
                if k + 1 >= len(c):
                    return None
                got += sh * o[k + 1] * (1 - COST)
                return (got / paid - 1) * 100
        elif paid == 0 and k > ts[-1] + 1:
            return None
        k += 1
    return None


def month_z(rows, val):
    g = {}
    for r in rows:
        g[r["month"]] = g.get(r["month"], 0.0) + r[val]
    d = math.sqrt(sum(x * x for x in g.values()))
    return sum(g.values()) / d if d else 0.0


def stat(rows, val):
    v = [r[val] for r in rows]
    if not v:
        return {"n": 0}
    return {"n": len(v), "mean": round(float(np.mean(v)), 3), "median": round(float(np.median(v)), 3), "win_pct": round(100 * float(np.mean(np.array(v) > 0)), 1),
            "z": round(month_z(rows, val), 2)}


def judge(rows, val):
    s, a, b = stat(rows, val), stat([r for r in rows if r["month"] < SPLIT], val), stat([r for r in rows if r["month"] >= SPLIT], val)
    if s["n"] < N_NEED or not a["n"] or not b["n"]:
        return {"verdict": "판단 불가", "all": s, "a": a, "b": b}
    ok = s["mean"] > 0 and s["z"] >= Z_NEED and a["mean"] > 0 and b["mean"] > 0
    return {"verdict": "채택" if ok else "기각", "all": s, "a": a, "b": b}


def account(trades, cal, closes, risk, start, days=None):
    """trades = [{code, buy_day, sell_day|None, px, sell, stop, val}] → 날마다 [day, 평가액], 끝난 매매 [(day, ret)]"""
    ds = [d for d in cal if d >= start][:days]
    by, eq, cash, pos, curve, closed = {}, SEED, float(SEED), {}, [], []
    for t in trades:
        by.setdefault(t["buy_day"], []).append(t)
    for d in ds:
        for code in [k for k, p in pos.items() if p["t"]["sell_day"] and p["t"]["sell_day"] <= d]:
            p = pos.pop(code)
            cash += p["sh"] * p["t"]["sell"]
            closed.append((d, (p["t"]["sell"] / p["t"]["px"] - 1) * 100))
        for t in sorted(by.get(d, []), key=lambda t: -t["val"]):
            if t["code"] in pos or len(pos) >= MAXPOS:
                continue
            sh = math.floor(min(eq * risk / (t["px"] - t["stop"]), eq * CAP / t["px"], cash / t["px"]))
            if sh > 0:
                pos[t["code"]] = {"t": t, "sh": sh, "last": t["px"]}
                cash -= sh * t["px"]
        for code, p in pos.items():
            p["last"] = closes[code].get(d, p["last"])
        eq = cash + sum(p["sh"] * p["last"] for p in pos.values())
        curve.append((d, eq))
    return curve, closed


def curve_stats(curve):
    e = np.array([x[1] for x in curve])
    m = {}
    for d, v in curve:
        m[d[:7]] = v
    mv = [SEED] + list(m.values())
    mr = np.array([b / a - 1 for a, b in zip(mv, mv[1:])]) * 100
    peak = np.maximum.accumulate(np.concatenate([[SEED], e]))[1:]
    yrs = len(e) / 245
    mean = float(mr.mean())
    return {"months": len(mr), "total_pct": round((e[-1] / SEED - 1) * 100, 1), "cagr_pct": round(((e[-1] / SEED) ** (1 / yrs) - 1) * 100, 2), "month_mean_pct": round(mean, 3),
            "month_median_pct": round(float(np.median(mr)), 3), "month_worst_pct": round(float(mr.min()), 2), "loss_months_pct": round(100 * float((mr < 0).mean()), 1),
            "mdd_pct": round(float((e / peak - 1).min()) * 100, 2), "need_eok_for_30m": round(0.3 / (mean / 100), 1) if mean > 0 else None,
            "by_year": {y: round((v1 / v0 - 1) * 100, 1) for y, v0, v1 in _years(curve)}}


def _years(curve):
    last, prev = {}, SEED
    for d, v in curve:
        last[d[:4]] = v
    for y, v in last.items():
        yield y, prev, v
        prev = v


def gate(curve, closed):
    """→ (멈춘 날 번호 1부터|None, 그때 손익 %, 이유)."""
    for i, (d, e) in enumerate(curve, 1):
        r = [x for day, x in closed if day <= d]
        if e / SEED - 1 <= GATE_DD:
            return i, (e / SEED - 1) * 100, "−5%"
        if len(r) >= GATE_N and np.mean(r) < 0 and np.std(r, ddof=1) > 0 and np.mean(r) / (np.std(r, ddof=1) / math.sqrt(len(r))) <= GATE_T:
            return i, (e / SEED - 1) * 100, "15건·t"
    return None, None, None


def gate_table(runs):
    """runs = [(시작일, curve, closed)] — 멈춤 vs 60거래일째."""
    rows = []
    for s, cv, cl in runs:
        if len(cv) < RUN_DAYS:
            continue
        i, pnl, why = gate(cv, cl)
        rows.append({"start": s, "stop_day": i, "stop_pnl": pnl and round(pnl, 2), "why": why, "d60": round((cv[OLD_DAYS - 1][1] / SEED - 1) * 100, 2), "d120": round((cv[-1][1] / SEED - 1) * 100, 2)})
    st = [r for r in rows if r["stop_day"]]
    f = lambda v: round(float(np.median(v)), 2) if v else None
    return {"runs": len(rows), "stopped": len(st), "stopped_before_60": sum(r["stop_day"] < OLD_DAYS for r in st), "stop_day_median": f([r["stop_day"] for r in st]),
            "stop_pnl_median": f([r["stop_pnl"] for r in st]), "d120_of_stopped_median": f([r["d120"] for r in st]), "d60_median": f([r["d60"] for r in rows]), "d120_median": f([r["d120"] for r in rows]),
            "with_gate_mean": round(float(np.mean([r["stop_pnl"] if r["stop_day"] else r["d120"] for r in rows])), 2) if rows else None,
            "with_old_mean": round(float(np.mean([r["d60"] if r["d60"] < 0 else r["d120"] for r in rows])), 2) if rows else None,
            "no_rule_mean": round(float(np.mean([r["d120"] for r in rows])), 2) if rows else None, "rows": rows}


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    import scalp_screen as ss
    fib, bk = _load("2026-12-16_theme_fib_pullback"), _load("2026-12-21_book_mock_backtest")
    why = harness.check_run_window(["kr"])
    cache = "/tmp/evgate_raw.pkl"
    if os.path.exists(cache):
        targets, raw = pickle.load(open(cache, "rb"))
    else:
        pages, pst = naver_kr.fetch_market_pages()
        targets = {f"{s['itemCode']}.{'KS' if m == 'KOSPI' else 'KQ'}": str(s["stockName"]) for m, s in pages if s.get("itemCode") and ss.is_target(s)}
        if len(targets) < 1500:
            raise SystemExit(f"[중단] 대상 {len(targets)}개 ({pst})")

        def one(t):
            for _ in range(2):
                try:
                    d = naver_kr.fetch_history(t, days=3300)
                    if d is not None and not d.empty:
                        return t, d
                except Exception:
                    pass
            return t, None
        with ThreadPoolExecutor(12) as ex:
            raw = dict(ex.map(one, sorted(targets)))
        pickle.dump((targets, raw), open(cache, "wb"))
    fail = sum(d is None for d in raw.values())
    if fail > 0.05 * len(targets):
        raise SystemExit(f"[중단] 일봉 실패 {fail}/{len(targets)}")
    big, _ = naver_kr.fetch_high_marketcap_allowed()
    rows, pairs, tr, closes, n_open, n_ev = [], [], [], {}, 0, 0
    for t, d in raw.items():
        if d is None:
            continue
        d = d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]
        if len(d) < 90:
            continue
        o, h, l, c, v = (d[k].values.astype(float) for k in ("Open", "High", "Low", "Close", "Volume"))
        ds = [str(x)[:10] for x in d.index]
        used = False
        for e in fib.events(c, v):
            leg = e["legs"][0]
            if leg["out"] == "peak_open" or leg.get("conf") is None:
                continue
            n_ev += 1
            s0 = c[leg["start"]]
            x = f5_trade(o, h, l, c, leg, s0)
            if not x or c[x["i"]] * v[x["i"]] < MIN_VAL:
                continue
            base = {"code": t, "buy_day": ds[x["b"]], "sell_day": ds[x["x"]] if x["x"] is not None else None, "px": x["px"], "stop": s0, "sell": x.get("sell"), "val": c[x["i"]] * v[x["i"]]}
            tr.append(base)
            used = True
            if x["x"] is None:
                n_open += 1
                continue
            r = {"code": t, "name": targets[t], "month": ds[x["b"]][:7], "buy_day": ds[x["b"]], "ret": x["ret"], "r": x["r"], "days": x["days"], "big": t in big}
            rows.append(r)
            p = plspo_trade(o, h, l, c, leg, s0)
            if p is not None:
                pairs.append({**r, "plspo": p, "diff": x["ret"] - p})
        if used:
            closes[t] = dict(zip(ds, c))
    if len(rows) < N_NEED:
        raise SystemExit(f"[중단] 거래 {len(rows)}건")
    idx = naver_kr.fetch_index_history("KOSDAQ", days=3300)
    bench = {str(i.date()): float(x) for i, x in idx["Close"].items()}
    cal = sorted(bench)
    out = {"run_window": why, "stamp": harness.run_stamp(), "universe": len(targets), "fetch_fail": fail, "events": n_ev, "open_left": n_open,
           "H1": judge(rows, "ret"), "H2": judge(pairs, "diff"), "plspo_same_events": stat(pairs, "plspo"), "f5_same_events": stat(pairs, "ret"),
           "f5_r": stat(rows, "r"), "f5_big_only": stat([r for r in rows if r["big"]], "ret"), "f5_small_only": stat([r for r in rows if not r["big"]], "ret"),
           "days_median": float(np.median([r["days"] for r in rows])), "ret_top5pct_share": None}
    acc = {}
    for k in (0.01, 0.02):
        cv, cl = account(tr, cal, closes, k, "2018-07-01")
        acc[str(k)] = {**curve_stats(cv), "closed": len(cl)}
    b0 = [bench[d] for d in cal if d >= "2018-07-01"]
    out["account"], out["kosdaq_total_pct"] = acc, round((b0[-1] / b0[0] - 1) * 100, 1)
    # §3 되돌려 보기
    q = [f"{y}-{m:02d}-01" for y in range(2018, 2027) for m in (1, 4, 7, 10)]
    f5 = [(s, *account(tr, cal, closes, 0.01, s, RUN_DAYS)) for s in q if s >= "2018-07-01"]
    out["gate_F5_all"] = gate_table(f5)
    out["gate_F5_same_period"] = gate_table([x for x in f5 if x[0] >= "2024-06-01"])
    import book_mock as bm
    bm.S1_STOP = "foot"
    bars, cands = {}, {}
    for t, df in raw.items():
        if df is None:
            continue
        cv = harness.CleanView(df.iloc[-1700:])
        if cv.dirty:
            continue
        rr = [(ts.strftime("%Y-%m-%d"), *(float(r[k]) for k in ("Open", "High", "Low", "Close", "Volume"))) for ts, r in cv.full.iterrows()]
        if len(rr) < 70:
            continue
        code, a = t.split(".")[0], [np.array([r[k] for r in rr], float) for k in range(1, 6)]
        bars[code] = bm.make_bars([r[:5] for r in rr])
        for kind, sig in (("swing", bk.swing_signals(*a)), ("long", {} if "스팩" in targets[t] else bk.long_signals(*a))):
            for i, b in sig.items():
                if rr[i][0] >= bk.START:
                    cands.setdefault(rr[i][0], {"swing": [], "long": []})[kind].append({"code": code, "name": targets[t], "base": {"date": rr[b["j"]][0], **{k: b[k] for k in b if k != "j"}}})
    runs = {"S1": [], "S2": [], "LT": []}
    for s in [x for x in ["2024-06-03"] + q if x >= "2024-06-01"]:
        ds = [d for d in cal if d >= s][:RUN_DAYS + 1]
        if len(ds) < RUN_DAYS + 1:
            continue
        st = bk.run_engine(bm, ds, bars, cands, bench, False)
        for k in runs:
            a = st["accounts"][k]
            runs[k].append((s, [(x[0], x[1]) for x in a["curve"]], [(x["exit_day"], x["ret_pct"]) for x in a["closed"]]))
    for k in runs:
        out["gate_" + k] = gate_table(runs[k])
    out["rows"] = [[r["code"], r["buy_day"], round(r["ret"], 2), round(r["r"], 2), r["days"], r["big"]] for r in rows]
    json.dump(out, open(os.path.join(HERE, "2026-12-25_evidence_gate.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps({k: v if not k.startswith("gate") else {a: b for a, b in v.items() if a != "rows"} for k, v in out.items() if k != "rows"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
