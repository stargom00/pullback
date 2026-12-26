"""v5.406 주도 섹터 판 — 테마 바구니(theme_baskets)별로 "지금 강한가"를 숫자로 줄 세운다(순수 함수, app.py 미의존).

사용자 2026-11-30 "내가 배우고 싶은건 +5%도 아니고 100%도 아니야. 지금 강한종목, 강한 섹터를 따라가는것이야."
→ 위에서 아래로(시장 → 섹터 → 대장 → 자리) 4단계 중 ①~③을 한 화면에. 사용자 "응 붙이고 매일루틴을 알림으로 받으면좋겠어. 웹에도 보여주고."

**관심 신호 · 측정 전.** 이 순위의 위쪽 섹터가 이후 더 오른다는 건 잰 적 없다 — 승률·우위 주장 금지.

가격 기준: 확정 봉까지 자른 naver 통합 일봉(app._downcast 정제). 등락률은 일봉 종가끼리라 증권사 화면(전일 정규장 종가 대비)과
다를 수 있다(theme_baskets.py docstring의 스튜디오드래곤 사례). 지표·순위용이라 일봉 기준을 쓴다(CLAUDE.md naver 절).

상수 출처 — 전부 AI 어림값(웹 검색·백테스트 없이 정함, 재검토 대상):
- MIN_BARS 61: 60일 수익률에 61봉이 필요(member_stats 내부 최대 요구 = 250봉 고점은 있는 만큼만 씀).
- 섹터 점수 = 4개 항목(5일 중앙 수익률 · 20일 중앙 수익률 · 50일선 위 비율 · 거래대금 상위 20 안 종목 수)의
  섹터 간 순위 백분위 평균. 가중치 없음(같은 무게) — 어느 항목이 더 중요한지 잰 적 없어서.
- LEAD_TOP 5: "주도 섹터" = 점수 상위 5. 유지 일수 = 연속 기록일 동안 상위 5에 든 날 수.
- MIN_PX 3: 가격 받은 종목이 3개 미만이면 섹터 점수를 매기지 않는다(중앙값이 한두 종목에 좌우됨).
- 대장 = 섹터 안에서 RS(스캐너 rs_ranks, 1~99) 높은 순, RS 없으면 20일 수익률 순. 52주(250봉) 고점 대비도 같이 보여 준다.
"""
from __future__ import annotations

import math
import statistics

MIN_BARS = 61
MIN_PX = 3
LEAD_TOP = 5
SHOW_LEADERS = 3
KEEP_DAYS = 60
METRICS = ("ret5", "ret20", "above50", "top20")


def _r(x, nd=4):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else round(float(x), nd)


def member_stats(df) -> "dict | None":
    """df = 확정 봉까지 자른 일봉(Close/High/Volume). 61봉 미만이면 None.
    내부 요구 봉수: 60일 수익률 61봉 · 50일선 50봉 · 20일선 20봉 · 250봉 고점은 있는 만큼(최소 61)."""
    if df is None or len(df) < MIN_BARS:
        return None
    c = df["Close"].astype(float)
    last = float(c.iloc[-1])
    hi = float(df["High"].astype(float).iloc[-250:].max())
    return {
        "date": str(df.index[-1])[:10],
        "close": _r(last, 2),
        "ret5": _r(last / float(c.iloc[-6]) - 1),
        "ret20": _r(last / float(c.iloc[-21]) - 1),
        "ret60": _r(last / float(c.iloc[-61]) - 1),
        "above20": bool(last > float(c.iloc[-20:].mean())),
        "above50": bool(last > float(c.iloc[-50:].mean())),
        "off_high": _r(last / hi - 1) if hi > 0 else None,
    }


def top20_streaks(turnover_days: dict, through: str) -> dict:
    """turnover_rank.json의 days({날짜: [{code, rank, ...}]}) → {code: (오늘 순위, 연속 일수)} — through 날짜 기준.
    through 기록이 없으면 빈 dict(그날 거래대금 상위는 모른다)."""
    order = sorted(d for d in turnover_days if d <= through)
    if not order or order[-1] != through:
        return {}
    out = {}
    for r in turnover_days[through]:
        n = 0
        for d in reversed(order):
            if any(x.get("code") == r.get("code") for x in turnover_days[d]):
                n += 1
            else:
                break
        out[r["code"]] = (r.get("rank"), n)
    return out


def basket_stats(basket: dict, stats: dict, rs_ranks: dict, top20: dict) -> dict:
    """basket = {id, name, members:[{ticker, name}]}, stats = {ticker: member_stats 결과 또는 None}."""
    rows = []
    for m in basket.get("members") or []:
        t = m["ticker"]
        s = stats.get(t)
        code = t.split(".")[0]
        rank, streak = top20.get(code, (None, 0))
        rows.append({"ticker": t, "name": m.get("name") or t, "rs": rs_ranks.get(t), "top20_rank": rank, "top20_days": streak,
                     **(s or {}), "ok": s is not None})
    px = [r for r in rows if r["ok"]]
    med = lambda k: _r(statistics.median([r[k] for r in px if r.get(k) is not None])) if any(r.get(k) is not None for r in px) else None
    leaders = sorted(px, key=lambda r: (r["rs"] is None, -(r["rs"] or 0), -(r.get("ret20") or -9)))[:SHOW_LEADERS]
    return {
        "id": basket.get("id"), "name": basket.get("name"), "n": len(rows), "n_px": len(px),
        "ret5": med("ret5"), "ret20": med("ret20"), "ret60": med("ret60"),
        "above50": _r(sum(r["above50"] for r in px) / len(px)) if px else None,
        "above20": _r(sum(r["above20"] for r in px) / len(px)) if px else None,
        "top20": sum(1 for r in rows if r["top20_rank"]) if top20 else None,   # 그날 순위 기록이 없으면 None — 0으로 세면 점수가 흐려진다
        "top20_names": [r["name"] for r in sorted((r for r in rows if r["top20_rank"]), key=lambda r: r["top20_rank"])],
        "leaders": [{k: r.get(k) for k in ("ticker", "name", "rs", "ret5", "ret20", "off_high", "above50", "top20_rank", "top20_days")} for r in leaders],
        "rows": sorted(rows, key=lambda r: (not r["ok"], r["rs"] is None, -(r["rs"] or 0))),
    }


