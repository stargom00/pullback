"""v5.393 테마 바구니 — 같은 테마 종목 묶음과 "테마 점화" 판정(순수 함수, app.py 미의존).

사용자 2026-11-19 "국장엔 테마가있어 … 종목 추적이 잘안돼" → 추적 설계 2단계 "이제 이거하자".
바구니 = {id, name, members:[{ticker, name}], note, status}. 종목별 오늘 등락률(전 봉 종가 대비)을 모아
테마가 같이 움직이는지를 한 줄로 요약한다.

**관심 신호 · 측정 전.** 점화한 테마가 이후 더 오른다는 건 잰 적 없다 — 승률·우위 주장 금지.

상수 출처(전부 AI 어림값 — 웹 검색·백테스트 없이 정함, 재검토 대상):
- IGNITE_UP_PCT 5.0: "강한 종목" = 오늘 +5% 이상. 눈에 띄는 양봉의 어림 기준.
- IGNITE_MIN_COUNT 3 · IGNITE_MIN_FRAC 0.3: 강한 종목이 3개 이상이면서 가격 받은 종목의 30% 이상이면 점화.
  한두 종목만 튄 것(개별 재료)과 테마가 같이 움직인 것을 가르려는 값.
- MAX_MEMBERS 60(v5.457, 예전 40): 한 바구니 종목 수 상한. 가격은 전 종목 목록 하나로 받아서 조회 부담은 없다 — 자동 추가가 들어갈 자리를 둔 어림값.

등락률 기준(v5.394 — 사용자 2026-11-19 "등락률이 너무 다른데"): **증권사·naver 화면과 같은 값**을 쓴다.
- KR = naver `/api/stock/{code}/basic`의 등락률(현재가 ÷ 전일 정규장 종가, 애프터마켓 중엔 애프터 현재가) — naver_kr.fetch_quote.
- US = 마지막 일봉 종가 ÷ 전 봉 종가(yfinance, 정규장).
v5.393은 KR을 naver 통합 일봉 종가끼리 나눴는데 화면과 크게 달랐다. 실측 2026-11-19 스튜디오드래곤: 화면 +29.96%(상한가) vs
일봉 기준 +6.0% — 11-18 애프터마켓에서 29,050까지 오른 것이 일봉으로는 11-18 봉에 들어갔기 때문. 지난 날짜의 화면 등락률은
naver가 주지 않아(지난 일봉 줄은 통합 종가 기준) "최근 점화" 되짚기는 뺐다.
"""
from __future__ import annotations

import math
import re

_TICKER_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")

IGNITE_UP_PCT = 5.0
IGNITE_MIN_COUNT = 3
IGNITE_MIN_FRAC = 0.3
MAX_MEMBERS = 60
MIN_MEMBERS = 2
STATUSES = ("추적", "종료")


def norm_ticker(t) -> str:
    return str(t or "").upper().strip()


def parse_members(text: str) -> list:
    """양식의 여러 줄 글 → members. 한 줄 = "이름 티커" 또는 "티커"(쉼표·탭도 구분). 티커 = 줄의 마지막 토막."""
    out = []
    for line in str(text or "").replace(",", "\n").splitlines():
        parts = line.split()
        if not parts:
            continue
        tk = norm_ticker(parts[-1])
        out.append({"ticker": tk, "name": " ".join(parts[:-1]).strip() or tk})
    return out


def invalid(rec: dict) -> "str | None":
    if not str(rec.get("id") or "").strip():
        return "id 없음"
    if not str(rec.get("name") or "").strip():
        return "테마 이름을 적어 줘"
    if rec.get("status", "추적") not in STATUSES:
        return f"status는 {'/'.join(STATUSES)}"
    ms = rec.get("members")
    if not isinstance(ms, list) or not (MIN_MEMBERS <= len(ms) <= MAX_MEMBERS):
        return f"종목은 {MIN_MEMBERS}~{MAX_MEMBERS}개"
    seen = set()
    for m in ms:
        if not isinstance(m, dict):
            return "종목 형식 오류"
        tk = norm_ticker(m.get("ticker"))
        if not _TICKER_RE.match(tk):
            return f"티커가 이상해: {m.get('ticker')!r}"
        if tk in seen:
            return f"같은 종목이 두 번: {tk}"
        seen.add(tk)
    return None


