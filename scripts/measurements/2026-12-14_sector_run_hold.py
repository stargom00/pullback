"""주도 섹터는 보통 며칠, 몇 % 가나 — 다시 재기(들고 있는 수익). 사전등록 docs/sector_run_hold.md (조건 변경 금지).
사건 정의는 2026-12-14_sector_run_length.py의 sector_frames·events를 그대로 불러 쓴다(사본 금지). 바뀐 것은 수익 식뿐.

실행: python3 scripts/measurements/2026-12-14_sector_run_hold.py   (KR 종가 확정 뒤)
결과: scripts/measurements/2026-12-14_sector_run_hold.json + static/sector_run.json(테마 단계 화면 요약)
"""
import importlib.util
import json
import os
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
_s = importlib.util.spec_from_file_location("srl", os.path.join(HERE, "2026-12-14_sector_run_length.py"))
srl = importlib.util.module_from_spec(_s)
_s.loader.exec_module(srl)
MIN_BARS, FRESH, HORIZON, FWD, DAYS, REGISTERED = srl.MIN_BARS, srl.FRESH, srl.HORIZON, srl.FWD, srl.DAYS, srl.REGISTERED


def hold_path(Cf: np.ndarray, valid: np.ndarray, cols: list, t: int, upto: int):
    """t일에 값 있는 종목(valid[t])을 같은 금액씩 사서 들고 있는 값 V[0..upto-t]. Cf = 앞으로 채운 종가(날짜×종목 배열). 종목이 없으면 None."""
    m = [c for c in cols if valid[t, c]]
    if not m:
        return None, m
    base = Cf[t, m]
    return (Cf[t:upto + 1][:, m] / base).mean(axis=1), m


def outcome(Cf, valid, cols, top, t):
    n = len(Cf)
    if t + HORIZON >= n or t < FRESH:
        return None
    V, m = hold_path(Cf, valid, cols, t, min(n - 1, t + HORIZON + 20))
    if V is None:
        return None
    seg = V[1:HORIZON + 1] - 1
    pk = int(np.argmax(seg))
    streak = 0
    while t + streak < n and top[t + streak]:
        streak += 1
    pre = [Cf[t, c] / Cf[t - FRESH, c] for c in m if np.isfinite(Cf[t - FRESH, c]) and Cf[t - FRESH, c] > 0]
    o = {"peak60": float(seg[pk]), "peak_day": pk + 1, "trough_before_peak": float(seg[:pk + 1].min()), "streak": streak, "n_members": len(m),
         "pre20": float(np.mean(pre) - 1) if pre else None,
         "after_peak20": float(V[pk + 1 + 20] / V[pk + 1] - 1) if pk + 1 + 20 < len(V) else None}
    for k in FWD:
        o[f"fwd{k}"] = float(V[k] - 1)
    return o