def _pct_rank(vals: list) -> list:
    """값 목록 → 섹터 간 백분위(0~1, 동점은 평균 순위). None은 None."""
    idx = [i for i, v in enumerate(vals) if v is not None]
    out = [None] * len(vals)
    if not idx:
        return out
    srt = sorted(idx, key=lambda i: vals[i])
    n = len(srt)
    i = 0
    while i < n:
        j = i
        while j + 1 < n and vals[srt[j + 1]] == vals[srt[i]]:
            j += 1
        p = ((i + j) / 2) / (n - 1) if n > 1 else 1.0
        for k in range(i, j + 1):
            out[srt[k]] = p
        i = j + 1
    return out


def rank_baskets(bs: list) -> list:
    """점수(4항목 섹터 간 백분위 평균) 높은 순. 가격 받은 종목이 MIN_PX 미만이면 점수 없음(맨 뒤)."""
    ok = [b for b in bs if b["n_px"] >= MIN_PX]
    cols = {k: _pct_rank([b[k] for b in ok]) for k in METRICS}
    for i, b in enumerate(ok):
        ps = [cols[k][i] for k in METRICS if cols[k][i] is not None]
        b["score"] = _r(sum(ps) / len(ps) * 100, 1) if ps else None
        b["parts"] = {k: _r(cols[k][i] * 100, 0) if cols[k][i] is not None else None for k in METRICS}
    for b in bs:
        if b["n_px"] < MIN_PX:
            b["score"], b["parts"] = None, None
    out = sorted(bs, key=lambda b: (b["score"] is None, -(b["score"] or 0)))
    for i, b in enumerate(out):
        b["rank"] = i + 1 if b["score"] is not None else None
    return out


def lead_streaks(history: dict, day: str, ids_today: list) -> dict:
    """history = {날짜: {"lead_ids": [...]}} → 오늘 상위 LEAD_TOP 각 id의 연속 일수(오늘 포함)·어제 순위 여부."""
    order = sorted(d for d in history if d < day)
    out = {}
    for bid in ids_today:
        n = 1
        for d in reversed(order):
            if bid in (history[d].get("lead_ids") or []):
                n += 1
            else:
                break
        out[bid] = n
    return out


def lead_prev(history: dict, day: str, bid: str) -> "dict | None":
    """v5.517 쉬었다 돌아온 섹터 — 지금 연속(day 포함) 바로 앞에 주도했던 구간. {days: 주도한 일수, rest: 그 뒤 쉰 일수, last: 마지막 날}.
    앞서 주도한 기록이 없으면 None(처음이거나 기록 시작 전이라 모름). 일수 = 기록이 있는 거래일."""
    ds = sorted(d for d in history if d < day)
    on = [bid in (history[d].get("lead_ids") or []) for d in ds]
    i = len(on) - 1
    while i >= 0 and on[i]:
        i -= 1                               # 지금 연속 구간을 건너뛴다
    end = i
    while i >= 0 and not on[i]:
        i -= 1
    if i < 0:
        return None
    rest, last = end - i, ds[i]
    n = 0
    while i >= 0 and on[i]:
        n, i = n + 1, i - 1
    return {"days": n, "rest": rest, "last": last}


def market_block(name: str, df) -> "dict | None":
    """지수 일봉 → 종가 · 20/50일선 위 여부 · 5/20일 수익률. 51봉 미만이면 None."""
    if df is None or len(df) < 51:
        return None
    c = df["Close"].astype(float)
    last = float(c.iloc[-1])
    ma20, ma50 = float(c.iloc[-20:].mean()), float(c.iloc[-50:].mean())
    return {"name": name, "date": str(df.index[-1])[:10], "close": _r(last, 2), "ma20": _r(ma20, 2), "ma50": _r(ma50, 2),
            "above20": last > ma20, "above50": last > ma50, "ma50_up": ma50 > float(c.iloc[-55:-5].mean()),
            "ret5": _r(last / float(c.iloc[-6]) - 1), "ret20": _r(last / float(c.iloc[-21]) - 1)}


def market_verdict(blocks: list) -> str:
    """지수 상태 한 줄(표시 전용) — 둘 다 50일선 위면 '공격 가능', 하나라도 아래면 '조심', 둘 다 아래면 '쉬기'."""
    bs = [b for b in blocks if b]
    if not bs:
        return "지수 일봉을 못 받았어"
    n = sum(b["above50"] for b in bs)
    return "공격 가능 — 지수가 50일선 위" if n == len(bs) else ("쉬기 — 지수가 50일선 아래" if n == 0 else "조심 — 한쪽 지수만 50일선 위")


def trim(days: dict, keep: int = KEEP_DAYS) -> dict:
    return {d: days[d] for d in sorted(days)[-keep:]}
