"""v5.490 오늘의 원픽 — 장 끝나고 한 종목을 골라 근거를 적고, 다음 5거래일을 정규장 기준으로 기록한다(순수 함수, 네트워크·파일 없음).
사용자 2026-12-22 "홈에 매일 원픽1종목을 내가 장끝나고 골라서 근거를 적을 수 잇는 메뉴만들어줘. 매일 종목을 고르는 훈련 … 다음날 그 종목
흐름이 어떻게 되는지 나에게 알림을 보내주고 매일 장이 끝나고 난 뒤에 1종목 골라야된다고 알림보내줘."

- 고르는 때: 거래일 15:30 ~ 다음 거래일 08:00(NXT 프리마켓이 열려 다음 날 흐름이 보이기 전). 그 안에는 바꿀 수 있고 뒤에는 잠긴다.
- 기준값 = 고른 날 정규장 마지막 1분봉 종가, 결과 = 다음 5거래일 정규장 시·고·저·종(둘 다 naver 1분봉 09:00~15:30 — 장외 1주 체결에 안 흔들리게).
- 훈련 기록이다 — 측정·판정에 쓰지 않는다. 08:00 · 5거래일 · 20번은 AI 판단."""
from __future__ import annotations

from datetime import datetime, timedelta

OPEN_HM, CLOSE_HM, LOCK_HM = "0900", "1530", "0800"
TRACK_DAYS = 5
MIN_N = 20               # 이만큼 고르기 전엔 성적을 결론으로 읽지 않는다
REASONS = ["섹터가 강함", "거래량 붙음", "돌파 직전", "눌림 뒤 반등", "지지 확인", "수급 들어옴", "뉴스·재료", "정배열"]


def _step(day: str, is_trading, sign: int) -> str:
    d = datetime.strptime(day, "%Y-%m-%d")
    for _ in range(20):
        d += timedelta(days=sign)
        if is_trading(d.strftime("%Y-%m-%d")):
            return d.strftime("%Y-%m-%d")
    raise ValueError(f"20일 안에 거래일이 없음: {day}")


def next_day(day: str, is_trading) -> str:
    return _step(day, is_trading, 1)


def pick_window(now: datetime, is_trading) -> "dict | None":
    """지금 고를 수 있는 날 {day, until}. 거래일 08:00~15:30이면 None(잠김). now는 KST."""
    today, hm = now.strftime("%Y-%m-%d"), now.strftime("%H%M")
    if is_trading(today):
        if hm >= CLOSE_HM:
            day = today
        elif hm < LOCK_HM:
            day = _step(today, is_trading, -1)
        else:
            return None
    else:
        day = _step(today, is_trading, -1)
    return {"day": day, "until": f"{next_day(day, is_trading)} 08:00"}


def regular_bar(bars: list) -> "dict | None":
    """compact 1분봉 → 정규장 {o,h,l,c}. 정규장 체결이 없으면 None."""
    reg = [b for b in bars or [] if OPEN_HM <= b[0] <= CLOSE_HM]
    if not reg:
        return None
    return {"o": reg[0][1], "h": max(b[2] for b in reg), "l": min(b[3] for b in reg), "c": reg[-1][4], "at": reg[-1][0]}


def todo_days(rec: dict, now: datetime, is_trading) -> list:
    """이 기록에서 아직 안 채운 날(정규장이 끝난 날만) — 고른 날 기준값 포함, 오래된 순."""
    today, done_today = now.strftime("%Y-%m-%d"), now.strftime("%H%M") >= "1540"
    closed = lambda d: d < today or (d == today and done_today)     # noqa: E731
    out = [] if rec.get("base") else ([rec["day"]] if closed(rec["day"]) else [])
    have, d = {x["d"] for x in rec.get("days") or []}, rec["day"]
    for _ in range(TRACK_DAYS):
        d = next_day(d, is_trading)
        if not closed(d):
            break
        if d not in have:
            out.append(d)
    return out


def pct(v, base) -> "float | None":
    return None if v is None or not base else round((v / base - 1) * 100, 2)


def view(rec: dict) -> dict:
    """화면용 — 날마다 기준값 대비 %. 틀림(wrong_hit) = 정규장 종가가 적어 둔 가격 아래로 끝난 첫날, wrong_touch = 장중에만 닿은 첫날.
    v5.525 전엔 저가가 닿기만 해도 틀림이었다(사용자 2026-12-26 "종가로 판단해야되지않아?")."""
    b = rec.get("base")
    days = [{"d": x["d"], "halt": x.get("c") is None, **{k: pct(x.get(k), b) for k in ("o", "h", "l", "c")}} for x in rec.get("days") or []]
    w = rec.get("wrong_px")
    hit = next((i + 1 for i, x in enumerate(rec.get("days") or []) if w and x.get("c") is not None and x["c"] < w), None)
    touch = next((i + 1 for i, x in enumerate(rec.get("days") or []) if w and x.get("l") is not None and x["l"] <= w), None)
    return {**rec, "days": days, "wrong_hit": hit, "wrong_touch": touch, "wrong_pct": pct(w, b)}


def stats(recs: list) -> dict:
    """다음 날(D1) 종가 기준 성적. 근거별은 그 근거를 고른 기록끼리."""
    d1 = [(r, v["days"][0]) for r in recs for v in [view(r)] if v["days"] and v["days"][0]["c"] is not None]

    def s(rows):
        n = len(rows)
        return {"n": n, "up": sum(x["c"] > 0 for _, x in rows), "avg": round(sum(x["c"] for _, x in rows) / n, 2) if n else None,
                "avg_high": round(sum(x["h"] for _, x in rows) / n, 2) if n else None}
    by = [{"reason": k, **s([p for p in d1 if k in (p[0].get("reasons") or [])])} for k in REASONS]
    return {**s(d1), "min_n": MIN_N, "ready": len(d1) >= MIN_N, "by_reason": [x for x in by if x["n"]]}


def clean(body: dict) -> "tuple[dict | None, str | None]":
    """저장할 근거 부분만 — (값, 오류). 근거는 칩이나 글 중 하나는 있어야 한다."""
    reasons = [r for r in REASONS if r in (body.get("reasons") or [])]
    why = str(body.get("why") or "").strip()[:500]
    if not reasons and not why:
        return None, "근거를 하나는 골라 줘(또는 한 줄 적기)"
    w = str(body.get("wrong_px") or "").replace(",", "").strip()
    try:
        w = float(w) if w else None
    except ValueError:
        return None, "틀렸다고 볼 가격은 숫자로"
    if w is not None and not 0 < w < 1e9:                 # nan도 여기서 걸린다
        return None, "틀렸다고 볼 가격이 이상해"
    return {"reasons": reasons, "why": why, "wrong_px": w}, None
