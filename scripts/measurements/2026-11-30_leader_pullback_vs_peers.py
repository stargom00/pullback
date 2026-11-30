"""주도 섹터 대장 눌림 vs 같은 섹터 2등주·안 오른 종목 — H1 판정 측정. 사전등록: docs/leader_pullback_vs_sector_peers.md §1.

사용자 2026-11-30 "대장주가 뜨면, 대장주 눌림에 진입이나 같은 섹터에서 아직 안오른 종목을 찾아본다. 이렇게 해야되나?" → "응재봐".
재사용(사본 없음): leaders.member_stats·basket_stats·rank_baskets·LEAD_TOP · scanner.rs_raw_score · harness.CleanView/check_run_window/run_stamp.
실행: MEAS_CACHE=<lp_1900.pkl> python3 scripts/measurements/2026-11-30_leader_pullback_vs_peers.py
      DRY=1 이면 실행 시각 검사 없이 이벤트 수만 센다(결과 지표 계산 없음 — 코드 점검용).
"""
import json
import math
import os
import pickle
import statistics
import sys
from collections import defaultdict

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import harness  # noqa: E402
import leaders as ld  # noqa: E402
import naver_kr  # noqa: E402
from scanner import rs_raw_score  # noqa: E402

# ── 사전등록 값(§1.5) ──
STEP = 5            # 판정일 간격(거래일) — AI 어림값
START = 260         # 기준 달력 앞 260봉 이후
HOLD = 20           # 20거래일(사용자 확인)
COOLDOWN = 20       # 같은 종목·군 재이벤트 금지 — AI 어림값
NEAR20 = 1.03       # 종가 ≤ 20일선×1.03(사용자 확인)
SECOND = (3, 5)     # RS 3~5등 — AI 어림값
LAG_FRAC = 1 / 3    # 20일 수익률 하위 1/3 — AI 어림값
UP, DN = 0.10, -0.07  # O2 — AI 어림값
Z_MIN = 2.24        # Bonferroni 2(양측 0.025)
N_MIN = 100
REF = "005930.KS"
OUT = os.path.join(HERE, os.path.basename(__file__).replace(".py", ".results.json"))


def outcome(df, j):
    """j = 판정일 위치. t+1 시가 매수, t+20 종가. (O1, O2) 또는 None."""
    if j + HOLD >= len(df):
        return None
    o = float(df["Open"].iloc[j + 1])
    if not o > 0:
        return None
    win = df.iloc[j + 1:j + HOLD + 1]
    o1 = float(win["Close"].iloc[-1]) / o - 1
    o2 = 0
    for h, l in zip(win["High"].astype(float), win["Low"].astype(float)):
        if l <= o * (1 + DN):
            break
        if h >= o * (1 + UP):
            o2 = 1
            break
    return o1, o2


def zstat(diffs):
    n = len(diffs)
    if n < 2:
        return None
    sd = statistics.stdev(diffs)
    return statistics.mean(diffs) / (sd / math.sqrt(n)) if sd > 0 else None


