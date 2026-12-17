"""모의투자(v5.469) — 저점 주봉 신호 **전방 모의 운용**. 순수 계산(네트워크·파일 없음 — app.py가 시세·저장을 맡는다).

사용자 2026-12-17: (제미나이 모의투자 카드를 보내며) "재미나이도 하는데 클로드왜못해? 모의투자." → 계획 확인 뒤
"응 그동안 우리가 만들고 추적한것들로 싹다 활용해서, 너의 스마트함을 겸비해서 싹 만들어봐."
2026-11-10에 정한 순서(백테스트 → **모의 운용** → 소액 실주문)의 2단계 = 표본 밖 확인. 정의는 docs/lowpoint_paper_portfolio.md
(등록부 12-17)에 고정 — 결과를 본 뒤 규칙·숫자를 바꾸지 않는다(바꾸면 새 계좌로 새로 등록).

규칙 = docs/lowpoint_portfolio_backtest.md §1(사용자 확인 "좋아. 좋아 좋아") 그대로:
신호 다음 첫 거래일 시가 매수(+5% 이상 갭이면 패스) · +5% 전량 익절 · −50%에 같은 수량 물타기 · 평단에서 추가분 덜어내기 · 손절·기한 없음 ·
거래대금 큰 순 · 매수 슬리피지 0.2% · 매도 비용 0.25%. 백테스트와 다른 점 셋(전부 "진짜 계좌처럼" 쪽):
  ① 주식 수는 정수(백테스트는 소수 주식) ② 금액은 원 단위 ③ +5% 익절은 **정규장 분봉 고가**로 확인(받을 수 있을 때 —
     통합 일봉 고가는 애프터마켓 1주 체결로도 찍힌다, CLAUDE.md 꿈비 10-06).

계좌 3개가 **같은 신호**를 받는다(비교는 표시만 — 판정 규칙은 문서 §3):
  A 기본          = 백테스트 기본(동시 10종목 · 1차 5%)
  B 다이버전스 진입 = 같은 자리·비중, 진입만 divergence.entry_signal(측정 채택 — docs/lowpoint_entry_timing.md 후보 B) 다음 날 시가
  C 자리 20        = 동시 20종목 · 1차 5%(docs/lowpoint_portfolio_cash_reserve.md 등록값 C — 놀고 있는 현금 줄이기)
"""
from __future__ import annotations

import math
from collections import Counter
from datetime import date

import pandas as pd

STATE_V = 1
SEED_KRW = 10_000_000        # 가상 원금(AI 어림값 — 1차 5% = 50만 원이라 대부분 종목을 1주 이상 살 수 있는 크기)

# ── docs/lowpoint_portfolio_backtest.md §1 값(측정 스크립트 2026-11-10_lowpoint_portfolio_backtest.py와 같은 숫자 —
#    test_mock_invest.py::test_constants_match_backtest_script가 그 파일의 값과 같은지 고정한다) ──
TARGET = 0.05                # +5% 전량 익절(사용자 규칙)
GAP_SKIP = 0.05              # 시가 ≥ 기준가 × 1.05면 패스(채널 조건 3)
BUY_SLIP = 0.002             # 매수 시가 슬리피지 0.2%(AI 어림값)
SELL_COST = 0.0025           # 매도 금액 0.25%(AI 어림값)
ADD_AT = 0.5                 # 1차 매수가 × 0.5 = −50%에 같은 수량 물타기(사용자 규칙)
TURNOVER_DAYS = 20           # 신호 우선순위 = 직전 20일 평균 거래대금(사용자 "좋아")
DEDUP_DAYS = 28              # 같은 종목 4주 안 새 신호는 건너뜀(11-10 측정)

ACCOUNTS = {
    "A": {"name": "기본", "n": 10, "frac": 0.05, "entry": "next_open",
          "desc": "백테스트 규칙 그대로 · 동시 10종목 · 1차 5%"},
    "B": {"name": "다이버전스 진입", "n": 10, "frac": 0.05, "entry": "div",
          "desc": "신호 뒤 일봉 다이버전스+양봉이 뜬 다음 날 시가에만 매수"},
    "C": {"name": "자리 20", "n": 20, "frac": 0.05, "entry": "next_open",
          "desc": "동시 20종목 · 1차 5% — 놀고 있는 현금 줄이기"},
}

