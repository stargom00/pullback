"""바닥 → 첫 급등 → 박스 → 거래량 최저 지지 — 사전등록 docs/bottom_limitup_box_coil.md (조건 변경 금지).

실행: MEAS_CACHE=/home/claude/bvh_20261203.pkl python3 scripts/measurements/2026-12-08_bottom_limitup_box_coil.py
      DRY=1 이면 실행 시각 검사 없이 사건 수만 센다(결과값 계산 없음).
재사용: 측정 F 스크립트의 load()(같은 캐시 형식) · harness.CleanView·passes_liquidity_filter·check_run_window·run_stamp ·
scanner.volume_info·price_frozen_check · app._MCAP_MIN_EOK.
"""
import importlib.util
import json
import os
import statistics
import sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
import harness  # noqa: E402
from scanner import price_frozen_check, volume_info  # noqa: E402

_spec = importlib.util.spec_from_file_location("bvh", os.path.join(HERE, "2026-12-03_breakout_volume_half.py"))
bvh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bvh)

# §1 — 문서와 같은 값
LB_LOW, LB_PEAK, DROP = 120, 120, 0.50
JUMP_WIN, JUMP, JUMP_VOL = 30, 0.25, 2.0
BOX, BOX_W = 10, 0.25
VOL_HALF = 0.5
MA, MA_SLOPE = 20, 5
COOLDOWN = 10
BREAK_WIN, HOLD, DD = 10, 20, 0.85
Z_MIN, N_MIN = 2.24, 100
OUT = os.path.join(HERE, os.path.basename(__file__).replace(".py", ".results.json"))


def flags(df):
    """봉마다 (P 여부, ③⑤ 여부, 박스 최고 고가). 각 봉은 그 봉까지의 정보만 쓴다."""
    o, h, lo, c, v = (df[k].astype(float).to_numpy() for k in ("Open", "High", "Low", "Close", "Volume"))
    n = len(c)
    ma = np.full(n, np.nan)
    cs = np.cumsum(np.insert(c, 0, 0))
    ma[MA - 1:] = (cs[MA:] - cs[:-MA]) / MA
    out = []
    for j in range(max(MA + MA_SLOPE, BOX), n):
        box_c = c[j - BOX + 1:j + 1]
        cmin, cmax = box_c.min(), box_c.max()
        box_ok = cmax / cmin - 1 <= BOX_W
        sup = (c[j] <= cmin + (cmax - cmin) / 3) and c[j] > ma[j] and ma[j] > ma[j - MA_SLOPE]
        base = bool(box_ok and sup)
        p = False
        if base:
            vol_ok = v[j] <= v[j - BOX + 1:j + 1].min() and v[j] <= v[j - 20:j].mean() * VOL_HALF
            if vol_ok:
                s = max(0, j - LB_LOW + 1)
                b = s + int(np.argmin(lo[s:j + 1]))
                pk = h[max(0, b - LB_PEAK):b]
                if len(pk) and lo[b] <= pk.max() * (1 - DROP):
                    for k in range(b + 1, min(b + JUMP_WIN, j) + 1):
                        if k >= 20 and c[k] / c[k - 1] - 1 >= JUMP and v[k] >= np.median(v[k - 20:k]) * JUMP_VOL:
                            p = True
                            break
        out.append((j, p, base, float(h[j - BOX + 1:j + 1].max())))
    return out


def outcome(df, j, box_hi):
    o, h, lo, c = (df[k].astype(float).to_numpy() for k in ("Open", "High", "Low", "Close"))
    if j + HOLD >= len(c) or not o[j + 1] > 0:
        return None
    e = o[j + 1]
    return {"o1": int((h[j + 1:j + 1 + BREAK_WIN] > box_hi).any()), "o2": c[j + HOLD] / e - 1,
            "dd": int((lo[j + 1:j + 1 + HOLD] <= e * DD).any())}


def keep(t, df, j, mc, st):
    import app
    c, h, lo, v = (df[k].astype(float) for k in ("Close", "High", "Low", "Volume"))
    m = mc.get(t.split(".")[0])
    if m is not None and m[0] * float(c.iloc[j]) / m[1] < app._MCAP_MIN_EOK:
        st["mcap_drop"] += 1
        return False
    if m is None:
        st["mcap_unknown"] += 1
    hit = {**volume_info(float(c.iloc[j]), v.iloc[:j + 1]),
           **price_frozen_check(c.iloc[:j + 1], h.iloc[:j + 1], lo.iloc[:j + 1], v.iloc[:j + 1])}
    if not harness.passes_liquidity_filter(hit, True):
        st["liq_drop"] += 1
        return False
    return True


