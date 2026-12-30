"""돈이 먼저 온 날 다음에 사기 — 사전등록 docs/first_money.md (조건 변경 금지). 실행: python3 … [--selftest]"""
import importlib.util
import json
import os
import pickle
import sys
from collections import Counter

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, HERE]
import theme_calendar as tc   # noqa: E402
import theme_money as tm      # noqa: E402

BUY, SELL, JUMP = 0.002, 0.0045, 0.40
MULT, WEAK, QUIET, CHG, VAL, LOW, HIGH, YEAR = 10.0, 5.0, 60, 0.05, 5e8, 1.5, 0.6, 250
KEEP_D, DRY, H_SEC, H_FOOT = 10, 0.2, 20, 60
Z_NEED, N_NEED, HALF = 2.24, 100, 30
SKIP = {"360350", "475560"}
RAW = "/tmp/second_try_raw.pkl"      # 12-27 측정이 받은 자료(전 상장 + 상장폐지, ~2026-12-24)


def _load(name):
    s = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def prep(d):
    d = d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]
    if len(d) < 60:
        return None
    o, h, l, c, v = (d[k].values.astype(float) for k in ("Open", "High", "Low", "Close", "Volume"))
    sv = pd.Series(v)
    k = (sv / sv.rolling(20).median().shift(1)).values
    weak = pd.Series(np.where(np.nan_to_num(k) >= WEAK, 1.0, 0.0))
    prev = np.r_[np.nan, c[:-1]]
    lo, hi = pd.Series(l).rolling(YEAR).min().shift(1).values, pd.Series(h).rolling(YEAR).max().shift(1).values
    with np.errstate(invalid="ignore"):
        place = (prev <= lo * LOW) & (prev <= hi * HIGH)
        jump = pd.Series((np.abs(c / prev - 1) > JUMP).astype(float)).rolling(20, min_periods=1).max().values > 0
        calm = (weak.rolling(QUIET).sum().shift(1).values == 0)
        mark = (k >= MULT) & (c > o) & (c / prev - 1 >= CHG) & (c * v >= VAL) & calm & place & ~jump
    ds = [str(x)[:10] for x in d.index]
    return {"d": ds, "ix": {x: i for i, x in enumerate(ds)}, "o": o, "c": c, "v": v, "k": k, "chg": c / prev - 1, "val": c * v, "mark": mark,
            "quiet": place & calm & (np.nan_to_num(k) < WEAK) & ~jump, "jump": jump}


def kept(a, i):
    """흔적일 i 뒤 KEEP_D일: (지킴, 마름) | None(기간 부족)"""
    if i + KEEP_D >= len(a["c"]):
        return None
    return bool(a["c"][i + 1:i + KEEP_D + 1].min() >= a["c"][i - 1]), bool(np.median(a["v"][i + KEEP_D - 4:i + KEEP_D + 1]) <= a["v"][i] * DRY)


def trade(a, i, hold, stop, dead):
    """신호 봉 i 다음 봉 시가 매수 → dict | 못 산 이유"""
    o, c, n = a["o"], a["c"], len(a["c"])
    b = i + 1
    if b >= n or (b + hold >= n and not dead):
        return "unfinished"
    if stop is not None and o[b] <= stop:
        return "gap"
    end = min(b + hold, n)
    x = end if stop is None else next((j + 1 for j in range(b, end) if c[j] < stop), end)
    px = o[b] * (1 + BUY)

    def at(e):
        return (o[e], a["d"][e]) if e < n else (c[-1], a["d"][-1])
    sp, sd = at(x)
    seg = c[b:end] / px - 1
    r = {"buy_day": a["d"][b], "sell_day": sd, "month": a["d"][b][:7], "ret": (sp * (1 - SELL) / px - 1) * 100, "out": "stop" if x < end else "time",
         "up20": bool(seg.max() >= 0.2), "dn20": bool(seg.min() <= -0.2)}
    for m in (5, 20):
        r[f"r{m}"] = (at(min(b + m, end))[0] * (1 - SELL) / px - 1) * 100
    return r


