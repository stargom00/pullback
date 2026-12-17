"""모의투자(v5.470) — 플스포 "돌려차기"(급등 뒤 피보나치 눌림 분할매수) 가상 계좌. 순수 계산(네트워크·파일 없음).

사용자 2026-12-17: (v5.469 저점 주봉 모의투자를 보고) "아니 rsi30아래 이거 하지마. 그 매매는 안해이제. 플스포 매매법으로할꺼야" →
고른 것: 종목 "셋다 각 탭으로" · 매수 "0.382·0.5·0.618 3분할" · 매도 "전고점 절반 + 5일선 이탈" · 손절 = 상승 시작점 종가 이탈 전량(내 안에 동의) ·
기존 저점 계좌 "지우기". 정의 docs/plspo_mock.md(등록부 12-17). 실제 주문 없음.

사건(급등·꼭지·눌림·닿음) 정의는 눌림 추적과 같은 함수(scripts/screens/fib_pullback.state = 측정 2026-12-16_theme_fib_pullback의 정의)를
app이 넘겨준다 — 여기엔 사본이 없다. 신호는 **확정 종가**로 보고 주문은 **다음 거래일 시가**에 낸다(저녁 알림을 보고 다음 날 사는 사람과 같게).

  매수  눌림이 0.382·0.5·0.618에 종가로 처음 닿은 다음 날 시가(+0.2%) — 닿을 때마다 종목 몫의 1/3
  1차 매도  장중 고가가 전고점(눌림 전 꼭지 종가)에 닿으면 절반
  나머지  절반을 판 뒤 종가가 5일선 아래면 다음 날 시가에 정리
  손절  종가가 상승 시작점 아래면 다음 날 시가에 전량
  계좌  가상 1,000만 원 · 동시 3종목 · 종목당 계좌의 20%(3분할) — 강의 11강 "스윙은 최대 3종목" · 12강 "현금 30% 이상"
"""
from __future__ import annotations

import math
from collections import Counter

STATE_V = 2
SEED_KRW = 10_000_000        # 가상 원금(AI 어림값)
LEVELS = (0.382, 0.5, 0.618) # 사용자 선택 "0.382·0.5·0.618 3분할" — 같은 금액씩 1:1:1
MAX_POS = 3                  # 플스포 11강 "스윙은 테마별 1종목씩 최대 3종목"
STOCK_FRAC = 0.20            # 종목당 계좌의 20%(AI 어림값 — 3종목 다 채워도 현금 40%, 12강 "현금 30% 이상")
HALF_AT_PEAK = 0.5           # 사용자 선택 "전고점에서 절반"
MA_EXIT = 5                  # 사용자 선택 "나머지는 5일선을 종가로 깨면 정리"
BUY_SLIP = 0.002             # 매수 시가 슬리피지 0.2%(AI 어림값 — v5.469와 같은 값)
SELL_COST = 0.0025           # 매도 금액 0.25%(AI 어림값 — v5.469와 같은 값)
LEADER_DAYS = 30             # 테마 신호가 뜬 뒤 이 달력일 동안 그 테마 거래대금 1위를 대장으로 본다(AI 어림값 — 31강 "수명은 길게 1달")
MIN_DAYS_FOR_VERDICT = 60    # 거래일(약 3개월) 전엔 결론 없음(AI 어림값)

ACCOUNTS = {
    "L": {"name": "테마 대장주", "desc": "테마 신호가 뜬 테마의 거래대금 1위 종목만"},
    "P": {"name": "눌림 전체", "desc": "눌림 추적 목록 전부(시총 1,000억↑ 테마 종목)"},
    "W": {"name": "내 관찰종목", "desc": "내가 적어 둔 관찰종목만"},
}
MISS_LABEL = {"slots_full": "자리 없음", "no_cash": "현금 부족", "too_pricey": "1주도 못 삼", "below_start": "시가가 손절선 아래",
              "above_peak": "시가가 전고점 위", "no_open": "그날 거래 없음"}
EV_LABEL = {"buy": "매수", "half": "절반 익절", "exit": "5일선 이탈 정리", "stop": "손절"}


def new_state(start_after: str, now_iso: str, seed: int = SEED_KRW) -> dict:
    """start_after = 이 날 다음 거래일부터 본다(그 전의 닿음은 사지 않는다 — 소급 없음)."""
    return {"v": STATE_V, "start_after": start_after, "seed": int(seed), "created_at": now_iso, "processed_through": start_after,
            "days_done": 0, "bench": [], "blocked": None,
            "accounts": {k: {"cash": int(seed), "pos": {}, "closed": [], "orders": [], "missed": {}, "done": [], "curve": [],
                             "last_eq": int(seed)} for k in ACCOUNTS}}


