"""v5.475 책 기법 모의투자 — 순수 계산(네트워크·파일 없음). 실제 주문 없음.

사용자 2026-12-21 "모의투자하는거, 플스포 기법만 하지말고 책내가 보내준거로도 해봐. 여러가지 방법으로 검증단계" → 고른 것:
계좌 "스윙 공격 · 스윙 방어 · 장투 230선 · 스캘핑 당일" · 스윙 매도 "머리 절반 + 5일선 이탈" · 장투 매도 "발바닥 이탈만 손절" ·
과거 검증 "응, 같이 돌려". 정의 docs/book_mock.md(등록부 12-21).

종목 = 조건검색 스윙·장투(swing_screen·long_screen — 사본 없음, 그날 걸린 결과를 app이 넘겨준다)와 스캘핑(scalp_hits).
신호는 **확정 종가**로 보고 시장가 주문은 **다음 거래일 시가**에 낸다. 지정가(발바닥)는 다음 거래일부터 장중 저가가 닿으면 체결.

  S1 스윙 공격  기준봉(양봉) 뒤 종가가 5일선 밑으로 들어오면(발바닥 위) → 다음 날 시가 매수            책 p.268 1차 진입
  S2 스윙 방어  기준봉 발바닥(시가)에 지정가 → 저가가 닿으면 발바닥 가격에 체결(시가가 발바닥 아래면 안 삼) 책 p.269 N자
     S1·S2 매도  머리(기준봉 고가) 닿으면 절반 · 나머지는 종가 5일선 이탈 → 다음 날 시가 · 손절(S1 몸통 절반, S2 발바닥) 종가 이탈 → 다음 날 시가 전량
     v5.479 S1 손절선 = 기준봉 몸통 절반((시가+종가)/2) — 사용자 2026-12-22 "공격형만 바꾸자. 책에서 나온대로." (책 4.3 "손절 = 몸통 절반").
     v5.480 여유 −3% — 사용자 2026-12-22 "너무 타이트하게 하면안될거같아 … +-3%정도 여유" → "응 스윙이면 내려야지. 여유있게하자".
                    손절선 = max(몸통 절반 × 0.97, 발바닥) — 몸통이 작은 봉에서 발바닥 아래로 내려가지 않게(Claude 제안, 사용자 "응").
                    S1 후보도 종가가 그 선 밑이면 지운다(이미 깨짐). 과거 검증 docs/book_mock_half.md.
  LT 장투 230선 장투 검색 종목 중 1년 최대 거래량 봉이 양봉·몸통>꼬리 → 그 발바닥에 지정가              책 p.276
     매도  종가가 발바닥 아래면 다음 날 시가 전량 · 그 전엔 들고 간다 · 평단 +50%·+100%에 1/3씩(사용자 선택 "+50%마다 1/3")
  SC 스캘핑 당일  조건검색에 처음 걸린 분의 다음 1분 시가 매수 → −2% 손절 또는 15:19 종가 청산(그날 안에)   책 p.263 "당일 내에 종료"

계좌마다 가상 1,000만 원 · 동시 3종목 · 종목당 계좌의 20%(플스포 계좌와 같은 값 — 비교하려고) · 매수 0.2% 불리하게 · 매도 비용 0.25%.
"""
from __future__ import annotations

import math
from collections import Counter

