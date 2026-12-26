"""v5.519 1월 추적 — 하나증권 "1월 효과에는 조건이 있다"(2026-12-28)를 우리 자료로 따라가는 순수 함수. 정의·예측은 docs/january_track.md에
결과를 보기 전에 고정했다(바꾸면 새로 등록). 사용자 2026-12-26 "응 그리고 우리 시스템이랑 연결해서 추적할수있는건 해서 계속 업데이트해봐."
표시·기록 전용 · 측정 전. 섹터 = 테마 바구니, 섹터 수익률 = 종목 수익률의 가운데 값(리포트의 29개 업종 지수와 다르다)."""
from __future__ import annotations

import csv
import io
from statistics import median

YEAR = 2027
START = "2026-12"              # 12월은 연습(예측에 안 씀)
PICK_BASE = "2026-12-24"       # 리포트 직전 마지막 확정 종가
TOP = 2                        # 리포트: 1월 1·2등 / 꼴찌 2개
MIN_PX = 3                     # 값이 있는 종목이 이보다 적은 섹터는 순위에서 뺀다(leaders.MIN_PX와 같은 뜻)
MOVE_BP = 5                    # 금리차·스프레드가 "움직였다"고 볼 폭(bp) — AI 어림값
MOVE_PCT = 0.5                 # 회사채 ETF − 국채 ETF가 "움직였다"고 볼 폭(%) — 듀레이션 8년 남짓으로 나누면 약 6bp, AI 어림값
PICKS = [("005930.KS", "삼성전자"), ("000660.KS", "SK하이닉스"), ("402340.KS", "SK스퀘어"), ("068270.KS", "셀트리온"),
         ("012450.KS", "한화에어로스페이스"), ("329180.KS", "HD현대중공업"), ("035420.KS", "NAVER"), ("096770.KS", "SK이노베이션"),
         ("042660.KS", "한화오션"), ("003490.KS", "대한항공")]          # 리포트 본문이 꼽은 10종목
PHASES = (("feb_mar", f"{YEAR}-01", f"{YEAR}-03"), ("apr_jun", f"{YEAR}-03", f"{YEAR}-06"))


def closes(df) -> dict:
    """일봉 → {날짜: 종가}."""
    if df is None or df.empty:
        return {}
    return {str(i)[:10]: float(v) for i, v in df["Close"].items() if v and v > 0}


def at_end(c: dict, ym: str):
    """ym(달)의 마지막 종가. 그 달에 봉이 없으면 None(정지·상장 전 종목을 옛 값으로 채우지 않는다)."""
    ds = [d for d in c if d[:7] == ym]
    return c[max(ds)] if ds else None