def span(a, d0, d1):
    """비교군 한 종목 — d0 시가에 사서 d1 시가(그날 봉이 없으면 그 앞 마지막 종가)에 판 값. d0에 봉이 없으면 None."""
    i = a["ix"].get(d0)
    if i is None:
        return None
    j = a["ix"].get(d1)
    if j is None:
        j = int(np.searchsorted(a["d"], d1)) - 1
        s = a["c"][max(j, i)]
    else:
        s = a["o"][j]
    px = a["o"][i] * (1 + BUY)
    seg = a["c"][i:max(j, i + 1)] / px - 1
    return (s * (1 - SELL) / px - 1) * 100, bool(seg.max() >= 0.2), bool(seg.min() <= -0.2)


def selftest():
    n = 330
    c = np.r_[np.full(60, 100.0), np.full(210, 40.0), [46.0], np.full(59, 45.0)]
    o = np.r_[c[:270], [40.0], c[271:]]
    v = np.r_[np.full(270, 1e6), [2e7], np.full(59, 1e6)]
    df = pd.DataFrame({"Open": o, "High": np.maximum(o, c), "Low": np.minimum(o, c), "Close": c, "Volume": v}, index=pd.bdate_range("2015-01-01", periods=n))
    a = prep(df)
    assert list(np.where(a["mark"])[0]) == [270], np.where(a["mark"])[0]
    assert kept(a, 270) == (True, True) and a["quiet"][269] and not a["quiet"][270] and not a["quiet"][280]
    r = trade(a, 270, 20, 40.0, False)
    assert r["buy_day"] == a["d"][271] and r["sell_day"] == a["d"][291] and abs(r["ret"] - (45 * (1 - SELL) / (45 * (1 + BUY)) - 1) * 100) < 1e-9
    assert trade(a, 270, 60, 40.0, False) == "unfinished" and trade(a, 270, 60, 40.0, True)["sell_day"] == a["d"][-1]
    c2 = c.copy()
    c2[275:] = 39.0
    b = prep(df.assign(Close=c2, High=np.maximum(o, c2), Low=np.minimum(o, c2)))
    assert kept(b, 270) == (False, True) and trade(b, 270, 20, 40.0, False)["out"] == "stop" and trade(b, 270, 20, 40.0, False)["sell_day"] == b["d"][276]
    # 룩어헤드: 흔적일 뒤를 잘라도 같은 날이 잡힌다
    assert list(np.where(prep(df.iloc[:271])["mark"])[0]) == [270]
    assert abs(span(a, a["d"][271], a["d"][291])[0] - r["ret"]) < 1e-9 and span(a, "2014-01-01", a["d"][5]) is None
    print("selftest ok")


