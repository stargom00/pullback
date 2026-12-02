"""돌파 거래량 절반 규칙 — H1 판정 측정. 사전등록: docs/breakout_volume_half.md §1.

사용자 2026-12-03 책 지지·저항 장 "이걸 체화시키고싶어" → "A+C, 그리고 F 해봐".
재사용(사본 없음): harness.fetch_universe_data·CleanView·passes_liquidity_filter·check_run_window·run_stamp ·
scanner.volume_info·price_frozen_check · app._MCAP_MIN_EOK · naver_kr.fetch_market_pages.
실행: MEAS_CACHE=<경로.pkl> python3 scripts/measurements/2026-12-03_breakout_volume_half.py
      (MEAS_CACHE가 없으면 받아서 저장 — 같은 날 재실행용)
      DRY=1 이면 실행 시각 검사 없이 이벤트 수만 센다(결과 지표 계산 없음 — 코드 점검용). DRY_N=숫자면 그만큼만 받는다.
"""
import json
import math
import os
import pickle
import statistics
import sys
from collections import Counter

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import harness  # noqa: E402
import naver_kr  # noqa: E402
from scanner import price_frozen_check, volume_info  # noqa: E402

# ── 사전등록 값(§1.5) ──
LOOK = 60           # 저항 = 직전 60거래일 최고 고가(사용자 확인)
TOUCH = 0.03        # 기준봉 = 저항 −3% 안에 닿은 봉(스캐너 NEAR_PCT와 같은 값)
HALF = 0.5          # 책 규칙
HOLD = 20           # O1 20거래일(사용자 확인)
FAIL_WIN = 10       # O2 10거래일 안 종가 < 저항 −3%(사용자 확인)
COOLDOWN = 20       # AI 어림값
Z_MIN = 2.24        # Bonferroni 2
N_MIN = 100
KR_DAYS = 1900
OUT = os.path.join(HERE, os.path.basename(__file__).replace(".py", ".results.json"))


def mcap_now():
    """{6자리 코드: (시총 억원, 지금 종가)} — naver marketValue 전 종목(app._MCAP 필터와 같은 소스)."""
    rows, st = naver_kr.fetch_market_pages()
    out = {}
    for mk, s in rows:
        try:
            mv = float(str(s.get("marketValue")).replace(",", ""))
            cl = float(str(s.get("closePrice")).replace(",", ""))
        except (TypeError, ValueError):
            continue
        if mv > 0 and cl > 0 and s.get("itemCode"):
            out[str(s["itemCode"])] = (mv, cl)      # 6자리 코드로 — 접미사(.KS/.KQ)가 어긋나도 맞게(CLAUDE.md to_code 메모)
    return out, st


def load(dry):
    cache = os.environ.get("MEAS_CACHE")
    if cache and os.path.exists(cache):
        print(f"[cache] load {cache}", flush=True)
        return pickle.load(open(cache, "rb"))
    if dry and os.environ.get("DRY_N"):
        from universe import get_universe
        tks = sorted(get_universe("kr"))[: int(os.environ["DRY_N"])]
        data = {}
        for t in tks:
            _, df = harness._fetch_kr_one(t, KR_DAYS)
            if df is not None:
                data[t] = df
    else:
        data, _, _ = harness.fetch_universe_data(markets=("kr",), kr_days=KR_DAYS)
    mc, mst = mcap_now()
    blob = {"data": data, "mcap": mc, "mcap_stats": mst}
    if cache:
        pickle.dump(blob, open(cache, "wb"))
    return blob


def events_for(t, df, mc, st):
    """한 종목(정제 끝난 일봉)의 돌파 이벤트 목록."""
    import app
    h, lo, c, v, o = (df[k].astype(float) for k in ("High", "Low", "Close", "Volume", "Open"))
    R = h.shift(1).rolling(LOOK).max()
    out, last = [], -10 ** 9
    for j in range(LOOK, len(df) - HOLD):
        r = R.iloc[j]
        if not (r > 0) or not (c.iloc[j] > r):
            continue
        if j - last <= COOLDOWN:
            st["cooldown_skip"] += 1
            continue
        win_h, win_v = h.iloc[j - LOOK:j], v.iloc[j - LOOK:j]
        cand = win_v[(win_h >= r * (1 - TOUCH)) & (win_v > 0)]
        if cand.empty:
            st["no_ref"] += 1
            continue
        if not v.iloc[j] > 0:
            st["zero_vol"] += 1
            continue
        m = mc.get(t.split(".")[0])
        if m is None:
            st["mcap_unknown"] += 1
        elif m[0] * c.iloc[j] / m[1] < app._MCAP_MIN_EOK:
            st["mcap_drop"] += 1
            continue
        hit = {**volume_info(float(c.iloc[j]), v.iloc[:j + 1]),
               **price_frozen_check(c.iloc[:j + 1], h.iloc[:j + 1], lo.iloc[:j + 1], v.iloc[:j + 1])}
        if not harness.passes_liquidity_filter(hit, True):
            st["liq_drop"] += 1
            continue
        if not o.iloc[j + 1] > 0:
            st["no_entry"] += 1
            continue
        last = j
        ref_i = cand.idxmax()
        ratio = float(v.iloc[j]) / float(cand.max())
        entry = float(o.iloc[j + 1])
        o1 = float(c.iloc[j + HOLD]) / entry - 1
        o2 = int(any(float(x) < r * (1 - TOUCH) for x in c.iloc[j + 1:j + 1 + FAIL_WIN]))
        out.append({"t": t, "date": str(df.index[j].date()), "ref_date": str(pd.Timestamp(ref_i).date()),
                    "R": float(r), "ratio": ratio, "o1": o1, "o2": o2})
    return out


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return None
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    return (statistics.mean(a) - statistics.mean(b)) / se if se > 0 else None


