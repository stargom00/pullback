"""조용하던 종목 거래대금 폭발 (v5.415).

사용자 2026-12-08 "조용하던 종목에 거래대금이 1000억이상 터지면 알림받을수잇어?" → 조용함 "20일 평균 100억 이하",
시각 "둘 다"(장중 넘는 순간 + 장 마감 뒤 정리) — 선택지 답.

순수 계산 — 네트워크·파일 없음.
- 오늘 거래대금 = naver marketValue `accumulatedTradingValue`(정규장+애프터 누적, 백만 원) — 거래대금 순위(v5.403)와 같은 값.
- 20일 평균 = 오늘 **전** 20봉의 종가 × 거래량 평균(naver 통합 일봉). 실제 거래대금(체결가 × 수량 합)과 몇 % 다를 수 있다 — 근사값.
표시·알림 전용 · 측정 전(이 조건으로 뒤에 오르는지 잰 적 없다).
"""
from __future__ import annotations

MIN_EOK = 1000       # 사용자 지정 "1000억이상"
QUIET_EOK = 100      # 사용자 선택 "20일 평균 100억 이하"
AVG_BARS = 20
EOK = 1e8


def avg_turnover_eok(df, day: str) -> tuple[float | None, int]:
    """day 전 20봉(종가×거래량) 평균, 억 원. 반환 (값 | None, 쓴 봉 수) — 봉이 20개 미만이면 None(신규상장은 판단 안 함)."""
    if df is None or len(df) == 0:
        return None, 0
    prev = df[df.index.strftime("%Y-%m-%d") < day].tail(AVG_BARS)
    if len(prev) < AVG_BARS:
        return None, len(prev)
    return float((prev["Close"].astype(float) * prev["Volume"].astype(float)).mean()) / EOK, len(prev)


def candidates(rows: list, day: str) -> list:
    """오늘(day) 거래대금 1000억 이상인 일반 주식(ETF·ETN 제외)."""
    return [r for r in rows if r.get("is_stock") and r.get("date") == day and (r.get("value_mil") or 0) * 1e6 >= MIN_EOK * EOK]


def bursts(cands: list, avgs: dict) -> list:
    """avgs: {code: 20일 평균 억 | None}. 평균이 100억 이하인 것만, 거래대금 큰 순."""
    out = []
    for r in cands:
        a = avgs.get(r["code"])
        if a is None or a > QUIET_EOK:
            continue
        v = r["value_mil"] * 1e6 / EOK
        out.append({"code": r["code"], "ticker": r["ticker"], "name": r["name"], "value_eok": round(v),
                    "avg20_eok": round(a, 1), "ratio": round(v / a, 1) if a > 0 else None,
                    "close": r["close"], "chg_pct": r["chg_pct"]})
    return sorted(out, key=lambda x: -x["value_eok"])


# ── v5.458 초반(평소의 몇 배가 들어온 날) + 예열(같은 테마에서 같이 들어온 종목) ─────────────────────────
# 사용자 2026-12-16 (한국정보인증 11-30 "80억 7.4배" 줄을 가리키며) "이때 평소보다 돈이 몇배 들어온날, 이날 알림을 받아야돼" ·
# "테마주는 초반 거래량 거래대금(들어온돈) 이 중요해" · 예열까지 포함 "좋아" · 하루 5건·저녁 한 개로 합치기 "괜찮아".
# 7배·80억·10거래일·3거래일·2종목은 전부 AI 어림값(2026-12-16 한국정보인증 11-30~12-03 한 사례를 보며 잡음). 표시·알림 전용 · 측정 전.
EARLY_MULT = 7.0     # 평소(20일 평균)의 몇 배
EARLY_EOK = 80       # 그날 거래대금 최소(억)
EARLY_LOOK = 10      # '몇 번째'를 세는 앞 거래일 수
WARM_DAYS = 3        # 예열: 오늘 포함 이 거래일 수 안에
WARM_MIN = 2         # 같은 테마에서 이만큼 이상 걸리면 예열
WARM_SHOW = 2        # 한 종목에 붙이는 테마 이름 수


