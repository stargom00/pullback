"""v5.492 매매일지(/diary) — 한 종목을 사서 다 팔 때까지가 기록 하나(순수 함수, 네트워크·파일 없음).
사용자 2026-12-22 "매매일지도 새롭게 만들고싶음" + 플스포 "메타 캘린더" 화면 8장 "이거 참고해서 직관적으로 만들어줘ㅜ 설정부분은 없어도돼".

- 번 돈 = 판 가격 − 그때까지의 평균 매수가(이동평균법). 같은 날이면 산 것을 먼저 센다. 수수료·세금은 안 뺀다.
- 번 돈은 판 날에 적힌다(달력·월 합계). 원화와 달러는 섞어 더하지 않는다.
- 옛 추추일지(journal_user.json)와 별개 파일 diary.json — 옛 일지는 건드리지 않는다."""
from __future__ import annotations

import re
from datetime import date

from one_pick import REASONS as BUY_REASONS

MOODS = ["충동", "불안", "보통", "신중", "계획대로"]               # 참고 화면의 5단계(왼쪽이 충동, 오른쪽이 차분) — 이름은 AI 판단
SELL_REASONS = ["목표 도달", "손절 자리 깨짐", "흐름이 꺾임", "무서워서", "지루해서", "다른 종목 사려고", "계획대로"]     # AI 판단
MAX_LEGS, MAX_PHOTOS, MAX_TEXT = 30, 6, 2000
NOTE_TAGS, MAX_NOTE = ["복기", "생각", "메모"], 5000             # v5.495 거래 없이 쓰는 글(이름은 사용자 말 그대로, 길이는 AI 어림값)
ATR_N = 14                                                     # 트레이딩뷰 기본값
_EPS = 1e-9


def _num(v) -> "float | None":
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if 0 < x < 1e12 else None                         # nan·inf·0·음수는 여기서 걸린다


def _legs(raw, label: str, today: str) -> "tuple[list, str | None]":
    if not isinstance(raw, list) or len(raw) > MAX_LEGS:
        return [], f"{label} 내역이 이상해요"
    out = []
    for i, x in enumerate(raw):
        px, qty, d = _num((x or {}).get("px")), _num((x or {}).get("qty")), str((x or {}).get("d") or "")
        try:
            date.fromisoformat(d)
        except ValueError:
            return [], f"{i + 1}차 {label} 날짜를 골라 주세요"
        if d > today:
            return [], f"{i + 1}차 {label} 날짜가 오늘보다 뒤예요"
        if px is None or qty is None:
            return [], f"{i + 1}차 {label}의 가격과 수량을 넣어 주세요"
        at = x.get("at")                                        # v5.498 이 줄을 처음 저장한 시각(ms) — 일지 순서·표시용. 옛 줄엔 없다
        ok = isinstance(at, int) and not isinstance(at, bool) and 1e12 < at < 1e13
        out.append({"d": d, "px": px, "qty": qty, **({"at": at} if ok else {})})
    return sorted(out, key=lambda x: x["d"]), None


def _photos(b: dict) -> list:
    return [p for p in b.get("photos") or [] if isinstance(p, str) and re.fullmatch(r"[0-9a-f]{24}", p)][:MAX_PHOTOS]


def clean_note(b: dict, today: str) -> "tuple[dict | None, str | None]":
    """v5.495 거래가 아닌 글(복기·생각·메모) → 저장할 모양. 종목은 붙여도 되고 안 붙여도 된다. diary.json에 kind="note"로 같이 산다."""
    d, text, tag = str(b.get("d") or ""), str(b.get("text") or "").strip(), b.get("tag")
    try:
        date.fromisoformat(d)
    except ValueError:
        return None, "날짜를 골라 주세요"
    if d > today:
        return None, "날짜가 오늘보다 뒤예요"
    if len(text) > MAX_NOTE:
        return None, f"글이 너무 길어요({MAX_NOTE:,}자까지)"
    photos = _photos(b)
    if not text and not photos:
        return None, "내용을 적어 주세요"
    code, name = str(b.get("code") or "").strip().upper(), str(b.get("name") or "").strip()[:60]
    kr = re.fullmatch(r"\d[0-9A-Z]{5}", code)
    if code and (not name or not (kr or re.fullmatch(r"[A-Z][A-Z.\-]{0,6}", code))):
        return None, "종목을 다시 골라 주세요"
    return {"kind": "note", "d": d, "tag": tag if tag in NOTE_TAGS else "메모", "text": text, "code": code, "name": name if code else "",
            "mkt": ("KR" if kr else "US") if code else "", "photos": photos}, None


