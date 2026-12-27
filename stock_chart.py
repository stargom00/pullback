"""v5.530 /chart 자료 — 일봉을 일·주·월봉과 지표로(순수 함수, 네트워크·파일 없음). 표시 전용, 매수·매도 신호를 만들지 않는다.
지표 정의는 트레이딩뷰 기본값: 이동평균 단순, 볼린저 20·2(모표준편차), RSI 14 고전 Wilder(lowpoint.rsi_wilder_sma), MACD 12·26·9(지수, 첫 값부터)."""
from __future__ import annotations

import bisect
import math

import pandas as pd

MAS = (5, 20, 60, 120)
KEEP = {"D": 1300, "W": 540, "M": 240}          # 화면에 보내는 봉 수 — AI 어림값(일봉 5년쯤)
FUTURE = 40                                     # 오늘 뒤로 비워 두는 봉(선을 늘려 볼 자리)


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    """주·월봉. 봉 날짜는 그 기간의 마지막 거래일."""
    d = df[["Open", "High", "Low", "Close", "Volume"]].astype(float)
    d.index = pd.DatetimeIndex(d.index).tz_localize(None).normalize()
    if tf == "D":
        return d
    iso = d.index.isocalendar()
    key = (iso.year * 100 + iso.week).to_numpy() if tf == "W" else (d.index.year * 100 + d.index.month).to_numpy()
    g = d.assign(_d=d.index).groupby(key, sort=False)
    out = g.agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"), Volume=("Volume", "sum"), _d=("_d", "last"))
    return out.set_index("_d")


def _r(x):
    return None if x is None or not math.isfinite(x) else round(float(x), 4)


def payload(df: pd.DataFrame, tf: str) -> dict:
    """df = 정제된 일봉. RSI는 lowpoint 것을 그대로 쓴다(사본 금지) — scripts/screens가 sys.path에 있어야 한다(app._lp_watch_mod)."""
    from lowpoint import rsi_wilder_sma
    d = resample(df, tf)
    c = d["Close"]
    ma = {str(n): c.rolling(n).mean() for n in MAS}
    mid, sd = c.rolling(20).mean(), c.rolling(20).std(ddof=0)
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    sig = macd.ewm(span=9, adjust=False).mean()
    cols = {**{f"ma{k}": v for k, v in ma.items()}, "bbu": mid + 2 * sd, "bbl": mid - 2 * sd, "rsi": rsi_wilder_sma(c), "macd": macd, "sig": sig}
    n = KEEP[tf]
    days = [str(x.date()) for x in d.index][-n:]
    step = {"D": pd.offsets.BDay(1), "W": pd.offsets.Week(1), "M": pd.offsets.BMonthEnd(1)}[tf]
    fut, cur = [], d.index[-1]
    for _ in range(FUTURE):
        cur = cur + step
        fut.append(str(cur.date()))
    bars = [[t, *(float(v) for v in r)] for t, r in zip(days, d[["Open", "High", "Low", "Close", "Volume"]].tail(n).itertuples(index=False))]
    return {"tf": tf, "bars": bars, "future": fut, "ind": {k: [_r(v) for v in s.tail(n)] for k, s in cols.items()}}


def bar_of(days: list, d: str) -> "str | None":
    """날짜 d가 들어 있는 봉의 날짜(봉 날짜 = 기간의 마지막 거래일). 화면 밖(앞)이면 None."""
    if not days or d < days[0]:
        return None
    i = bisect.bisect_left(days, d)
    return days[min(i, len(days) - 1)]


def lines(rows: list, days: list, line_value) -> list:
    """내 선 → 봉마다의 값. 첫 점보다 앞은 None(긋기 전 과거로 늘리지 않는다). 수평선은 전부."""
    out = []
    for x in rows:
        a, b = sorted((x["p1"], x["p2"]), key=lambda p: p[0])
        flat = abs(float(a[1]) / float(b[1]) - 1) < 1e-9
        out.append({"id": x["id"], "label": x.get("label") or "선", "rev": x.get("rev"), "flat": flat, "note": x.get("note") or "",
                    "values": [_r(line_value(x, t)) if flat or t >= a[0] else None for t in days]})
    return out


def marks(trades: list, days: list) -> list:
    """일지의 산 것·판 것 → 차트 표시. 같은 봉의 같은 쪽은 하나로(수량으로 평균)."""
    m = {}
    for t in trades:
        for side, L in (("buy", t.get("buys")), ("sell", t.get("sells"))):
            for x in L or []:
                b = bar_of(days, x["d"])
                if b:
                    k = m.setdefault((b, side), [0.0, 0.0])
                    k[0] += x["px"] * x["qty"]
                    k[1] += x["qty"]
    return [{"t": b, "side": s, "px": v[0] / v[1], "qty": v[1]} for (b, s), v in sorted(m.items())]
