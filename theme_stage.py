"""테마 단계(v5.431) — 순수 함수. 섹터(테마 바구니)가 지금 오름·내림의 어디쯤인지 한 단어로.

사용자 2026-12-14 "테마 오름과 내림을 내가 더 직관적으로 판단할 수 있게 보여줘. 지금 바닥에서 막출발하려는 AI다음 테마주가 뭔지 고민해야해".
입력은 주도 섹터 판(leaders.basket_stats)의 섹터 값 그대로: 5·20·60일 중앙 수익률, 20일선 위 종목 비율.
문턱은 전부 AI 어림값(측정 없음) — 표시 전용, 판정·측정에 쓰지 않는다. 섹터가 보통 얼마나 가는지는 docs/sector_run_length.md 측정.
"""
from __future__ import annotations

HOT = 0.40        # 20일 +40% 이상 = 과열
UP = 0.10         # 20일 +10% 이상 = 오른 섹터
START5 = 0.03     # 막 출발: 5일 +3% 이상
START_A20 = 0.6   # 막 출발: 종목 60% 이상이 20일선 위
DOWN = -0.05      # 하락: 20일 −5% 이하
DOWN_A20 = 0.4
ORDER = ("막 출발", "상승 중", "과열", "꺾임", "바닥·횡보", "하락")
CURVE_N = 60


def stage(b: dict) -> "str | None":
    r5, r20, r60, a20 = b.get("ret5"), b.get("ret20"), b.get("ret60"), b.get("above20")
    if None in (r5, r20, r60, a20):
        return None
    if r20 >= HOT:
        return "과열"
    if r20 >= UP:
        return "꺾임" if r5 < 0 else "상승 중"
    if r5 >= START5 and a20 >= START_A20 and r60 < UP:
        return "막 출발"
    if r20 <= DOWN and a20 < DOWN_A20:
        return "하락"
    return "바닥·횡보"


def curve(dfs: list) -> list:
    """섹터 종목 일봉들 → 최근 CURVE_N봉의 섹터 지수(하루 수익률의 종목 중앙값을 곱해 감, 시작 100). 종목 3개 미만이면 []."""
    import pandas as pd
    cols = [df["Close"].astype(float).tail(CURVE_N + 1).pct_change().iloc[1:] for df in dfs if df is not None and len(df) > CURVE_N]
    if len(cols) < 3:
        return []
    med = pd.concat(cols, axis=1).median(axis=1, skipna=True).fillna(0.0)
    out, v = [], 100.0
    for r in med:
        v *= 1 + float(r)
        out.append(round(v, 1))
    return out
