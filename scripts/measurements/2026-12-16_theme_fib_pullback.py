"""급등 뒤 눌림은 0.5~0.618에서 멈추고 다시 가나 — 사전등록 docs/theme_fib_pullback.md (조건 변경 금지).

실행: python3 scripts/measurements/2026-12-16_theme_fib_pullback.py   (KR 종가 확정 20:10 KST 뒤)
결과: scripts/measurements/2026-12-16_theme_fib_pullback.json
"""
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

LOOK, GAIN, RET, BASE, VAL_X = 20, 1.5, 0.25, 60, 3.0
ZONES = (("얕음", 0.25, 0.45), ("0.5 부근", 0.45, 0.55), ("0.618 부근", 0.55, 0.68), ("깊음", 0.68, 1.0))
TOUCH = (0.382, 0.5, 0.618, 0.786)
H1_LO, H1_HI, H1_P0 = 0.45, 0.68, 0.23 / 0.75
PEER_BARS, PEER_MIN, DAYS, Z_NEED, N_NEED, SPLIT = 10, 3, 3300, 2.24, 100, "2023-01-01"


def peak_from(c: np.ndarray, start_level: float, i0: int):
    """i0부터 꼭지를 찾는다. → (꼭지 idx, 확정 idx) 또는 (꼭지 idx, None)(자료 끝까지 25% 되돌림 없음)."""
    p = i0
    for j in range(i0 + 1, len(c)):
        if c[j] > c[p]:
            p = j
        elif c[j] <= c[p] - RET * (c[p] - start_level):
            return p, j
    return p, None


def pullback(c: np.ndarray, start_level: float, p: int):
    """꼭지 p 뒤 눌림. → dict(out = 'again'|'broke'|'open', end idx, low idx, depth, touches{L: {i, entry, r}|{skip}})."""
    P, low, out, end = c[p], p, "open", len(c) - 1
    for k in range(p + 1, len(c)):
        if c[k] < start_level:
            out, end = "broke", k
            if c[k] < c[low]:
                low = k
            break
        if c[k] > P:
            out, end = "again", k
            break
        if c[k] < c[low]:
            low = k
    span = P - start_level
    touches = {}
    for L in TOUCH:
        lvl = P - L * span
        i = next((k for k in range(p + 1, end + 1) if c[k] <= lvl), None)
        if i is None:
            continue
        if c[i] <= start_level:
            touches[str(L)] = {"i": i, "skip": True}
        elif out != "open":
            touches[str(L)] = {"i": i, "entry": float(c[i]), "r": float((c[end] - c[i]) / (c[i] - start_level))}
        else:
            touches[str(L)] = {"i": i, "entry": float(c[i]), "r": None}
    return {"out": out, "end": end, "low": low, "depth": float((P - c[low]) / span), "touches": touches}


def chain(c: np.ndarray, s: int, t: int):
    """시작 s(첫 상승, t = 조건을 처음 채운 날)부터 이어진 상승들. → (legs, 끝 idx). 첫 꼭지가 확정 안 되면 ([], 자료 끝)."""
    legs, start_i, i0 = [], s, s
    while True:
        start_level = c[start_i]
        p, conf = peak_from(c, start_level, i0)
        if conf is None:
            if legs:
                legs[-1]["next_open"] = True          # 다시 갔지만 그 상승의 꼭지가 아직 안 정해짐
                legs.append({"start": start_i, "peak": p, "conf": None, "gain": float(c[p] / start_level - 1), "out": "peak_open"})
            return legs, len(c) - 1
        pb = pullback(c, start_level, p)
        legs.append({"start": start_i, "peak": p, "conf": conf, "gain": float(c[p] / start_level - 1), **pb})
        if pb["out"] != "again":
            return legs, pb["end"]
        start_i, i0 = pb["low"], pb["end"]


def events(c: np.ndarray, v: np.ndarray) -> list:
    """한 종목의 사건들(겹치지 않게). c·v는 NaN 없는 배열."""
    out, t, n = [], BASE + 1, len(c)
    val = c * v
    while t < n:
        a = max(0, t - LOOK)
        w = c[a:t]
        s = a + len(w) - 1 - int(np.argmin(w[::-1]))               # 최저 종가가 여럿이면 가장 늦은 날(상승이 시작된 날)
        if s >= BASE and c[s] > 0 and c[t] >= GAIN * c[s]:
            p, conf = peak_from(c, c[s], s)
            clean = conf is None or conf > t                       # s~t 사이에 25% 되돌림이 없어야 한다
            base = val[s - BASE:s].mean()
            if clean and base > 0 and val[s + 1:t + 1].mean() >= VAL_X * base:
                legs, end = chain(c, s, t)
                if legs:
                    out.append({"s": s, "t": t, "legs": legs, "end": end})
                    t = end + 1
                    continue
        t += 1
    return out


def zone(d: float):
    return next((nm for nm, lo, hi in ZONES if lo <= d < hi), "이탈" if d >= 1.0 else None)


