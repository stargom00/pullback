"""v5.507 시작된 섹터의 눌림 추적(순수 함수, 네트워크·파일 없음).

사용자 2026-12-25 "시작된 섹터를 피보나치 눌림에서 잡을꺼야. 추적하면서 눌림이 온 구간에 표시해줘".
- 대상 = 섹터 달력에서 신호가 시작된 섹터(위 3개 안이든 밖이든)의, 시작일부터 3거래일 안에 +10%·50억을 넘긴 종목 최대 6개
  (그 날짜까지 아는 것만 쓴다 — 나중에 오른 종목을 되돌아가 넣지 않는다).
- 바닥 = 그 종목이 처음 뽑힌 날 **앞** 20거래일의 최저 종가(여럿이면 가장 늦은 날), 꼭지 = 그 뒤 최고 종가. 전부 종가 기준.
- 바닥에서 20% 넘게 올랐을 때만 되돌림을 센다. 종가가 0.382·0.5·0.618 선 아래로 처음 내려온 날이 "눌림이 온 날"(꼭지가 새로 생기면 다시 센다).
- 종가가 바닥 아래로 내려가면 끝(무효). 뽑힌 날부터 30거래일까지만 따라간다.
20거래일 바닥은 눌림 추적(docs/theme_fib_pullback.md)과 같은 값이고, 3거래일·6개·+20%·30거래일은 Claude 어림값.
표시 전용 · 측정 전 — 0.5·0.618에서 멈춘다는 증거는 없었다(H1 기각), 눌림 매수 전체는 평균 −0.39%였다(docs/evidence_gate.md). 매수 신호가 아니다."""
from __future__ import annotations

LEVELS = (0.382, 0.5, 0.618)
BASE_LOOK, PICK_DAYS, N_STOCK, MIN_RISE, TRACK = 20, 3, 6, 0.20, 30


def started(rec: dict) -> list:
    """달력 하루 기록 → 그날 신호가 시작된 섹터 [(id, 이름)]."""
    return [(s["id"], s["name"]) for s in rec.get("sectors") or [] if (s.get("flow") or {}).get("n") == 1] + [(s["id"], s["name"]) for s in rec.get("starts") or []]


def picks(members: list, bars: dict, days: list, k0: int, hot_chg: float, hot_eok: float) -> list:
    """시작일 days[k0]부터 PICK_DAYS 안에 조건을 넘긴 종목 [(티커, 뽑힌 날 번호)] — 먼저 뽑힌 날, 그 안에선 거래대금 큰 순."""
    got = {}
    for k in range(k0, min(k0 + PICK_DAYS, len(days))):
        row = [(t, *bars[t][days[k]]) for t in members if t in bars and days[k] in bars[t] and t not in got]
        for t, _c, eok, chg in sorted([r for r in row if r[3] is not None and r[3] >= hot_chg and r[2] >= hot_eok], key=lambda r: -r[2]):
            if len(got) < N_STOCK:
                got[t] = k
    return list(got.items())


def walk(bar: dict, days: list, k0: int) -> "dict | None":
    """한 종목 — bar = {날짜: (종가, 거래대금 억, 등락률)}. {base, base_day, peak, peak_day, hit(이번 꼭지에서 닿은 가장 깊은 선), events, state, close, depth}.
    events = [{d, ev(0.382|0.5|0.618|'again'|'broke'), depth}]. 앞 20거래일 봉이 없으면(신규상장) None."""
    pre = [(d, bar[d][0]) for d in days[max(0, k0 - BASE_LOOK):k0] if d in bar]
    if len(pre) < BASE_LOOK // 2:
        return None
    base = min(c for _d, c in pre)
    out = {"base": base, "base_day": max(d for d, c in pre if c == base), "peak": 0.0, "peak_day": None, "hit": None, "events": [], "state": "track"}
    for d in days[k0:k0 + TRACK + 1]:
        if d not in bar:
            continue
        c = bar[d][0]
        out["close"], out["day"] = c, d
        if c < base:
            if out["hit"]:
                out["events"].append({"d": d, "ev": "broke", "depth": None})
            out["state"] = "broke"
            return out
        if c > out["peak"]:
            if out["hit"]:
                out["events"].append({"d": d, "ev": "again", "depth": 0.0})
            out.update(peak=c, peak_day=d, hit=None)
        lv, dep = level(c, base, out["peak"])
        out["depth"], out["zone"] = dep, lv
        if lv and lv > (out["hit"] or 0):
            out["hit"] = lv
            out["events"].append({"d": d, "ev": lv, "depth": dep})
    if len(days) - 1 > k0 + TRACK:
        out["state"] = "done"
    return out


