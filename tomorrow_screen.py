"""v5.481 내일 후보 — 저항선 바로 밑까지 올라온 종목(순수 계산, 네트워크 없음).

사용자 2026-12-22: 책 저자가 전날 밤 올린 단타 재료 4종목(케이엔알시스템·TLB·비나텍·에스에프에이반도체) 차트를 보내며 "이유가뭔지 차트에서
찾아봐 … 내가 어려운게 신규진입할 종목을 찾는일인데, 전날 내가 해야될일이 뭔지 알려줘" → Claude가 네 종목 공통점(저항선 −5% 안 · 5>20>60
정배열 · 230선 위 · 그날 거래량)과 전날 밤 할 일을 정리하고 "스캐너가 매일 밤 자동으로 걸러서 '내일 후보' 목록과 봇 알림으로" 제안 → "응".

조건(ok = ①·②) — 숫자는 전부 Claude 어림값(책·측정 근거 없음, 재검토 대상):
  ① 박스 위쪽 근접  박스 위쪽 = 오늘 전 20봉의 [종가 최고, 고가 최고] 띠(꼬리 하나로 선이 정해지지 않게 띠로 본다 — 사용자 선호 "선은 박스로").
                    오늘 종가 ≥ 종가 최고 × 0.95 이고 < 고가 최고(아직 띠 위로 못 나감)
  ② 이평            단순 5 > 20 > 60 · 종가 > 단순 230
표시·정렬: 거래량 배수(오늘 ÷ 오늘 전 50봉 평균, ≥ 1이면 ★ — 큰 순 정렬) · 위 매물(최근 250봉 중 종가가 띠 위 ~ +30%였던 봉의
거래량 비중) · 1년 고점(최근 250봉 고가 최고, 띠보다 1% 넘게 높을 때) · 그날 등락.
**정의를 고른 과정**: 2026-12-22 네 예시 종목(12-21 종가)에 60봉 고가 최고 −5%를 대 보니 0/4였다(케이엔알 12-11 윗꼬리 22,150이 선을 정함).
20봉 띠로 바꾸니 3/4(케이엔알·TLB·에스에프에이반도체)가 ①에 걸렸다 — 예시를 보고 고른 정의라 검증이 아니다.
**가로 저항만 본다** — 비나텍처럼 기울어진 추세선 밑 종목은 못 잡는다. 측정 전 — 걸렸다고 뚫는다는 뜻 아님.

필요 봉: 230(230일선) — 그보다 짧으면 None.
"""
from __future__ import annotations

RES_LOOKBACK = 20     # 박스 위쪽 = 오늘 전 20봉(약 한 달, 어림값)
NEAR_PCT = 5.0        # 종가 최고의 −5% 안(어림값 — 사용자 대화에서 쓴 숫자)
VOL_LOOKBACK = 50     # 거래량 평균 봉 수(어림값)
VOL_X = 1.0           # ★ = 오늘 거래량 ≥ 평균 × 1.0(표시·정렬만)
MA_LONG = 230
SUPPLY_LOOKBACK = 250
SUPPLY_BAND = 0.30    # 위 매물 = 저항 ~ +30% 구간(어림값)
NEXT_GAP = 0.01
MIN_BARS = MA_LONG
_EPS = 1e-9


def _sma(xs, n):
    return sum(xs[-n:]) / n


def check(bars: list) -> dict | None:
    """bars = [(YYYY-MM-DD, o, h, l, c, v), …] 시간순, 마지막 = 판정일. 봉이 MIN_BARS보다 적으면 None."""
    if len(bars) < MIN_BARS or len(bars) < RES_LOOKBACK + 1:
        return None
    c = [b[4] for b in bars]
    h = [b[2] for b in bars]
    v = [b[5] for b in bars]
    close, prev = c[-1], c[-2]
    win = bars[-RES_LOOKBACK - 1:-1]
    res_c = max(b[4] for b in win)
    hb = max(win, key=lambda b: (b[2], b[0]))
    res = hb[2]
    gap = (res_c / close - 1) * 100 if close else None
    near = close >= res_c * (1 - NEAR_PCT / 100) - _EPS and close < res
    m5, m20, m60, m230 = _sma(c, 5), _sma(c, 20), _sma(c, 60), _sma(c, MA_LONG)
    aligned = m5 > m20 > m60 and close > m230
    base = v[-VOL_LOOKBACK - 1:-1]
    avg = sum(base) / len(base) if base else 0
    vol_x = v[-1] / avg if avg > 0 else None
    vol_ok = vol_x is not None and vol_x >= VOL_X - _EPS
    look = bars[-SUPPLY_LOOKBACK - 1:-1]
    tot = sum(b[5] for b in look)
    above = sum(b[5] for b in look if res < b[4] <= res * (1 + SUPPLY_BAND))
    top = max(b[2] for b in look)
    return {"ok": bool(near and aligned), "near": bool(near), "aligned": bool(aligned), "vol_ok": bool(vol_ok),
            "close": close, "chg_pct": round((close / prev - 1) * 100, 2) if prev else None,
            "res": res, "res_c": res_c, "res_date": hb[0], "gap_pct": round(gap, 2) if gap is not None else None,
            "ma": {"5": round(m5), "20": round(m20), "60": round(m60), "230": round(m230)},
            "vol_x": round(vol_x, 2) if vol_x is not None else None,
            "supply_pct": round(above / tot * 100, 1) if tot > 0 else None,
            "year_high": top if top > res * (1 + NEXT_GAP) else None}