# 백테스트 참고 숫자(docs/lowpoint_portfolio_backtest.md §2 · 2023-09~2026-11 · 상장폐지 누락 한계). 숫자를 고치면 그 문서부터.
BACKTEST_REF = {"A": {"cagr_pct": 4.4, "mdd_pct": -17.6, "win_pct": 96, "cash_pct": 62},
                "C": {"cagr_pct": 2.1, "mdd_pct": -13.1, "win_pct": 98, "cash_pct": 62,
                      "note": "백테스트의 20종목은 1차 2.5%였다 — 이 계좌(1차 5%)와 같은 설정이 아니다"}}
MIN_DAYS_FOR_VERDICT = 120   # 거래일(약 6개월) 전엔 결론 없음 — AI 어림값(문서 §3)

SKIP_LABEL = {"stale": "지난 주 봉", "dup": "4주 안 같은 종목", "no_data": "시세 못 받음", "no_base_bar": "신호 봉 없음",
              "illiquid": "거래 너무 적음"}
MISS_LABEL = {"gap_skip": "갭 +5%↑", "already_held": "이미 보유", "slots_full": "자리 없음", "no_cash": "현금 부족",
              "too_pricey": "1주도 못 삼", "no_open": "그날 거래 없음", "late": "등록이 늦음",
              "expired": "신호 없이 창 끝", "trigger_past": "신호 날 놓침", "not_listed_1y": "상장 1년 안 됨"}


def new_state(start_label: str, now_iso: str, seed: int = SEED_KRW) -> dict:
    """start_label = 이 라벨(주봉 금요일) 이후 코호트부터 받는다. 처리 시작은 그 다음 거래일."""
    return {"v": STATE_V, "start_label": start_label, "seed": int(seed), "created_at": now_iso,
            "processed_through": start_label, "days_done": 0, "signals": {}, "bench": [], "blocked": None,
            "accounts": {k: {"cash": int(seed), "pos": {}, "closed": [], "sig": {}, "curve": [], "last_eq": int(seed),
                             "add_no_cash": 0} for k in ACCOUNTS}}


# ── 신호 등록(발견) — 발견 값은 등록 순간에 고정하고 다시 쓰지 않는다 ──────────────────────────────────────
def register(state: dict, watch_recs: list, now_iso: str) -> list:
    """저점 관찰 레코드(주봉·KR) → 신호 등록. 반환: 새로 등록한 id 목록(건너뛴 것도 사유와 함께 등록 — 다시 안 본다)."""
    sigs = state["signals"]
    week = [r for r in watch_recs or [] if r.get("tf") == "week" and r.get("mkt") != "US" and r.get("id")
            and r.get("label") and r.get("base_date") and r.get("base_price")]
    mode = {}                                      # 코호트별 base_date 최빈값 — 그보다 이른 봉은 stale(11-10 측정과 같은 규칙)
    for lbl in {r["label"] for r in week}:
        mode[lbl] = Counter(r["base_date"] for r in week if r["label"] == lbl).most_common(1)[0][0]
    added = []
    for r in sorted(week, key=lambda x: (x["label"], x["code"])):
        if r["label"] < state["start_label"] or r["id"] in sigs:
            continue
        s = {"id": r["id"], "code": r["code"], "name": r.get("name") or r["code"], "market": r.get("market"),
             "label": r["label"], "base_date": r["base_date"], "base_price": float(r["base_price"]),
             "found_at": now_iso, "entry_day": None, "prep": None, "skip": None}
        if r["base_date"] < mode[r["label"]]:
            s["skip"] = "stale"
        else:
            b = date.fromisoformat(r["base_date"])
            for o in sigs.values():
                if o["code"] == r["code"] and not o["skip"] and 0 <= (b - date.fromisoformat(o["base_date"])).days < DEDUP_DAYS:
                    s["skip"] = "dup"
                    break
        sigs[s["id"]] = s
        added.append(s["id"])
    return added


def needed_codes(state: dict) -> dict:
    """이번 실행에 일봉이 필요한 종목 → {"held": 보유(못 받으면 멈춤), "other": 준비·진입 대기(못 받으면 그 신호만 뺌)}."""
    held = {p["code"] for a in state["accounts"].values() for p in a["pos"].values()}
    other = set()
    for s in state["signals"].values():
        if s["skip"]:
            continue
        open_ = any(_status(state, k, s["id"]) in (None, "waiting") for k in ACCOUNTS)
        if s["prep"] is None or open_:
            other.add(s["code"])
    return {"held": sorted(held), "other": sorted(other - held)}


