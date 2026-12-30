"""v5.455 수급 터진 종목 — 한 종목의 외국인·기관 순매수가 그 종목 평소보다 크게 들어온 날.
사용자 2026-12-16 (트레이더 율 채널 에스엘 "최근 기관 순매수중" 캡처) "수급현황을 보여주되, 많이 들어오면 특별하게 알려주는거야 … 평소보다 많을때."
범위 질문에 "전종목은 불가능?" → 시총 1,000억 이상(Claude 추천, 사용자 "응").

정의(숫자 전부 AI 어림값 · 측정 전 — 2026-12-16 시총 1,000억↑ 보통주 1,283종목의 최근 10거래일을 돌려 보고 잡음:
  5배·30억이면 하루 5~20건(12-10 선물옵션 만기일 84건), 7배·30억이면 하루 2~15건(만기일 67건) → 7배로 시작. 에스엘 12-11 기관 106억 = 평소의 12.8배 첫날):
  그날 금액 = 순매수 수량 × 그날 종가(억, 근사).  평소 = 그 앞 거래일들의 |금액| 평균(최소 MIN_BASE일, 최대 19일 — naver trend가 20일뿐).
  터짐 = 그날 금액 > 0(순매수) · 금액 ≥ MIN_EOK · 금액 ÷ 평소 ≥ MULT.
  nth = 최근 LOOK거래일(오늘 포함) 안에서 그 투자자의 터진 날이 몇 번째인지(1 = 첫날). 평소를 계산할 앞 날이 MIN_BASE일 미만인 날은 판단하지 않는다.
입력은 stock_compare.parse_flow_rows 결과(날짜 오름차순 — foreign·organ 수량, close). 순수 함수.
"""
from __future__ import annotations

MULT, MIN_EOK, MIN_BASE, LOOK = 7.0, 30.0, 10, 10
WHO = (("organ", "기관"), ("foreign", "외국인"))
EOK = 1e8


def _amt(r, k):
    return r[k] * r["close"] / EOK


def day_surge(rows: list, i: int, k: str) -> "dict | None":
    """rows[i]가 k(organ·foreign)의 터진 날이면 {eok, base_eok, mult}, 아니면 None. 앞 날이 모자라면 None(판단 안 함)."""
    if i < MIN_BASE:
        return None
    a = _amt(rows[i], k)
    base = sum(abs(_amt(r, k)) for r in rows[:i]) / i
    if a < MIN_EOK or base <= 0 or a / base < MULT:
        return None
    return {"eok": round(a, 1), "base_eok": round(base, 1), "mult": round(a / base, 1)}


def surge(rows: list, day: str) -> list:
    """그 종목의 day 터짐 — [{who, who_ko, eok, base_eok, mult, nth, since}] (없으면 []). 마지막 줄 날짜가 day가 아니면 [] (날짜를 섞지 않는다)."""
    if not rows or rows[-1]["date"] != day:
        return []
    n = len(rows)
    out = []
    for k, ko in WHO:
        hit = day_surge(rows, n - 1, k)
        if not hit:
            continue
        prev = [rows[i]["date"] for i in range(max(MIN_BASE, n - LOOK), n - 1) if day_surge(rows, i, k)]
        out.append({"who": k, "who_ko": ko, **hit, "nth": len(prev) + 1, "since": prev[0] if prev else None})
    return out


def board(flows: dict, names: dict, day: str) -> list:
    """flows: {ticker: parse_flow_rows 결과}. 터진 종목 줄 — 첫날(nth 1)이 앞, 그 안에선 배수 큰 순.
    한 종목에 기관·외국인이 둘 다 터졌으면 한 줄로 합친다(both = True, 큰 쪽을 대표로)."""
    out = []
    for t, rows in flows.items():
        hits = surge(rows or [], day)
        if not hits:
            continue
        hits.sort(key=lambda h: -h["mult"])
        top = hits[0]
        out.append({"ticker": t, "name": names.get(t) or t, "close": rows[-1]["close"], **top, "both": len(hits) > 1,
                    "other": {"who_ko": hits[1]["who_ko"], "eok": hits[1]["eok"], "mult": hits[1]["mult"]} if len(hits) > 1 else None})
    return sorted(out, key=lambda x: (x["nth"] != 1, -x["mult"]))


# ── v5.459 꾸준히 사는 종목 — 연속 순매수 일수 ─────────────────────────────────────────────────────
# 사용자 2026-12-16 (플스포 18강 "2~3일 들어 온다고 좋은게 아니라 최근 영업일 기준으로 6~7일 정도 꾸준히 들어와야 함"을 보고
# 내가 낸 아이디어 2번에) "1번2번 6번 쉬운건 지금하고". 6일 = 강의의 숫자, 상위 20개 저장 = AI 판단. 표시·알림 전용 · 측정 전.
# 프로그램 매매는 naver trend에 없어서 외국인·기관만 본다.
STEADY_DAYS = 6
STEADY_KEEP = 20


