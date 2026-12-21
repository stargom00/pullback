"""책 기법(스윙 공격·스윙 방어·장투 230선) 과거 검증 — 사전등록 docs/book_mock.md (조건 변경 금지).

실행: python3 scripts/measurements/2026-12-21_book_mock_backtest.py   (KR 종가 확정 20:10 KST 뒤)
결과: scripts/measurements/2026-12-21_book_mock_backtest.json
"""
import json
import math
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
START, SPLIT, DAYS, Z_NEED, CHECK_N = "2024-06-03", "2025-07-01", 2400, 2.13, 20
N_NEED = {"S1": 100, "S2": 100, "LT": 30}


# ── 신호(벡터) — swing_screen.check · long_screen.check와 같은 결과여야 한다(실행 때 대조, 다르면 중단) ──
def _sma(x, n):
    cs = np.concatenate([[0.0], np.cumsum(x)])
    out = np.full(len(x), np.nan)
    out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def swing_signals(o, h, l, c, v):
    """→ {i: base dict} — i일 종가에 스윙 조건(B·F·H) 충족. base = swing_screen.check()["base"]의 판정에 쓰는 값."""
    import swing_screen as sw
    n, eps = len(c), sw._EPS
    vm5, vm20, vm60 = _sma(v, 5), _sma(v, 20), _sma(v, 60)
    ma5 = _sma(c, 5)
    vmax20 = np.full(n, np.nan)
    for i in range(19, n):
        vmax20[i] = v[i - 19:i + 1].max()
    newhi = np.zeros(n, bool)
    newhi[19:] = (v[19:] > 0) & (v[19:] >= vmax20[19:] - eps)
    out = {}
    for i in range(sw.MIN_BARS - 1, n):
        if not (vm60[i] < vm20[i] < vm5[i]):
            continue
        if not ma5[i] or abs((c[i] / ma5[i] - 1) * 100) > sw.NEAR_PCT + eps:
            continue
        js = [j for j in range(i - 4, i + 1) if newhi[j]]
        if not js:
            continue
        j = js[-1]
        out[i] = {"j": j, "open": float(o[j]), "high": float(h[j]), "close": float(c[j]), "vol": float(v[j]), "bull": bool(c[j] > o[j])}
    return out


def long_signals(o, h, l, c, v):
    import long_screen as lg
    n, eps = len(c), lg._EPS
    m = {k: _sma(c, k) for k in (5, 20, 60, 120, 240, 500)}
    spike = np.zeros(n, bool)
    spike[1:] = (v[:-1] > 0) & (v[1:] >= v[:-1] * lg.L_X - eps)
    cs = np.concatenate([[0], np.cumsum(spike)])
    out = {}
    for i in range(lg.MIN_BARS - 1, n):
        a, b = i - lg.A_AGO, i - lg.C_AGO
        if not (m[240][a] < m[120][a] < m[60][a]):
            continue
        if not (m[120][b] < m[240][b] < m[500][b]):
            continue
        if not (abs(m[5][i] / m[20][i] - 1) * 100 <= lg.E_PCT + eps):
            continue
        lo = max(1, i - lg.L_WINDOW + 1)
        if cs[i + 1] - cs[lo] < lg.L_TIMES or c[i] < lg.G_MIN_CLOSE:
            continue
        w0 = max(0, i - lg.BASE_LOOKBACK + 1)
        seg = v[w0:i + 1]
        j = w0 + int(np.flatnonzero(seg == seg.max())[-1])
        rng, body = h[j] - l[j], abs(c[j] - o[j])
        out[i] = {"j": j, "open": float(o[j]), "high": float(h[j]), "close": float(c[j]), "vol": float(v[j]), "bull": bool(c[j] > o[j]),
                  "body_gt_wick": bool(rng > 0 and body > (rng - body) + eps)}
    return out