def prep(state: dict, dfs: dict, failed: set, liquid) -> dict:
    """새 신호의 준비값(직전 20일 평균 거래대금 · 신호 봉까지 봉 수) + 저유동성 제외. liquid(pre_df) -> bool (app이 측정과 같은 함수를 넘긴다)."""
    out = Counter()
    for s in state["signals"].values():
        if s["skip"] or s["prep"] is not None:
            continue
        df = dfs.get(s["code"])
        if df is None or len(df) == 0:
            if s["code"] in failed:
                s["skip"] = "no_data"
                out["no_data"] += 1
            continue
        pre = df[df.index <= pd.Timestamp(s["base_date"])]
        if len(pre) == 0 or str(pre.index[-1].date()) != s["base_date"]:
            s["skip"] = "no_base_bar"
            out["no_base_bar"] += 1
            continue
        if not liquid(pre):
            s["skip"] = "illiquid"
            out["illiquid"] += 1
            continue
        tail = pre.iloc[-TURNOVER_DAYS:]
        s["prep"] = {"turnover": float((tail["Close"].astype(float) * tail["Volume"].astype(float)).mean()), "bars": int(len(pre))}
        out["ready"] += 1
    return dict(out)


# ── 하루 처리 ─────────────────────────────────────────────────────────────────────────────────────
def _status(state, key, sid):
    return state["accounts"][key]["sig"].get(sid)


def _bar(df, day: str):
    if df is None:
        return None
    ts = pd.Timestamp(day)
    if ts not in df.index:
        return None
    r = df.loc[ts]
    o, h, lo, c = float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])
    if not (o > 0 and h > 0 and lo > 0 and c > 0):
        return None
    return o, h, lo, c


def _buy(acct: dict, cfg: dict, s: dict, day: str, o: float, ref_price: float, via: str) -> str:
    """시가 매수 시도 → 상태 문자열. ref_price = 갭 판정 기준(기본 계좌 = 신호 기준가, 다이버전스 = 트리거 종가)."""
    if o >= ref_price * (1 + GAP_SKIP):
        return "gap_skip"
    if any(p["code"] == s["code"] for p in acct["pos"].values()):
        return "already_held"
    if len(acct["pos"]) >= cfg["n"]:
        return "slots_full"
    px = o * (1 + BUY_SLIP)
    sh = math.floor(acct["last_eq"] * cfg["frac"] / px)
    if sh < 1:
        return "too_pricey"
    cost = int(round(sh * px))
    if acct["cash"] < cost:
        return "no_cash"
    acct["cash"] -= cost
    acct["pos"][s["id"]] = {
        "sid": s["id"], "code": s["code"], "name": s["name"], "entry_day": day, "via": via, "first_px": px, "first_sh": sh,
        "shares": sh, "add": None, "adds": 0, "paid": cost, "got": 0, "last": o, "last_day": day, "tdays": 0, "otc_touch": None,
        "events": [{"t": "buy", "day": day, "px": round(px, 2), "sh": sh, "amt": cost}]}
    return "entered"


def _sell_amt(sh: int, px: float) -> int:
    return int(round(sh * px * (1 - SELL_COST)))


