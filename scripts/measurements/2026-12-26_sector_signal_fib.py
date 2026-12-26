"""시작된 섹터의 주도주를 피보나치 눌림에서 사기 — 사전등록 docs/sector_signal_fib.md (조건 변경 금지).
실행: python3 scripts/measurements/2026-12-26_sector_signal_fib.py [--selftest]  → 같은 이름 .json"""
import importlib.util
import json
import os
import pickle
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, HERE]
import sector_pullback as sp       # noqa: E402
import theme_calendar as tc        # noqa: E402
import theme_money as tm           # noqa: E402

BUY, SELL, MIN_EOK, HOLD, JUMP = 0.002, 0.0045, 10.0, sp.TRACK, 40.0
Z_NEED, N_NEED, HALF_NEED, SPLIT, CTRL_MIN = 2.13, 100, 30, "2023-01", 5


def _load(name):
    s = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def trade(a: dict, day: str, base: float, peak: float) -> "dict | str":
    """a = {ix{날짜: 번호}, d, o, c}. 신호일 종가 뒤 → 다음 봉 시가 매수, 종가 > 꼭지 / < 바닥 다음 봉 시가 매도, 30봉이면 그 시가 매도. 못 사면 이유."""
    i, o, c = a["ix"][day], a["o"], a["c"]
    b = i + 1
    if b + HOLD >= len(c):
        return "unfinished"
    if not base < o[b] < peak:
        return "gap"
    k = next((k for k in range(b, b + HOLD - 1) if c[k] > peak or c[k] < base), None)
    x = b + HOLD if k is None else k + 1
    px, sell = o[b] * (1 + BUY), o[x] * (1 - SELL)
    return {"buy_day": a["d"][b], "sell_day": a["d"][x], "px": px, "sell": sell, "stop": base, "ret": (sell / px - 1) * 100, "days": x - b,
            "out": "time" if k is None else "peak" if c[k] > peak else "base"}


def touches(w: dict, bar: dict, days: list, k: int) -> list:
    """walk 결과 → [(선, 닿은 날, 그날까지의 꼭지)] — 선마다 이 추적에서 처음 닿은 날만."""
    out, seen = [], set()
    for e in w["events"]:
        if isinstance(e["ev"], float) and e["ev"] not in seen:
            seen.add(e["ev"])
            out.append((e["ev"], e["d"], max(bar[d][0] for d in days[k:days.index(e["d"], k) + 1] if d in bar)))
    return out


def signal_tracks(recs, members, bars, days, idx):
    """sector_pullback.run과 같은 순서·겹침 규칙 → [(티커, 시작일, 뽑힌 번호, walk)], busy 구간."""
    out, busy, spans = [], {}, {}
    for d in sorted(recs):
        if d not in idx:
            continue
        for sid, _n in sp.started(recs[d]):
            for t, k in sp.picks(members.get(sid) or [], bars, days, idx[d], tc.HOT_CHG, tc.HOT_EOK):
                if busy.get(t, -1) >= k:
                    continue
                w = sp.walk(bars[t], days, k)
                if not w:
                    continue
                busy[t] = idx[w["day"]] if w["state"] == "broke" else k + sp.TRACK
                spans.setdefault(t, []).append((k, busy[t]))
                out.append((t, d, k, w))
    return out, spans


def control_tracks(themes_of, active, spans, bars, days, idx):
    """대조 — 같은 테마 종목이 +10%·50억을 넘겼지만 그 종목의 어느 테마에도 살아 있는 신호가 없던 날부터 같은 추적."""
    out = []
    for t, th in themes_of.items():
        end = -1
        for d in sorted(bars.get(t) or {}):
            _c, eok, chg = bars[t][d]
            k = idx[d]
            if chg is None or chg < tc.HOT_CHG or eok < tc.HOT_EOK or k <= end or active.get(d, set()) & th or any(x <= k <= y for x, y in spans.get(t, [])):
                continue
            w = sp.walk(bars[t], days, k)
            if not w:
                continue
            end = idx[w["day"]] if w["state"] == "broke" else k + sp.TRACK
            out.append((t, d, k, w))
    return out


