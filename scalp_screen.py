"""v5.473 조건검색 · 스캘핑/단타(국장) — 사용자 2026-12-20 "조건검색식을 홈에 만들어줘. 스캘핑단타, 스윙, 장투 세 카테고리고
일단 스켈핑조건부터 보냇어. 공부하고 활용해서 만들어" (책 4.2 스캘핑/단타 · Figure 94.1~94.6, p.247~249).

책의 키움 조건식(실시간검색) — 조건식 B and G and C and D and H and J:
  B [1분] 1봉전 종가 대비 0봉전 종가 +0.5% 이상            → 1분봉 흐름이 살아 있다
  G [1분] 1봉전 거래량 대비 0봉전 거래량 비율 100% 이상     → 책 설명 "1분 전 캔들 대비 거래량이 2배 이상" (비율 100% = 2배로 읽음)
  C [일]  1봉전 종가 대비 0봉전 종가 +3% 이상               → 일봉 흐름도 살아 있다(높일수록 상한 30%가 가까워 먹을 폭이 좁다)
  D [일]  3봉 평균 거래량 대비 0봉전 거래량 비율 50% 이상   → G와 같은 읽기로 "평균의 1.5배"(책: 전일 대비 어중간하게 붙으면 의미 없다.
                                                                장이 나쁘면 30%까지 낮춘다). 평균은 오늘을 뺀 앞 3거래일 — 해석이다.
  H [일]  단순 이평 60 < 20 < 5 (정배열)                    → 책: 설정 안 해도 된다(하면 출력이 준다) → 화면 토글, 판정은 둘 다 남긴다
  J 예상체결금액 1.5억(150,000천원) 이상                     → **자료 없음**(장 시작 전 예상체결 금액은 naver에서 못 받는다) → 빠짐
  대상: 우선주·거래정지·정리매매·ETF·ETN 제외(정리매매는 naver에 표시가 없어 못 뺀다).

실시간이 아니다: 서버가 정규장(09:00~15:30) 동안 1분마다 전 종목 시세를 받아 C·D를 먼저 거르고, 남은 종목만 1분봉을 받아
B·G를 본다. 그래서 키움보다 최대 1~2분 늦고, 1분 안에서 잠깐 섰다 사라진 신호는 놓칠 수 있다. 직전 완성봉 쌍도 같이 봐서
"폴링 사이에 끝난 1분"은 놓치지 않게 했다. 걸린 종목은 그날 내내 쌓인다(책: "작동 이후 출력이 누적된다").
표시 전용 · 측정 전 — 걸렸다고 오른다는 뜻이 아니다(책도 장초 5~10분에 걸리는 종목은 대개 일시적이라고 한다)."""
from __future__ import annotations

import re

# ── 조건 값(출처 = 책 Figure 94.x — 바꾸면 화면 설명도 같이) ──
B_MIN_PCT = 0.5          # Figure 94.1
G_MIN_X = 2.0            # Figure 94.2 "비율 100% 이상" = 책 설명 "2배 이상"
C_MIN_PCT = 3.0          # Figure 94.3
D_MIN_X = 1.5            # Figure 94.4 "50% 이상" — G와 같은 읽기(증가율)로 1.5배. 해석이라 화면에 적는다
D_AVG_DAYS = 3           # Figure 94.4 "3봉 평균"
MA = (5, 20, 60)         # Figure 94.5 단순 이평
MINUTE_BUDGET = 300      # 한 번에 1분봉을 받는 최대 종목 수(AI 어림값 — naver 요청 수 제한용). 넘치면 거래대금 큰 순으로 자르고 화면에 남긴다.
                         # v5.477: 120 → 300 — 12-21 첫날 12:03부터 후보가 120을 넘어 최대 99개를 못 봤다(실시간 알림엔 다 봐야 함). 실패 0·한 번 20초였다
REGULAR = ("0900", "1530")
_EPS = 1e-9              # 100.5/100 같은 경계가 부동소수 오차로 0.4999…가 되어 떨어지지 않게(값 바꾸기가 아님)

_PREF_RE = re.compile(r"(\d?우[A-C]?|\(전환\))$")


def _num(v):
    if v is None:
        return None
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def is_target(s: dict) -> bool:
    """키움 대상(우선주·거래정지·ETF·ETN 제외)에 드는 종목인가 — naver marketValue 한 줄."""
    name = str(s.get("stockName") or "")
    if not name or s.get("stockEndType") != "stock":
        return False
    import naver_kr
    if naver_kr._is_etf_like(name) or _PREF_RE.search(name):
        return False
    stop = (s.get("tradeStopType") or {}).get("name")
    return stop in (None, "TRADING")


def parse_live(pages: list) -> dict:
    """naver_kr.fetch_market_pages 원본 [(시장, 줄)] → {code: {name, ticker, close, chg_pct, vol, value_eok, at}} (대상 종목만).
    chg_pct = 화면 등락률(전일 정규장 종가 대비 — 키움 일봉 등락률과 같은 기준), vol = 오늘 누적 거래량."""
    out = {}
    for market, s in pages or []:
        code = s.get("itemCode")
        if not code or not is_target(s):
            continue
        close, chg = _num(s.get("closePriceRaw") or s.get("closePrice")), _num(s.get("fluctuationsRatio"))
        vol = _num(s.get("accumulatedTradingVolumeRaw") or s.get("accumulatedTradingVolume"))
        val = _num(s.get("accumulatedTradingValueRaw"))
        if val is None:
            v = _num(s.get("accumulatedTradingValue"))            # 백만 원
            val = v * 1e6 if v is not None else None
        if close is None or chg is None or vol is None or close <= 0:
            continue
        out[str(code)] = {"name": str(s["stockName"]), "ticker": f"{code}.{'KS' if market == 'KOSPI' else 'KQ'}",
                          "close": close, "chg_pct": chg, "vol": int(vol), "value_eok": round((val or 0) / 1e8, 1),
                          "at": s.get("localTradedAt")}
    return out