def analyze(C: pd.DataFrame, baskets: list):
    score, _ = srl.sector_frames(C, baskets)
    evs, top = srl.events(score)
    valid = (C.shift(MIN_BARS - 1).notna() & C.notna()).values
    Cf = C.ffill().values.astype(float)
    pos = {t: i for i, t in enumerate(C.columns)}
    cols = {b["id"]: [pos[m["ticker"]] for m in b["members"] if m["ticker"] in pos] for b in baskets}
    rows = []
    for c, t in evs:
        o = outcome(Cf, valid, cols[c], top[c].values, t)
        if o and o["pre20"] is not None:
            rows.append({"sector": c, "date": str(C.index[t])[:10], **o})
    rows.sort(key=lambda r: r["date"])
    base20, basepk = [], []
    sc = score.notna()
    for c in score.columns:
        for t in np.flatnonzero(sc[c].values):
            if t + HORIZON < len(Cf):
                V, _m = hold_path(Cf, valid, cols[c], int(t), int(t) + HORIZON)
                if V is not None:
                    base20.append(V[20] - 1)
                    basepk.append(V[1:].max() - 1)
    q = srl.q
    summ = {k: {"p25": q([r[k] for r in rows], 25), "p50": q([r[k] for r in rows], 50), "p75": q([r[k] for r in rows], 75)}
            for k in ("peak60", "peak_day", "trough_before_peak", "streak", "pre20", "after_peak20", *[f"fwd{k}" for k in FWD])}
    h1 = {"verdict": "판단 불가", "n_hi": 0, "n_lo": 0}
    if rows:
        med = statistics.median(r["pre20"] for r in rows)
        hi = [r for r in rows if r["pre20"] >= med]
        lo = [r for r in rows if r["pre20"] < med]
        half = len(rows) // 2

        def diff(rs):
            a, b = [r["fwd20"] for r in rs if r["pre20"] >= med], [r["fwd20"] for r in rs if r["pre20"] < med]
            return statistics.mean(a) - statistics.mean(b) if a and b else None
        z = srl.welch([r["fwd20"] for r in hi], [r["fwd20"] for r in lo])
        d1, d2 = diff(rows[:half]), diff(rows[half:])
        h1 = {"pre20_median": round(med, 4), "n_hi": len(hi), "n_lo": len(lo), "mean_hi": round(statistics.mean(r["fwd20"] for r in hi), 4) if hi else None,
              "mean_lo": round(statistics.mean(r["fwd20"] for r in lo), 4) if lo else None, "z": None if z is None else round(z, 2), "half_diffs": [d1, d2]}
        if min(len(hi), len(lo)) < 30:
            h1["verdict"] = "판단 불가"
        else:
            h1["verdict"] = "채택" if z is not None and z <= -1.96 and d1 is not None and d2 is not None and d1 < 0 and d2 < 0 else "기각"
    return {"n_events": len(rows), "first": rows[0]["date"] if rows else None, "last": rows[-1]["date"] if rows else None, "summary": summ,
            "fwd20_pos_rate": round(sum(r["fwd20"] > 0 for r in rows) / len(rows), 3) if rows else None,
            "peak60_ge": {str(x): round(sum(r["peak60"] >= x for r in rows) / len(rows), 3) for x in (0.1, 0.2, 0.3, 0.5)} if rows else None,
            "baseline": {"n": len(base20), "fwd20_p50": q(base20, 50), "fwd20_pos_rate": round(float(np.mean(np.array(base20) > 0)), 3) if base20 else None,
                         "peak60_p25": q(basepk, 25), "peak60_p50": q(basepk, 50), "peak60_p75": q(basepk, 75)},
            "h1": h1, "events": rows}


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    why = harness.check_run_window(["kr"])
    seed = json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8"))
    baskets = seed if isinstance(seed, list) else seed["baskets"]
    baskets = [b for b in baskets if b["id"] in REGISTERED]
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
    C = C[C.notna().sum(axis=1) >= len(ok) * 0.3]
    res = analyze(C, baskets)
    if res["n_events"] == 0 or not res["baseline"]["n"]:
        raise SystemExit("[중단] 사건 또는 기준선 0건")
    res.update(run_window=why, run_stamp=harness.run_stamp(), n_tickers=len(ok), n_tickers_asked=len(tks), n_sectors=len(baskets),
               first_bar=str(C.index[0])[:10], last_bar=str(C.index[-1])[:10])
    json.dump(res, open(os.path.join(HERE, "2026-12-14_sector_run_hold.json"), "w"), ensure_ascii=False, indent=1, default=str)
    s, b = res["summary"], res["baseline"]
    pc = lambda v: "-" if v is None else f"{v * 100:+.0f}%"
    lines = [f"새로 상위 5에 든 섹터 {res['n_events']}번({res['first'][:7]}~{res['last'][:7]}), 그날 종목을 같은 금액씩 사서 들고 있었다면: 60거래일 안 최고 {pc(s['peak60']['p50'])}(가운데 값, 절반은 {pc(s['peak60']['p25'])}~{pc(s['peak60']['p75'])}) · 정점까지 {s['peak_day']['p50']:.0f}거래일",
             f"아무 섹터·아무 날에 샀을 때는 60거래일 안 최고 {pc(b['peak60_p50'])}(절반은 {pc(b['peak60_p25'])}~{pc(b['peak60_p75'])}) — 차이를 볼 것",
             f"20거래일 뒤 {pc(s['fwd20']['p50'])} · 플러스 비율 {res['fwd20_pos_rate'] * 100:.0f}% (아무 날 {pc(b['fwd20_p50'])} · {b['fwd20_pos_rate'] * 100:.0f}%) · 상위 5 유지 {s['streak']['p50']:.0f}거래일 · 정점 뒤 20일 {pc(s['after_peak20']['p50'])}"]
    json.dump({"as_of": res["last_bar"], "lines": lines,
               "note": "지금 테마 바구니를 과거에 적용해서 절대 수익은 실제보다 크게 좋게 나온다(지금 남은 종목만 봄) — 아무 날 대비 차이만 볼 것 · 사건끼리 기간이 겹친다 · 근거 docs/sector_run_hold.md"},
              open(os.path.join(ROOT, "static", "sector_run.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in res.items() if k != "events"}, ensure_ascii=False, indent=1, default=str))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