def _hold_day(acct: dict, p: dict, day: str, bar, reg_high) -> bool:
    """보유 종목 하루 봉 처리(백테스트와 같은 순서: 익절 → 덜어내기 → 물타기). 반환: 청산됐으면 True."""
    p["tdays"] += 1
    if bar is None:                                  # 그 종목 무거래(정지) — 마지막 종가 유지
        return False
    o, h, lo, c = bar
    target = p["first_px"] * (1 + TARGET)
    if h >= target:
        rh = reg_high(p["code"], day) if reg_high else None
        if rh is not None and rh < target:
            p["otc_touch"] = day                     # 통합 고가만 닿음(장외 체결) — 익절로 안 친다
        else:
            px = max(o, target)
            amt = _sell_amt(p["shares"], px)
            acct["cash"] += amt
            p["got"] += amt
            p["events"].append({"t": "sell", "day": day, "px": round(px, 2), "sh": p["shares"], "amt": amt,
                                "basis": "regular" if rh is not None else "daily"})
            acct["closed"].append({**{k: p[k] for k in ("sid", "code", "name", "entry_day", "via", "first_sh", "adds", "paid",
                                                          "got", "tdays", "events")},
                                   "first_px": round(p["first_px"], 2), "exit_day": day, "pnl": p["got"] - p["paid"],
                                   "ret_pct": round((p["got"] / p["paid"] - 1) * 100, 2)})
            return True
    if p["add"] is not None:
        avg = (p["first_px"] + p["add"]["px"]) / 2
        if h >= avg:
            px = max(o, avg)
            amt = _sell_amt(p["add"]["sh"], px)
            acct["cash"] += amt
            p["got"] += amt
            p["shares"] -= p["add"]["sh"]
            p["events"].append({"t": "trim", "day": day, "px": round(px, 2), "sh": p["add"]["sh"], "amt": amt})
            p["add"] = None
            p["last"], p["last_day"] = c, day
            return False
    if p["add"] is None and lo <= p["first_px"] * ADD_AT:
        px = min(o, p["first_px"] * ADD_AT)
        need = int(round(p["first_sh"] * px))
        if acct["cash"] >= need:
            acct["cash"] -= need
            p["shares"] += p["first_sh"]
            p["add"] = {"px": px, "sh": p["first_sh"], "day": day}
            p["adds"] += 1
            p["paid"] += need
            p["events"].append({"t": "add", "day": day, "px": round(px, 2), "sh": p["first_sh"], "amt": need})
        else:
            acct["add_no_cash"] += 1                 # 물타기 못 한 일수(조건이 이어지면 매일 셈 — 백테스트와 같음)
    p["last"], p["last_day"] = c, day
    return False


def _step(state: dict, key: str, day: str, prev: str, dfs: dict, div_entry, div_window, reg_high) -> None:
    acct, cfg = state["accounts"][key], ACCOUNTS[key]
    sigs = [s for s in state["signals"].values() if not s["skip"] and s["prep"] is not None]
    tries = []                                        # (신호, 시가, 갭 기준가, 경로)
    if cfg["entry"] == "next_open":
        for s in sigs:
            if s["entry_day"] != day or acct["sig"].get(s["id"]) is not None:
                continue
            bar = _bar(dfs.get(s["code"]), day)
            if bar is None:
                acct["sig"][s["id"]] = "no_open"
                continue
            tries.append((s, bar[0], s["base_price"], "next_open"))
    else:
        for s in sigs:
            st = acct["sig"].get(s["id"])
            if st not in (None, "waiting") or not s["base_date"] < day:
                continue
            acct["sig"][s["id"]] = "waiting"
            df = dfs.get(s["code"])
            if df is None:
                continue
            sl = df[df.index <= pd.Timestamp(prev)]
            if len(sl) == 0:
                continue
            if int((sl.index > pd.Timestamp(s["base_date"])).sum()) > div_window:
                acct["sig"][s["id"]] = "expired"
                continue
            trig = div_entry(sl, s["base_date"]) if div_entry else None
            if not trig:
                continue
            if not trig.get("listed_ok"):
                acct["sig"][s["id"]] = "not_listed_1y"
                continue
            if trig["date"] != str(sl.index[-1].date()) or trig["date"] < prev:
                acct["sig"][s["id"]] = "trigger_past"     # 첫 트리거 날의 다음 시가를 이미 지났다(정지·늦은 등록)
                continue
            bar = _bar(df, day)
            if bar is None:
                acct["sig"][s["id"]] = "no_open"
                continue
            s.setdefault("trig", {"date": trig["date"], "close": trig["close"], "b_date": trig.get("b_date")})
            tries.append((s, bar[0], float(trig["close"]), "div"))
    for s, o, ref, via in sorted(tries, key=lambda x: -x[0]["prep"]["turnover"]):      # 거래대금 큰 순
        acct["sig"][s["id"]] = _buy(acct, cfg, s, day, o, ref, via)
    for sid in list(acct["pos"]):
        p = acct["pos"][sid]
        if _hold_day(acct, p, day, _bar(dfs.get(p["code"]), day), reg_high):
            del acct["pos"][sid]
    eq = acct["cash"] + sum(int(round(p["shares"] * p["last"])) for p in acct["pos"].values())
    acct["curve"].append([day, eq, len(acct["pos"]), acct["cash"]])
    acct["last_eq"] = eq