def streak(rows: list, k: str) -> dict:
    """마지막 날부터 거슬러 같은 방향(순매수 + / 순매도 −)이 이어진 날 수와 그 기간 금액(억).
    0주인 날에서 끊는다. capped = 받은 줄 전부가 같은 방향(실제로는 더 길 수 있다 — naver trend는 20거래일만 준다)."""
    n, eok = 0, 0.0
    for r in reversed(rows or []):
        v = r[k]
        if v == 0 or (n and (v > 0) != (n > 0)):
            break
        n += 1 if v > 0 else -1
        eok += _amt(r, k)
    return {"n": n, "eok": round(eok, 1), "capped": bool(rows) and abs(n) == len(rows)}


def steady(flows: dict, names: dict, day: str) -> "tuple[list, dict]":
    """그날까지 외국인이나 기관이 STEADY_DAYS일 이상 이어서 순매수한 종목. 반환 (줄 목록, 수 세기).
    줄 = 둘 다 이어서 산 종목이 앞, 그 안에선 이어 산 금액(둘 다면 합) 큰 순, STEADY_KEEP개까지. 그날 줄이 없는 종목은 뺀다(전날 값을 오늘로 쓰지 않는다)."""
    out, cnt = [], {"foreign": 0, "organ": 0, "both": 0}
    for t, rows in flows.items():
        if not rows or rows[-1]["date"] != day:
            continue
        f, o = streak(rows, "foreign"), streak(rows, "organ")
        fo, oo = f["n"] >= STEADY_DAYS, o["n"] >= STEADY_DAYS
        if not (fo or oo):
            continue
        cnt["foreign"] += fo
        cnt["organ"] += oo
        cnt["both"] += fo and oo
        out.append({"ticker": t, "name": names.get(t) or t, "close": rows[-1]["close"], "foreign": f, "organ": o, "both": fo and oo,
                    "eok": round((f["eok"] if fo else 0.0) + (o["eok"] if oo else 0.0), 1)})
    out.sort(key=lambda x: (not x["both"], -x["eok"]))
    return out[:STEADY_KEEP], cnt


# ── v5.547 한 달 수급 — 20거래일 외국인 + 기관 합이 플러스인 종목 ─────────────────────────────────────
# 사용자 2026-12-30 "저렇게 한달동안 기관 외국인 합쳐서 +인 종목을 뽑을수있지? 어디서봐?"
# 20일 = 그 대화에서 정한 한 달. 30억·12일·하루 50% = Claude 어림값(2026-12-29 자료로 1,320종목 중 합 + 734 · 30억 이상 261 · 둘 다 샀고 꾸준한 것 58개로 줄어드는 것을 보고 잡음).
# 표시 전용 · 측정 전(이 목록이 뒤에 오르는지 잰 적 없다).
MONTH_BARS, MONTH_MIN_EOK, MONTH_DAYS, MONTH_ONE_DAY = 20, 30.0, 12, 50.0


def month(flows: dict, names: dict, day: str) -> list:
    """줄 = {eok 합, foreign·organ 각각, days 합이 +인 날 수, five 최근 5일 합, vol_pct 거래량 대비 순매수 %, one_day_pct 가장 많이 산 하루가 합에서 차지하는 %, ret_pct 첫날 종가 대비, both, even}.
    even = 꾸준함(MONTH_DAYS일 이상 샀고 하루에 MONTH_ONE_DAY% 이상 몰리지 않음). 20일이 안 되거나 그날 줄이 없으면 뺀다. 합 큰 순."""
    out = []
    for t, rows in flows.items():
        r = (rows or [])[-MONTH_BARS:]
        if len(r) < MONTH_BARS or r[-1]["date"] != day:
            continue
        f, o = [_amt(x, "foreign") for x in r], [_amt(x, "organ") for x in r]
        c = [a + b for a, b in zip(f, o)]
        s, vol = sum(c), sum(x["volume"] for x in r)
        if s < MONTH_MIN_EOK or not vol:
            continue
        days, one = sum(1 for a in c if a > 0), max(c) / s * 100
        out.append({"ticker": t, "code": t.split(".")[0], "name": names.get(t) or t, "close": r[-1]["close"], "eok": round(s, 1), "foreign": round(sum(f), 1), "organ": round(sum(o), 1),
                    "days": days, "five": round(sum(c[-5:]), 1), "vol_pct": round(sum(x["foreign"] + x["organ"] for x in r) / vol * 100, 1),
                    "one_day_pct": round(one), "ret_pct": round((r[-1]["close"] / r[0]["close"] - 1) * 100, 1),
                    "both": sum(f) > 0 and sum(o) > 0, "even": days >= MONTH_DAYS and one < MONTH_ONE_DAY})
    return sorted(out, key=lambda x: -x["eok"])
