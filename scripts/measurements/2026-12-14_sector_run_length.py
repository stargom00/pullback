"""주도 섹터는 보통 며칠, 몇 % 가나 — 사전등록 docs/sector_run_length.md (조건 변경 금지).

실행: python3 scripts/measurements/2026-12-14_sector_run_length.py   (KR 종가 확정 뒤 — harness.check_run_window(["kr"]))
결과: scripts/measurements/2026-12-14_sector_run_length.json + static/sector_run.json(테마 단계 화면 한 줄 요약)
"""
import json
import math
import os
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

MIN_BARS, MIN_PX, LEAD_TOP = 61, 3, 5          # leaders.py와 같은 값
MIN_SECTORS, FRESH, HORIZON = 10, 20, 60
FWD = (5, 10, 20, 40, 60)
DAYS = 1500
REGISTERED = {"tb2_enter", "tb2_content", "tb2_cosmetic", "tb2_travel", "tb2_robot", "tb2_semi", "tb2_semi_equip", "tb2_dementia", "tb2_optic", "tb2_security",
              "tb2_space", "tb2_food", "tb2_power", "tb2_nuclear", "tb2_defense", "tb2_ship", "tb2_battery", "tb2_bio_obesity"}


def sector_frames(C: pd.DataFrame, baskets: list):
    """C = 날짜×종목 종가. → (score 날짜×섹터, index 날짜×섹터)."""
    valid = C.shift(MIN_BARS - 1).notna() & C.notna()
    r5 = (C / C.shift(5) - 1).where(valid)
    r20 = (C / C.shift(20) - 1).where(valid)
    a50 = (C > C.rolling(50).mean()).where(valid)
    d1 = C.pct_change(fill_method=None).where(valid)
    cols = {}
    for b in baskets:
        t = [m["ticker"] for m in b["members"] if m["ticker"] in C.columns]
        n = valid[t].sum(axis=1)
        ok = n >= MIN_PX
        cols[b["id"]] = (r5[t].median(axis=1).where(ok), r20[t].median(axis=1).where(ok), a50[t].astype(float).mean(axis=1).where(ok),
                         d1[t].median(axis=1).where(ok))
    ids = list(cols)
    parts = []
    for k in range(3):
        m = pd.DataFrame({i: cols[i][k] for i in ids})
        n = m.notna().sum(axis=1)
        parts.append((m.rank(axis=1, method="average") - 1).div((n - 1).where(n > 1), axis=0))
    score = (parts[0] + parts[1] + parts[2]) / 3
    score = score.where(score.notna().sum(axis=1) >= MIN_SECTORS)
    idx = (1 + pd.DataFrame({i: cols[i][3] for i in ids}).fillna(0.0)).cumprod()
    return score, idx


def events(score: pd.DataFrame):
    """[(섹터 id, 날짜 위치)] — 상위 5에 든 날 중 직전 FRESH일 동안 상위 5가 아니었던 날."""
    rank = score.rank(axis=1, ascending=False, method="first")
    top = (rank <= LEAD_TOP) & score.notna()
    prev = top.shift(1).rolling(FRESH).sum()
    scored = score.notna().any(axis=1).shift(1).rolling(FRESH).sum() == FRESH        # 직전 FRESH일 모두 점수가 있는 날만(초반 구간 제외)
    ev = top & (prev == 0) & scored.values[:, None]
    return [(c, int(i)) for c in ev.columns for i in np.flatnonzero(ev[c].values)], top


def outcome(I: np.ndarray, top: np.ndarray, t: int):
    n = len(I)
    if t + HORIZON >= n or t < FRESH:
        return None
    seg = I[t + 1:t + HORIZON + 1] / I[t] - 1
    pk = int(np.argmax(seg))
    streak = 0
    while t + streak < n and top[t + streak]:
        streak += 1
    o = {"peak60": float(seg[pk]), "peak_day": pk + 1, "trough_before_peak": float(seg[:pk + 1].min()), "streak": streak,
         "pre20": float(I[t] / I[t - FRESH] - 1),
         "after_peak20": float(I[t + 1 + pk + 20] / I[t + 1 + pk] - 1) if t + 1 + pk + 20 < n else None}
    for k in FWD:
        o[f"fwd{k}"] = float(I[t + k] / I[t] - 1)
    return o


def q(v, p):
    v = sorted(x for x in v if x is not None)
    return None if not v else round(float(np.percentile(v, p)), 4)


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return None
    va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    return (statistics.mean(a) - statistics.mean(b)) / math.sqrt(va + vb) if va + vb > 0 else None