STATE_V = 1
SEED_KRW = 10_000_000
MAX_POS = 3
STOCK_FRAC = 0.20
BUY_SLIP = 0.002
SELL_COST = 0.0025
MA_EXIT = 5
WATCH_SWING = 10       # 스윙 후보를 기다리는 거래일 수(AI 어림값 — 책 "대략 5일 내외를 기다리면서", 넉넉히 두 배)
WATCH_LONG = 60        # 장투 발바닥 지정가를 두는 거래일 수(AI 어림값 — 약 3개월)
TIME_EXIT_SWING = 20   # 스윙 보유 한도 거래일(AI 어림값 — 책 "1-2주 이내로 매매를 마칠 수 있는 계획이 선다면 단기 스윙")
LT_TAKE = (0.5, 1.0)   # 사용자 선택 "+50%마다 1/3" — 평단 +50%·+100%에 1/3씩, 나머지는 발바닥 이탈까지
SC_STOP = 0.02         # 스캘핑 손절 −2%(AI 어림값 — 책에 숫자 없음)
SC_EXIT_HM = "1519"    # 스캘핑 청산 = 15:19 봉 종가(동시호가 전, AI 판단)
MIN_DAYS_FOR_VERDICT = 60
S1_STOP = "half3"      # v5.480 "half3" = max(몸통 절반 × (1 − S1_BUF), 발바닥) · "foot" = 발바닥(시가, v5.475~478 — 12-21 과거 검증 스크립트가 이 값으로 재현)
S1_BUF = 0.03          # 사용자 2026-12-22 "+-3%정도 여유"

ACCOUNTS = {
    "S1": {"name": "스윙 공격", "desc": "기준봉 뒤 종가가 5일선 밑으로 들어온 다음 날 시가 매수 · 머리 절반 · 5일선 이탈 정리 · 몸통 절반 −3%(발바닥 위) 이탈 손절"},
    "S2": {"name": "스윙 방어", "desc": "기준봉 발바닥(시가)에 지정가 · 머리 절반 · 5일선 이탈 정리 · 발바닥 이탈 손절"},
    "LT": {"name": "장투 230선", "desc": "1년 최대 거래량 양봉의 발바닥에 지정가 · +50%·+100%에 1/3씩 · 발바닥 이탈 손절"},
    "SC": {"name": "스캘핑 당일", "desc": "걸린 분의 다음 1분 시가 매수 · −2% 손절 · 15:19 청산(그날 안에)"},
}
MISS_LABEL = {"held": "이미 보유", "slots_full": "자리 없음", "no_cash": "현금 부족", "too_pricey": "1주도 못 삼", "below_stop": "시가가 발바닥 아래",
              "above_target": "시가가 머리 위", "no_open": "그날 거래 없음", "expired": "기다리다 기한 지남", "broke": "발바닥이 먼저 깨짐",
              "no_minutes": "분봉 없음", "late": "다음 1분이 없음(장 끝)"}
EV_LABEL = {"buy": "매수", "half": "머리 절반", "take": "1/3 익절", "exit": "5일선 이탈 정리", "stop": "손절", "time": "기한 정리",
            "close": "장 마감 전 청산"}


# ── 가격 ────────────────────────────────────────────────────────────────────────────────────────
def make_bars(rows: list) -> dict:
    """[(YYYY-MM-DD, o, h, l, c), …] 시간순 → {"d": 날짜들, "i": {날짜: 위치}, "o","h","l","c"}. 0 이하 값의 봉은 뺀다."""
    rows = [r for r in rows if min(r[1:5]) > 0]
    return {"d": [r[0] for r in rows], "i": {r[0]: k for k, r in enumerate(rows)},
            "o": [float(r[1]) for r in rows], "h": [float(r[2]) for r in rows], "l": [float(r[3]) for r in rows], "c": [float(r[4]) for r in rows]}


def _bar(b, day):
    if not b or day not in b["i"]:
        return None
    k = b["i"][day]
    return k, b["o"][k], b["h"][k], b["l"][k], b["c"][k]


def _ma(b, k, n=MA_EXIT):
    return sum(b["c"][k - n + 1:k + 1]) / n if k + 1 >= n else None


# ── 상태 ────────────────────────────────────────────────────────────────────────────────────────
def new_state(start_after: str, now_iso: str, seed: int = SEED_KRW) -> dict:
    return {"v": STATE_V, "start_after": start_after, "seed": int(seed), "created_at": now_iso, "processed_through": start_after,
            "days_done": 0, "bench": [], "blocked": None,
            "accounts": {k: {"cash": int(seed), "pos": {}, "closed": [], "orders": [], "watch": {}, "missed": {}, "done": [],
                             "curve": [], "last_eq": int(seed)} for k in ACCOUNTS}}


