"""일봉 돌파 연습(v5.425) — 순수 함수. 네트워크·파일 없음.

사용자 2026-12-13 "선을 넘을때 짧은 손절선으로 진입하기. 이걸 연습할래" → "일봉 연습 새로". 연습할 방식(같은 날 대화):
저항선을 **종가로** 넘기고 **다음 날 거래량이 받쳐 줄 때** 진입, 손절은 **돌파한 선 바로 밑**(짧음).

문제 = 과거 KR 일봉에서 "직전 고점대(저항)를 종가로 처음 넘은 날"이 있는 구간. 성공·실패를 고르지 않는다 — 실제 돌파가 반쯤 실패하는
그대로 섞인다. 문제는 돌파 며칠 전에서 시작해 하루씩 넘기므로, 언제 넘는지·넘은 뒤 버티는지는 화면에서 판단해야 한다.
숫자(LOOKBACK·GAP·MIN_DEPTH·창 길이)는 전부 AI 어림값 — 측정 없음. 훈련 전용, 판정·측정에 쓰지 않는다.
"""
from __future__ import annotations

import random

LOOKBACK = 60        # 저항 = 돌파일 전 LOOKBACK봉 ~ GAP봉 사이 최고가
GAP = 5              # 바로 앞 며칠은 빼야 "며칠 전에 생긴 고점"이 아니라 쌓인 고점이 된다
MIN_DEPTH = 0.08     # 그 구간 최저가가 저항보다 8% 이상 낮아야 "선 아래에서 다진 자리"
SHOW_BEFORE = 120    # 시작 시 보이는 지난 봉 수
LEAD = (3, 12)       # 돌파일보다 며칠 앞에서 시작(무작위)
AFTER = 30           # 돌파일 뒤로 넘길 수 있는 봉 수
MIN_HISTORY = LOOKBACK + SHOW_BEFORE


def resistance(bars: list, t: int):
    """bars[i] = [date, o, h, l, c, v]. t일의 저항(앞 LOOKBACK~GAP봉 최고가)과 그 구간 최저가."""
    win = bars[t - LOOKBACK:t - GAP]
    if len(win) < LOOKBACK - GAP:
        return None, None
    return max(b[2] for b in win), min(b[3] for b in win)


def find_breaks(bars: list) -> list:
    """저항을 종가로 처음 넘은 날 인덱스들 — 전날 종가는 저항 이하, 앞뒤로 화면에 쓸 봉이 충분한 날만."""
    out = []
    for t in range(MIN_HISTORY + LEAD[1], len(bars) - AFTER):
        r, lo = resistance(bars, t)
        if r is None or lo is None or lo > r * (1 - MIN_DEPTH):
            continue
        if bars[t][4] > r and bars[t - 1][4] <= r and all(b[4] <= r for b in bars[t - GAP:t]):
            out.append(t)
    return out


def make_problem(bars: list, t: int, rng: random.Random) -> dict:
    """화면에 줄 문제 — 날짜는 숨기고 봉 순번만. start 전 SHOW_BEFORE봉이 처음 보이고, 그 뒤는 하루씩."""
    start = t - rng.randint(*LEAD)
    lo = start - SHOW_BEFORE
    seg = bars[lo:t + AFTER + 1]
    r, _ = resistance(bars, t)
    return {"bars": [[round(b[1], 2), round(b[2], 2), round(b[3], 2), round(b[4], 2), int(b[5])] for b in seg],
            "start": start - lo, "break_at": t - lo, "resistance": round(r, 2),
            "first_date": bars[lo][0], "break_date": bars[t][0], "last_date": seg[-1][0]}