def needed_codes(state: dict) -> list:
    """보유·주문 대기 종목(못 받으면 그날을 처리하지 않는다)."""
    out = set()
    for a in state["accounts"].values():
        out |= set(a["pos"]) | {o["code"] for o in a["orders"]}
    return sorted(out)


def _bar(df, day: str):
    import pandas as pd
    if df is None:
        return None
    ts = pd.Timestamp(day)
    if ts not in df.index:
        return None
    r = df.loc[ts]
    o, h, lo, c = float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])
    return (o, h, lo, c) if o > 0 and h > 0 and lo > 0 and c > 0 else None


def _upto(df, day: str):
    import pandas as pd
    return df[df.index <= pd.Timestamp(day)]


def _sell(acct: dict, p: dict, sh: int, px: float, day: str, kind: str, **extra) -> None:
    amt = int(round(sh * px * (1 - SELL_COST)))
    acct["cash"] += amt
    p["got"] += amt
    p["shares"] -= sh
    p["events"].append({"t": kind, "day": day, "px": round(px, 2), "sh": sh, "amt": amt, **extra})


def _close_if_flat(acct: dict, code: str, day: str) -> None:
    p = acct["pos"][code]
    if p["shares"] > 0:
        return
    risk = p["avg_px"] - p["start"]
    acct["closed"].append({**{k: p[k] for k in ("code", "name", "theme", "entry_day", "start", "peak", "start_date", "peak_date", "levels",
                                                 "bought", "paid", "got", "tdays", "events")},
                           "exit_day": day, "pnl": p["got"] - p["paid"], "ret_pct": round((p["got"] / p["paid"] - 1) * 100, 2),
                           "r": round((p["got"] / p["paid"] - 1) * p["avg_px"] / risk, 2) if risk > 0 else None,
                           "how": p["events"][-1]["t"]})
    acct["done"].append(f"{code}|{p['peak_date']}")
    del acct["pos"][code]


def _miss(acct: dict, o: dict, why: str) -> None:
    acct["missed"].setdefault(f"{o['code']}|{o['peak_date']}|{o.get('level')}", {"code": o["code"], "name": o["name"], "why": why, "day": o["made"]})


def _fill(acct: dict, o: dict, day: str, bar) -> None:
    """전날 종가 신호로 만든 주문을 오늘 시가에 체결."""
    code = o["code"]
    p = acct["pos"].get(code)
    if o["type"] == "sell":
        if p is None:
            return
        if bar is None:
            acct["orders"].append(o)                    # 거래 없는 날 — 다음 거래일로 넘긴다
            return
        _sell(acct, p, p["shares"], bar[0], day, o["kind"])
        _close_if_flat(acct, code, day)
        return
    if bar is None:
        return _miss(acct, o, "no_open")
    op = bar[0]
    if op <= o["start"]:
        return _miss(acct, o, "below_start")
    if op >= o["peak"]:
        return _miss(acct, o, "above_peak")
    if p is None and len(acct["pos"]) >= MAX_POS:
        return _miss(acct, o, "slots_full")
    px = op * (1 + BUY_SLIP)
    sh = math.floor(acct["last_eq"] * STOCK_FRAC / len(LEVELS) / px)
    if sh < 1:
        return _miss(acct, o, "too_pricey")
    cost = int(round(sh * px))
    if acct["cash"] < cost:
        return _miss(acct, o, "no_cash")
    acct["cash"] -= cost
    if p is None:
        p = acct["pos"][code] = {"code": code, "name": o["name"], "theme": o.get("theme"), "entry_day": day, "start": o["start"],
                                 "peak": o["peak"], "start_date": o["start_date"], "peak_date": o["peak_date"], "levels": o["levels"],
                                 "bought": [], "shares": 0, "paid": 0, "got": 0, "cost_sh": 0, "avg_px": px, "half_sold": False,
                                 "last": op, "last_day": day, "tdays": 0, "otc_touch": None, "events": []}
    p["avg_px"] = (p["avg_px"] * p["cost_sh"] + px * sh) / (p["cost_sh"] + sh)
    p["cost_sh"] += sh
    p["shares"] += sh
    p["paid"] += cost
    p["bought"].append(o["level"])
    p["events"].append({"t": "buy", "day": day, "px": round(px, 2), "sh": sh, "amt": cost, "level": o["level"]})