def main():
    dry = os.environ.get("DRY") == "1"
    run_window = "DRY" if dry else harness.check_run_window(("kr",))
    data = pickle.load(open(os.environ["MEAS_CACHE"], "rb"))["data"]
    seed = json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8"))
    baskets = seed if isinstance(seed, list) else seed["baskets"]
    members = sorted({m["ticker"] for b in baskets for m in b["members"]})
    clean, dirty, missing = {}, [], []
    for t in members:
        if t not in data:
            missing.append(t)
            continue
        v = harness.CleanView(data[t])
        (dirty.append(t) if v.dirty else clean.__setitem__(t, v.full))
    cal = data[REF].index
    last_day = cal[-1]
    idx = {}
    for code in ("KOSPI", "KOSDAQ"):
        h = naver_kr.fetch_index_history(code, days=1950)
        idx[code] = h[pd.to_datetime(h.index).normalize() <= last_day]["Close"].astype(float)
    pos = {t: {d: i for i, d in enumerate(df.index)} for t, df in clean.items()}
    days = list(range(START, len(cal) - HOLD - 1, STEP))
    if dry:
        days = days[:40]
    last_ev = defaultdict(lambda: -10 ** 9)
    clusters = []          # [(day, basket, {"L": [...], "S": [...], "G": [...]}, base_mean, market_up)]
    n_ev = {"L": 0, "S": 0, "G": 0}
    for k, di in enumerate(days):
        d = cal[di]
        stats, rs, at = {}, {}, {}
        for t, df in clean.items():
            j = pos[t].get(d)
            if j is None:
                continue
            sub = df.iloc[:j + 1]
            s = ld.member_stats(sub)
            if s is None:
                continue
            stats[t], at[t] = s, j
            raw = rs_raw_score(sub["Close"].astype(float))
            if raw is not None:
                bi = idx["KOSPI" if t.endswith(".KS") else "KOSDAQ"]
                braw = rs_raw_score(bi[bi.index <= d])
                rs[t] = raw - (braw or 0.0)
        bs = ld.rank_baskets([ld.basket_stats(b, stats, {}, {}) for b in baskets])
        lead = [b for b in bs if b["rank"] and b["rank"] <= ld.LEAD_TOP]
        mk = [ld.market_block(nm, pd.DataFrame({"Close": idx[c][idx[c].index <= d]})) for c, nm in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥"))]
        market_up = all(m and m["above50"] for m in mk)
        base = [] if dry else [outcome(clean[t], at[t]) for t in stats]
        base = [x for x in base if x]
        base_mean = statistics.mean(x[0] for x in base) if base else None
        for b in lead:
            mem = [m["ticker"] for m in next(x for x in baskets if x["id"] == b["id"])["members"] if m["ticker"] in stats]
            ranked = sorted([t for t in mem if t in rs], key=lambda t: -rs[t])
            leaders_ = ranked[:2]
            second = ranked[SECOND[0] - 1:SECOND[1]]
            top5 = set(ranked[:5])
            cut = sorted(stats[x]["ret20"] for x in mem)[max(0, int(len(mem) * LAG_FRAC) - 1)] if mem else None
            lag = [t for t in mem if t not in top5 and cut is not None and stats[t]["ret20"] <= cut]

            def pull(t):
                df, j = clean[t], at[t]
                c = float(df["Close"].iloc[j])
                return c <= float(df["Close"].iloc[j - 19:j + 1].mean()) * NEAR20 and c > float(df["Close"].iloc[j - 49:j + 1].mean())
            L = [t for t in leaders_ if pull(t) and di - last_ev[("L", t)] >= COOLDOWN]
            if not L:
                continue
            grp = {"L": L, "S": [t for t in second if di - last_ev[("S", t)] >= COOLDOWN],
                   "G": [t for t in lag if di - last_ev[("G", t)] >= COOLDOWN]}
            res = {}
            for g, ts in grp.items():
                rows = []
                for t in ts:
                    o = ((0.0, 0) if at[t] + HOLD < len(clean[t]) else None) if dry else outcome(clean[t], at[t])   # DRY: 결과 계산 없이 수만
                    if o:
                        rows.append(o)
                        last_ev[(g, t)] = di
                res[g] = rows
                n_ev[g] += len(rows)
            if res["L"]:
                clusters.append((str(d.date()), b["name"], res, base_mean, market_up))
        if k % 40 == 0:
            print(f"[{k}/{len(days)}] {d.date()} 묶음 {len(clusters)} · 이벤트 {n_ev}", flush=True)
    meta = {"run_window": run_window, "stamp": harness.run_stamp(data), "n_members": len(members), "n_clean": len(clean),
            "n_dirty": len(dirty), "n_missing": len(missing), "n_days": len(days), "first_day": str(cal[days[0]].date()),
            "last_day": str(cal[days[-1]].date()), "events": n_ev, "n_clusters": len(clusters)}
    if dry:
        print(json.dumps(meta, ensure_ascii=False, indent=1))
        return
    if not clusters:
        raise SystemExit("[중단] 묶음 0개 — 표본 없음(하드 실패)")

    def compare(other, key, subset=None):
        cl = [c for c in clusters if c[2]["L"] and c[2][other] and (subset is None or subset(c))]
        diffs = [statistics.mean(x[key] for x in c[2]["L"]) - statistics.mean(x[key] for x in c[2][other]) for c in cl]
        if not diffs:
            return {"n": 0}
        mid = sorted(c[0] for c in cl)[len(cl) // 2]
        h1 = [dv for c, dv in zip(cl, diffs) if c[0] < mid]
        h2 = [dv for c, dv in zip(cl, diffs) if c[0] >= mid]
        return {"n": len(diffs), "mean_diff": statistics.mean(diffs), "z": zstat(diffs),
                "half1": statistics.mean(h1) if h1 else None, "half2": statistics.mean(h2) if h2 else None,
                "L_mean": statistics.mean(statistics.mean(x[key] for x in c[2]["L"]) for c in cl),
                "other_mean": statistics.mean(statistics.mean(x[key] for x in c[2][other]) for c in cl)}

    def verdict(r):
        if r["n"] < N_MIN:
            return "판단 불가(표본 부족)"
        if r["z"] is not None and r["z"] >= Z_MIN and r["half1"] > 0 and r["half2"] > 0:
            return "채택(대장 눌림이 나음)"
        if r["z"] is not None and r["z"] <= -Z_MIN and r["half1"] < 0 and r["half2"] < 0:
            return "역방향(비교 대상이 나음)"
        return "차이 없음"
    out = {"meta": meta, "H1a_L_vs_S": {}, "H1b_L_vs_G": {}}
    for name, g in (("H1a_L_vs_S", "S"), ("H1b_L_vs_G", "G")):
        o1, o2 = compare(g, 0), compare(g, 1)
        out[name] = {"O1": o1, "O2": o2, "verdict": verdict(o1),
                     "market_up_O1": compare(g, 0, lambda c: c[4]), "market_down_O1": compare(g, 0, lambda c: not c[4])}
    groups = {}
    for g in ("L", "S", "G"):
        xs = [x for c in clusters for x in c[2][g]]
        groups[g] = {"n": len(xs), "O1_mean": statistics.mean(x[0] for x in xs) if xs else None,
                     "O1_median": statistics.median(x[0] for x in xs) if xs else None,
                     "O2_rate": statistics.mean(x[1] for x in xs) if xs else None}
    bm = [c[3] for c in clusters if c[3] is not None]
    groups["base_same_day_mean_O1"] = statistics.mean(bm) if bm else None
    out["groups"] = groups
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
