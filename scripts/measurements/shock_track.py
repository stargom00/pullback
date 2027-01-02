"""외부 충격 뒤 시장이 며칠 만에 돌아오나 — 이번(2027-01-01 이란 공습 재개) 흐름 기록과 과거 비교. 정의 docs/shock_track.md. 표시·기록 전용.
실행: python3 scripts/measurements/shock_track.py [--past]   결과 → shock_track.json(이미 적힌 날은 안 바꾼다)"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, HERE]
PATH = os.path.join(HERE, "shock_track.json")
BASE, MAX_DAYS = "2026-12-30", 60
STOCKS = {"셀트리온": "068270", "한화솔루션": "009830", "에쓰오일": "010950", "LIG디펜스": "079550", "한화에어로": "012450", "대한항공": "003490", "삼성전자": "005930", "SK하이닉스": "000660"}
# (이름, 충격을 처음 반영한 국장 거래일) — 값을 보기 전에 정한 목록
PAST = [("연평도 포격", "2010-11-24"), ("동일본 대지진", "2011-03-14"), ("미국 신용등급 강등", "2011-08-08"), ("브렉시트", "2016-06-24"), ("북한 괌 위협", "2017-08-09"), ("미국 솔레이마니 공습", "2020-01-06"), ("코로나 확산", "2020-02-24"),
        ("러시아 우크라이나 침공", "2022-02-24"), ("하마스 이스라엘 공격", "2023-10-10"), ("엔캐리 청산", "2024-08-05"), ("미국 상호관세", "2025-04-03"), ("이스라엘 이란 공습", "2025-06-13"), ("미국·이스라엘 이란 공습", "2026-03-03")]


def path(close, first):
    """[(날짜, 종가)], 충격 첫 거래일 → 첫날·바닥·회복. 기준 = 그 전날 종가. n일째는 첫날을 1로 센다."""
    i = next(k for k, (d, _) in enumerate(close) if d >= first)
    b = close[i - 1][1]
    seg = [(d, (c / b - 1) * 100) for d, c in close[i:]]
    fell = next((k for k, (_, r) in enumerate(seg) if r < 0), None)
    back = next((k + 1 for k, (_, r) in enumerate(seg) if fell is not None and k > fell and r >= 0), None)
    low = min(seg[:back or len(seg)], key=lambda x: x[1])
    return {"d1": round(seg[0][1], 1), "low": round(low[1], 1), "low_day": [d for d, _ in seg].index(low[0]) + 1, "back": back}


def selftest():
    f = lambda v: path([(f"d{k}", x) for k, x in enumerate(v)], "d1")
    assert f([100, 90, 80, 95, 101]) == {"d1": -10.0, "low": -20.0, "low_day": 2, "back": 4}
    assert f([100, 90, 95])["back"] is None and f([100, 101, 99, 100])["back"] == 3 and f([100, 101, 102])["back"] is None


def main():
    import naver_kr
    selftest()
    series = lambda df: [(str(i)[:10], float(c)) for i, c in df["Close"].items() if c > 0]
    if "--past" in sys.argv:
        k, q = (series(naver_kr.fetch_index_history(x, 6300)) for x in ("KOSPI", "KOSDAQ"))
        out = [{"name": n, "day": d, "KOSPI": path(k, d), "KOSDAQ": path(q, d)} for n, d in PAST]
        for o in out:
            print(o)
        json.dump(out, open(os.path.join(HERE, "shock_track_past.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return
    now = datetime.now(timezone(timedelta(hours=9)))
    last = now.strftime("%Y-%m-%d") if now.hour * 60 + now.minute >= 1210 else (now - timedelta(days=1)).strftime("%Y-%m-%d")
    S = {"코스피": series(naver_kr.fetch_index_history("KOSPI", 420)), "코스닥": series(naver_kr.fetch_index_history("KOSDAQ", 420)), **{n: series(naver_kr.fetch_history(t, days=420)) for n, t in STOCKS.items()}}
    st = json.load(open(PATH, encoding="utf-8")) if os.path.exists(PATH) else {"base": BASE, "days": {}, "notes": []}
    base = {n: dict(v)[BASE] for n, v in S.items()}
    for d in [d for d, _ in S["코스피"] if BASE < d <= last][:MAX_DAYS]:
        st["days"].setdefault(d, {n: round((dict(v)[d] / base[n] - 1) * 100, 1) for n, v in S.items() if d in dict(v)})
    try:
        import yfinance as yf
        for n, t in (("브렌트유", "BZ=F"), ("원달러", "KRW=X"), ("VIX", "^VIX"), ("S&P500", "^GSPC")):
            c = yf.Ticker(t).history(period="3mo")["Close"]
            st.setdefault("world", {})[n] = {str(i)[:10]: round(float(v), 2) for i, v in c.items() if str(i)[:10] >= "2026-12-28"}
    except Exception as e:
        print("⚠️ 해외 값 실패", type(e).__name__, e)
    json.dump(st, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    days, kd = sorted(st["days"]), [d for d, _ in S["코스피"]]
    i = kd.index("2026-03-03")
    kv = dict(S["코스피"])
    print("기준", BASE, "코스피", base["코스피"], "· 기록", len(days), "일")
    for n, d in enumerate(days, 1):
        print(n, d, st["days"][d], "| 지난해 3월 같은 날째 코스피", round((kv[kd[i + n - 1]] / kv[kd[i - 1]] - 1) * 100, 1))
    for ix in ("코스피", "코스닥"):
        if days:
            print(ix, path([(BASE, 100.0)] + [(d, 100 + st["days"][d][ix]) for d in days], days[0]))
    print({n: list(v.items())[-6:] for n, v in st.get("world", {}).items()})


if __name__ == "__main__":
    main()