def cluster_z(x: list, n: list) -> float:
    """묶음별 (합 − 기대) / sqrt(Σ(합 − 기대)²) — x = 묶음별 초과 합(이미 기대를 뺀 값), n은 안 쓴다(모양 맞춤)."""
    den = math.sqrt(sum(a * a for a in x))
    return float(sum(x) / den) if den > 0 else 0.0


def _month_groups(rows: list, key, val) -> list:
    g = {}
    for r in rows:
        g.setdefault(key(r), []).append(val(r))
    return [sum(v) for v in g.values()]


def summarize(evs: list) -> dict:
    """evs: [{ticker, month(꼭지 확정 월), year, legs…}] — 첫 눌림 기준 요약 + 상승 수 분포."""
    first = [e for e in evs if e["legs"][0]["out"] in ("again", "broke")]
    again = [e for e in first if e["legs"][0]["out"] == "again"]
    n_open = sum(1 for e in evs if e["legs"][0]["out"] == "open")
    width = {nm: hi - lo for nm, lo, hi in ZONES}
    zcount = {nm: 0 for nm, _, _ in ZONES}
    for e in again:
        z = zone(e["legs"][0]["depth"])
        zcount[z if z in zcount else "깊음"] += 1          # 종가가 시작과 정확히 같은 날(깊이 1.0)까지 버틴 경우 = 깊음
    na = len(again)
    in_h1 = lambda e: H1_LO <= e["legs"][0]["depth"] < H1_HI
    h1_share = sum(in_h1(e) for e in again) / na if na else None
    h1_z = cluster_z(_month_groups(again, lambda e: e["month"], lambda e: (1.0 if in_h1(e) else 0.0) - H1_P0), None) if na else None
    touch = {}
    for L in TOUCH:
        rs = [(e, e["legs"][0]["touches"][str(L)]) for e in first if str(L) in e["legs"][0]["touches"]]
        ok = [(e, tt) for e, tt in rs if not tt.get("skip") and tt.get("r") is not None]
        r = [tt["r"] for _, tt in ok]
        touch[str(L)] = {"n": len(ok), "skipped": sum(1 for _, tt in rs if tt.get("skip")),
                         "again_pct": round(100 * sum(e["legs"][0]["out"] == "again" for e, _ in ok) / len(ok), 1) if ok else None,
                         "r_mean": round(float(np.mean(r)), 3) if r else None, "r_med": round(float(np.median(r)), 3) if r else None,
                         "z": round(cluster_z(_month_groups(ok, lambda x: x[0]["month"], lambda x: x[1]["r"]), None), 2) if ok else None}
    nlegs = [sum(1 for l in e["legs"] if l.get("conf") is not None) for e in evs]
    return {"events": len(evs), "first_resolved": len(first), "first_open": n_open,
            "again_pct": round(100 * na / len(first), 1) if first else None, "again_n": na,
            "zones": {nm: {"n": zcount[nm], "share_pct": round(100 * zcount[nm] / na, 1) if na else None,
                           "density": round(zcount[nm] / na / width[nm], 2) if na else None} for nm in zcount},
            "depth_median_again": round(float(np.median([e["legs"][0]["depth"] for e in again])), 3) if again else None,
            "h1": {"share": round(h1_share, 4) if na else None, "p0": round(H1_P0, 4), "z": round(h1_z, 2) if na else None, "n": na},
            "touch": touch,
            "legs": {"ge2_pct": round(100 * sum(x >= 2 for x in nlegs) / len(evs), 1) if evs else None,
                     "ge3_pct": round(100 * sum(x >= 3 for x in nlegs) / len(evs), 1) if evs else None,
                     "dist": {str(k): sum(1 for x in nlegs if x == k) for k in sorted(set(nlegs))}},
            "gain_median": round(float(np.median([e["legs"][0]["gain"] for e in evs])), 3) if evs else None}


def mark_leaders(evs: list, themes_of: dict, pos_of) -> None:
    """대장주 표시(제자리) — 같은 테마를 하나라도 같이 하는 종목의 사건 중 시작일 ±PEER_BARS거래일 안이 PEER_MIN건 이상이고 그중 첫 상승폭 최대.
    pos_of(event) = 공통 달력에서의 시작일 위치(정수)."""
    by_theme = {}
    for e in evs:
        for th in themes_of.get(e["ticker"], ()):
            by_theme.setdefault(th, []).append(e)
    for e in evs:
        peers = {id(e): e}
        for th in themes_of.get(e["ticker"], ()):
            for o in by_theme[th]:
                if abs(pos_of(o) - pos_of(e)) <= PEER_BARS:
                    peers[id(o)] = o
        e["peers"] = len(peers)
        e["leader"] = len(peers) >= PEER_MIN and all(e["legs"][0]["gain"] >= o["legs"][0]["gain"] for o in peers.values())


