"""v5.502 모의투자 목표판 — 순수 자료(네트워크·파일 없음). 사용자 2026-12-25 "내 목표는 주식투지로 한달에 3000만원 수익을 내는거야. 지금 모의투지 하는걸
이만큼 벌수있도록해 … 목표에 맞추도록 방법을 찾고 쌓이는 데이터를 보고 고쳐가면서 더 나은 투자법을 찾아내."

증거 문: 규칙은 과거 검증(전 상장 종목 · 다음 날 시가 · 비용 · 두 시기 · 100건 이상)을 통과해야 "본선"이 된다. 통과 전 계좌는 "연습" — 계속 기록하되 돈을 걸 근거가 아니다.
EVIDENCE의 숫자는 결과 파일과 같아야 한다(test_mock_goal.py가 고정). 새 측정이 나오면 여기 한 곳만 고친다."""
from __future__ import annotations

GOAL_KRW = 30_000_000
START = "2026-12-17"            # 플스포 계좌 첫 신호일(책 계좌는 12-21부터)
# status: fail 기각 · none 과거로 잴 수 없음(전방 기록만)
EVIDENCE = {
    "L": {"status": "fail", "text": "이 규칙(눌림 3분할)은 전 상장 종목 1,452건에서 평균 -0.39%"},
    "P": {"status": "fail", "text": "전 상장 종목 1,452건에서 평균 -0.39%. 살아남은 큰 회사만 보면 좋아 보였다"},
    "W": {"status": "none", "text": "관찰종목은 사람이 고르는 거라 과거로 잴 수 없음. 규칙 자체는 평균 -0.39%"},
    "S1": {"status": "fail", "text": "7,790건 평균 -0.36%"},
    "S2": {"status": "fail", "text": "7,519건 평균 -0.16%"},
    "LT": {"status": "fail", "text": "401건 평균 -0.88%"},
    "SC": {"status": "none", "text": "1분봉이 6일만 남아 과거로 잴 수 없음. 앞으로 쌓이는 기록으로만 판단"},
}
# 2026-12-25 방법 찾기 1차(docs/method_search_2026-12-25.md) — 2019-02 ~ 2026-12, 95달, 비용 포함
METHODS = [
    {"key": "hold", "name": "KODEX 200 그냥 보유", "month": 1.625, "mdd": -41.5, "status": "base"},
    {"key": "C4", "name": "KODEX 200, 200일선 위에서만", "month": 1.555, "mdd": -36.0, "status": "fail"},
    {"key": "C3", "name": "1년 신고가 근처 20종목", "month": -0.472, "mdd": -66.3, "status": "fail"},
    {"key": "C2", "name": "1년간 가장 오른 20종목", "month": -1.361, "mdd": -88.9, "status": "fail"},
]


def bench(rows: list, start: str = START) -> "dict | None":
    """KODEX 200 [(날짜, 종가)] 오래된 순 → 시작일부터의 수익률. 시작일 값이 없으면 None."""
    r = [x for x in rows if x[0] >= start]
    if not r or r[0][0] != start:
        return None
    return {"start": start, "last": r[-1][0], "ret_pct": round((r[-1][1] / r[0][1] - 1) * 100, 2), "series": [[d, c] for d, c in r]}
