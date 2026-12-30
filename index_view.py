"""v5.546 지수 화면 /jisu — 코스피·코스닥 일봉과 20·50일선 위치(순수 함수, 네트워크·파일 없음).

사용자 2026-12-30 "홈에서 지수먼저보기가 안열려": 할 일 "지수 먼저 보기"가 섹터 표로 이어져 지수는 회색 한 줄뿐이었다.
위치·판단 말은 leaders.market_block·market_verdict 그대로(새 정의 없음). 표시 전용.
"""
from __future__ import annotations

import leaders as ld

BARS = 250          # 화면에 주는 봉 수(약 1년)


def view(name: str, df, today: str, open_now: bool) -> dict:
    """df = 지수 일봉(오늘 장중 봉 포함). 못 받았거나 51봉 미만이면 {name, error}."""
    b = ld.market_block(name, df)
    if b is None:
        return {"name": name, "error": "지수 일봉을 못 받았어요"}
    c = df["Close"].astype(float)
    m20, m50 = c.rolling(20).mean(), c.rolling(50).mean()
    bars = [[str(i)[:10], float(r.Open), float(r.High), float(r.Low), float(r.Close), None if a != a else round(float(a), 2), None if z != z else round(float(z), 2)]
            for (i, r), a, z in zip(df.iterrows(), m20, m50)][-BARS:]
    return {**b, "chg_pct": round((float(c.iloc[-1]) / float(c.iloc[-2]) - 1) * 100, 2), "live": bool(open_now and b["date"] == today), "bars": bars}


def page(views: list) -> dict:
    ok = [v for v in views if not v.get("error")]
    return {"rows": views, "live": any(v["live"] for v in ok), "day": max((v["date"] for v in ok), default=None), "verdict": ld.market_verdict(ok) if ok else None}