def advance(state: dict, dfs: dict, cal: list, through: str, bench: dict | None = None, *, div_entry=None,
            div_window: int = 120, reg_high=None) -> dict:
    """processed_through 다음 거래일부터 through까지 하루씩. cal = 거래일 목록(YYYY-MM-DD, 지수 일봉 날짜).
    dfs = {code: 정제 일봉}. bench = {day: 코스닥 종가}. 같은 날을 두 번 처리하지 않는다."""
    cal = sorted(cal)
    for s in state["signals"].values():              # 진입일 = 라벨 다음 첫 거래일. 이미 지난 날이면 기본 계좌는 "늦음"
        if s["entry_day"] is None and not s["skip"]:
            nxt = [d for d in cal if d > s["label"]]
            if nxt:
                s["entry_day"] = nxt[0]
        if s["entry_day"] and s["entry_day"] <= state["processed_through"] and not s["skip"]:
            for k, cfg in ACCOUNTS.items():
                if cfg["entry"] == "next_open" and state["accounts"][k]["sig"].get(s["id"]) is None:
                    state["accounts"][k]["sig"][s["id"]] = "late"
    if bench and not state["bench"] and bench.get(state["processed_through"]):
        state["bench"].append([state["processed_through"], float(bench[state["processed_through"]])])   # 비교 출발점 = 시작 전날 종가
    todo = [d for d in cal if state["processed_through"] < d <= through]
    for day in todo:
        for s in state["signals"].values():
            if s["entry_day"] == day and not s["skip"] and s["prep"] is None:
                s["skip"] = "no_data"                # 진입일까지 준비값을 못 만든 신호 — 조용히 넘기지 않고 사유를 남긴다
        prev = max([d for d in cal if d < day], default=state["processed_through"])
        for key in ACCOUNTS:
            _step(state, key, day, prev, dfs, div_entry, div_window, reg_high)
        if bench and bench.get(day):
            state["bench"].append([day, float(bench[day])])
        state["processed_through"] = day
        state["days_done"] += 1
    return {"days": todo}


# ── 화면용 요약 ───────────────────────────────────────────────────────────────────────────────────
def _median(xs):
    xs = sorted(xs)
    if not xs:
        return None
    m = len(xs) // 2
    return xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2


def summary(state: dict, key: str) -> dict:
    a, cfg, seed = state["accounts"][key], ACCOUNTS[key], state["seed"]
    curve = a["curve"]
    eq = curve[-1][1] if curve else seed
    peak, mdd = seed, 0.0
    for _, e, _, _ in curve:
        peak = max(peak, e)
        mdd = min(mdd, e / peak - 1)
    closed = a["closed"]
    opens = list(a["pos"].values())
    unreal = sum(int(round(p["shares"] * p["last"])) - (p["paid"] - p["got"]) for p in opens)
    miss = Counter(v for v in a["sig"].values() if v in MISS_LABEL)
    bench = state["bench"]
    return {
        "equity": eq, "ret_pct": round((eq / seed - 1) * 100, 2), "mdd_pct": round(mdd * 100, 2),
        "bench_pct": round((bench[-1][1] / bench[0][1] - 1) * 100, 2) if len(bench) >= 2 else None,
        "cash": a["cash"], "cash_pct": round(a["cash"] / eq * 100, 1) if eq else None,
        "slots": len(opens), "slots_max": cfg["n"],
        "realized": sum(c["pnl"] for c in closed), "unrealized": unreal,
        "closed": len(closed), "wins": sum(c["pnl"] > 0 for c in closed),
        "win_pct": round(sum(c["pnl"] > 0 for c in closed) / len(closed) * 100) if closed else None,
        "median_days": _median([c["tdays"] for c in closed]),
        "oldest_days": max([p["tdays"] for p in opens], default=None),
        "underwater": sum(1 for p in opens if p["last"] < p["first_px"]),
        "waiting": sum(1 for v in a["sig"].values() if v == "waiting"),
        "missed": {k: miss[k] for k in MISS_LABEL if miss[k]}, "add_no_cash_days": a["add_no_cash"],
    }