def main():
    import harness
    import naver_kr
    eg = _load("2026-12-25_evidence_gate")
    why = harness.check_run_window(["kr"])
    names, gone, lst, raw = pickle.load(open(RAW, "rb"))
    A = {}
    for t, d in raw.items():
        if t in SKIP or d is None:
            continue
        a = prep(d)
        if a:
            A[t] = a
    if len(A) < 2500:
        raise SystemExit(f"[중단] 종목 {len(A)}")
    etf = naver_kr.fetch_history("069500.KS", days=6200)
    etf = etf[(etf["Open"] > 0)]
    kd, ko = [str(x)[:10] for x in etf.index], etf["Open"].values.astype(float)

    def kodex(a, b):
        i, j = (min(int(np.searchsorted(kd, x)), len(kd) - 1) for x in (a, b))
        return (ko[j] / ko[i] - 1) * 100
    drop = Counter()
    out = {"run_window": why, "stamp": harness.run_stamp(), "last_bar": max(a["d"][-1] for a in A.values()), "stocks": len(A), "delisted": sum(t in gone for t in A), "delisted_list": lst}

    # ── 섹터 ──
    cache = "/tmp/first_money_themes.pkl"
    if os.path.exists(cache):
        themes = pickle.load(open(cache, "rb"))
    else:
        themes, tst = naver_kr.fetch_themes()
        if tst["failed"] or len(themes) < 200:
            raise SystemExit(f"[중단] 테마 {tst}")
        pickle.dump(themes, open(cache, "wb"))
    seed = json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8"))
    own = [b for b in (seed.get("baskets", seed) if isinstance(seed, dict) else seed) if b.get("status") != "종료"]
    bk = [{**b, "members": [m for m in b["members"] if m["ticker"][:6] in A]} for b in own + tm.wide_baskets(themes)]
    tk = {m["ticker"] for b in bk for m in b["members"]}
    dfs = {t: raw[t[:6]][raw[t[:6]].index >= "2017-09-01"] for t in tk}
    dfs = {t: d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)] for t, d in dfs.items()}
    days = sorted({str(x)[:10] for d in dfs.values() for x in d.index})
    rows = tm.board(bk, dfs, days[-1], len(days))
    flow = tc.flows(rows)
    of = {}
    for b in bk:
        for m in b["members"]:
            of.setdefault(m["ticker"][:6], set()).add(b["id"])
    H1, H2, seen = [], [], set()
    for d in sorted(flow):
        if d < "2018-01-01":
            continue
        live = set(flow[d])
        free = [t for t, s in of.items() if not s & live and d in A[t]["ix"]]
        for b in bk:
            f = flow[d].get(b["id"])
            if not f or f["n"] != 1:
                continue
            ms = [t for t in {m["ticker"][:6] for m in b["members"]} if d in A[t]["ix"]]
            lead = max(ms, key=lambda t: A[t]["val"][A[t]["ix"][d]])
            if (d, lead) in seen:
                drop["섹터 겹침"] += 1
                continue
            seen.add((d, lead))
            i = A[lead]["ix"][d]
            chg = A[lead]["chg"][i]
            r = "jump" if A[lead]["jump"][i] else trade(A[lead], i, H_SEC, None, False)
            if isinstance(r, str):
                drop["H1 " + r] += 1
            else:
                q = [span(A[t], r["buy_day"], r["sell_day"]) for t in free if A[t]["val"][A[t]["ix"][d]] >= 50e8 and abs(A[t]["chg"][A[t]["ix"][d]] - chg) <= 0.03]
                q = [x[0] for x in q if x]
                H1.append({**r, "code": lead, "sig": d, "theme": b["name"], "chg": round(chg * 100, 1), "ex": r["ret"] - kodex(r["buy_day"], r["sell_day"]), "vs": r["ret"] - float(np.mean(q)) if len(q) >= 3 else None})
            g = [trade(A[t], A[t]["ix"][d], H_SEC, None, False) for t in ms if A[t]["val"][A[t]["ix"][d]] >= 10e8 and not A[t]["jump"][A[t]["ix"][d]]]
            g = [x for x in g if isinstance(x, dict)]
            if len(g) < 3:
                drop["H2 종목 부족"] += 1
                continue
            bd, sd = Counter(x["buy_day"] for x in g).most_common(1)[0][0], Counter(x["sell_day"] for x in g).most_common(1)[0][0]
            q = [span(A[t], bd, sd) for t in free if A[t]["val"][A[t]["ix"][d]] >= 10e8]
            q = [x[0] for x in q if x]
            m = {k: float(np.mean([x[k] for x in g])) for k in ("ret", "r5", "r20")}
            H2.append({**m, "month": bd[:7], "sig": d, "theme": b["name"], "ex": m["ret"] - kodex(bd, sd), "vs": m["ret"] - float(np.mean(q)) if len(q) >= 5 else None})

    # ── 흔적 ──
    H3, H4, KB = [], [], {"지킴": [], "깨짐": []}
    quiet_on = {}
    for t, a in A.items():
        for i in np.where(a["quiet"])[0]:
            quiet_on.setdefault(a["d"][i], []).append(t)
    for t, a in A.items():
        dead, busy3, busy4 = t in gone, "", ""
        for i in np.where(a["mark"])[0]:
            d, stop = a["d"][i], a["c"][i - 1]
            if d < "2010-01-01":
                continue
            jobs = [("H3", i, H3)]
            kp = kept(a, i)
            if kp and all(kp):
                jobs.append(("H4", i + KEEP_D, H4))
            if kp:
                x = trade(a, i + KEEP_D, H_FOOT, None, dead)
                if isinstance(x, dict):
                    KB["지킴" if kp[0] else "깨짐"].append(x)
            for tag, j, box in jobs:
                if a["d"][j] <= (busy3 if tag == "H3" else busy4):
                    drop[tag + " 보유 중"] += 1
                    continue
                r = trade(a, j, H_FOOT, stop, dead)
                if isinstance(r, str):
                    drop[f"{tag} {r}"] += 1
                    continue
                if tag == "H3":
                    busy3 = r["sell_day"]
                else:
                    busy4 = r["sell_day"]
                q = [span(A[s], r["buy_day"], r["sell_day"]) for s in quiet_on.get(a["d"][j], []) if s != t]
                q = [x for x in q if x]
                # 간/안 간 비율은 60봉 전체 기준이라 비교군도 60봉으로 따로 센다
                full = [trade(A[s], A[s]["ix"][a["d"][j]], H_FOOT, None, s in gone) for s in quiet_on.get(a["d"][j], []) if s != t]
                full = [x for x in full if isinstance(x, dict)]
                box.append({**r, "code": t, "sig": d, "ex": r["ret"] - kodex(r["buy_day"], r["sell_day"]), "vs": r["ret"] - float(np.mean([x[0] for x in q])) if len(q) >= 5 else None,
                            "c_up20": float(np.mean([x["up20"] for x in full])) if len(full) >= 5 else None, "c_dn20": float(np.mean([x["dn20"] for x in full])) if len(full) >= 5 else None})

    def block(rs, key, split):
        rs = [r for r in rs if r.get(key) is not None]
        a, b = [r for r in rs if r["month"] < split], [r for r in rs if r["month"] >= split]
        s = {"all": eg.stat(rs, key), "a": eg.stat(a, key), "b": eg.stat(b, key)}
        s["pass"] = bool(s["all"]["n"] >= N_NEED and min(s["a"]["n"], s["b"]["n"]) >= HALF and s["all"]["mean"] > 0 and s["all"]["z"] >= Z_NEED and s["a"]["mean"] > 0 and s["b"]["mean"] > 0)
        return s
    out["hyp"] = {}
    for name, rs, sp in (("H1", H1, "2023-01"), ("H2", H2, "2023-01"), ("H3", H3, "2019-01"), ("H4", H4, "2019-01")):
        if len(rs) < 30:
            raise SystemExit(f"[중단] {name} {len(rs)}건 · {drop}")
        x = {k: block(rs, k, sp) for k in ("ret", "ex", "vs")}
        v = sorted(r["ret"] for r in rs)
        x.update(verdict="채택" if all(x[k]["pass"] for k in ("ret", "ex", "vs")) else "기각", r5=eg.stat(rs, "r5"), r20=eg.stat(rs, "r20"), mean_wo_top5=round(float(np.mean(v[:int(len(v) * 0.95)])), 3))
        if name in ("H3", "H4"):
            w = [r for r in rs if r["c_up20"] is not None]
            x["reach"] = {"n": len(w), "up20": round(100 * np.mean([r["up20"] for r in w]), 1), "c_up20": round(100 * np.mean([r["c_up20"] for r in w]), 1),
                          "dn20": round(100 * np.mean([r["dn20"] for r in w]), 1), "c_dn20": round(100 * np.mean([r["c_dn20"] for r in w]), 1), "stopped": round(100 * np.mean([r["out"] == "stop" for r in rs]), 1)}
        out["hyp"][name] = x
    out["kept_vs_broken"] = {k: {**eg.stat(v, "ret"), "up20": round(100 * float(np.mean([r["up20"] for r in v])), 1), "dn20": round(100 * float(np.mean([r["dn20"] for r in v])), 1)} for k, v in KB.items()}
    out["drop"], out["themes"] = dict(drop), len(bk)
    out["sample"] = {"H1_last": [(r["sig"], r["theme"], names.get(r["code"], r["code"]), r["chg"], round(r["ret"], 1)) for r in H1[-12:]], "H4_last": [(r["sig"], names.get(r["code"], r["code"]), round(r["ret"], 1)) for r in sorted(H4, key=lambda r: r["sig"])[-12:]]}
    json.dump(out, open(os.path.splitext(os.path.abspath(__file__))[0] + ".json", "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