def needed_codes(state: dict) -> list:
    out = set()
    for k, a in state["accounts"].items():
        if k != "SC":
            out |= set(a["pos"]) | {o["code"] for o in a["orders"]} | {w["code"] for w in a["watch"].values()}
    return sorted(out)


def _sell(acct, p, sh, px, day, kind, **extra):
    amt = int(round(sh * px * (1 - SELL_COST)))
    acct["cash"] += amt
    p["got"] += amt
    p["shares"] -= sh
    p["events"].append({"t": kind, "day": day, "px": round(px, 2), "sh": sh, "amt": amt, **extra})


def _close_if_flat(acct, code, day):
    p = acct["pos"][code]
    if p["shares"] > 0:
        return
    risk = p["avg_px"] - p["stop"]
    acct["closed"].append({**{k: p[k] for k in ("code", "name", "entry_day", "stop", "target", "base_date", "paid", "got", "tdays", "events")},
                           "exit_day": day, "pnl": p["got"] - p["paid"], "ret_pct": round((p["got"] / p["paid"] - 1) * 100, 2),
                           "r": round((p["got"] / p["paid"] - 1) * p["avg_px"] / risk, 2) if risk > 0 else None, "how": p["events"][-1]["t"]})
    del acct["pos"][code]


def _miss(acct, w, why, day):
    acct["missed"].setdefault(f"{w['code']}|{w['base_date']}", {"code": w["code"], "name": w["name"], "why": why, "day": day})


def _open_pos(acct, w, day, px_raw):
    """px_raw에 산다(슬리피지 더함). 성공하면 None, 못 사면 사유.
    같은 종목의 다른 기준봉 주문이 같은 날 둘 오면 두 번째가 보유를 덮어써 첫 매수 돈이 사라졌다(2026-12-21 과거 검증 준비 중 발견) → held."""
    if w["code"] in acct["pos"]:
        return "held"
    if len(acct["pos"]) >= MAX_POS:
        return "slots_full"
    px = px_raw * (1 + BUY_SLIP)
    sh = math.floor(acct["last_eq"] * STOCK_FRAC / px)
    if sh < 1:
        return "too_pricey"
    cost = int(round(sh * px))
    if acct["cash"] < cost:
        return "no_cash"
    acct["cash"] -= cost
    acct["pos"][w["code"]] = {"code": w["code"], "name": w["name"], "entry_day": day, "stop": w["stop"], "target": w.get("target"),
                              "base_date": w["base_date"], "stop_mode": w.get("stop_mode"), "shares": sh, "paid": cost, "got": 0, "avg_px": px, "half_sold": False,
                              "takes": 0, "sh0": sh, "last": px_raw, "last_day": day, "tdays": 0,
                              "events": [{"t": "buy", "day": day, "px": round(px, 2), "sh": sh, "amt": cost}]}
    acct["done"].append(f"{w['code']}|{w['base_date']}")
    return None


