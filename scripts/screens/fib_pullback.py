"""v5.460 눌림 추적 — 급등(20거래일 안 +50% · 거래대금 3배) 뒤 눌림이 지금 어디까지 왔는지.
사용자 2026-12-16 (측정 결과를 보고 내가 낸 안 "대장이 꼭지에서 25% 이상 되돌리면 눌림 시작 · 0.382·0.5·0.618에 종가가 닿을 때마다 한 줄 ·
시작점을 깨면 무효"에) "만들자."

사건·꼭지·눌림 정의는 측정 스크립트(scripts/measurements/2026-12-16_theme_fib_pullback.py — docs/theme_fib_pullback.md 사전등록)의
함수를 **그대로 불러 쓴다**(사본 없음). 여기는 "마지막 봉에서 무슨 일이 있었나"만 뽑는다.
AGAIN = 첫 눌림이 닿은 날 뒤 전고점을 다시 넘은 비율 %(2018~2026-12, 꼭지 때 추정 시총 1,000억 이상 2,112건 — docs/evidence_gate.md). 상장폐지 종목은 여전히 빠져 있다.
표시·알림 전용 — 0.5·0.618에서 멈춘다는 증거는 없었다(H1 기각). 깊이를 알려 줄 뿐 매수 신호가 아니다.
"""
import importlib.util
import os

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("theme_fib_measure", os.path.join(os.path.dirname(_HERE), "measurements", "2026-12-16_theme_fib_pullback.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

LEVELS = (0.382, 0.5, 0.618)
AGAIN = {0.382: 51.6, 0.5: 41.3, 0.618: 31.2}      # v5.502 scripts/measurements/2026-12-25_touch_all_listed.json "cap_then_1000"(옛 62.7·52.8·41.7은 지금 큰 회사만 본 값)
NEED_BARS = M.BASE + M.LOOK + 2                    # 사건 하나를 찾는 데 필요한 최소 봉 수(평소 60 + 상승 20 + 여유)
EOK = 1e8


def state(df) -> "dict | None":
    """일봉 df(Close·Volume, 확정 봉까지) → 마지막 사건이 아직 살아 있거나 오늘 끝났으면 그 상태, 아니면 None.
    stage: '상승'(꼭지 미확정 — 다시 간 뒤) · '눌림' · '무효'(오늘 시작점 아래 종가) .
    today: 마지막 봉에서 일어난 일 — 'start'(25% 되돌림으로 눌림 시작) · 0.382/0.5/0.618(그 깊이에 처음 종가로 닿음) · 'again'(전고점 돌파) · 'broke'."""
    if df is None or len(df) < NEED_BARS:
        return None
    d = df[["Close", "Volume"]].dropna()
    c, v = d["Close"].to_numpy(dtype=float), d["Volume"].to_numpy(dtype=float)
    n = len(c)
    evs = M.events(c, v)
    if not evs or evs[-1]["end"] != n - 1:
        return None
    legs = evs[-1]["legs"]
    cur = legs[-1]
    pb = cur if cur.get("out") != "peak_open" else (legs[-2] if len(legs) > 1 else None)   # 가장 최근에 눌림이 있었던 상승
    if pb is None:
        return None
    no = legs.index(pb) + 1
    s, p = pb["start"], pb["peak"]
    S, P = float(c[s]), float(c[p])
    span = P - S
    today = []
    if pb.get("conf") == n - 1:
        today.append("start")
    for L in LEVELS:
        t = pb["touches"].get(str(L))
        if t and t["i"] == n - 1 and not t.get("skip"):
            today.append(L)
    if pb["out"] in ("again", "broke") and pb["end"] == n - 1:
        today.append(pb["out"])
    if pb["out"] == "again" and pb["end"] != n - 1:
        return None                                   # 이미 다시 가서 새 상승 중 — 새 눌림이 확정될 때까지 알릴 게 없다
    val = c * v
    rise = float(val[s + 1:p + 1].mean()) if p > s else None
    since = float(val[p + 1:].mean()) if n - 1 > p else None
    date = lambda i: d.index[i].strftime("%Y-%m-%d")
    wave = wave_money(val, legs, no)
    return {"stage": {"open": "눌림", "broke": "무효", "again": "다시 감"}[pb["out"]], "leg": no, "today": today,
            "start": S, "start_date": date(s), "peak": P, "peak_date": date(p), "gain_pct": round((P / S - 1) * 100, 1),
            "close": float(c[-1]), "depth": round((P - float(c[-1])) / span, 3), "deepest": round(pb["depth"], 3),
            "days": n - 1 - p, "levels": {str(L): round(P - L * span) for L in LEVELS},
            "touched": [L for L in LEVELS if str(L) in pb["touches"] and not pb["touches"][str(L)].get("skip")],
            "vol_keep_pct": round(since / rise * 100) if rise and since is not None else None,
            "value_eok": round(rise / EOK) if rise else None, **wave}


def wave_money(val, legs, no) -> dict:
    """v5.461 파동끼리 거래대금 비교(플스포 15강 차트 주석 "2파동 > 1파동 거래대금" · "거래대금은 앞전 파동보다 증가").
    사용자 2026-12-16 "붙여줘." 한 파동 = 측정이 정의한 상승 하나(시작 다음 날~꼭지), 그 안에서 하루 거래대금(종가×거래량, 근사)이
    가장 컸던 날끼리 비교한다 — 강의 그림이 봉 꼭대기끼리 선을 이은 모양이라 '가장 큰 날'로 잡았다(AI 판단).
    wave_prev_pct = 이번 파동 최대 ÷ 바로 앞 파동 최대 × 100 (첫 파동은 None). 100 미만 = 앞 파동보다 돈이 줄었다. 표시 전용 · 측정 전."""
    def top(leg):
        a, b = leg["start"] + 1, leg["peak"] + 1
        return float(val[a:b].max()) if b > a else None
    cur = top(legs[no - 1])
    prev = top(legs[no - 2]) if no >= 2 else None
    return {"wave_top_eok": round(cur / EOK) if cur else None,
            "wave_prev_pct": round(cur / prev * 100) if cur and prev else None}


def board(dfs: dict, names: dict) -> list:
    """{ticker: df} → 살아 있는 눌림 목록. 오늘 일이 있는 종목이 앞, 그 안에선 상승 때 하루 평균 거래대금 큰 순."""
    out = []
    for t, df in dfs.items():
        st = state(df)
        if st:
            out.append({"ticker": t, "name": names.get(t) or t, **st})
    return sorted(out, key=lambda x: (not x["today"], -(x["value_eok"] or 0)))
