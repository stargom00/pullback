"""v5.450 테마 돈 흐름 — 테마 바구니별로 그날 거래대금이 평소보다 얼마나 쏠렸나 (순수 함수).

사용자 2026-12-15 "테마란을 홈에 하나 만들어서 매일 돈이 어디로 몰리는지 상황을 볼수있게 해줘 … 오늘 테마별 돈이 쏠린 순서대로 매일 쌓이게 기록을 남겨줘."

- 테마 = 테마 바구니. 그날 거래대금 = 구성 종목의 종가 × 거래량 합(근사 — 실제 거래대금과 몇 % 차이, quiet_burst와 같은 근사).
- **쏠림(mult) = 그날 거래대금 ÷ 앞선 WIN(20)거래일 평균.** 순위는 이 배수 큰 순 — 절대 금액으로 줄 세우면 반도체가 늘 1위라 "어디로 새로 몰리나"가 안 보인다.
- 같이 적는 것: 거래대금(억), 구성 종목 등락률 가운데 값, +10% 이상·상한가(+29% 이상) 종목 수, 거래대금 큰 종목 3개.
- 등락률은 통합 일봉 종가끼리 나눈 값이라 증권사 화면(전일 정규장 종가 기준)과 몇 %p 다를 수 있다.
- 숫자(20일·10%·29%)는 AI 어림값. 표시 전용 · 측정 전.
"""
import statistics

WIN = 20            # 평소 = 앞선 이 거래일 수의 평균
BACK = 30           # 한 번 만들 때 뒤로 채우는 날 수
KEEP_DAYS = 250
BIG_UP, LIMIT_UP = 10.0, 29.0
TOP_N = 3


def member_series(df):
    """일봉 → {날짜: (거래대금 원, 등락률 % 또는 None)}. 종가·거래량이 없는 봉은 뺀다."""
    out, prev = {}, None
    for i, c, v in zip(df.index, df["Close"], df["Volume"]):
        c, v = float(c), float(v)
        if not (c > 0) or v != v:
            continue
        out[str(i)[:10]] = (c * max(v, 0.0), None if prev is None else (c / prev - 1) * 100)
        prev = c
    return out


def basket_day(basket: dict, series: dict, days: list, k: int):
    """days[k]의 한 줄. 앞선 WIN일이 없거나 평소 거래대금이 0이면 mult None. 그날 봉 있는 종목이 없으면 None."""
    d = days[k]
    rows = []
    for m in basket["members"]:
        s = series.get(m["ticker"])
        if s and d in s:
            rows.append((m, s[d]))
    if not rows:
        return None
    value = sum(v for _m, (v, _c) in rows)
    prev = days[max(0, k - WIN):k]
    base = None
    if len(prev) == WIN:
        base = sum(sum((series.get(m["ticker"]) or {}).get(p, (0.0, None))[0] for m in basket["members"]) for p in prev) / WIN
    chgs = [c for _m, (_v, c) in rows if c is not None]
    top = sorted(rows, key=lambda r: -r[1][0])[:TOP_N]
    return {"id": basket["id"], "name": basket["name"], "value_eok": round(value / 1e8, 1), "avg_eok": None if base is None else round(base / 1e8, 1),
            "mult": round(value / base, 2) if base else None, "chg_med": round(statistics.median(chgs), 2) if chgs else None,
            "n": len(rows), "n_up10": sum(c >= BIG_UP for c in chgs), "n_limit": sum(c >= LIMIT_UP for c in chgs),
            "top": [{"ticker": m["ticker"], "name": m.get("name") or m["ticker"], "value_eok": round(v / 1e8, 1), "chg": None if c is None else round(c, 2)}
                    for m, (v, c) in top]}


def rank(rows: list) -> list:
    """쏠림 큰 순(배수 없는 줄은 뒤, 그 안에선 거래대금 큰 순). rank는 배수 있는 줄에만."""
    rows = sorted(rows, key=lambda r: (r["mult"] is None, -(r["mult"] or 0), -r["value_eok"]))
    n = 0
    for r in rows:
        if r["mult"] is not None:
            n += 1
            r["rank"] = n
        else:
            r["rank"] = None
    return rows