def _pos_view(p: dict, sig: dict, tags: dict) -> dict:
    cost_left = p["paid"] - p["got"]
    val = int(round(p["shares"] * p["last"]))
    avg = (p["first_px"] + p["add"]["px"]) / 2 if p["add"] else p["first_px"]
    return {"sid": p["sid"], "code": p["code"], "name": p["name"], "via": p["via"], "entry_day": p["entry_day"],
            "shares": p["shares"], "first_px": round(p["first_px"], 2), "avg_px": round(avg, 2),
            "target": round(p["first_px"] * (1 + TARGET), 2), "add_at": round(p["first_px"] * ADD_AT, 2),
            "last": p["last"], "last_day": p["last_day"], "tdays": p["tdays"], "adds": p["adds"], "paid": p["paid"],
            "value": val, "pnl": val - cost_left, "ret_pct": round((val / cost_left - 1) * 100, 2) if cost_left > 0 else None,
            "to_target_pct": round((p["first_px"] * (1 + TARGET) / p["last"] - 1) * 100, 2) if p["last"] else None,
            "otc_touch": p["otc_touch"], "events": p["events"], "found": _found(sig, p["via"]), "tags": tags.get(p["sid"]) or {}}


def _found(sig: dict | None, via: str | None = None) -> dict | None:
    if not sig:
        return None
    return {"label": sig["label"], "base_date": sig["base_date"], "base_price": sig["base_price"], "found_at": sig["found_at"],
            "trig": sig.get("trig") if via == "div" else None}      # 다이버전스 신호는 그걸로 산 계좌 카드에만


def view(state: dict, tags: dict | None = None, closed_limit: int = 60) -> dict:
    """GET /api/mock 본문. tags = {신호 id: 관찰 레코드의 표시 전용 칩 값} — 판정에 안 쓴다."""
    tags = tags or {}
    sigs = state["signals"]
    out = {"v": state["v"], "start_label": state["start_label"], "seed": state["seed"], "created_at": state["created_at"],
           "processed_through": state["processed_through"], "days_done": state["days_done"],
           "verdict_ready": state["days_done"] >= MIN_DAYS_FOR_VERDICT, "min_days_for_verdict": MIN_DAYS_FOR_VERDICT,
           "blocked": state.get("blocked"), "bench": state["bench"], "backtest_ref": BACKTEST_REF,
           "rules": {"target_pct": TARGET * 100, "gap_skip_pct": GAP_SKIP * 100, "buy_slip_pct": BUY_SLIP * 100,
                     "sell_cost_pct": SELL_COST * 100, "add_at_pct": -(1 - ADD_AT) * 100},
           "miss_label": MISS_LABEL, "skip_label": SKIP_LABEL,
           "signals": {"total": len(sigs), "skipped": dict(Counter(s["skip"] for s in sigs.values() if s["skip"])),
                       "upcoming": sorted([{"sid": s["id"], "code": s["code"], "name": s["name"], "label": s["label"],
                                            "base_price": s["base_price"], "entry_day": s["entry_day"],
                                            "turnover": (s["prep"] or {}).get("turnover"), "tags": tags.get(s["id"]) or {}}
                                           for s in sigs.values() if not s["skip"] and (s["entry_day"] is None or s["entry_day"] > state["processed_through"])],
                                          key=lambda x: -(x["turnover"] or 0))},
           "accounts": {}}
    for key, cfg in ACCOUNTS.items():
        a = state["accounts"][key]
        out["accounts"][key] = {
            "key": key, "name": cfg["name"], "desc": cfg["desc"], "n": cfg["n"], "frac_pct": cfg["frac"] * 100, "entry": cfg["entry"],
            "summary": summary(state, key),
            "open": sorted([_pos_view(p, sigs.get(p["sid"]), tags) for p in a["pos"].values()], key=lambda x: -x["tdays"]),
            "closed": [{**c, "found": _found(sigs.get(c["sid"]), c["via"]), "tags": tags.get(c["sid"]) or {}}
                       for c in sorted(a["closed"], key=lambda x: x["exit_day"], reverse=True)[:closed_limit]],
            "waiting": [{"sid": sid, "code": sigs[sid]["code"], "name": sigs[sid]["name"], "label": sigs[sid]["label"],
                         "base_price": sigs[sid]["base_price"], "tags": tags.get(sid) or {}}
                        for sid, v in a["sig"].items() if v == "waiting" and sid in sigs][:80],
            "curve": [[d, e] for d, e, _, _ in a["curve"]],
        }
    return out