def _eligible(key: str, code: str, day: str, ctx: dict):
    """→ (자격 있음, 테마 이름). ctx = {"board": {code}, "watch": {code: 추가일}, "leaders": [{day, code, theme}]}."""
    if key == "P":
        return code in ctx["board"], None
    if key == "W":
        added = ctx["watch"].get(code)
        return code in ctx["watch"] and (not added or added <= day), None
    from datetime import date
    for s in sorted(ctx["leaders"], key=lambda x: x["day"], reverse=True):
        if s["code"] == code and s["day"] <= day and (date.fromisoformat(day) - date.fromisoformat(s["day"])).days <= LEADER_DAYS:
            return True, s["theme"]
    return False, None


def _step(state: dict, key: str, day: str, dfs: dict, states: dict, names: dict, ctx: dict, reg_high) -> None:
    acct = state["accounts"][key]
    todo, acct["orders"] = acct["orders"], []
    for o in sorted(todo, key=lambda x: (x["type"] != "sell", -(x.get("value_eok") or 0))):     # 파는 것 먼저, 사는 건 거래대금 큰 순
        _fill(acct, o, day, _bar(dfs.get(o["code"]), day))
    for code in list(acct["pos"]):
        p = acct["pos"][code]
        p["tdays"] += 1
        bar = _bar(dfs.get(code), day)
        if bar is None:
            continue
        o_, h, _lo, c = bar
        if not p["half_sold"] and h >= p["peak"]:
            rh = reg_high(code, day) if reg_high else None
            if rh is not None and rh < p["peak"]:
                p["otc_touch"] = day                    # 통합 고가만 닿음(장외 체결) — 익절로 안 친다
            else:
                sh = p["shares"] if p["shares"] == 1 else max(1, math.floor(p["shares"] * HALF_AT_PEAK))
                _sell(acct, p, sh, max(o_, p["peak"]), day, "half", basis="regular" if rh is not None else "daily")
                p["half_sold"] = True
                _close_if_flat(acct, code, day)
                if code not in acct["pos"]:
                    continue
        p["last"], p["last_day"] = c, day
    # 오늘 종가로 내일 주문 만들기
    for code in list(acct["pos"]):
        p = acct["pos"][code]
        df = dfs.get(code)
        if df is None or p["last_day"] != day:
            continue
        c = p["last"]
        d = _upto(df, day)
        ma = float(d["Close"].iloc[-MA_EXIT:].mean()) if len(d) >= MA_EXIT else None
        if c < p["start"]:
            acct["orders"].append({"type": "sell", "kind": "stop", "code": code, "name": p["name"], "made": day})
        elif p["half_sold"] and ma is not None and c < ma:
            acct["orders"].append({"type": "sell", "kind": "exit", "code": code, "name": p["name"], "made": day, "ma": round(ma, 2)})
    for code, st in states.items():
        if not st or st.get("stage") != "눌림":
            continue
        hits = [L for L in LEVELS if L in (st.get("today") or [])]
        if not hits:
            continue
        ok, theme = _eligible(key, code, day, ctx)
        if not ok:
            continue
        p = acct["pos"].get(code)
        leg = f"{code}|{st['peak_date']}"
        if p is not None and (p["peak_date"] != st["peak_date"] or p["half_sold"]):
            continue                                    # 다른 상승의 눌림이거나 이미 절반 판 종목 — 더 안 산다
        if p is None and leg in acct["done"]:
            continue                                    # 이 상승의 눌림에서 이미 한 번 사고 나왔다 — 같은 눌림을 다시 사지 않는다
        if any(o["type"] == "sell" and o["code"] == code for o in acct["orders"]):
            continue
        for L in hits:
            if p is not None and L in p["bought"]:
                continue
            acct["orders"].append({"type": "buy", "code": code, "name": names.get(code) or code, "theme": theme, "level": L, "made": day,
                                   "start": st["start"], "peak": st["peak"], "start_date": st["start_date"], "peak_date": st["peak_date"],
                                   "levels": st["levels"], "close": st["close"], "value_eok": st.get("value_eok")})
    eq = acct["cash"] + sum(int(round(p["shares"] * p["last"])) for p in acct["pos"].values())
    acct["curve"].append([day, eq, len(acct["pos"]), acct["cash"]])
    acct["last_eq"] = eq