def crosscheck(rows: list) -> int:
    """rows = [(date,o,h,l,c,v)] — 모든 날을 check()와 대조(그날까지 전부 넣는다), 다른 날 수."""
    import swing_screen as sw
    import long_screen as lg
    o, h, l, c, v = (np.array([r[k] for r in rows], float) for k in range(1, 6))
    S, L = swing_signals(o, h, l, c, v), long_signals(o, h, l, c, v)
    bad = 0
    for i in range(len(rows)):
        s = sw.check(rows[:i + 1])
        ok_s = bool(s and s["ok"])
        if ok_s != (i in S) or (ok_s and (s["base"]["date"] != rows[S[i]["j"]][0] or s["base"]["bull"] != S[i]["bull"])):
            bad += 1
        if i + 1 >= lg.MIN_BARS:
            r = lg.check(rows[:i + 1])
            ok_l = bool(r and r["ok"])
            if ok_l != (i in L) or (ok_l and (r["base"]["date"] != rows[L[i]["j"]][0] or r["base"]["body_gt_wick"] != L[i]["body_gt_wick"])):
                bad += 1
    return bad


# ── 판정 ────────────────────────────────────────────────────────────────────────────────────────
def month_z(trades):
    g = {}
    for t in trades:
        g[t["entry_day"][:7]] = g.get(t["entry_day"][:7], 0.0) + t["ret_pct"]
    den = math.sqrt(sum(x * x for x in g.values()))
    return float(sum(g.values()) / den) if den > 0 else 0.0


def stats(trades):
    r = [t["ret_pct"] for t in trades]
    if not r:
        return {"n": 0}
    hows = {}
    for t in trades:
        hows[t["how"]] = hows.get(t["how"], 0) + 1
    return {"n": len(r), "mean": round(float(np.mean(r)), 3), "median": round(float(np.median(r)), 3),
            "win_pct": round(100 * sum(x > 0 for x in r) / len(r), 1), "z": round(month_z(trades), 2),
            "median_days": float(np.median([t["tdays"] for t in trades])), "how": hows}


def judge(key, trades):
    s, a, b = stats(trades), stats([t for t in trades if t["entry_day"] < SPLIT]), stats([t for t in trades if t["entry_day"] >= SPLIT])
    if s["n"] < N_NEED[key]:
        return {"verdict": "판단 불가", "why": f"거래 {s['n']} < {N_NEED[key]}", "all": s, "a": a, "b": b}
    same = a["n"] and b["n"] and (a["mean"] > 0) == (b["mean"] > 0) == (s["mean"] > 0)
    ok = s["mean"] > 0 and s["z"] >= Z_NEED and same
    return {"verdict": "채택" if ok else "기각", "all": s, "a": a, "b": b, "halves_same": bool(same), "z_need": Z_NEED}


class _Done(list):
    """done 목록 — 엔진은 list로 쓰고(append·in), 백테스트는 수만 건이라 in을 집합으로(동작 같음)."""
    def __init__(self, it=()):
        super().__init__(it)
        self._s = set(self)

    def append(self, x):
        super().append(x)
        self._s.add(x)

    def __contains__(self, x):
        return x in self._s


def run_engine(bm, cal, bars, cands, bench, unconstrained):
    if unconstrained:
        bm.MAX_POS, bm.STOCK_FRAC = 10 ** 9, 1e-6
        st = bm.new_state(cal[0], "bt", seed=10 ** 13)
    else:
        st = bm.new_state(cal[0], "bt")
    for a in st["accounts"].values():
        a["done"] = _Done(a["done"])
    for d in cal[1:]:
        bm.advance_day(st, d, bars, cands.get(d) or {}, bench.get(d))
    return st