def level(close: float, base: float, peak: float) -> tuple:
    """(지금 내려와 있는 가장 깊은 선 | None, 깊이). 바닥에서 MIN_RISE 넘게 오른 적이 없으면 선을 안 센다."""
    if peak <= base:
        return None, 0.0
    dep = (peak - close) / (peak - base)
    ok = peak >= base * (1 + MIN_RISE)
    return (max([x for x in LEVELS if dep >= x - 1e-9], default=None) if ok else None), round(dep, 3)


def run(records: dict, members: dict, bars: dict, names: dict, hot_chg: float, hot_eok: float) -> tuple:
    """records = 달력 {날짜: 기록}, members = {섹터 id: [티커]}, bars = {티커: {날짜: (종가, 억, 등락률)}}.
    → ({날짜: [그날 일]}, [지금 따라가는 종목]). 같은 종목이 여러 섹터에 들면 먼저 시작한 섹터 하나에만."""
    days = sorted({d for b in bars.values() for d in b})
    idx = {d: k for k, d in enumerate(days)}
    ev, now, busy = {}, [], {}
    for d in sorted(records):
        if d not in idx:
            continue
        for sid, sname in started(records[d]):
            for t, k in picks(members.get(sid) or [], bars, days, idx[d], hot_chg, hot_eok):
                if busy.get(t, -1) >= k:                        # 이미 다른 섹터로 따라가는 중
                    continue
                w = walk(bars[t], days, k)
                if not w:
                    continue
                busy[t] = idx[w["day"]] if w["state"] == "broke" else k + TRACK
                info = {"t": t, "n": names.get(t, t), "sector": sname, "start": d}
                for e in w["events"]:
                    ev.setdefault(e["d"], []).append({**info, "ev": e["ev"], "depth": e["depth"]})
                if w["state"] == "track":
                    now.append({**info, "base": w["base"], "base_day": w["base_day"], "peak": w["peak"], "peak_day": w["peak_day"], "hit": w["hit"],
                                "close": w["close"], "depth": w["depth"], "zone": w["zone"], "rise": round((w["peak"] / w["base"] - 1) * 100, 1), "left": k + TRACK - (len(days) - 1),
                                "levels": [round(w["peak"] - x * (w["peak"] - w["base"])) for x in LEVELS]})
    for v in ev.values():
        v.sort(key=lambda e: (e["ev"] == "broke", e["ev"] == "again", -(e["ev"] if isinstance(e["ev"], float) else 0)))
    return ev, sorted(now, key=lambda r: (r["start"], r["sector"], -(r["depth"] or 0)), reverse=False)


def live(now: list, closes: dict) -> tuple:
    """장중 지금 — closes = {티커: 현재가}. → (오늘 새로 온 일, 갱신한 목록). 저장하지 않는다(종가로 확정)."""
    ev, out = [], []
    for r in now:
        c = closes.get(r["t"])
        if not c:
            out.append(r)
            continue
        info = {k: r[k] for k in ("t", "n", "sector", "start")}
        if c < r["base"]:
            if r["hit"]:
                ev.append({**info, "ev": "broke", "depth": None})
            continue
        r = {**r, "close": c}
        if c > r["peak"]:
            if r["hit"]:
                ev.append({**info, "ev": "again", "depth": 0.0})
            r.update(peak=c, hit=None, rise=round((c / r["base"] - 1) * 100, 1), levels=[round(c - x * (c - r["base"])) for x in LEVELS])
        lv, r["depth"] = level(c, r["base"], r["peak"])
        r["zone"] = lv
        if lv and lv > (r["hit"] or 0):
            r["hit"] = lv
            ev.append({**info, "ev": lv, "depth": r["depth"]})
        out.append(r)
    return ev, out