def analyze(C, baskets):
    score, idx = sector_frames(C, baskets)
    evs, top = events(score)
    rows = []
    for c, t in evs:
        o = outcome(idx[c].values, top[c].values, t)
        if o:
            rows.append({"sector": c, "date": str(C.index[t])[:10], **o})
    rows.sort(key=lambda r: r["date"])
    base20, basepk = [], []
    sc = score.notna()
    for c in score.columns:
        I = idx[c].values
        for t in np.flatnonzero(sc[c].values):
            if t + HORIZON < len(I):
                base20.append(I[t + 20] / I[t] - 1)
                basepk.append(I[t + 1:t + HORIZON + 1].max() / I[t] - 1)
    summ = {k: {"p25": q([r[k] for r in rows], 25), "p50": q([r[k] for r in rows], 50), "p75": q([r[k] for r in rows], 75)}
            for k in ("peak60", "peak_day", "trough_before_peak", "streak", "pre20", "after_peak20", *[f"fwd{k}" for k in FWD])}
    h1 = {"verdict": "판단 불가", "n_hi": 0, "n_lo": 0}
    if rows:
        med = statistics.median(r["pre20"] for r in rows)
        hi = [r for r in rows if r["pre20"] >= med]
        lo = [r for r in rows if r["pre20"] < med]
        half = len(rows) // 2
        diff = lambda rs: (statistics.mean([r["fwd20"] for r in rs if r["pre20"] >= med]) - statistics.mean([r["fwd20"] for r in rs if r["pre20"] < med])
                           if any(r["pre20"] >= med for r in rs) and any(r["pre20"] < med for r in rs) else None)
        z = welch([r["fwd20"] for r in hi], [r["fwd20"] for r in lo])
        d1, d2 = diff(rows[:half]), diff(rows[half:])
        h1 = {"pre20_median": round(med, 4), "n_hi": len(hi), "n_lo": len(lo), "mean_hi": round(statistics.mean(r["fwd20"] for r in hi), 4) if hi else None,
              "mean_lo": round(statistics.mean(r["fwd20"] for r in lo), 4) if lo else None, "z": None if z is None else round(z, 2), "half_diffs": [d1, d2]}
        if min(len(hi), len(lo)) < 30:
            h1["verdict"] = "판단 불가"
        else:
            h1["verdict"] = "채택" if z is not None and z <= -1.96 and d1 is not None and d2 is not None and d1 < 0 and d2 < 0 else "기각"
    return {"n_events": len(rows), "first": rows[0]["date"] if rows else None, "last": rows[-1]["date"] if rows else None, "summary": summ,
            "fwd20_pos_rate": round(sum(r["fwd20"] > 0 for r in rows) / len(rows), 3) if rows else None,
            "baseline": {"n": len(base20), "fwd20_p50": q(base20, 50), "fwd20_pos_rate": round(float(np.mean(np.array(base20) > 0)), 3) if base20 else None,
                         "peak60_p50": q(basepk, 50)},
            "h1": h1, "events": rows}


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    why = harness.check_run_window(["kr"])
    seed = json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8"))
    baskets = seed if isinstance(seed, list) else seed["baskets"]
    baskets = [b for b in baskets if b["id"] in REGISTERED]      # 사전등록 당시 18개로 고정 — 등록 뒤 추가된 바구니(tb2_software, 같은 날 오후)는 뺀다
    assert len(baskets) == 18, len(baskets)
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
    C = C[C.notna().sum(axis=1) >= len(ok) * 0.3]            # 거래일만(종목 대부분이 비는 날 = 휴장 잔여 행 제거)
    res = analyze(C, baskets)
    if res["n_events"] == 0:
        raise SystemExit("[중단] 사건 0건")
    res.update(run_window=why, run_stamp=harness.run_stamp(), n_tickers=len(ok), n_tickers_asked=len(tks), n_sectors=len(baskets),
               first_bar=str(C.index[0])[:10], last_bar=str(C.index[-1])[:10])
    json.dump(res, open(os.path.join(HERE, "2026-12-14_sector_run_length.json"), "w"), ensure_ascii=False, indent=1, default=str)
    s, b = res["summary"], res["baseline"]
    pc = lambda v: "-" if v is None else f"{v * 100:+.0f}%"
    lines = [f"새로 상위 5에 든 섹터 {res['n_events']}번({res['first'][:7]}~{res['last'][:7]}): 60거래일 안 최고 {pc(s['peak60']['p50'])}(가운데 값, 절반은 {pc(s['peak60']['p25'])}~{pc(s['peak60']['p75'])}) · 정점까지 {s['peak_day']['p50']:.0f}거래일",
             f"들어온 날부터 20거래일 뒤 {pc(s['fwd20']['p50'])} · 플러스였던 비율 {res['fwd20_pos_rate'] * 100:.0f}% (아무 날이나 산 경우 {pc(b['fwd20_p50'])} · {b['fwd20_pos_rate'] * 100:.0f}%)",
             f"상위 5 유지 {s['streak']['p50']:.0f}거래일(가운데 값) · 들어올 때 이미 20일간 {pc(s['pre20']['p50'])} 오른 상태 · 정점 뒤 20일 {pc(s['after_peak20']['p50'])}"]
    json.dump({"as_of": res["last_bar"], "lines": lines,
               "note": "지금 테마 바구니를 과거에 적용해 실제보다 좋게 나올 수 있다 · 사건끼리 기간이 겹친다 · 근거 docs/sector_run_length.md"},
              open(os.path.join(ROOT, "static", "sector_run.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "events"}, ensure_ascii=False, indent=1, default=str))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
