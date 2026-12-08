"""120일선 돌파 장대양봉 (v5.416).

사용자 2026-12-08 "120일선 돌파 장대양봉(20%이상) 일때 알림받을수잇어?".
정의(숫자 20%·120일은 사용자 지정, 나머지는 AI 판단 — 측정 근거 없음):
- 장대양봉 = 종가 ≥ 전일 종가 × 1.20 그리고 종가 > 시가(양봉).
- 120일선 돌파 = 전일 종가 ≤ 전일 120일 이동평균 그리고 오늘 종가 > 오늘 120일 이동평균(오늘 위로 올라선 날만).
- 판정은 확정 종가로만(KR 20:10 KST 뒤) — 장중 값은 잠정치라 쓰지 않는다. naver 통합 일봉(app._downcast 정제).
순수 계산 — 네트워크·파일 없음. 표시·알림 전용 · 측정 전.
"""
from __future__ import annotations

MA = 120
JUMP = 0.20
PREFILTER_PCT = 12.0     # 전 종목 목록(화면 등락률 = 전일 정규장 종가 기준)에서 일봉을 받을 후보만 — 통합 일봉 기준과 수 %p 다를 수 있어 넉넉히(판정은 일봉으로 다시)


def check(df, day: str) -> dict | None:
    """df = 정제 일봉(마지막 봉이 day여야 판정). 통과하면 값 dict, 아니면 None."""
    if df is None or len(df) < MA + 1:
        return None
    if str(df.index[-1].date()) != day:
        return None
    c, o = df["Close"].astype(float), df["Open"].astype(float)
    ma = c.rolling(MA).mean()
    cl, pc, op = c.iloc[-1], c.iloc[-2], o.iloc[-1]
    m_now, m_prev = ma.iloc[-1], ma.iloc[-2]
    if not (pc > 0 and m_prev == m_prev and m_now == m_now):
        return None
    jump = cl / pc - 1
    if jump < JUMP or not cl > op:
        return None
    if not (pc <= m_prev and cl > m_now):
        return None
    return {"close": round(cl, 2), "prev_close": round(pc, 2), "chg_pct": round(jump * 100, 2),
            "ma120": round(m_now, 2), "above_ma_pct": round((cl / m_now - 1) * 100, 2),
            "volume": float(df["Volume"].iloc[-1])}