# ── 하루 ────────────────────────────────────────────────────────────────────────────────────────
def _step(state, key, day, bars):
    acct = state["accounts"][key]
    # 1) 어제 종가로 정한 시가 주문(매도 먼저, 매수는 기준봉 거래대금 큰 순)
    todo, acct["orders"] = acct["orders"], []
    for o in sorted(todo, key=lambda x: (x["type"] != "sell", -(x.get("rank") or 0))):
        b = _bar(bars.get(o["code"]), day)
        if o["type"] == "sell":
            p = acct["pos"].get(o["code"])
            if p is None:
                continue
            if b is None:
                acct["orders"].append(o)
                continue
            _sell(acct, p, p["shares"], b[1], day, o["kind"])
            _close_if_flat(acct, o["code"], day)
            continue
        if b is None:
            _miss(acct, o, "no_open", day)
            continue
        op = b[1]
        if op <= o["stop"]:
            _miss(acct, o, "below_stop", day)
        elif o.get("target") and op >= o["target"]:
            _miss(acct, o, "above_target", day)
        else:
            why = _open_pos(acct, o, day, op)
            if why:
                _miss(acct, o, why, day)
    # 2) 지정가(발바닥) — S2·LT. 시가가 발바닥 아래면 안 산다(이미 깨짐), 저가가 닿으면 발바닥 가격
    if key in ("S2", "LT"):
        for wk, w in sorted(acct["watch"].items(), key=lambda kv: -(kv[1].get("rank") or 0)):
            b = _bar(bars.get(w["code"]), day)
            if b is None or w["code"] in acct["pos"] or day <= w["from"]:
                continue
            _, o_, h, lo, c = b
            if o_ < w["stop"]:
                _miss(acct, w, "broke", day)
                del acct["watch"][wk]
            elif lo <= w["stop"]:
                why = _open_pos(acct, w, day, w["stop"])
                if why:
                    _miss(acct, w, why, day)
                del acct["watch"][wk]
    # 3) 장중 익절
    for code in list(acct["pos"]):
        p = acct["pos"][code]
        b = _bar(bars.get(code), day)
        if b is None:
            continue
        k, o_, h, lo, c = b
        if p["entry_day"] != day:
            p["tdays"] += 1
        if key in ("S1", "S2") and not p["half_sold"] and p["target"] and h >= p["target"] and p["entry_day"] != day:
            sh = p["shares"] if p["shares"] == 1 else max(1, math.floor(p["shares"] / 2))
            _sell(acct, p, sh, max(o_, p["target"]), day, "half")
            p["half_sold"] = True
            _close_if_flat(acct, code, day)
            if code not in acct["pos"]:
                continue
        if key == "LT":
            while p["takes"] < len(LT_TAKE) and p["shares"] > 0 and h >= p["avg_px"] * (1 + LT_TAKE[p["takes"]]) and p["entry_day"] != day:
                lvl = p["avg_px"] * (1 + LT_TAKE[p["takes"]])
                sh = max(1, math.floor(p["sh0"] / 3))
                _sell(acct, p, min(sh, p["shares"]), max(o_, lvl), day, "take", level=LT_TAKE[p["takes"]])
                p["takes"] += 1
            _close_if_flat(acct, code, day)
            if code not in acct["pos"]:
                continue
        p["last"], p["last_day"] = c, day
    # 4) 오늘 종가로 내일 시가 매도
    for code, p in acct["pos"].items():
        b = _bar(bars.get(code), day)
        if b is None or p["last_day"] != day:
            continue
        k, c = b[0], b[4]
        ma = _ma(bars[code], k)
        if c < p["stop"]:
            acct["orders"].append({"type": "sell", "kind": "stop", "code": code, "name": p["name"], "made": day})
        elif key in ("S1", "S2") and p["half_sold"] and ma is not None and c < ma:
            acct["orders"].append({"type": "sell", "kind": "exit", "code": code, "name": p["name"], "made": day})
        elif key in ("S1", "S2") and p["tdays"] >= TIME_EXIT_SWING:
            acct["orders"].append({"type": "sell", "kind": "time", "code": code, "name": p["name"], "made": day})
    # 5) 기다리는 후보 — S1은 종가 5일선 밑이면 내일 시가 매수, 기한·발바닥 이탈이면 지운다
    for wk, w in list(acct["watch"].items()):
        b = _bar(bars.get(w["code"]), day)
        if b is None:
            continue
        k, c = b[0], b[4]
        w["age"] += 1
        if c < w["stop"]:
            _miss(acct, w, "broke", day)
            del acct["watch"][wk]
            continue
        if key == "S1" and w["code"] not in acct["pos"]:
            ma = _ma(bars[w["code"]], k)
            if ma is not None and c < ma:
                acct["orders"].append({**w, "type": "buy", "made": day})
                del acct["watch"][wk]
                continue
        if w["age"] >= (WATCH_LONG if key == "LT" else WATCH_SWING):
            _miss(acct, w, "expired", day)
            del acct["watch"][wk]
    eq = acct["cash"] + sum(int(round(p["shares"] * p["last"])) for p in acct["pos"].values())
    acct["curve"].append([day, eq, len(acct["pos"]), acct["cash"]])
    acct["last_eq"] = eq


