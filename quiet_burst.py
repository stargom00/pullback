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
