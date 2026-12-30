"""v5.548 흔적 — 거래가 갑자기 터진 날과 그 뒤 값을 지키는지(순수 함수, 네트워크·파일 없음).
사용자 2026-12-30 "소형주나 다른 종목이라도 세력의 움직임을 중요하게 체크해. 무조건 … 특히 바닥에서 올라오는 주식일수록 더 비중있게 관찰해."
보이는 것은 큰 거래뿐이다 — 누가, 사는 쪽인지 파는 쪽인지는 차트로 알 수 없다. 화면 말도 "흔적"까지만 쓴다.

흔적 = 거래량이 앞 20일 가운데 값의 MULT배 이상인 날. 시작값 = 그 전날 종가. 지킴 = 그날부터 지금까지 종가가 한 번도 시작값 아래로 안 감.
마름 = 최근 5일 거래량 가운데 값이 그날 거래량의 DRY 이하. 대표 = 최근 RECENT봉 안에서 배수가 가장 큰 날.
5배·60봉·20%는 Claude 어림값(코셈 2026-02-03 11배·09-14 12배, 더본코리아 11-27 18배를 보고 잡음). 표시 전용 · 측정 전."""
from __future__ import annotations

MULT, BASE, RECENT, DRY, YEAR = 5.0, 20, 60, 0.2, 250


def look(df) -> dict:
    """df = 정제된 일봉(오래된 순). {from_low 1년 최저가에서 %, from_high, marks: [{date, i 뒤에서 몇 번째, mult, chg, up, wick}], main}."""
    o, h, l, c, v = (df[k].astype(float).tolist() for k in ("Open", "High", "Low", "Close", "Volume"))
    n, days = len(c), [str(x)[:10] for x in df.index]
    y = slice(max(0, n - YEAR), n)
    out = {"from_low": round((c[-1] / min(l[y]) - 1) * 100), "from_high": round((c[-1] / max(h[y]) - 1) * 100), "bars": n, "marks": [], "main": None}
    for i in range(max(BASE, n - RECENT), n):
        b = sorted(v[i - BASE:i])
        med = (b[BASE // 2 - 1] + b[BASE // 2]) / 2
        if med <= 0 or v[i] / med < MULT:
            continue
        rng = h[i] - l[i]
        out["marks"].append({"date": days[i], "back": n - 1 - i, "mult": round(v[i] / med, 1), "chg": round((c[i] / c[i - 1] - 1) * 100, 1), "up": c[i] >= o[i],
                             "wick": rng > 0 and (h[i] - max(o[i], c[i])) / rng >= 0.5, "start": c[i - 1], "held": min(c[i:]) >= c[i - 1], "above": c[-1] >= c[i - 1],
                             "dry": n - 1 - i >= 5 and sorted(v[-5:])[2] <= v[i] * DRY})
    if out["marks"]:
        out["main"] = max(out["marks"], key=lambda m: m["mult"])
    return out