def board(baskets: list, dfs: dict, upto: str, back: int = BACK) -> dict:
    """{날짜: [줄…]} — upto까지의 마지막 back 거래일. 거래일 = 종목 일봉에 한 번이라도 나온 날."""
    series = {t: member_series(df) for t, df in dfs.items() if df is not None and len(df)}
    days = sorted({d for s in series.values() for d in s if d <= upto})
    out = {}
    for k in range(max(0, len(days) - back), len(days)):
        rows = [r for r in (basket_day(b, series, days, k) for b in baskets) if r]
        if rows:
            out[days[k]] = rank(rows)
    return out


def merge(stored: dict, fresh: dict, build_day: str) -> dict:
    """기록에 더하기 — 없는 날은 넣고, 만든 날(build_day)은 새 값으로 바꾸고, 지난날엔 새로 생긴 테마 줄만 더해 순위를 다시 매긴다
    (지난날의 기존 줄은 그대로 둔다 — 나중에 바구니 종목을 바꿔도 그날 기록이 바뀌지 않게)."""
    out = dict(stored)
    for d, rows in fresh.items():
        if d not in out or d == build_day:
            out[d] = rows
            continue
        have = {r["id"] for r in out[d]}
        add = [r for r in rows if r["id"] not in have]
        if add:
            out[d] = rank([dict(r) for r in out[d]] + add)
    return {d: out[d] for d in sorted(out)[-KEEP_DAYS:]}


def live(baskets: list, last_rows: list, quotes: dict) -> list:
    """장중 지금 — quotes = {티커: {"value_mil", "chg_pct"}}(화면 등락률·누적 거래대금). 평소 = 마지막 기록일의 avg_eok.
    장중 누적이라 장 초반엔 배수가 작게 나온다."""
    avg = {r["id"]: r.get("avg_eok") for r in last_rows or []}
    rows = []
    for b in baskets:
        ms = [(m, quotes[m["ticker"]]) for m in b["members"] if m["ticker"] in quotes]
        if not ms:
            continue
        value = sum(q["value_mil"] for _m, q in ms) / 100
        chgs = [q["chg_pct"] for _m, q in ms]
        base = avg.get(b["id"])
        top = sorted(ms, key=lambda r: -r[1]["value_mil"])[:TOP_N]
        rows.append({"id": b["id"], "name": b["name"], "value_eok": round(value, 1), "avg_eok": base, "mult": round(value / base, 2) if base else None,
                     "chg_med": round(statistics.median(chgs), 2), "n": len(ms), "n_up10": sum(c >= BIG_UP for c in chgs),
                     "n_limit": sum(c >= LIMIT_UP for c in chgs),
                     "top": [{"ticker": m["ticker"], "name": m.get("name") or m["ticker"], "value_eok": round(q["value_mil"] / 100, 1), "chg": q["chg_pct"]}
                             for m, q in top]})
    return rank(rows)


def history(days: dict, last: int = 20) -> dict:
    """최근 last일의 테마별 순위 표 — {"days": [...], "rows": [{id, name, ranks: [순위 또는 None…], mults: […]}]} (마지막 날 순위 순)."""
    ds = sorted(days)[-last:]
    names, order = {}, []
    for d in ds:
        for r in days[d]:
            names[r["id"]] = r["name"]
    if ds:
        order = [r["id"] for r in days[ds[-1]]] + [i for i in names if i not in {r["id"] for r in days[ds[-1]]}]
    idx = {d: {r["id"]: r for r in days[d]} for d in ds}
    return {"days": ds, "rows": [{"id": i, "name": names[i], "ranks": [(idx[d].get(i) or {}).get("rank") for d in ds],
                                  "mults": [(idx[d].get(i) or {}).get("mult") for d in ds]} for i in order]}