def daily_ctx(rows: list, today: str) -> dict | None:
    """일봉 [(YYYY-MM-DD, close, volume)] 시간순 → 오늘 전 봉으로 {avg3_vol, closes(오늘 전 최근 59개)}.
    오늘 봉이 들어 있어도(장중 잠정치) 뺀다. 앞 3거래일이 없으면 None."""
    prev = [r for r in rows if r[0] < today and r[2] is not None]
    if len(prev) < D_AVG_DAYS:
        return None
    vols = [float(r[2]) for r in prev[-D_AVG_DAYS:]]
    return {"avg3_vol": sum(vols) / D_AVG_DAYS, "closes": [float(r[1]) for r in prev[-(max(MA) - 1):]]}


def day_check(live: dict, ctx: dict | None) -> dict:
    """C·D·H(오늘 현재가를 0봉 종가로) — {c_ok, d_x, d_ok, h_ok, ma}. ctx가 없으면 D·H는 None."""
    out = {"c_ok": live["chg_pct"] >= C_MIN_PCT, "d_x": None, "d_ok": None, "h_ok": None, "ma": None}
    if not ctx:
        return out
    if ctx["avg3_vol"] > 0:
        x = live["vol"] / ctx["avg3_vol"]
        out["d_x"] = round(x, 2)                   # 표시용 — 판정은 반올림 전 값으로(1.499가 1.5로 통과하지 않게)
        out["d_ok"] = x >= D_MIN_X - _EPS
    closes = ctx["closes"] + [live["close"]]
    if len(closes) >= max(MA):
        ma = {n: sum(closes[-n:]) / n for n in MA}
        out["ma"] = {str(n): round(v, 2) for n, v in ma.items()}
        out["h_ok"] = ma[60] < ma[20] < ma[5]
    return out


def minute_pairs(bars: list) -> list:
    """compact 1분봉 [[hhmm, o, h, l, c, v], …](정규장) → 마지막 두 쌍의 B·G 판정 [{at, b_pct, g_x, ok, forming}].
    마지막 봉은 진행 중일 수 있다(forming) — 키움 실시간처럼 그것도 본다. 직전 완성봉 쌍도 봐서 폴링 사이에 끝난 1분을 놓치지 않는다."""
    reg = [b for b in bars or [] if REGULAR[0] <= b[0] <= REGULAR[1]]
    out = []
    for k, forming in ((len(reg) - 2, False), (len(reg) - 1, True)):
        if k < 1:
            continue
        p, c = reg[k - 1], reg[k]
        if p[4] <= 0:
            continue
        b = (c[4] / p[4] - 1) * 100
        g = (c[5] / p[5]) if p[5] > 0 else (float("inf") if c[5] > 0 else 0.0)
        out.append({"at": c[0], "b_pct": round(b, 2), "g_x": (None if g == float("inf") else round(g, 1)),
                    "ok": b >= B_MIN_PCT - _EPS and g >= G_MIN_X - _EPS, "forming": forming, "px": c[4], "vol": c[5]})
    return out


def pick_minute_targets(live: dict, checks: dict, budget: int = MINUTE_BUDGET) -> tuple[list, int]:
    """C·D를 통과한 종목(D를 못 잰 종목은 뺀다) → 거래대금 큰 순 코드 목록(최대 budget), 통과 수."""
    ok = [c for c, k in checks.items() if k["c_ok"] and k["d_ok"]]
    ok.sort(key=lambda c: -live[c]["value_eok"])
    return ok[:budget], len(ok)


def merge_hits(hits: dict, code: str, live: dict, chk: dict, pair: dict, now_hm: str) -> dict:
    """그날 쌓인 걸림 dict에 한 번 더 — 처음 걸린 시각·가격은 그대로, 횟수·마지막 값만 바꾼다. 같은 1분은 한 번만 센다."""
    h = hits.get(code)
    snap = {"chg_pct": live["chg_pct"], "b_pct": pair["b_pct"], "g_x": pair["g_x"], "d_x": chk["d_x"], "h_ok": chk["h_ok"],
            "value_eok": live["value_eok"], "px": pair["px"]}
    if h is None:
        hits[code] = {"code": code, "ticker": live["ticker"], "name": live["name"], "first_at": pair["at"], "first_px": pair["px"],
                      "first_chg": live["chg_pct"], "last_at": pair["at"], "count": 1, "minutes": [pair["at"]], "seen": now_hm, **snap}
    elif pair["at"] not in h["minutes"]:
        h["minutes"] = (h["minutes"] + [pair["at"]])[-60:]
        h.update(last_at=pair["at"], count=h["count"] + 1, seen=now_hm, **snap)
    else:
        h.update(seen=now_hm, **snap)
    return hits[code]