def advance(state: dict, dfs: dict, cal: list, through: str, bench: dict | None = None, *, fib_state, names: dict | None = None,
            ctx: dict | None = None, reg_high=None) -> dict:
    """processed_through 다음 거래일부터 through까지 하루씩. dfs = {code: 정제 일봉}. fib_state(df) = fib_pullback.state.
    같은 날을 두 번 처리하지 않는다."""
    ctx = {"board": set(), "watch": {}, "leaders": [], **(ctx or {})}
    cal = sorted(cal)
    if bench and not state["bench"] and bench.get(state["processed_through"]):
        state["bench"].append([state["processed_through"], float(bench[state["processed_through"]])])
    todo = [d for d in cal if state["processed_through"] < d <= through]
    for day in todo:
        states = {}
        for code, df in dfs.items():
            d = _upto(df, day)
            if len(d) and str(d.index[-1].date()) == day:        # 그날 봉이 있는 종목만(없는 날의 상태로 주문하지 않는다)
                states[code] = fib_state(d)
        for key in ACCOUNTS:
            _step(state, key, day, dfs, states, names or {}, ctx, reg_high)
        if bench and bench.get(day):
            state["bench"].append([day, float(bench[day])])
        state["processed_through"] = day
        state["days_done"] += 1
    return {"days": todo}


# ── 화면용 ────────────────────────────────────────────────────────────────────────────────────
def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def summary(state: dict, key: str) -> dict:
    a, seed = state["accounts"][key], state["seed"]
    eq = a["curve"][-1][1] if a["curve"] else seed
    peak, mdd = seed, 0.0
    for _, e, _, _ in a["curve"]:
        peak = max(peak, e)
        mdd = min(mdd, e / peak - 1)
    closed, opens, bench = a["closed"], list(a["pos"].values()), state["bench"]
    rs = [c["r"] for c in closed if c.get("r") is not None]
    return {"equity": eq, "ret_pct": round((eq / seed - 1) * 100, 2), "mdd_pct": round(mdd * 100, 2),
            "bench_pct": round((bench[-1][1] / bench[0][1] - 1) * 100, 2) if len(bench) >= 2 else None,
            "cash": a["cash"], "cash_pct": round(a["cash"] / eq * 100, 1) if eq else None, "slots": len(opens), "slots_max": MAX_POS,
            "realized": sum(c["pnl"] for c in closed),
            "closed": len(closed), "wins": sum(c["pnl"] > 0 for c in closed), "stops": sum(c["how"] == "stop" for c in closed),
            "win_pct": round(sum(c["pnl"] > 0 for c in closed) / len(closed) * 100) if closed else None,
            "avg_r": round(sum(rs) / len(rs), 2) if rs else None, "median_days": _median([c["tdays"] for c in closed]),
            "missed": dict(Counter(m["why"] for m in a["missed"].values()))}


def _pos_view(p: dict) -> dict:
    val = int(round(p["shares"] * p["last"]))
    return {**{k: p[k] for k in ("code", "name", "theme", "entry_day", "start", "peak", "start_date", "peak_date", "levels", "bought",
                                   "shares", "half_sold", "last", "last_day", "tdays", "otc_touch", "events", "paid")},
            "avg_px": round(p["avg_px"], 2), "value": val, "pnl": val + p["got"] - p["paid"],
            "ret_pct": round(((val + p["got"]) / p["paid"] - 1) * 100, 2) if p["paid"] else None,
            "to_peak_pct": round((p["peak"] / p["last"] - 1) * 100, 2) if p["last"] else None,
            "to_stop_pct": round((p["start"] / p["last"] - 1) * 100, 2) if p["last"] else None}


def view(state: dict, closed_limit: int = 60) -> dict:
    out = {"v": state["v"], "seed": state["seed"], "created_at": state["created_at"], "start_after": state["start_after"],
           "processed_through": state["processed_through"], "days_done": state["days_done"],
           "verdict_ready": state["days_done"] >= MIN_DAYS_FOR_VERDICT, "min_days_for_verdict": MIN_DAYS_FOR_VERDICT,
           "blocked": state.get("blocked"), "bench": state["bench"], "miss_label": MISS_LABEL, "ev_label": EV_LABEL,
           "rules": {"levels": list(LEVELS), "max_pos": MAX_POS, "stock_pct": STOCK_FRAC * 100, "ma_exit": MA_EXIT,
                     "buy_slip_pct": BUY_SLIP * 100, "sell_cost_pct": SELL_COST * 100, "leader_days": LEADER_DAYS},
           "accounts": {}}
    for key, cfg in ACCOUNTS.items():
        a = state["accounts"][key]
        out["accounts"][key] = {"key": key, "name": cfg["name"], "desc": cfg["desc"], "summary": summary(state, key),
                                "open": sorted([_pos_view(p) for p in a["pos"].values()], key=lambda x: x["entry_day"]),
                                "closed": sorted(a["closed"], key=lambda x: x["exit_day"], reverse=True)[:closed_limit],
                                "orders": a["orders"],
                                "missed": sorted(a["missed"].values(), key=lambda x: x["day"], reverse=True)[:30],
                                "curve": [[d, e] for d, e, _, _ in a["curve"]]}
    return out
