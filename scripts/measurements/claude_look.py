"""Claude 모의 계좌가 매일 저녁 보는 표 — 시장 · 테마(돈 쏠림, 며칠째, 대장) · 종목 위치. 정의 docs/claude_account.md. 표시만 하고 판정하지 않는다.
실행: python3 scripts/measurements/claude_look.py [테마 이름 …]   (이름을 주면 그 테마 종목 표까지)"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, HERE]
OHLC = ["Open", "High", "Low", "Close"]


def row(d):
    """일봉 → 위치 한 줄(%). 120봉 미만이면 None."""
    if len(d) < 121:
        return None
    c, h, l, v = d["Close"], d["High"], d["Low"], d["Volume"]
    p = c.iloc[-1]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    up = lambda n: (p / c.iloc[-1 - n] - 1) * 100
    ma = lambda n: (p / c.iloc[-n:].mean() - 1) * 100
    return {"종가": p, "1일": up(1), "5일": up(5), "20일": up(20), "60일": up(60), "20선": ma(20), "60선": ma(60), "200선": ma(200) if len(c) >= 200 else None, "1년고점": (p / h.iloc[-250:].max() - 1) * 100,
            "ATR": tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1] / p * 100, "대금억": (c * v).iloc[-20:].mean() / 1e8, "거래량배": v.iloc[-1] / v.iloc[-21:-1].mean(), "60일고가까지": (h.iloc[-60:].max() / p - 1) * 100}


def main():
    import naver_kr
    import scalp_screen as ss
    import theme_calendar as tc
    import theme_money as tm
    pd.set_option("display.width", 250, "display.max_columns", 30, "display.max_rows", 300)
    for ix in ("KOSPI", "KOSDAQ"):
        c = naver_kr.fetch_index_history(ix, 500)["Close"]
        print(ix, c.index[-1].date(), c.iloc[-1], {n: f"{(c.iloc[-1] / c.iloc[-n:].mean() - 1) * 100:+.1f}%" for n in (20, 60, 200)}, f"5일 {(c.iloc[-1] / c.iloc[-6] - 1) * 100:+.1f}%")
    pages, _ = naver_kr.fetch_market_pages()
    names = {s["itemCode"]: str(s["stockName"]) for _, s in pages if s.get("itemCode") and ss.is_target(s) and "스팩" not in str(s["stockName"])}

    def one(c):
        try:
            d = naver_kr._fetch_sise_history(c, 420)
            return c, d[(d[OHLC] > 0).all(axis=1) & (d["Volume"] > 0)]
        except Exception:
            return c, None
    with ThreadPoolExecutor(12) as ex:
        raw = {c: d for c, d in ex.map(one, names) if d is not None and len(d)}
    if len(raw) < 0.9 * len(names):
        raise SystemExit(f"[중단] 일봉 {len(raw)}/{len(names)}")
    themes, st = naver_kr.fetch_themes()
    if st["failed"]:
        print("⚠️ 네이버 테마 일부 실패", st)
    own = json.load(open(os.path.join(ROOT, "theme_baskets_seed.json"), encoding="utf-8"))
    bk = [{**b, "members": [m for m in b["members"] if m["ticker"][:6] in raw]} for b in own + tm.wide_baskets(themes)]
    dfs = {m["ticker"]: raw[m["ticker"][:6]] for b in bk for m in b["members"]}
    days = sorted({str(x)[:10] for d in dfs.values() for x in d.index[-60:]})
    rows = tm.board(bk, dfs, days[-1], 60)
    flow = tc.flows(rows).get(days[-1], {})
    X = pd.DataFrame({c: r for c, d in raw.items() if str(d.index[-1])[:10] == days[-1] and (r := row(d))}).T.astype(float)
    X.insert(0, "이름", [names[c] for c in X.index])
    print("마지막 봉", days[-1], "· 종목", len(X), "· 20일 수익 가운데 값", round(X["20일"].median(), 1))
    out = []
    for b in bk:
        cs = [m["ticker"][:6] for m in b["members"] if m["ticker"][:6] in X.index]
        r = [next((q for q in rows[d] if q["id"] == b["id"]), None) for d in days[-5:]]
        if len(cs) < 4 or not r[-1]:
            continue
        q = X.loc[cs]
        out.append({"테마": b["name"], "종목": len(cs), "며칠째": (flow.get(b["id"]) or {}).get("n"), "쏠림5일": " ".join(str(x["mult"]) if x and x["mult"] else "-" for x in r), "오늘가운데": r[-1]["chg_med"],
                    "5일": round(q["5일"].median(), 1), "20일": round(q["20일"].median(), 1), "대장(돈)": r[-1]["top"][0]["name"] if r[-1]["top"] else ""})
    T = pd.DataFrame(out)
    print("\n== 신호가 살아 있는 테마")
    print(T[T["며칠째"].notna()].sort_values("며칠째").to_string(index=False))
    print("\n== 20일 가장 강한 테마 25")
    print(T.sort_values("20일", ascending=False).head(25).to_string(index=False))
    for n in sys.argv[1:]:
        for b in [b for b in bk if b["name"] == n][:1]:
            print("\n==", n)
            print(X.loc[[m["ticker"][:6] for m in b["members"] if m["ticker"][:6] in X.index]].sort_values("대금억", ascending=False).head(15).round(1).to_string())


if __name__ == "__main__":
    main()
