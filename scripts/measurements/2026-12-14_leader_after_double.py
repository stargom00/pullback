"""이미 100% 오른 주도 섹터·종목은 눌림을 주면서 더 가나 — 사전등록 docs/leader_after_double.md (조건 변경 금지).

실행: python3 scripts/measurements/2026-12-14_leader_after_double.py   (KR 종가 확정 뒤)
결과: scripts/measurements/2026-12-14_leader_after_double.json
"""
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

LOOK, MULT, END, MORE = 250, 2.0, 0.7, 1.5       # 1년 최저의 2배 · 고점의 0.7배면 끝 · 사건일 값의 1.5배
LEVELS = (3, 4, 6, 10)                           # 저점 대비 +200 · +300 · +500 · +900%
MIN_MEMBERS, BASE_STEP, DAYS, Z_NEED = 3, 20, 5500, 2.24


def sector_index(C: pd.DataFrame, tickers: list) -> np.ndarray:
    """같은 금액 지수(하루 수익률 평균을 곱해 감). 값 있는 종목 3개 미만인 날은 NaN, 3개 이상인 첫날 = 1."""
    Cf = C[tickers].ffill()
    d = Cf.pct_change(fill_method=None)
    n = d.notna().sum(axis=1).values
    m = d.mean(axis=1).values
    out = np.full(len(C), np.nan)
    v = None
    for i in range(len(C)):
        if n[i] >= MIN_MEMBERS:
            v = 1.0 if v is None else v * (1 + m[i])
            out[i] = v
        elif v is not None:
            out[i] = v
    return out


def follow(x: np.ndarray, i: int):
    """i일부터 끝(고점의 0.7배 이하)까지. → (끝 인덱스 또는 None, 최고가 인덱스, 1.5배에 처음 닿은 인덱스 또는 None)."""
    peak, pj, hit = x[i], i, None
    for j in range(i + 1, len(x)):
        if x[j] > peak:
            peak, pj = x[j], j
        if hit is None and x[j] >= MORE * x[i]:
            hit = j
        if x[j] <= END * peak:
            return j, pj, hit
    return None, pj, hit


def scan(x: np.ndarray) -> list:
    """한 계열(NaN 없는 구간)의 사건들."""
    out, i, lo_from, n = [], LOOK, 0, len(x)
    while i < n:
        a = max(lo_from, i - LOOK)
        lo = x[a:i + 1].min()
        if x[i] >= MULT * lo and lo > 0:
            end, pj, hit = follow(x, i)
            seg = x[i:pj + 1]
            run = np.maximum.accumulate(seg)
            dd = float((1 - seg / run).max())
            under, longest = 0, 0
            for k in range(1, len(seg)):
                under = 0 if seg[k] >= run[k] else under + 1
                longest = max(longest, under)
            last = end if end is not None else n - 1
            top = x[i:last + 1].max()
            out.append({"at": i, "low": float(lo), "p0": float(x[i]), "end": end, "peak_at": pj, "days_to_peak": pj - i,
                        "peak_vs_low": float(top / lo - 1), "peak_vs_p0": float(top / x[i] - 1), "max_pullback": dd, "longest_under": longest,
                        "levels": {str(L): bool(top >= L * lo) for L in LEVELS},
                        "result": "win" if hit is not None else ("lose" if end is not None else "open")})
            if end is None:
                break
            lo_from, i = end, end + 1
        else:
            i += 1
    return out


def baseline(x: np.ndarray) -> list:
    out = []
    for i in range(LOOK, len(x), BASE_STEP):
        end, _pj, hit = follow(x, i)
        if hit is not None:
            out.append(1)
        elif end is not None:
            out.append(0)
    return out


def clean(x: np.ndarray):
    """앞쪽 NaN을 잘라낸 계열과 잘라낸 길이."""
    ok = np.flatnonzero(np.isfinite(x) & (x > 0))
    return (x[ok[0]:], int(ok[0])) if len(ok) else (np.array([]), 0)


def q(v, p):
    v = [a for a in v if a is not None]
    return None if not v else round(float(np.percentile(v, p)), 4)


