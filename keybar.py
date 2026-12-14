"""기준봉(v5.429) — 순수 함수. 네트워크·파일 없음.

사용자 2026-12-14 "기준봉이 매우 중요하더라고 … 이것도 메뉴에 넣으면 좋겠음. 결국은 주도주종목에서 기준봉이 뜨느냐를 먼저 보는거야"
(참고로 보낸 것: Threads jodago_ "기준봉센터" 화면 — 그 앱의 규칙은 모른다. 아래 정의는 전부 AI 어림값, 측정 없음. 사용자의 기준봉 기법 자료가
오면 맞춘다.)

기준봉 = 양봉 · 종가가 전일 종가 +10% 이상 · 거래량이 직전 20봉 평균의 3배 이상 · 거래대금(종가×거래량 근사) 200억 이상.
최근 LOOK봉 안의 가장 최근 것 하나만 본다. 표시 전용 — 판정·측정에 쓰지 않는다.
"""
from __future__ import annotations

UP_PCT = 0.10
VOL_X = 3.0
VALUE_EOK = 200.0
LOOK = 20          # 최근 20거래일 안의 기준봉
AVG_N = 20


def find(bars: list):
    """bars[i] = [date, o, h, l, c, v](확정 봉, 오래된 것부터). 최근 LOOK봉 안의 가장 최근 기준봉과 지금 위치. 없으면 None."""
    n = len(bars)
    for t in range(n - 1, max(n - 1 - LOOK, AVG_N) - 1, -1):
        d, o, h, l, c, v = bars[t]
        pc = bars[t - 1][4]
        avg = sum(b[5] for b in bars[t - AVG_N:t]) / AVG_N
        if not (pc > 0 and avg > 0 and c > o and c >= pc * (1 + UP_PCT) and v >= avg * VOL_X and c * v / 1e8 >= VALUE_EOK):
            continue
        after = bars[t + 1:]
        last = bars[-1][4]
        mid = (h + l) / 2
        pos = "고가 위" if last > h else "윗절반" if last >= mid else "아랫절반" if last >= l else "저가 이탈"
        return {"date": d, "pct": round((c / pc - 1) * 100, 1), "value_eok": round(c * v / 1e8), "vol_x": round(v / avg, 1),
                "high": h, "mid": round(mid, 2), "low": l, "close": c, "days": len(after), "last": last, "pos": pos,
                "pull_vol": round(sum(b[5] for b in after) / len(after) / v, 2) if after else None,
                "from_high_pct": round((last / h - 1) * 100, 1)}
    return None


def df_bars(df) -> list:
    return [[str(i)[:10], float(r.Open), float(r.High), float(r.Low), float(r.Close), float(r.Volume)] for i, r in df.iterrows()]


def board(ranked: list, dfs: dict) -> list:
    """주도 섹터 판의 섹터 목록(ranked — rank·name·rows) + 종목별 일봉 → 기준봉이 있는 종목 목록(한 종목은 순위가 가장 높은 섹터 하나에만)."""
    out, seen = [], set()
    for b in sorted((x for x in ranked if x.get("rank")), key=lambda x: x["rank"]):
        for r in b.get("rows") or []:
            t = r.get("ticker")
            df = dfs.get(t)
            if not t or t in seen or df is None or len(df) < AVG_N + 2:
                continue
            k = find(df_bars(df.tail(AVG_N + LOOK + 5)))
            if k:
                seen.add(t)
                out.append({"ticker": t, "name": r.get("name") or t, "sector": b["name"], "sector_rank": b["rank"], **k})
    return out