def _half(o, c):
    """S1 손절선 = max(몸통 절반 × (1 − S1_BUF), 발바닥)."""
    o, c = float(o), float(c)
    return max((o + c) / 2 * (1 - S1_BUF), o)


def _s1_migrate(state, bars):
    """v5.479 전에 만든 S1 후보·주문·보유(발바닥 손절)를 몸통 절반으로 — 기준봉 날짜의 시가·종가를 bars에서 다시 읽는다.
    그날 봉이 없으면 발바닥 그대로 두고 stop_mode "foot"으로 남긴다."""
    if S1_STOP != "half3":
        return
    a = state["accounts"]["S1"]
    for x in list(a["watch"].values()) + [o for o in a["orders"] if o.get("type") == "buy"] + list(a["pos"].values()):
        if x.get("stop_mode") in ("half3", "foot"):      # v5.479 "half"(여유 없음)도 다시 계산
            continue
        b = bars.get(x["code"])
        k = b["i"].get(x.get("base_date")) if b else None
        if k is None:
            x["stop_mode"] = "foot"
            continue
        x["stop"], x["stop_mode"] = _half(b["o"][k], b["c"][k]), "half3"


def _add_watch(state, day, cands):
    """그날 조건검색에 걸린 종목 → 계좌별 후보. cands = {"swing": [hit], "long": [hit]} (swing_screen·long_screen check 결과 + code·name)."""
    for h in cands.get("swing") or []:
        b = h.get("base") or {}
        if not b.get("bull") or not b.get("open"):
            continue
        w = {"code": h["code"], "name": h.get("name") or h["code"], "stop": float(b["open"]), "target": float(b["high"]),
             "base_date": b["date"], "from": day, "age": 0, "rank": float(b["close"]) * float(b["vol"])}
        for key in ("S1", "S2"):
            acct = state["accounts"][key]
            wk = f"{w['code']}|{w['base_date']}"
            if wk in acct["watch"] or wk in acct["done"] or w["code"] in acct["pos"]:
                continue
            acct["watch"][wk] = dict(w)
            if key == "S1":
                half = S1_STOP == "half3" and b.get("close")
                acct["watch"][wk].update(stop=_half(b["open"], b["close"]) if half else w["stop"], stop_mode="half3" if half else "foot")
    for h in cands.get("long") or []:
        b = h.get("base") or {}
        if not b.get("bull") or not b.get("body_gt_wick") or not b.get("open"):
            continue
        w = {"code": h["code"], "name": h.get("name") or h["code"], "stop": float(b["open"]), "target": None,
             "base_date": b["date"], "from": day, "age": 0, "rank": float(b["close"]) * float(b["vol"])}
        acct = state["accounts"]["LT"]
        wk = f"{w['code']}|{w['base_date']}"
        if wk in acct["watch"] or wk in acct["done"] or w["code"] in acct["pos"]:
            continue
        acct["watch"][wk] = w


def advance_day(state: dict, day: str, bars: dict, cands: dict, bench: float | None = None) -> None:
    """하루(일봉 계좌 S1·S2·LT). bars = {code: make_bars(...)} — 보유·주문·후보 종목이 다 있어야 한다.
    순서: 어제 주문 체결 → 지정가 → 장중 익절 → 오늘 종가로 내일 주문 → 오늘 걸린 종목을 후보에(내일부터 본다)."""
    if day <= state["processed_through"]:
        return
    _s1_migrate(state, bars)
    for key in ("S1", "S2", "LT"):
        _step(state, key, day, bars)
    _add_watch(state, day, cands)
    # S1은 걸린 그날 종가가 벌써 5일선 밑이면 내일 시가에 산다(책: 5일선 밑으로 쏙 들어오는 때)
    a = state["accounts"]["S1"]
    for wk, w in list(a["watch"].items()):
        if w["from"] != day:
            continue
        b = _bar(bars.get(w["code"]), day)
        if b is None:
            continue
        ma = _ma(bars[w["code"]], b[0])
        if ma is not None and b[4] < ma and b[4] > w["stop"]:
            a["orders"].append({**w, "type": "buy", "made": day})
            del a["watch"][wk]
    if bench:
        state["bench"].append([day, float(bench)])
    state["processed_through"] = day
    state["days_done"] += 1