def selftest():
    days = [f"d{i:03d}" for i in range(90)]
    px = [100.0] * 20 + [112, 125, 140, 160] + [140, 135, 129, 150, 165] + [120] * 61      # 바닥 100, 꼭지 160 → 140(0.333) 135(0.417) 129(0.517)
    bar = {d: (float(p), 60.0, 0.0 if i == 0 else (p / px[i - 1] - 1) * 100) for i, (d, p) in enumerate(zip(days, px))}
    w = sp.walk(bar, days, 20)
    ts = touches(w, bar, days, 20)
    assert ts[:2] == [(0.382, "d025", 160.0), (0.5, "d026", 160.0)], ts
    a = {"ix": {d: i for i, d in enumerate(days)}, "d": days, "o": np.array(px), "c": np.array(px)}
    r = trade(a, "d025", 100.0, 160.0)
    assert r["buy_day"] == "d026" and r["sell_day"] == "d029" and r["out"] == "peak" and abs(r["sell"] - 120 * (1 - SELL)) < 1e-9, r
    a2 = {**a, "c": np.array(px[:26] + [130.0] * 64), "o": np.array(px[:26] + [130.0] * 64)}
    assert trade(a2, "d025", 100.0, 160.0)["days"] == HOLD and trade(a2, "d025", 100.0, 160.0)["out"] == "time"
    assert trade(a2, "d025", 131.0, 160.0) == "gap" and trade(a, "d070", 100.0, 160.0) == "unfinished"
    # 룩어헤드: 닿은 날 뒤 가격을 바꿔도 신호와 꼭지가 같다
    cut = {d: v for d, v in bar.items() if d <= "d025"}
    assert touches(sp.walk(cut, days, 20), cut, days, 20)[0] == ts[0]
    recs = {"d020": {"sectors": [{"id": "x", "name": "x", "flow": {"since": "d020", "n": 1}}], "starts": []}}
    idx = {d: i for i, d in enumerate(days)}
    tr, spans = signal_tracks(recs, {"x": ["A"]}, {"A": bar}, days, idx)
    assert len(tr) == 1 and tr[0][2] == 20
    assert not control_tracks({"A": {"x"}}, {}, spans, {"A": {d: v for d, v in bar.items() if d <= "d040"}}, days, idx)
    assert len(control_tracks({"A": {"x"}}, {}, {}, {"A": bar}, days, idx)) == 1
    assert control_tracks({"A": {"x"}}, {d: {"x"} for d in days}, {}, {"A": bar}, days, idx) == []
    print("selftest ok")