def clean(rec: dict) -> dict:
    """저장할 모양으로(티커 대문자, 이름 없으면 티커)."""
    out = {k: v for k, v in rec.items() if k not in ("rows", "summary")}
    out["members"] = [{"ticker": norm_ticker(m.get("ticker")), "name": str(m.get("name") or "").strip() or norm_ticker(m.get("ticker"))}
                      for m in rec.get("members") or []]
    out["name"] = str(rec.get("name") or "").strip()
    out["note"] = str(rec.get("note") or "").strip()
    out.setdefault("status", "추적")
    return out


def member_row(member: dict, close, chg_pct, day) -> dict:
    """한 종목의 오늘 줄. 가격을 못 받았으면 chg_pct None(요약에서 빠지고 화면에 드러난다)."""
    ok = close is not None and chg_pct is not None and close > 0 and bool(day)
    return {"ticker": member["ticker"], "name": member.get("name") or member["ticker"],
            "close": float(close) if ok else None, "chg_pct": round(float(chg_pct), 2) if ok else None, "date": day if ok else None}


def summary(rows: list) -> dict:
    """바구니 요약. 가장 최근 봉 날짜(date)의 줄만 센다 — 거래정지·옛 봉은 n_stale로 따로 센다."""
    px = [r for r in rows if r.get("chg_pct") is not None]
    day = max((r["date"] for r in px if r.get("date")), default=None)
    cur = [r for r in px if r.get("date") == day]
    strong = [r for r in cur if r["chg_pct"] >= IGNITE_UP_PCT]
    need = max(IGNITE_MIN_COUNT, math.ceil(len(cur) * IGNITE_MIN_FRAC)) if cur else IGNITE_MIN_COUNT
    lead = max(cur, key=lambda r: r["chg_pct"], default=None)
    return {"n": len(rows), "n_px": len(cur), "n_failed": len(rows) - len(px), "n_stale": len(px) - len(cur),
            "date": day, "up": sum(1 for r in cur if r["chg_pct"] > 0), "strong": len(strong), "need": need,
            "avg_pct": round(sum(r["chg_pct"] for r in cur) / len(cur), 2) if cur else None,
            "leader": {"ticker": lead["ticker"], "name": lead["name"], "chg_pct": lead["chg_pct"]} if lead else None,
            "ignited": bool(cur) and len(strong) >= need}



# ── v5.457 자동 갱신 — 네이버 테마에 새로 들어온 종목을 바구니에 넣는다 ─────────────────────────────
# 사용자 2026-12-16 "지금 테마가 엮여져잇는종목들, 네가 스스로 업데이트도 해주면좋겠어. 새로운 종목, 새로운 상장족목이 새로 테마에
# 엮여서 상승이나 하락을 한다 할때 종목 리스트를 계속 업데이트해줘."
# 바구니 → 뿌리가 되는 네이버 테마 번호. tb2_enter~tb2_bio_obesity는 씨앗을 만들 때 쓴 번호 그대로(씨앗 note와 같은지 테스트가 고정).
# tb2_software·tb2_localpay는 손으로 만든 바구니라 Claude가 가까운 테마를 골랐다(AI 판단).
SOURCES = {
    "tb2_enter": (128, 98), "tb2_content": (127, 48, 488), "tb2_cosmetic": (110,), "tb2_travel": (380, 47, 147, 407, 318, 166),
    "tb2_robot": (505, 587), "tb2_semi": (536, 608, 155, 614), "tb2_semi_equip": (12, 14), "tb2_dementia": (377,),
    "tb2_optic": (586,), "tb2_security": (55,), "tb2_space": (200, 584), "tb2_food": (113, 105), "tb2_power": (123, 178, 229),
    "tb2_nuclear": (205,), "tb2_defense": (144,), "tb2_ship": (30, 94), "tb2_battery": (64,), "tb2_bio_obesity": (540,),
    "tb2_software": (529,),            # AI 챗봇(챗GPT 등)
    "tb2_localpay": (575, 272),        # 지역화폐 · 전자결제(전자화폐)
    "tb2_autodrive": (362, 332),       # v5.463 자율주행차 · 스마트카(SMART CAR) — 손으로 만든 바구니, 가까운 테마는 Claude가 골랐다(AI 판단)
    "tb2_rareearth": (298,),           # v5.500 희귀금속(희토류 등)
    "tb2_solar": (191,),               # v5.539 태양광에너지
    "tb2_ess": (329,),                 # v5.538 전력저장장치(ESS)
    "tb2_ai_bio": (376, 597),          # v5.488 유전자 치료제/분석 · 오가노이드 — 손으로 만든 바구니, 가까운 테마는 Claude가 골랐다(AI 판단)
}
# v5.518 이 바구니에는 넣지 않는 종목 — 사용자 2026-12-26 "자율주행섹터에 삼성전자가 들어가있는데, 왜?" → 자율주행·로봇에서 빼고 반도체에만 "응".
# 한 종목이 섹터 수급·거래대금을 다 차지한다(12-24 자율주행 5일 수급의 96%). 자동 추가도 막는다. 사용자가 손으로 다시 넣는 건 막지 않는다.
EXCLUDE = {"tb2_autodrive": ("005930.KS",), "tb2_robot": ("005930.KS",)}
# v5.535 네이버 뿌리 테마에 없어 자동으로 못 들어온 종목을 이미 있는 바구니에 한 번 넣는다 — 사용자 2026-12-29 "소프트웨어 종목에 노타가없어. 추가해".
# 한 번만 넣는다(표식 add:바구니:티커) — 사용자가 뺀 뒤에는 다시 넣지 않는다.
# 마키나락스 — 같은 날 "맞는 섹터에 추가해줘"(매출이 산업용 AI 소프트웨어라 소프트웨어로, 국방은 상반기 매출의 27%라 방산엔 안 넣음 — AI 판단).
INCLUDE = {"tb2_software": (("486990.KQ", "노타"), ("477850.KQ", "마키나락스"))}
ADD_CAP = 10        # 한 번에 한 바구니에 넣는 최대 수 — 넘으면 네이버 쪽 개편·오류로 보고 하나도 넣지 않는다(AI 어림값)