# ── 스캘핑(당일 분봉) ───────────────────────────────────────────────────────────────────────────
def scalp_day(state: dict, day: str, hits: list, minutes: dict) -> None:
    """hits = 그날 scalp_hits 값들(first_at·code·name) · minutes = {code: compact 1분봉 [[hhmm,o,h,l,c,v], …]}.
    걸린 순서대로, 다음 1분 시가에 산다. 동시 3종목 · 종목당 20%. −2% 손절(저가가 닿으면 손절가) 또는 15:19 종가."""
    acct = state["accounts"]["SC"]
    open_until = []          # (청산 분, 코드) — 자리 계산
    start_eq = acct["last_eq"]
    for h in sorted(hits, key=lambda x: (x.get("first_at") or "", x["code"])):
        code, at = h["code"], h.get("first_at") or ""
        key = f"{code}|{day}"
        if key in acct["done"]:
            continue
        acct["done"].append(key)
        bars = [b for b in (minutes.get(code) or []) if "0900" <= b[0] <= SC_EXIT_HM]
        w = {"code": code, "name": h.get("name") or code, "base_date": day, "stop": 0}
        if not bars:
            acct["missed"][key] = {"code": code, "name": w["name"], "why": "no_minutes", "day": day, "sc": True}
            continue
        nxt = [b for b in bars if b[0] > at]
        if not nxt:
            acct["missed"][key] = {"code": code, "name": w["name"], "why": "late", "day": day, "sc": True}
            continue
        open_until = [(t, c) for t, c in open_until if t > nxt[0][0]]
        if len(open_until) >= MAX_POS:
            acct["missed"][key] = {"code": code, "name": w["name"], "why": "slots_full", "day": day, "sc": True}
            continue
        px = nxt[0][1] * (1 + BUY_SLIP)
        sh = math.floor(start_eq * STOCK_FRAC / px)
        if sh < 1:
            acct["missed"][key] = {"code": code, "name": w["name"], "why": "too_pricey", "day": day, "sc": True}
            continue
        cost = int(round(sh * px))
        stop = px * (1 - SC_STOP)
        exit_px, exit_at, how = None, None, "close"
        for b in nxt:
            if b[3] <= stop:                            # 저가가 손절가에 닿음 — 시가가 이미 아래면 시가(갭), 아니면 손절가
                exit_px, exit_at, how = min(b[1], stop), b[0], "stop"
                break
        if exit_px is None:
            exit_px, exit_at = nxt[-1][4], nxt[-1][0]
        amt = int(round(sh * exit_px * (1 - SELL_COST)))
        acct["cash"] += amt - cost
        open_until.append((exit_at, code))
        acct["closed"].append({"code": code, "name": w["name"], "entry_day": day, "exit_day": day, "entry_at": nxt[0][0], "exit_at": exit_at,
                               "stop": round(stop, 2), "target": None, "base_date": day, "paid": cost, "got": amt, "tdays": 0,
                               "events": [{"t": "buy", "day": day, "at": nxt[0][0], "px": round(px, 2), "sh": sh, "amt": cost},
                                          {"t": how, "day": day, "at": exit_at, "px": round(exit_px, 2), "sh": sh, "amt": amt}],
                               "pnl": amt - cost, "ret_pct": round((amt / cost - 1) * 100, 2),
                               "r": round((amt / cost - 1) / SC_STOP, 2), "how": how})
    acct["last_eq"] = acct["cash"]
    acct["curve"].append([day, acct["cash"], 0, acct["cash"]])