def main():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, HERE)
    import harness
    import naver_kr
    import scalp_screen as ss
    import app
    why = harness.check_run_window(["kr"])
    pages, pst = naver_kr.fetch_market_pages()
    targets = {}
    for market, s in pages:
        if s.get("itemCode") and ss.is_target(s):
            targets[f"{s['itemCode']}.{'KS' if market == 'KOSPI' else 'KQ'}"] = str(s["stockName"])
    if len(targets) < 1500:
        raise SystemExit(f"[중단] 대상 종목 {len(targets)}개 — 전 종목 목록을 제대로 못 받음({pst})")

    def one(t):
        try:
            df = naver_kr.fetch_history(t, days=DAYS)
            return t, df if df is not None and not df.empty else None
        except Exception:
            return t, None

    with ThreadPoolExecutor(8) as ex:
        raw = dict(ex.map(one, sorted(targets)))
    fail = sorted(t for t, d in raw.items() if d is None)
    if len(fail) > len(targets) * 0.05:
        raise SystemExit(f"[중단] 일봉 실패 {len(fail)}/{len(targets)}")
    rows, dirty = {}, []
    for t, df in raw.items():
        if df is None:
            continue
        cv = harness.CleanView(df)
        if cv.dirty:
            dirty.append(t)
            continue
        d = cv.full
        rows[t] = [(ts.strftime("%Y-%m-%d"), float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"]), float(r["Volume"]))
                   for ts, r in d.iterrows()]
    import book_mock as bm
    bm.S1_STOP = "foot"   # v5.479에서 S1 기본이 몸통 절반으로 바뀜 — 이 측정은 실행 당시 규칙(발바닥)으로 재현
    idx = naver_kr.fetch_index_history("KOSDAQ", days=DAYS)
    bench = {str(i.date()): float(x) for i, x in idx["Close"].items()}
    cal = [d for d in sorted(bench) if d >= START]
    cal = [d for d in cal if d <= max(r[-1][0] for r in rows.values())]
    cands, bars, n_sig = {}, {}, {"swing": 0, "long": 0}
    for t, rr in rows.items():
        code = t.split(".")[0]
        bars[code] = bm.make_bars([r[:5] for r in rr])
        o, h, l, c, v = (np.array([r[k] for r in rr], float) for k in range(1, 6))
        name = targets[t]
        for kind, sig in (("swing", swing_signals(o, h, l, c, v)), ("long", {} if "스팩" in name else long_signals(o, h, l, c, v))):
            for i, b in sig.items():
                d = rr[i][0]
                if d < START:
                    continue
                base = {"date": rr[b["j"]][0], **{k: b[k] for k in b if k != "j"}}
                cands.setdefault(d, {"swing": [], "long": []})[kind].append({"code": code, "name": name, "base": base})
                n_sig[kind] += 1
    # 벡터 신호 = check() 대조(하드 실패) — 무작위 CHECK_N + 장투 신호가 있는 종목 CHECK_N(장투는 드물어 무작위로는 양성이 안 걸린다)
    random.seed(20261221)
    pool = sorted(t for t in rows if len(rows[t]) >= 650)
    lt_has = sorted({t for t in pool if any(x["code"] == t.split(".")[0] for d in cands.values() for x in d["long"])})
    sample = sorted(set(random.sample(pool, CHECK_N)) | set(random.sample(lt_has, min(CHECK_N, len(lt_has)))))
    bad = {t: crosscheck(rows[t]) for t in sample}
    if any(bad.values()):
        raise SystemExit(f"[중단] 벡터 신호 ≠ check(): { {t: b for t, b in bad.items() if b} }")
    out = {"run_window": why, "stamp": harness.run_stamp({t: raw[t] for t in rows}), "universe": len(targets), "fetch_fail": len(fail),
           "dirty_excluded": len(dirty), "used": len(rows), "crosscheck": {"n": len(sample), "with_long": len(set(sample) & set(lt_has)), "bad": 0}, "period": [cal[0], cal[-1]],
           "signals": n_sig, "start": START, "split": SPLIT}
    defaults = (bm.MAX_POS, bm.STOCK_FRAC)
    st_u = run_engine(bm, cal, bars, cands, bench, True)
    bm.MAX_POS, bm.STOCK_FRAC = defaults
    st_a = run_engine(bm, cal, bars, cands, bench, False)
    out["judge"], out["open_left"], out["account"] = {}, {}, {}
    for key in ("S1", "S2", "LT"):
        tr = st_u["accounts"][key]["closed"]
        out["judge"][key] = judge(key, tr)
        out["open_left"][key] = len(st_u["accounts"][key]["pos"])
        s = bm.summary(st_a, key)
        out["account"][key] = {k: s[k] for k in ("ret_pct", "mdd_pct", "bench_pct", "closed", "win_pct", "missed")}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(HERE, "2026-12-21_book_mock_backtest.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