def seen_init(themes: list) -> dict:
    """테마 번호 → 지금까지 본 종목. 처음 만들 때는 그날 목록 전체가 '이미 본 것'이다(그날 있던 종목을 새 종목으로 넣지 않는다)."""
    return {str(t["no"]): sorted({m["ticker"] for m in t["members"]}) for t in themes}


def newcomers(seen: dict, themes: list) -> "tuple[dict, dict]":
    """(테마 번호 → 새로 들어온 종목 [{ticker,name}], 갱신된 seen).
    '새로' = 그 테마에서 한 번도 본 적 없는 종목. 어제 목록과만 비교하면 목록에서 잠깐 빠졌다 돌아온 종목이나 사용자가 바구니에서 뺀
    종목이 다시 들어온다 — 그래서 본 적 있는 종목은 다시 넣지 않는다. 처음 보는 테마 번호는 통째로 '본 것'에만 넣는다."""
    out, nxt = {}, {k: list(v) for k, v in seen.items()}
    for t in themes:
        k = str(t["no"])
        if k not in seen:
            nxt[k] = sorted({m["ticker"] for m in t["members"]})
            continue
        had = set(seen[k])
        fresh = [m for m in t["members"] if m["ticker"] not in had]
        if fresh:
            out[t["no"]] = [{"ticker": m["ticker"], "name": m["name"]} for m in fresh]
            nxt[k] = sorted(had | {m["ticker"] for m in fresh})
    return out, nxt


def auto_add(basket: dict, fresh: dict, theme_names: dict) -> dict:
    """바구니 하나에 넣을 종목. 반환 {added: [{ticker,name,theme}], skipped: 이유 | None}. basket은 고치지 않는다.
    종료 바구니·뿌리 테마가 없는 바구니는 건드리지 않는다. 자리가 모자라거나 한 번에 ADD_CAP 넘게 생기면 하나도 넣지 않고 이유를 남긴다."""
    nos = SOURCES.get(basket.get("id")) or ()
    if not nos or basket.get("status") == "종료":
        return {"added": [], "skipped": None}
    have, add = {m["ticker"] for m in basket.get("members") or []}, []
    for no in nos:
        for m in fresh.get(no) or []:
            if m["ticker"] not in have and m["ticker"] not in EXCLUDE.get(basket.get("id"), ()):
                have.add(m["ticker"])
                add.append({"ticker": m["ticker"], "name": m["name"], "theme": theme_names.get(no) or str(no)})
    if not add:
        return {"added": [], "skipped": None}
    if len(add) > ADD_CAP:
        return {"added": [], "skipped": f"한 번에 {len(add)}개 — {ADD_CAP}개 넘어서 넣지 않음(네이버 테마 개편인지 확인 필요)", "wanted": add}
    if len(basket.get("members") or []) + len(add) > MAX_MEMBERS:
        return {"added": [], "skipped": f"자리 없음(상한 {MAX_MEMBERS}개)", "wanted": add}
    return {"added": add, "skipped": None}