def month_z(d):
    m = defaultdict(list)
    for x in d:
        m[x["date"][:7]].append(x["diff"])
    vals = [statistics.mean(v) for v in m.values()]
    if len(vals) < 2 or statistics.stdev(vals) == 0:
        return None, len(vals)
    return statistics.mean(vals) / (statistics.stdev(vals) / len(vals) ** 0.5), len(vals)


def main():
    dry = os.environ.get("DRY") == "1"
    run_window = "DRY" if dry else harness.check_run_window(("kr",))
    blob = bvh.load(dry)
    data, mc = blob["data"], blob["mcap"]
    st = Counter()
    pats, ctl = [], defaultdict(list)
    for t in sorted(data):
        cv = harness.CleanView(data[t])
        if cv.dirty:
            st["dirty_excluded"] += 1
            continue
        df = cv.full
        if len(df) < MA + MA_SLOPE + HOLD + 2:
            st["short"] += 1
            continue
        st["tickers_used"] += 1
        last = -10 ** 9
        for j, p, base, box_hi in flags(df):
            if not base or j + HOLD >= len(df):
                continue
            d = str(df.index[j].date())
            if p and j - last <= COOLDOWN:
                st["cooldown_skip"] += 1
                continue
            if not keep(t, df, j, mc, st):
                continue
            oc = None if dry else outcome(df, j, box_hi)
            if not dry and oc is None:
                continue
            if p:
                last = j
                pats.append({"t": t, "date": d, **(oc or {})})
            else:
                ctl[d].append(oc)
    print(f"[counts] P {len(pats)} · 비교군 날짜 {len(ctl)} · 비교군 사건 {sum(len(x) for x in ctl.values())} · {dict(st)}", flush=True)
    res = {"prereg": "docs/bottom_limitup_box_coil.md", "run_window": run_window, "stamp": harness.run_stamp(data),
           "stats": dict(st), "n_pattern": len(pats), "pattern_by_year": dict(Counter(p["date"][:4] for p in pats))}
    if not pats:
        raise SystemExit("[중단] 패턴 0건 — 하드 실패")
    if dry:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    rows = []
    for p in pats:
        cs = ctl.get(p["date"]) or []
        if not cs:
            st["no_control_day"] += 1
            continue
        rows.append({**p, "c_o1": statistics.mean(x["o1"] for x in cs), "c_o2": statistics.mean(x["o2"] for x in cs),
                     "c_dd": statistics.mean(x["dd"] for x in cs), "nc": len(cs)})
    rows.sort(key=lambda r: r["date"])
    out = {}
    for key, ck in (("O1", "c_o1"), ("O2", "c_o2")):
        k = key.lower()
        d = [{"date": r["date"], "diff": r[k] - r[ck]} for r in rows]
        z, nm = month_z(d)
        half = len(d) // 2
        hv = [statistics.mean(x["diff"] for x in d[:half]), statistics.mean(x["diff"] for x in d[half:])] if half else [None, None]
        if len(rows) < N_MIN:
            verdict = "판단 불가(표본 부족)"
        elif z is not None and z >= Z_MIN and all(x > 0 for x in hv):
            verdict = "채택"
        else:
            verdict = "기각"
        out[key] = {"n": len(rows), "months": nm, "p_mean": statistics.mean(r[k] for r in rows),
                    "c_mean": statistics.mean(r[ck] for r in rows), "diff_mean": statistics.mean(x["diff"] for x in d),
                    "diff_median": statistics.median(x["diff"] for x in d), "z": z, "halves": hv, "verdict": verdict}
    out["record"] = {"dd15_p": statistics.mean(r["dd"] for r in rows), "dd15_c": statistics.mean(r["c_dd"] for r in rows),
                     "median_controls": statistics.median(r["nc"] for r in rows), "no_control_day": st["no_control_day"]}
    res["result"] = out
    res["events"] = rows
    json.dump(res, open(OUT, "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