# ── 화면용 ──────────────────────────────────────────────────────────────────────────────────────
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
    closed, bench = a["closed"], state["bench"]
    rs = [c["r"] for c in closed if c.get("r") is not None]
    return {"equity": eq, "ret_pct": round((eq / seed - 1) * 100, 2), "mdd_pct": round(mdd * 100, 2),
            "bench_pct": round((bench[-1][1] / bench[0][1] - 1) * 100, 2) if len(bench) >= 2 else None,
            "cash": a["cash"], "cash_pct": round(a["cash"] / eq * 100, 1) if eq else None, "slots": len(a["pos"]), "slots_max": MAX_POS,
            "realized": sum(c["pnl"] for c in closed), "closed": len(closed), "wins": sum(c["pnl"] > 0 for c in closed),
            "stops": sum(c["how"] == "stop" for c in closed),
            "win_pct": round(sum(c["pnl"] > 0 for c in closed) / len(closed) * 100) if closed else None,
            "avg_r": round(sum(rs) / len(rs), 2) if rs else None, "median_days": _median([c["tdays"] for c in closed]),
            "watching": len(a["watch"]), "missed": dict(Counter(m["why"] for m in a["missed"].values()))}


def _pos_view(p):
    val = int(round(p["shares"] * p["last"]))
    return {**{k: p.get(k) for k in ("code", "name", "entry_day", "stop", "stop_mode", "target", "base_date", "shares", "half_sold", "takes", "last",
                                      "last_day", "tdays", "events", "paid")},
            "avg_px": round(p["avg_px"], 2), "value": val, "pnl": val + p["got"] - p["paid"],
            "ret_pct": round(((val + p["got"]) / p["paid"] - 1) * 100, 2) if p["paid"] else None,
            "to_target_pct": round((p["target"] / p["last"] - 1) * 100, 2) if p.get("target") and p["last"] else None,
            "to_stop_pct": round((p["stop"] / p["last"] - 1) * 100, 2) if p["last"] else None}


def view(state: dict, closed_limit: int = 60) -> dict:
    out = {"v": state["v"], "seed": state["seed"], "created_at": state["created_at"], "start_after": state["start_after"],
           "processed_through": state["processed_through"], "days_done": state["days_done"],
           "verdict_ready": state["days_done"] >= MIN_DAYS_FOR_VERDICT, "min_days_for_verdict": MIN_DAYS_FOR_VERDICT,
           "blocked": state.get("blocked"), "bench": state["bench"], "miss_label": MISS_LABEL, "ev_label": EV_LABEL,
           "rules": {"max_pos": MAX_POS, "stock_pct": STOCK_FRAC * 100, "ma_exit": MA_EXIT, "watch_swing": WATCH_SWING, "watch_long": WATCH_LONG,
                     "time_exit": TIME_EXIT_SWING, "lt_take": list(LT_TAKE), "sc_stop_pct": SC_STOP * 100, "sc_exit": SC_EXIT_HM,
                     "buy_slip_pct": BUY_SLIP * 100, "sell_cost_pct": SELL_COST * 100},
           "accounts": {}}
    for key, cfg in ACCOUNTS.items():
        a = state["accounts"][key]
        out["accounts"][key] = {"key": key, "name": cfg["name"], "desc": cfg["desc"], "summary": summary(state, key),
                                "open": sorted([_pos_view(p) for p in a["pos"].values()], key=lambda x: x["entry_day"]),
                                "closed": sorted(a["closed"], key=lambda x: (x["exit_day"], x.get("exit_at") or ""), reverse=True)[:closed_limit],
                                "orders": a["orders"],
                                "watch": sorted(a["watch"].values(), key=lambda w: w["from"], reverse=True)[:30],
                                "missed": sorted(a["missed"].values(), key=lambda x: x["day"], reverse=True)[:30],
                                "curve": [[d, e] for d, e, _, _ in a["curve"]]}
    return out