def clean(b: dict, today: str) -> "tuple[dict | None, str | None]":
    """화면이 보낸 기록 → 저장할 모양. (값, 오류). today는 KST 날짜."""
    code = str(b.get("code") or "").strip().upper()
    name = str(b.get("name") or "").strip()[:60]
    kr = re.fullmatch(r"\d[0-9A-Z]{5}", code)
    if not name or not (kr or re.fullmatch(r"[A-Z][A-Z.\-]{0,6}", code)):
        return None, "종목을 골라 주세요"
    buys, e1 = _legs(b.get("buys"), "매수", today)
    sells, e2 = _legs(b.get("sells") or [], "매도", today)
    if e1 or e2:
        return None, e1 or e2
    if not buys:
        return None, "산 가격과 수량을 넣어 주세요"
    mood = lambda v: v if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= len(MOODS) else None      # noqa: E731
    text = lambda k: str(b.get(k) or "").strip()[:MAX_TEXT]                                                      # noqa: E731
    photos = _photos(b)
    stop = _num(b.get("stop")) if str(b.get("stop") or "").strip() else None
    if str(b.get("stop") or "").strip() and stop is None:
        return None, "손절 가격은 숫자로 넣어 주세요"
    target = _num(b.get("target")) if str(b.get("target") or "").strip() else None      # v5.542 올랐을 때 처음 팔 자리
    if str(b.get("target") or "").strip() and target is None:
        return None, "파는 가격은 숫자로 넣어 주세요"
    if target and stop and target <= stop:
        return None, "파는 가격이 손절 가격보다 높아야 해요"
    rec = {"code": code, "name": name, "mkt": "KR" if kr else "US", "buys": buys, "sells": sells, "stop": stop, "target": target,
           "buy_mood": mood(b.get("buy_mood")), "buy_reasons": [r for r in BUY_REASONS if r in (b.get("buy_reasons") or [])], "buy_why": text("buy_why"),
           "sell_mood": mood(b.get("sell_mood")) if sells else None,
           "sell_reasons": [r for r in SELL_REASONS if r in (b.get("sell_reasons") or [])] if sells else [],
           "sell_why": text("sell_why") if sells else "", "photos": photos}
    pid = b.get("plan_id")                                     # v5.530 /chart 계획에서 온 거래 — 계획과 실제를 견주는 열쇠
    if isinstance(pid, int) and not isinstance(pid, bool) and pid > 0:
        rec["plan_id"] = pid
    return (None, err) if (err := calc(rec).get("error")) else (rec, None)


def atr(bars: list) -> "dict | None":
    """v5.497 일봉 [(날짜, 고가, 저가, 종가)] 오래된 순 → {atr, pct, day}. 14일 Wilder(첫 값은 14개 단순평균) = 트레이딩뷰 기본 ATR과 같은 식.
    스캐너 카드의 atr(14일 중앙값, scanner.atr)과는 정의가 달라 값이 조금 다르다. 15봉이 안 되면 None."""
    tr = [max(h - lo, abs(h - pc), abs(lo - pc)) for (_, _, _, pc), (_, h, lo, _) in zip(bars, bars[1:])]
    if len(tr) < ATR_N:
        return None
    v = sum(tr[:ATR_N]) / ATR_N
    for x in tr[ATR_N:]:
        v = (v * (ATR_N - 1) + x) / ATR_N
    return {"atr": v, "pct": v / bars[-1][3] * 100, "day": bars[-1][0]}


def calc(rec: dict) -> dict:
    """산 것·판 것을 날짜순으로 밟아 평균 매수가·남은 수량·판 것마다 번 돈. 가진 것보다 많이 팔면 {"error"}."""
    ev = sorted([(x["d"], 0, x) for x in rec.get("buys") or []] + [(x["d"], 1, x) for x in rec.get("sells") or []], key=lambda t: t[:2])
    qty = cost = 0.0
    sold, days = [], []                                       # days = 날짜별 [산 수량, 판 수량, 번 돈, 그날 끝난 뒤 수량·평균] (v5.522 증권사 앱과 맞춰 보기)
    for d, is_sell, x in ev:
        if not days or days[-1]["d"] != d:
            days.append({"d": d, "buy": 0.0, "sell": 0.0, "pnl": None, "qty": qty, "avg": None})
        t = days[-1]
        if not is_sell:
            qty, cost = qty + x["qty"], cost + x["px"] * x["qty"]
            t.update(buy=t["buy"] + x["qty"], qty=qty, avg=cost / qty)
            continue
        if x["qty"] > qty + _EPS:
            return {"error": f"{int(d[5:7])}월 {int(d[8:])}일에 판 수량이 그때 가진 {qty:g}주보다 많아요"}
        c = cost / qty * x["qty"]
        sold.append({**x, "cost": c, "pnl": x["px"] * x["qty"] - c, "pct": (x["px"] * x["qty"] / c - 1) * 100})
        qty, cost = qty - x["qty"], cost - c
        if qty < _EPS:
            qty = cost = 0.0
        t.update(sell=t["sell"] + x["qty"], pnl=(t["pnl"] or 0) + sold[-1]["pnl"], qty=qty, avg=cost / qty if qty else None)
    sc = sum(s["cost"] for s in sold)
    pnl = sum(s["pnl"] for s in sold)
    tb = sum(x["px"] * x["qty"] for x in rec.get("buys") or [])
    tq = sum(x["qty"] for x in rec.get("buys") or [])
    return {"open_qty": qty, "avg": cost / qty if qty else None, "buy_avg": tb / tq if tq else None, "open_cost": cost, "sold": sold, "days": days,
            "sold_cost": sc, "pnl": pnl, "pct": pnl / sc * 100 if sc else None}