def prev_ym(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def ret(c: dict, a: str, b: str):
    """a달 마지막 종가 → b달 마지막 종가 수익률."""
    p, q = at_end(c, a), at_end(c, b)
    return None if p is None or q is None else q / p - 1


def group_ret(tickers, cs: dict, a: str, b: str) -> "tuple[float | None, int]":
    v = [r for r in (ret(cs.get(t) or {}, a, b) for t in tickers) if r is not None]
    return (median(v) if len(v) >= MIN_PX else None), len(v)


def month_board(baskets: list, cs: dict, kospi: dict, ym: str) -> dict:
    """한 달 섹터 순위. baskets = [{id, name, tickers}]. final = 다음 달 봉이 코스피에 생겼나(그 달이 끝났나)."""
    a, rows = prev_ym(ym), []
    for b in baskets:
        r, n = group_ret(b["tickers"], cs, a, ym)
        rows.append({"id": b["id"], "name": b["name"], "ret": r, "n": n, "tickers": list(b["tickers"])})
    ok = sorted([r for r in rows if r["ret"] is not None], key=lambda r: -r["ret"])
    for k, r in enumerate(ok, 1):
        r["rank"] = k
    return {"ym": ym, "rows": ok, "kospi": ret(kospi, a, ym), "mid": median([r["ret"] for r in ok]) if ok else None,
            "last_day": max((d for d in kospi if d[:7] == ym), default=None), "final": any(d[:7] > ym for d in kospi), "n_skip": len(rows) - len(ok)}


def update_months(months: dict, baskets: list, cs: dict, kospi: dict) -> dict:
    """끝난 달은 처음 확정한 그대로 두고(종목 목록까지), 안 끝난 달만 다시 센다."""
    out = dict(months)
    for ym in sorted({d[:7] for d in kospi if START <= d[:7] <= f"{YEAR}-06"}):
        if not (out.get(ym) or {}).get("final"):
            out[ym] = month_board(baskets, cs, kospi, ym)
    return out


def follow(jan: "dict | None", cs: dict, kospi: dict) -> "dict | None":
    """1월이 끝난 뒤 — 1·2등과 꼴찌 2개(1월 말 종목 목록 고정)의 2~3월 · 4~6월."""
    if not jan or not jan.get("final") or len(jan["rows"]) < TOP * 2:
        return None
    last = max(kospi)
    out = []
    for side, rs in (("top", jan["rows"][:TOP]), ("bottom", jan["rows"][-TOP:])):
        for r in rs:
            x = {"side": side, "id": r["id"], "name": r["name"], "rank": r["rank"], "jan": r["ret"], "phases": {}}
            for key, a, end in PHASES:
                b = min(last[:7], end)
                if b <= a:
                    continue
                g, n = group_ret(r["tickers"], cs, a, b)
                k = ret(kospi, a, b)
                x["phases"][key] = {"ret": g, "n": n, "kospi": k, "x": None if g is None or k is None else g - k, "final": last[:7] > end}
            out.append(x)
    return {"rows": out, "last": last, "judge": judge(out)}


def judge(rows: list) -> list:
    """고정한 예측 P1~P3의 답. 구간이 끝나기 전엔 ok = None. 한 해 = 표본 하나라 결론이 아니다."""
    def avg(side, key, f):
        v = [r["phases"].get(key) for r in rows if r["side"] == side]
        if len(v) < TOP or any(not p or not p["final"] or p[f] is None for p in v):
            return None
        return sum(p[f] for p in v) / len(v)
    a, b, tb, bb = avg("top", "apr_jun", "x"), avg("bottom", "apr_jun", "x"), avg("top", "feb_mar", "ret"), avg("bottom", "feb_mar", "ret")
    return [{"id": "P1", "text": "1월 1·2등이 4~6월에 코스피를 이긴다", "ok": None if a is None else a > 0, "v": a},
            {"id": "P2", "text": "4~6월에 1·2등이 꼴찌 둘보다 낫다", "ok": None if a is None or b is None else a > b, "v": None if a is None or b is None else a - b},
            {"id": "P3", "text": "1·2등은 2~3월엔 쉰다(꼴찌 둘보다 낫지 않다)", "ok": None if tb is None or bb is None else tb <= bb, "v": None if tb is None or bb is None else tb - bb}]


def picks(cs: dict, kospi: dict, day: str) -> dict:
    """리포트 10종목 — 12-24 종가 기준 수익률, 코스피 대비, 60·200일선 위 여부."""
    def since(c):
        p, q = c.get(PICK_BASE), c.get(day)
        return None if p is None or q is None else q / p - 1
    k, rows = since(kospi), []
    for t, name in PICKS:
        c = cs.get(t) or {}
        v = [c[d] for d in sorted(c) if d <= day]
        r = since(c)
        rows.append({"ticker": t, "name": name, "close": v[-1] if r is not None else None, "ret": r, "x": None if r is None or k is None else r - k,
                     **{f"ma{n}": (v[-1] / (sum(v[-n:]) / n) - 1) if r is not None and len(v) >= n else None for n in (60, 200)}})
    ok = [r["ret"] for r in rows if r["ret"] is not None]
    return {"base": PICK_BASE, "day": day, "kospi": k, "mid": median(ok) if ok else None, "n": len(ok), "rows": rows}


def parse_treasury(text: str) -> dict:
    """미국 재무부 일별 수익률 곡선 CSV(Date,…,"2 Yr",…,"10 Yr",…) → {DGS2, DGS10, T10Y2Y}(T10Y2Y = 10년−2년). 모양이 다르면 예외."""
    rows = list(csv.DictReader(io.StringIO(text.lstrip("\ufeff"))))
    if not rows or not {"Date", "2 Yr", "10 Yr"} <= set(rows[0]):
        raise ValueError(f"재무부 모양이 다름: {text[:80]!r}")
    out = {"DGS2": {}, "DGS10": {}, "T10Y2Y": {}}
    for r in rows:
        if not (r["2 Yr"] and r["10 Yr"]):
            continue
        m, d, y = r["Date"].split("/")
        day, a, b = f"{y}-{int(m):02d}-{int(d):02d}", float(r["2 Yr"]), float(r["10 Yr"])
        out["DGS2"][day], out["DGS10"][day], out["T10Y2Y"][day] = a, b, round(b - a, 2)
    if not out["DGS2"]:
        raise ValueError("재무부 값이 0건")
    return out


def _move(s: dict, base: str):
    ds = sorted(d for d in s if d <= base)
    if not ds:
        return None
    d = max(s)
    return {"base": s[ds[-1]], "base_day": ds[-1], "now": s[d], "day": d, "bp": round((s[d] - s[ds[-1]]) * 100, 1)}


def credit_ratio(corp: dict, gov: dict) -> dict:
    """회사채 ETF ÷ 국채 ETF(둘 다 배당 반영 종가) — 같은 날짜만. 오르면 회사채가 국채보다 낫다 = 가산금리가 줄어드는 쪽."""
    out = {d: corp[d] / gov[d] for d in corp if gov.get(d)}
    if not out:
        raise ValueError("회사채·국채 ETF가 겹치는 날이 0건")
    return out


def conditions(us: dict, base: str = PICK_BASE) -> list:
    """리포트의 두 조건이 12-24보다 어느 쪽으로 갔나. state: good(맞는 쪽) · flat · bad(반대) · mixed · None(자료 없음). now·delta = 화면·봇에 쓸 글자."""
    sp, y2, cr = (_move(us.get(k) or {}, base) for k in ("T10Y2Y", "DGS2", "LQDIEF"))
    c1 = {"id": "credit", "name": "미국 회사채 vs 국채", "state": None, "want": "회사채가 국채보다 오르기(가산금리가 줄어듦)"}
    if cr:
        g = round((cr["now"] / cr["base"] - 1) * 100, 2)
        st = "good" if g >= MOVE_PCT else "bad" if g <= -MOVE_PCT else "flat"
        c1.update(state=st, why={"good": "회사채가 더 오름", "bad": "회사채가 더 빠짐", "flat": "거의 그대로"}[st], now=f"{g:+.1f}%", delta=f"{cr['base_day'][5:]}부터 회사채 − 국채", day=cr["day"])
    c2 = {"id": "curve", "name": "미국 10년−2년 금리차", "state": None, "want": "2년물이 내려서 벌어지기"}
    if sp:
        if sp["bp"] >= MOVE_BP:
            fell = bool(y2 and y2["bp"] < 0)
            st, why = ("good", "2년물이 내려서 벌어짐") if fell else ("mixed", "벌어졌지만 10년물이 올라서")
        else:
            st, why = ("bad", "더 좁아짐") if sp["bp"] <= -MOVE_BP else ("flat", "거의 그대로")
        c2.update(state=st, why=why, now=f"{sp['now']:.2f}%p", delta=f"{sp['base_day'][5:]}보다 {sp['bp']:+.0f}bp", day=sp["day"],
                  extra=f"2년물 {y2['now']:.2f}% ({y2['bp']:+.0f}bp)" if y2 else None)
    return [c1, c2]