def main():
    import harness
    import naver_kr
    import scalp_screen as ss
    eg = _load("2026-12-25_evidence_gate")
    why = harness.check_run_window(["kr"])
    cache = "/tmp/secfib_raw.pkl"
    if os.path.exists(cache):
        targets, themes, raw = pickle.load(open(cache, "rb"))
    else:
        pages, pst = naver_kr.fetch_market_pages()
        targets = {f"{s['itemCode']}.{'KS' if m == 'KOSPI' else 'KQ'}": str(s["stockName"]) for m, s in pages if s.get("itemCode") and ss.is_target(s)}
        themes, tst = naver_kr.fetch_themes()
        if len(targets) < 1500 or tst["failed"] or len(themes) < 200:
            raise SystemExit(f"[중단] 대상 {len(targets)} ({pst}) · 테마 {tst}")

        def one(t):
            for _ in range(3):
                try:
                    d = naver_kr.fetch_history(t, days=3300)
                    if d is not None and not d.empty:
                        return t, d
                except Exception:
                    pass
            return t, None
        with ThreadPoolExecutor(12) as ex:
            raw = dict(ex.map(one, sorted(targets)))
        pickle.dump((targets, themes, raw), open(cache, "wb"))
    fail = sum(d is None for d in raw.values())
    if fail > 0.05 * len(targets):
        raise SystemExit(f"[중단] 일봉 실패 {fail}/{len(targets)}")
    own = [b for b in json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8")) if b.get("status") != "종료"]
    baskets = [{**b, "members": [m for m in b["members"] if m["ticker"] in targets]} for b in own + tm.wide_baskets(themes)]
    themed = {m["ticker"] for b in baskets for m in b["members"]}
    dfs, arr = {}, {}
    for t in themed:
        d = raw.get(t)
        if d is None:
            continue
        d = d[(d[["Open", "High", "Low", "Close"]] > 0).all(axis=1) & (d["Volume"] > 0)]
        if len(d) < 60:
            continue
        ds = [str(x)[:10] for x in d.index]
        dfs[t], arr[t] = d, {"d": ds, "ix": {x: i for i, x in enumerate(ds)}, "o": d["Open"].values.astype(float), "c": d["Close"].values.astype(float)}
    series = {t: tm.member_series(d) for t, d in dfs.items()}
    bars = {t: {d: (float(c), series[t][d][0] / 1e8, series[t][d][1]) for d, c in zip(arr[t]["d"], arr[t]["c"])} for t in dfs}
    days = sorted({d for s in series.values() for d in s})
    idx = {d: k for k, d in enumerate(days)}
    last = days[-1]
    recs = tc.board(baskets, series, targets, last, len(days))
    trows = tm.board(baskets, dfs, last, len(days))
    flow = tc.flows(trows)
    recs = {d: tc.attach(r, trows[d], flow[d]) for d, r in recs.items() if d in flow}
    members = {b["id"]: [m["ticker"] for m in b["members"]] for b in baskets}
    sig, spans = signal_tracks(recs, members, bars, days, idx)
    # 운영 함수와 같은 일을 하는지 대조 — 다르면 멈춘다
    ev, _now = sp.run(recs, members, bars, targets, tc.HOT_CHG, tc.HOT_EOK)
    if Counter((e["t"], d, e["ev"]) for d, v in ev.items() for e in v) != Counter((t, e["d"], e["ev"]) for t, _d, _k, w in sig for e in w["events"]):
        raise SystemExit("[중단] sector_pullback.run과 사건이 다르다")
    themes_of = {}
    for b in baskets:
        if not any(w in b["name"] for w in tc._SKIP):
            for m in b["members"]:
                themes_of.setdefault(m["ticker"], set()).add(b["id"])
    active = {d: set(f) for d, f in flow.items()}
    ctl = control_tracks(themes_of, active, spans, bars, days, idx)
    etf = naver_kr.fetch_history("069500.KS", days=3300)
    etf = etf[(etf["Open"] > 0) & (etf["Close"] > 0)]
    ko = {str(i)[:10]: float(x) for i, x in etf["Open"].items()}
    kc = {str(i)[:10]: float(x) for i, x in etf["Close"].items()}
    drop = {"sig": Counter(), "ctl": Counter()}

    def collect(tracks, tag):
        rows = {x: [] for x in sp.LEVELS}
        for t, d0, k, w in tracks:
            for lv, d, peak in touches(w, bars[t], days, k):
                if bars[t][d][1] < MIN_EOK:
                    drop[tag]["거래대금"] += 1
                    continue
                if tag == "ctl" and active.get(d, set()) & themes_of[t]:
                    drop[tag]["닿은 날 신호 있음"] += 1
                    continue
                i = arr[t]["ix"][d]
                lo = arr[t]["ix"][w["base_day"]]
                if any(abs(arr[t]["c"][j] / arr[t]["c"][j - 1] - 1) * 100 > JUMP for j in range(lo + 1, i + 1)):
                    drop[tag]["가격 튐"] += 1
                    continue
                r = trade(arr[t], d, w["base"], peak)
                if isinstance(r, str):
                    drop[tag][r] += 1
                    continue
                if r["buy_day"] not in ko or r["sell_day"] not in ko:
                    drop[tag]["KODEX 날짜 없음"] += 1
                    continue
                kx = (ko[r["sell_day"]] / ko[r["buy_day"]] - 1) * 100
                rows[lv].append({**r, "code": t, "sig_day": d, "start": d0, "month": r["buy_day"][:7], "kodex": kx, "ex": r["ret"] - kx, "val": bars[t][d][1]})
        return rows
    S, C = collect(sig, "sig"), collect(ctl, "ctl")
    if min(len(S[x]) for x in sp.LEVELS) < 30 or min(len(C[x]) for x in sp.LEVELS) < 100:
        raise SystemExit(f"[중단] 거래 수 {[len(S[x]) for x in sp.LEVELS]} / 대조 {[len(C[x]) for x in sp.LEVELS]} · 뺀 것 {drop}")

    def block(rows, val):
        a, b = [r for r in rows if r["month"] < SPLIT], [r for r in rows if r["month"] >= SPLIT]
        s = {"all": eg.stat(rows, val), "a": eg.stat(a, val), "b": eg.stat(b, val)}
        s["pass"] = bool(s["all"]["n"] >= N_NEED and min(s["a"]["n"], s["b"]["n"]) >= HALF_NEED and s["all"]["mean"] > 0 and s["all"]["z"] >= Z_NEED and s["a"]["mean"] > 0 and s["b"]["mean"] > 0)
        return s
    eg.CAP, eg.MAXPOS = 0.10, 10
    cal = sorted(kc)
    closes = {t: dict(zip(a["d"], a["c"])) for t, a in arr.items()}
    out = {"run_window": why, "stamp": harness.run_stamp(), "last_bar": last, "days": [days[0], last, len(days)], "universe": len(targets), "fetch_fail": fail, "themed": len(dfs), "baskets": len(baskets),
           "starts_total": sum(len(sp.started(r)) for r in recs.values()), "tracks": {"sig": len(sig), "ctl": len(ctl)}, "drop": {k: dict(v) for k, v in drop.items()},
           "last_starts": {d: [n for _i, n in sp.started(recs[d])] for d in sorted(recs)[-8:]}, "levels": {}}
    first = min(r["buy_day"] for x in sp.LEVELS for r in S[x])
    for lv in sp.LEVELS:
        g = {}
        for r in C[lv]:
            g.setdefault(r["month"], []).append(r["ret"])
        diff = [{**r, "diff": r["ret"] - float(np.mean(g[r["month"]]))} for r in S[lv] if len(g.get(r["month"], [])) >= CTRL_MIN]
        res = {"net": block(S[lv], "ret"), "vs_kodex": block(S[lv], "ex"), "vs_control": block(diff, "diff"), "control_net": block(C[lv], "ret"), "control_vs_kodex": eg.stat(C[lv], "ex"),
               "out": dict(Counter(r["out"] for r in S[lv])), "out_ret": {k: round(float(np.mean([r["ret"] for r in S[lv] if r["out"] == k])), 2) for k in {r["out"] for r in S[lv]}},
               "days_mean": round(float(np.mean([r["days"] for r in S[lv]])), 1)}
        res["verdict"] = "채택" if res["net"]["all"]["mean"] > 0 and res["vs_kodex"]["pass"] and res["vs_control"]["pass"] else "기각"
        cv, cl = eg.account([r for r in S[lv]], cal, closes, 1e9, first)
        res["account"] = {**eg.curve_stats(cv), "closed": len(cl)}
        out["levels"][str(lv)] = res
    ks = [(d, eg.SEED * kc[d] / ko[first]) for d in cal if d >= first]
    out["kodex_hold"] = {"start": first, **eg.curve_stats(ks)}
    out["rows"] = {str(lv): [[r["code"], r["sig_day"], r["buy_day"], r["sell_day"], round(r["ret"], 2), round(r["kodex"], 2), r["out"]] for r in S[lv]] for lv in sp.LEVELS}
    json.dump(out, open(os.path.join(HERE, "2026-12-26_sector_signal_fib.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