def prior_hits(df, day: str) -> list:
    """day 앞 EARLY_LOOK봉 가운데 '초반 또는 폭발' 기준(평소 100억 이하 · 7배 · 80억 · 전일보다 높은 종가)에 걸린 날짜들.
    일봉(종가×거래량 근사)으로 되짚는다 — 오늘 값(naver 누적 거래대금)과 소스가 달라 경계에서 하루쯤 어긋날 수 있다."""
    if df is None or len(df) == 0:
        return []
    d = df[df.index.strftime("%Y-%m-%d") < day]
    val = (d["Close"].astype(float) * d["Volume"].astype(float)) / EOK
    avg = val.shift(1).rolling(AVG_BARS).mean()
    up = d["Close"].astype(float) > d["Close"].astype(float).shift(1)
    ok = (avg <= QUIET_EOK) & (val >= EARLY_EOK) & (val >= EARLY_MULT * avg) & up
    ok = ok.fillna(False).iloc[-EARLY_LOOK:]
    return [x.strftime("%Y-%m-%d") for x in ok.index[ok.values]]


def early_candidates(rows: list, day: str) -> list:
    """오늘 거래대금 80억 이상 · 오르는 중인 일반 주식. 1000억 이상도 후보다(평소가 100억 넘어 '폭발'이 아닌 경우는 early()가 거른다)."""
    return [r for r in rows if r.get("is_stock") and r.get("date") == day and (r.get("value_mil") or 0) * 1e6 >= EARLY_EOK * EOK
            and (r.get("chg_pct") or 0) > 0]


def early(cands: list, info: dict) -> list:
    """info: {code: {"avg": 20일 평균 억 | None, "hits": [앞서 걸린 날짜]}}. 평소 100억 이하 · 7배 이상 · 1000억 미만(그 이상은 '폭발')."""
    out = []
    for r in cands:
        i = info.get(r["code"])
        a = i and i.get("avg")
        v = r["value_mil"] * 1e6 / EOK
        if not a or a > QUIET_EOK or v >= MIN_EOK or v < EARLY_MULT * a:
            continue
        out.append({"code": r["code"], "ticker": r["ticker"], "name": r["name"], "value_eok": round(v), "avg20_eok": round(a, 1),
                    "ratio": round(v / a, 1), "close": r["close"], "chg_pct": r["chg_pct"],
                    "nth": len(i.get("hits") or []) + 1, "prior": list(i.get("hits") or [])})
    return sorted(out, key=lambda x: -x["value_eok"])


def warm(today: list, recent: list, themes: list) -> tuple:
    """예열 테마. today = 오늘 걸린 종목 [{ticker,name}], recent = 앞 WARM_DAYS-1 거래일에 걸린 티커들, themes = 네이버 테마.
    반환 (테마 목록 [{id,name,n,members}] 많은 순, {ticker: [테마 이름 최대 WARM_SHOW]}).
    한 종목이 여러 테마에 걸쳐 있어서(한국정보인증 = 7개) '같이 걸린 종목이 많은 테마'에 붙인다. 오늘 걸린 종목이 하나도 없는 테마는 뺀다."""
    now = {x["ticker"]: x["name"] for x in today}
    pool = set(now) | set(recent or [])
    out = []
    for t in themes or []:
        ms = [m for m in t["members"] if m["ticker"] in pool]
        if len(ms) >= WARM_MIN and any(m["ticker"] in now for m in ms):
            out.append({"id": f"nv_{t['no']}", "name": t["name"], "n": len(ms),
                        "members": [m["name"] for m in sorted(ms, key=lambda m: m["ticker"] not in now)]})
    out.sort(key=lambda x: (-x["n"], x["name"]))
    tags = {tk: [w["name"] for w in out if now[tk] in w["members"]][:WARM_SHOW] for tk in now}
    return out, {k: v for k, v in tags.items() if v}