def keep_first_stop(rec: dict, old: "dict | None", today: str) -> None:
    """v5.512 처음 적은 손절(stop0)과 적은 날(stop0_d)을 이어 간다. 손절을 옮기면 stop만 바뀌고 stop0은 그대로라 R의 기준이 안 흔들린다.
    적은 그날 고친 것은 고쳐 쓴 것으로 보고 stop0도 바꾼다. stop0이 없던 옛 기록은 그때 적혀 있던 손절을 처음 손절로 삼는다."""
    old = old or {}
    first, day = old.get("stop0") or old.get("stop"), old.get("stop0_d")
    if first and not (day == today and rec.get("stop")):
        rec["stop0"], rec["stop0_d"] = first, day
    elif rec.get("stop"):
        rec["stop0"], rec["stop0_d"] = rec["stop"], today


def positions(recs: list) -> list:
    """v5.512 아직 안 판 기록 → 봇 알림용 [{id, ticker, name, mkt, entry(평균 매수가), stop, stop0, shares}]. 손절을 안 적었으면 stop은 None."""
    out = []
    for r in recs:
        if r.get("kind") == "note":
            continue
        c = calc(r)
        if not c.get("open_qty"):
            continue
        us = r["mkt"] == "US"
        out.append({"id": r["id"], "ticker": r["code"].replace(".", "-") if us else r["code"], "name": r["name"], "mkt": r["mkt"], "entry": c["avg"],
                    "stop": r.get("stop"), "stop0": r.get("stop0") or r.get("stop"), "shares": c["open_qty"],
                    "target": None if r.get("plan_id") or r["sells"] else r.get("target")})      # 계획에서 온 것은 계획 알림이 이미 알리고, 한 번 판 뒤에는 첫 팔 자리가 끝났다
    return out


def closed_codes(recs: list) -> dict:
    """v5.542 일지에서 다 판 종목 {코드: 마지막 매도일} — 같은 종목을 아직 들고 있는 기록이 있으면 빠진다. 다른 보유 목록보다 일지가 우선이다."""
    held, out = set(), {}
    for r in recs:
        if r.get("kind") == "note" or (c := calc(r)).get("error"):
            continue
        if c["open_qty"]:
            held.add(r["code"])
        elif r["sells"]:
            out[r["code"]] = max(out.get(r["code"], ""), max(x["d"] for x in r["sells"]))
    return {k: d for k, d in out.items() if k not in held}


def week(recs: list, start: str, end: str) -> dict:
    """v5.512 start~end에 판 것 요약. 건수는 종목 기록 단위(그 기간에 나눠 판 것은 한 건), 번 돈은 원화·달러를 따로."""
    pnl, wins, losses, rows, impulse, hold = {}, 0, 0, [], 0, []
    for r in recs:
        if r.get("kind") == "note":
            continue
        c = calc(r)
        if c.get("error"):
            continue
        s = [x for x in c["sold"] if start <= x["d"] <= end]
        if s:
            got, cost = sum(x["pnl"] for x in s), sum(x["cost"] for x in s)
            pnl[r["mkt"]] = pnl.get(r["mkt"], 0) + got
            wins, losses = wins + (got > 0), losses + (got < 0)
            rows.append({"name": r["name"], "mkt": r["mkt"], "pnl": got, "pct": got / cost * 100})
        if r.get("buy_mood") == 1 and any(start <= x["d"] <= end for x in r["buys"]):
            impulse += 1
        if c["open_qty"]:
            hold.append(r["name"])
    return {"start": start, "end": end, "n": len(rows), "wins": wins, "losses": losses, "pnl": pnl, "rows": rows, "impulse": impulse, "hold": hold}