def verdict(s_all: dict, s_a: dict, s_b: dict) -> dict:
    h1, h2 = s_all["h1"], s_all["touch"]["0.5"]
    same1 = None not in (s_a["h1"]["share"], s_b["h1"]["share"]) and (s_a["h1"]["share"] > H1_P0) == (s_b["h1"]["share"] > H1_P0) == (h1["share"] > H1_P0)
    same2 = None not in (s_a["touch"]["0.5"]["r_mean"], s_b["touch"]["0.5"]["r_mean"]) and \
        (s_a["touch"]["0.5"]["r_mean"] > 0) == (s_b["touch"]["0.5"]["r_mean"] > 0) == (h2["r_mean"] > 0)
    ok1 = h1["n"] >= N_NEED and h1["z"] >= Z_NEED and h1["share"] > H1_P0 and same1
    ok2 = h2["n"] >= N_NEED and h2["z"] >= Z_NEED and h2["r_mean"] > 0 and same2
    return {"H1": "채택" if ok1 else "기각", "H2": "채택" if ok2 else "기각", "H1_half_same": bool(same1), "H2_half_same": bool(same2),
            "z_need": Z_NEED, "n_need": N_NEED}


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    import pandas as pd
    why = harness.check_run_window(["kr"])
    allowed, st = naver_kr.fetch_high_marketcap_allowed()
    mrows, _ = naver_kr.fetch_market_rows()
    names = {r["ticker"]: r["name"] for r in mrows or [] if r.get("is_stock", True)}
    tks = sorted(t for t in allowed if t in names)
    if len(tks) < 800:
        raise SystemExit(f"[중단] 대상 종목 {len(tks)}개 — 시총·시세 목록을 제대로 못 받음({st})")
    themes, tst = naver_kr.fetch_themes()
    if tst.get("failed") or len(themes) < 100:
        raise SystemExit(f"[중단] 네이버 테마 목록 실패({tst})")
    themes_of = {}
    for th in themes:
        for m in th["members"]:
            themes_of.setdefault(m["ticker"], set()).add(th["no"])

    def fetch(t):
        try:
            df = naver_kr.fetch_history(t, days=DAYS)
            return t, (df[["Close", "Volume"]].astype(float) if df is not None and not df.empty else None)
        except Exception as e:
            print(f"  {t} 실패: {e}")
            return t, None
    with ThreadPoolExecutor(12) as ex:
        got = dict(ex.map(fetch, tks))
    ok = {t: d for t, d in got.items() if d is not None}
    if len(ok) < len(tks) * 0.9:
        raise SystemExit(f"[중단] 일봉 받은 종목 {len(ok)}/{len(tks)} — 90% 미만")
    cal = sorted(set().union(*[set(d.index) for d in ok.values()]))
    cal_pos = {d: i for i, d in enumerate(cal)}
    evs = []
    for t, d in ok.items():
        d = d[(d["Close"] > 0) & d["Close"].notna() & d["Volume"].notna()]
        if len(d) < BASE + LOOK + 5:
            continue
        c, v, idx = d["Close"].values, d["Volume"].values, d.index
        for e in events(c, v):
            l0 = e["legs"][0]
            conf = l0.get("conf")
            ref = idx[conf] if conf is not None else idx[e["t"]]
            evs.append({"ticker": t, "name": names[t], "start": str(idx[e["s"]])[:10], "peak": str(idx[l0["peak"]])[:10],
                        "month": str(ref)[:7], "year": int(str(ref)[:4]), "_pos": cal_pos[idx[e["s"]]], "legs": e["legs"]})
    if not evs:
        raise SystemExit("[중단] 사건 0건")
    mark_leaders(evs, themes_of, lambda e: e["_pos"])
    a = [e for e in evs if e["month"] < SPLIT[:7]]
    b = [e for e in evs if e["month"] >= SPLIT[:7]]
    s_all, s_a, s_b = summarize(evs), summarize(a), summarize(b)
    res = {"all": s_all, "half_2018_2022": s_a, "half_2023_": s_b, "verdict": verdict(s_all, s_a, s_b),
           "theme_move": summarize([e for e in evs if e["peers"] >= PEER_MIN]), "leaders": summarize([e for e in evs if e["leader"]]),
           "by_year": {str(y): sum(1 for e in evs if e["year"] == y) for y in sorted({e["year"] for e in evs})},
           "run_window": why, "run_stamp": harness.run_stamp(), "n_tickers": len(ok), "n_tickers_asked": len(tks), "n_themes": len(themes),
           "first_bar": str(cal[0])[:10], "last_bar": str(cal[-1])[:10],
           "events": [{k: v for k, v in e.items() if k != "_pos"} for e in evs]}
    json.dump(res, open(os.path.join(HERE, "2026-12-16_theme_fib_pullback.json"), "w"), ensure_ascii=False, default=str)
    print(json.dumps({k: res[k] for k in ("all", "half_2018_2022", "half_2023_", "verdict", "theme_move", "leaders", "by_year", "run_stamp", "n_tickers", "first_bar", "last_bar")},
                     ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
