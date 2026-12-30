"""섹터(테마 바구니) 수급 — 외국인·기관 순매수 금액 합 (v5.413).

사용자 2026-12-07 "업종별, 섹터별, 테마 흐름이 양호한지 수급을 체크하고싶어. 국장" → 묶음 "테마 바구니 18개",
받는 시각 "다음 날 아침 08:00"(선택지 답).

순수 계산 모듈 — 네트워크·파일 없음. 입력 = naver `/api/stock/{code}/trend` 행(`naver_kr.fetch_investor_trend`).
금액 = 그날 순매수 수량 × 그날 종가(행의 closePrice) — 원 단위 합을 억 원으로 낸다.
**표시 전용 · 측정 전.** 어떤 판정·순위에도 넣지 말 것. 개인·기타법인 없음(소스에 기타법인이 없다 — investor_flow.py 참고).

"양호" = 외국인+기관 합이 5일·20일 둘 다 플러스(AI 어림 정의, 측정 근거 없음).
"""
from __future__ import annotations

from investor_flow import FOREIGN_KEY, ORGAN_KEY, _num

WINDOWS = (5, 20)
EOK = 1e8
TOP_N = 3
SNAP_V = 7          # 판 모양이 바뀌면 올린다 — 마지막 판을 한 번 다시 만든다(v7: 한 달 수급 목록 flow_month.json을 같이 만든다 · v6: 겹친 종목은 본업 섹터에 한 번만, sector_main.py · v5: 꾸준히 사는 종목 steady · v2: 섹터별 buy·sell 대표 종목 · v3: 수급 터진 종목 surge · v4: 만기일 표시·추적 요약)


def _day(r) -> str:
    t = str(r.get("bizdate") or "")
    return f"{t[:4]}-{t[4:6]}-{t[6:8]}" if len(t) == 8 and t.isdigit() else ""


def member_flow(rows, day: str) -> dict | None:
    """한 종목 — day까지의 행으로 창별 외국인·기관 순매수 금액(원). 맨 위 행 날짜가 day가 아니면 None(날짜 섞지 않는다)."""
    if not rows:
        return None
    seg = [r for r in rows if _day(r) and _day(r) <= day]
    if not seg or _day(seg[0]) != day:
        return None
    out = {"date": day}
    for w in WINDOWS:
        f = o = 0.0
        n = 0
        for r in seg[:w]:
            px = _num(r.get("closePrice"))
            fq, oq = _num(r.get(FOREIGN_KEY)), _num(r.get(ORGAN_KEY))
            if px is None or (fq is None and oq is None):
                continue
            f += (fq or 0) * px
            o += (oq or 0) * px
            n += 1
        out[f"f{w}"], out[f"o{w}"], out[f"n{w}"] = f, o, n
    return out


def basket_flow(basket: dict, flows: dict) -> dict:
    """flows: {ticker: member_flow 결과 | None}."""
    got = [flows.get(m["ticker"]) for m in basket.get("members") or []]
    ok = [g for g in got if g]
    out = {"id": basket.get("id"), "name": basket.get("name"), "n": len(got), "n_ok": len(ok)}
    for w in WINDOWS:
        f = sum(g[f"f{w}"] for g in ok)
        o = sum(g[f"o{w}"] for g in ok)
        out[f"f{w}"] = round(f / EOK, 1)
        out[f"o{w}"] = round(o / EOK, 1)
        out[f"fo{w}"] = round((f + o) / EOK, 1)
        out[f"both{w}"] = sum(1 for g in ok if g[f"f{w}"] > 0 and g[f"o{w}"] > 0)   # 외국인·기관 둘 다 순매수인 종목 수
    out["good"] = bool(ok) and out["fo5"] > 0 and out["fo20"] > 0
    # v5.453 대표 종목 — 사용자 2026-12-16 "대표 종목이 없네. 이건 어떻게 연결시켜야될까": 섹터 합계를 만든 종목을 같이 보인다.
    # buy = 외국인+기관 5일 순매수가 큰 순 TOP_N(플러스만), sell = 순매도가 큰 순 TOP_N(마이너스만). both = 외국인·기관 둘 다 5일 순매수.
    ms = []
    for m in basket.get("members") or []:
        g = flows.get(m["ticker"])
        if g:
            ms.append({"ticker": m["ticker"], "name": m.get("name") or m["ticker"], "fo5": round((g["f5"] + g["o5"]) / EOK, 1),
                       "f5": round(g["f5"] / EOK, 1), "o5": round(g["o5"] / EOK, 1), "both": g["f5"] > 0 and g["o5"] > 0})
    ms.sort(key=lambda x: -x["fo5"])
    out["buy"] = [x for x in ms if x["fo5"] > 0][:TOP_N]
    out["sell"] = [x for x in reversed(ms) if x["fo5"] < 0][:TOP_N]
    return out


def rank(bs: list) -> list:
    """외국인+기관 5일 합 큰 순. 받은 종목이 0인 섹터는 맨 뒤."""
    return sorted(bs, key=lambda b: (b["n_ok"] == 0, -(b["fo5"] or 0)))


def ready(flows: dict, min_share: float = 0.5) -> bool:
    """그날 값이 나왔나 — 받은 종목 중 절반 이상이 day 행을 가졌으면 준비된 것(장 마감 직후엔 전날 행만 온다)."""
    vals = list(flows.values())
    return bool(vals) and sum(1 for v in vals if v) >= len(vals) * min_share