def prop_z(x_bad, x_good):
    """O2: L 되밀림 비율 − H 되밀림 비율(양수 = 규칙대로). 합동 비율 z."""
    n1, n2 = len(x_bad), len(x_good)
    if not n1 or not n2:
        return None
    p1, p2 = sum(x_bad) / n1, sum(x_good) / n2
    p = (sum(x_bad) + sum(x_good)) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    return (p1 - p2) / se if se > 0 else None


def judge(z, halves, nh, nl):
    if nh < N_MIN or nl < N_MIN:
        return "판단 불가(표본 부족)"
    if z is not None and z >= Z_MIN and all(x > 0 for x in halves):
        return "채택"
    if z is not None and z <= -Z_MIN and all(x < 0 for x in halves):
        return "역방향"
    return "차이 없음"


def compare(ev):
    H = [e for e in ev if e["ratio"] >= HALF]
    L = [e for e in ev if e["ratio"] < HALF]
    mid = sorted(e["date"] for e in ev)[len(ev) // 2]
    halves = [[e for e in ev if e["date"] < mid], [e for e in ev if e["date"] >= mid]]

    def m(xs, k):
        return statistics.mean(x[k] for x in xs) if xs else float("nan")
    d1 = [m([e for e in hv if e["ratio"] >= HALF], "o1") - m([e for e in hv if e["ratio"] < HALF], "o1") for hv in halves]
    d2 = [m([e for e in hv if e["ratio"] < HALF], "o2") - m([e for e in hv if e["ratio"] >= HALF], "o2") for hv in halves]
    z1 = welch([e["o1"] for e in H], [e["o1"] for e in L])
    z2 = prop_z([e["o2"] for e in L], [e["o2"] for e in H])
    grp = {k: {"n": len(g), "o1_mean": m(g, "o1"), "o1_median": statistics.median(x["o1"] for x in g) if g else None,
               "o2_rate": m(g, "o2")} for k, g in (("H", H), ("L", L))}
    srt = sorted(ev, key=lambda e: e["ratio"])
    q = [srt[i * len(srt) // 5:(i + 1) * len(srt) // 5] for i in range(5)]
    quint = [{"ratio_lo": g[0]["ratio"], "ratio_hi": g[-1]["ratio"], "n": len(g), "o1_mean": m(g, "o1"),
              "o2_rate": m(g, "o2")} for g in q if g]
    return {"groups": grp, "split_date": mid,
            "O1": {"diff": grp["H"]["o1_mean"] - grp["L"]["o1_mean"], "z": z1, "halves": d1,
                   "verdict": judge(z1, d1, len(H), len(L))},
            "O2": {"diff": grp["L"]["o2_rate"] - grp["H"]["o2_rate"], "z": z2, "halves": d2,
                   "verdict": judge(z2, d2, len(H), len(L))},
            "ratio_median": statistics.median(e["ratio"] for e in ev), "quintiles": quint,
            "by_year": {y: dict(Counter("H" if e["ratio"] >= HALF else "L" for e in ev if e["date"][:4] == y))
                        for y in sorted({e["date"][:4] for e in ev})}}


def main():
    dry = os.environ.get("DRY") == "1"
    run_window = "DRY" if dry else harness.check_run_window(("kr",))
    blob = load(dry)
    data, mc = blob["data"], blob["mcap"]
    st = Counter()
    ev = []
    for t in sorted(data):
        cv = harness.CleanView(data[t])
        if cv.dirty:
            st["dirty_excluded"] += 1
            continue
        df = cv.full
        if len(df) < LOOK + HOLD + 2:
            st["short"] += 1
            continue
        st["tickers_used"] += 1
        ev += events_for(t, df, mc, st)
    if not ev:
        raise SystemExit("[중단] 이벤트 0건 — 하드 실패(사전등록 §1.4)")
    nh = sum(e["ratio"] >= HALF for e in ev)
    print(f"[events] {len(ev)} · H {nh} · L {len(ev) - nh} · {dict(st)}", flush=True)
    res = {"prereg": "docs/breakout_volume_half.md", "run_window": run_window, "stamp": harness.run_stamp(data),
           "stats": dict(st), "n_tickers_data": len(data), "mcap_stats": blob.get("mcap_stats"),
           "n_events": len(ev), "first_date": min(e["date"] for e in ev), "last_date": max(e["date"] for e in ev)}
    if dry:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    res["result"] = compare(ev)
    res["events"] = ev
    json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1)
    r = res["result"]
    print(json.dumps({k: r[k] for k in ("groups", "O1", "O2", "ratio_median", "quintiles", "by_year")}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