def summarize(evs: list, base: list) -> dict:
    n = len(evs)
    if not n:
        return {"n": 0, "h1": {"verdict": "판단 불가", "n": 0}}
    dec = sorted((e for e in evs if e["result"] != "open"), key=lambda e: e["date"])
    wins = [1 if e["result"] == "win" else 0 for e in dec]
    h1 = {"n": len(dec), "open": n - len(dec), "verdict": "판단 불가"}
    if dec:
        p = sum(wins) / len(wins)
        half = len(wins) // 2
        z = (p - 0.5) / math.sqrt(0.25 / len(wins))
        p1 = sum(wins[:half]) / half if half else None
        p2 = sum(wins[half:]) / (len(wins) - half)
        h1.update(p=round(p, 3), z=round(z, 2), p_first_half=None if p1 is None else round(p1, 3), p_second_half=round(p2, 3))
        if len(wins) >= 30:
            h1["verdict"] = "채택" if z >= Z_NEED and p1 is not None and p1 > 0.5 and p2 > 0.5 else "기각"
    s = lambda k: {"p25": q([e[k] for e in evs], 25), "p50": q([e[k] for e in evs], 50), "p75": q([e[k] for e in evs], 75)}
    return {"n": n, "ended": sum(e["end"] is not None for e in evs), "open": sum(e["end"] is None for e in evs),
            "reach": {str(L): round(sum(e["levels"][str(L)] for e in evs) / n, 3) for L in LEVELS},
            "peak_vs_low": s("peak_vs_low"), "peak_vs_p0": s("peak_vs_p0"), "days_to_peak": s("days_to_peak"),
            "max_pullback": s("max_pullback"), "longest_under": s("longest_under"),
            "win_pullback": {"p50": q([e["max_pullback"] for e in evs if e["result"] == "win"], 50), "p75": q([e["max_pullback"] for e in evs if e["result"] == "win"], 75)},
            "baseline": {"n": len(base), "p": round(sum(base) / len(base), 3) if base else None}, "h1": h1}


def analyze(C: pd.DataFrame, baskets: list) -> dict:
    dates = [str(d)[:10] for d in C.index]
    sec_ev, sec_base, stk_ev, stk_base = [], [], [], []
    for b in baskets:
        t = [m["ticker"] for m in b["members"] if m["ticker"] in C.columns]
        x, off = clean(sector_index(C, t))
        if len(x) > LOOK:
            for e in scan(x):
                sec_ev.append({**e, "sector": b["name"], "date": dates[off + e["at"]], "peak_date": dates[off + e["peak_at"]],
                               "end_date": None if e["end"] is None else dates[off + e["end"]]})
            sec_base += baseline(x)
    names = {m["ticker"]: m.get("name") or m["ticker"] for b in baskets for m in b["members"]}
    for tk in C.columns:
        s = C[tk].ffill().values.astype(float)
        x, off = clean(s)
        if len(x) > LOOK:
            for e in scan(x):
                stk_ev.append({**e, "ticker": tk, "name": names.get(tk, tk), "date": dates[off + e["at"]], "peak_date": dates[off + e["peak_at"]],
                               "end_date": None if e["end"] is None else dates[off + e["end"]]})
            stk_base += baseline(x)
    return {"sector": summarize(sec_ev, sec_base), "stock": summarize(stk_ev, stk_base),
            "sector_events": sorted(sec_ev, key=lambda e: e["date"]), "stock_top": sorted(stk_ev, key=lambda e: -e["peak_vs_low"])[:40],
            "stock_events_n_by_year": pd.Series([e["date"][:4] for e in stk_ev]).value_counts().sort_index().to_dict()}


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    why = harness.check_run_window(["kr"])
    seed = json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8"))
    baskets = seed if isinstance(seed, list) else seed["baskets"]
    tks = sorted({m["ticker"] for b in baskets for m in b["members"]})

    def fetch(t):
        try:
            df = naver_kr.fetch_history(t, days=DAYS)
            return t, (df["Close"].astype(float) if df is not None and not df.empty else None)
        except Exception as e:
            print(f"  {t} 실패: {e}")
            return t, None
    with ThreadPoolExecutor(12) as ex:
        got = dict(ex.map(fetch, tks))
    ok = {t: s for t, s in got.items() if s is not None}
    if len(ok) < len(tks) * 0.9:
        raise SystemExit(f"[중단] 일봉 받은 종목 {len(ok)}/{len(tks)} — 90% 미만")
    C = pd.DataFrame(ok).sort_index()
    C = C[C.notna().sum(axis=1) >= len(ok) * 0.3]
    C = C.where(C > 0)
    res = analyze(C, baskets)
    if res["stock"]["n"] == 0:
        raise SystemExit("[중단] 종목 사건 0건")
    res.update(run_window=why, run_stamp=harness.run_stamp(), n_tickers=len(ok), n_tickers_asked=len(tks), n_sectors=len(baskets),
               first_bar=str(C.index[0])[:10], last_bar=str(C.index[-1])[:10])
    json.dump(res, open(os.path.join(HERE, "2026-12-14_leader_after_double.json"), "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: res[k] for k in ("sector", "stock", "stock_events_n_by_year", "run_stamp", "n_tickers", "first_bar", "last_bar")}, ensure_ascii=False, indent=1, default=str))
    for e in res["sector_events"]:
        print(e["date"], e["sector"], f"저점 대비 최고 {e['peak_vs_low'] * 100:+.0f}%", f"도달 뒤 {e['peak_vs_p0'] * 100:+.0f}%", e["result"], "끝", e["end_date"], f"눌림 {e['max_pullback'] * 100:.0f}%")


if __name__ == "__main__":
    main()
