"""일봉 돌파 연습(v5.425) — 순수 함수. 네트워크·파일 없음.

사용자 2026-12-13 "선을 넘을때 짧은 손절선으로 진입하기. 이걸 연습할래" → "일봉 연습 새로". 연습할 방식(같은 날 대화):
저항선을 **종가로** 넘기고 **다음 날 거래량이 받쳐 줄 때** 진입, 손절은 **돌파한 선 바로 밑**(짧음).

문제 = 과거 KR 일봉에서 "직전 고점대(저항)를 종가로 처음 넘은 날"이 있는 구간. 성공·실패를 고르지 않는다 — 실제 돌파가 반쯤 실패하는
그대로 섞인다. 문제는 돌파 며칠 전에서 시작해 하루씩 넘기므로, 언제 넘는지·넘은 뒤 버티는지는 화면에서 판단해야 한다.
숫자(LOOKBACK·GAP·MIN_DEPTH·창 길이)는 전부 AI 어림값 — 측정 없음. 훈련 전용, 판정·측정에 쓰지 않는다.
"""
from __future__ import annotations

import random

LOOKBACK = 60        # 저항 = 돌파일 전 LOOKBACK봉 ~ GAP봉 사이 최고가
GAP = 5              # 바로 앞 며칠은 빼야 "며칠 전에 생긴 고점"이 아니라 쌓인 고점이 된다
MIN_DEPTH = 0.08     # 그 구간 최저가가 저항보다 8% 이상 낮아야 "선 아래에서 다진 자리"
SHOW_BEFORE = 120    # 문제로 쓰려면 앞에 꼭 있어야 하는 봉 수(상장 얼마 안 된 종목도 나오게 그대로 둔다)
PRIOR_MAX = 360      # v5.524 화면에 주는 지난 봉 수의 최대 — 사용자 2026-12-26 "앞전 차트를 더 많이 보여주면 좋겠어. 2배나 3배정도?" 120의 3배. 모자라면 있는 만큼
LEAD = (3, 12)       # 돌파일보다 며칠 앞에서 시작(무작위)
AFTER = 250          # 돌파일 뒤로 넘길 수 있는 봉 수(약 1년) — 30 → 120(v5.466, 사용자 2026-12-17 "다음날 누르는게 너무 짧아") → 250(v5.531, 사용자
                     # 2026-12-28 "너무 일찍 끝나는거같은데", 연습 메모 "아직 안끝낫는데, 너무 일찍 끝나버린다"). 250은 AI 어림값. 일봉은 이미 1,900일을 받아 와서 추가 조회 없음.
MIN_HISTORY = LOOKBACK + SHOW_BEFORE


def resistance(bars: list, t: int):
    """bars[i] = [date, o, h, l, c, v]. t일의 저항(앞 LOOKBACK~GAP봉 최고가)과 그 구간 최저가."""
    win = bars[t - LOOKBACK:t - GAP]
    if len(win) < LOOKBACK - GAP:
        return None, None
    return max(b[2] for b in win), min(b[3] for b in win)


def find_breaks(bars: list) -> list:
    """저항을 종가로 처음 넘은 날 인덱스들 — 전날 종가는 저항 이하, 앞뒤로 화면에 쓸 봉이 충분한 날만."""
    out = []
    for t in range(MIN_HISTORY + LEAD[1], len(bars) - AFTER):
        r, lo = resistance(bars, t)
        if r is None or lo is None or lo > r * (1 - MIN_DEPTH):
            continue
        if bars[t][4] > r and bars[t - 1][4] <= r and all(b[4] <= r for b in bars[t - GAP:t]):
            out.append(t)
    return out


def make_problem(bars: list, t: int, rng: random.Random) -> dict:
    """화면에 줄 문제 — 날짜는 숨기고 봉 순번만. start 전 최대 PRIOR_MAX봉이 처음 보이고, 그 뒤는 하루씩."""
    start = t - rng.randint(*LEAD)
    lo = max(0, start - PRIOR_MAX)
    seg = bars[lo:t + AFTER + 1]
    r, _ = resistance(bars, t)
    return {"bars": [[round(b[1], 2), round(b[2], 2), round(b[3], 2), round(b[4], 2), int(b[5])] for b in seg],
            "start": start - lo, "break_at": t - lo, "resistance": round(r, 2),
            "first_date": bars[lo][0], "break_date": bars[t][0], "last_date": seg[-1][0]}


# ── 못 넘는 문제 · 오늘의 돌파 후보(v5.438) ─────────────────────────
# 사용자 2026-12-14 "문제는 네가 퀴즈를 내준 시점을 내가 알아야된다는거야 … 상승전 딱 그 시점을 어떻게 알수있어?" → 제안 둘(오늘의 돌파 후보 목록 ·
# 퀴즈에 안 넘는 문제 섞기)에 "둘다". 돌파 문제는 "곧 넘는다"는 걸 알고 푸는 연습이라, 저항 밑까지 왔다가 못 넘은 구간을 섞고,
# 같은 저항 정의를 오늘 봉에 돌려 "저항 바로 밑" 종목을 찾는다. NEAR·FAIL_AHEAD·FAIL_MIX는 AI 어림값(측정 없음). 훈련·표시 전용.
NEAR = 0.05          # 종가가 저항 밑 5% 안이면 "저항 바로 밑"
FAIL_AHEAD = 15      # 다가간 날부터 이만큼 지나도록 종가로 못 넘으면 "못 넘은 자리"
FAIL_MIX = 0.35      # A 문제 중 못 넘는 문제 비율
MORE_AFTER = 120     # 끝낸 뒤 "그 뒤 흐름"으로 더 보여 주는 봉 수(v5.443, AI 어림값 — 약 6개월)
MIX_B = 1 / 3        # 섞어서(x) 모드에서 B 추세 눌림 문제 비율(v5.439, AI 어림값)


def _is_near(bars: list, t: int):
    """t일 종가가 저항 밑 NEAR 안(저항 이하)이고 다진 자리면 저항, 아니면 None. 앞 GAP봉 종가도 저항 이하(아직 안 넘음)."""
    r, lo = resistance(bars, t)
    if r is None or lo is None or lo > r * (1 - MIN_DEPTH):
        return None
    c = bars[t][4]
    if not (r * (1 - NEAR) <= c <= r) or any(b[4] > r for b in bars[t - GAP:t]):
        return None
    return r


def find_fails(bars: list) -> list:
    """저항 밑 NEAR 안으로 처음 들어온 날(전날은 밖) 중, 그 뒤 FAIL_AHEAD봉 동안 종가로 그 저항을 못 넘은 날 인덱스들."""
    out = []
    for t in range(MIN_HISTORY + LEAD[1], len(bars) - AFTER):
        r = _is_near(bars, t)
        if r is None or bars[t - 1][4] >= r * (1 - NEAR):
            continue
        if all(b[4] <= r for b in bars[t + 1:t + 1 + FAIL_AHEAD]):
            out.append(t)
    return out


def near_now(bars: list):
    """오늘(마지막 확정 봉) 상태. 'broke' = 오늘 종가로 저항을 처음 넘음(find_breaks와 같은 조건) ·
    'near' = 내일을 돌파일로 봤을 때의 저항 밑 NEAR 안에서 아직 안 넘음. 아니면 None."""
    n = len(bars)
    if n < LOOKBACK + 25:
        return None
    last = bars[-1]
    avg = sum(b[5] for b in bars[-21:-1]) / 20
    base = {"close": last[4], "date": last[0], "vol_x": round(last[5] / avg, 1) if avg > 0 else None}
    t = n - 1
    r, lo = resistance(bars, t)
    if r is not None and lo <= r * (1 - MIN_DEPTH) and last[4] > r and all(b[4] <= r for b in bars[t - GAP:t]):
        return {**base, "status": "broke", "resistance": r, "gap_pct": round((r / last[4] - 1) * 100, 1), "depth_pct": round((lo / r - 1) * 100, 1)}
    win = bars[n - LOOKBACK:n - GAP]            # 내일(n)이 돌파일이라면 resistance(bars, n)이 보는 구간
    r, lo = max(b[2] for b in win), min(b[3] for b in win)
    if lo > r * (1 - MIN_DEPTH) or not (r * (1 - NEAR) <= last[4] <= r) or any(b[4] > r for b in bars[n - GAP:]):
        return None
    return {**base, "status": "near", "resistance": r, "gap_pct": round((r / last[4] - 1) * 100, 1), "depth_pct": round((lo / r - 1) * 100, 1)}


def near_board(ranked: list, dfs: dict) -> list:
    """주도 섹터 판의 섹터 목록 + 종목별 일봉 → 저항 바로 밑·오늘 넘은 종목(한 종목은 순위가 가장 높은 섹터 하나에만)."""
    out, seen = [], set()
    for b in sorted((x for x in ranked if x.get("rank")), key=lambda x: x["rank"]):
        for row in b.get("rows") or []:
            t = row.get("ticker")
            df = dfs.get(t)
            if not t or t in seen or df is None or len(df) < LOOKBACK + 25:
                continue
            d = df.tail(LOOKBACK + 30)
            k = near_now([[str(i)[:10], float(x.Open), float(x.High), float(x.Low), float(x.Close), float(x.Volume)] for i, x in d.iterrows()])
            if k:
                seen.add(t)
                out.append({"ticker": t, "name": row.get("name") or t, "sector": b["name"], "sector_rank": b["rank"], **k})
    return out


def more_after(bars: list, t: int) -> list:
    """문제가 끝난 봉(t+AFTER) 다음부터 MORE_AFTER봉 — 판을 끝낸 뒤에만 준다(날짜 없이). 자료가 모자라면 있는 만큼."""
    return [[round(b[1], 2), round(b[2], 2), round(b[3], 2), round(b[4], 2), int(b[5])] for b in bars[t + AFTER + 1:t + AFTER + 1 + MORE_AFTER]]


# ── B 추세 눌림(v5.428) ─────────────────────────────────────────
# 사용자 2026-12-14 "추세안에서 움직이는 매매(하락할때 rsi30미만일때 진입, 추세선 상단에서 매도 등)를 겸해야해" → B 연습 "응 만들어서 같이 붙여줘".
# 문제 = 오르는 추세(120일선이 20봉 전보다 높고, 최근 60봉 안에 종가가 120일선 위였던 날이 절반 이상) 안에서 일봉 RSI14가 30 아래로
# 처음 내려간 날. RSI = 고전 Wilder(첫 14개 단순평균 — 트레이딩뷰와 같은 시딩). 추세 정의·숫자는 AI 어림값, 측정 없음.
RSI_N = 14
RSI_CUT = 30.0
MA_N = 120


def rsi_wilder(closes: list, n: int = RSI_N) -> list:
    out = [None] * len(closes)
    if len(closes) <= n:
        return out
    ch = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    ag = sum(max(c, 0) for c in ch[:n]) / n
    al = sum(max(-c, 0) for c in ch[:n]) / n
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n, len(ch)):
        ag = (ag * (n - 1) + max(ch[i], 0)) / n
        al = (al * (n - 1) + max(-ch[i], 0)) / n
        out[i + 1] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def find_dips(bars: list) -> list:
    """오르는 추세 안에서 RSI가 30 아래로 처음 내려간 날 인덱스들(전날 RSI ≥ 30)."""
    c = [b[4] for b in bars]
    rsi = rsi_wilder(c)
    out = []
    for t in range(max(MIN_HISTORY + LEAD[1], MA_N + 80), len(bars) - AFTER):
        if rsi[t] is None or rsi[t - 1] is None or not (rsi[t] < RSI_CUT <= rsi[t - 1]):
            continue
        ma = lambda i: sum(c[i - MA_N + 1:i + 1]) / MA_N
        if ma(t) <= ma(t - 20):
            continue
        above = sum(1 for i in range(t - 60, t) if c[i] > ma(i))
        if above >= 30:
            out.append(t)
    return out


def make_dip_problem(bars: list, t: int, rng: random.Random) -> dict:
    start = t - rng.randint(*LEAD)
    lo = max(0, start - PRIOR_MAX)
    seg = bars[lo:t + AFTER + 1]
    return {"bars": [[round(b[1], 2), round(b[2], 2), round(b[3], 2), round(b[4], 2), int(b[5])] for b in seg],
            "start": start - lo, "break_at": t - lo, "resistance": None,
            "first_date": bars[lo][0], "break_date": bars[t][0], "last_date": seg[-1][0]}


def round_r(rec: dict):
    """저장된 판의 R을 지금 정의로(drill.html roundR과 같은 식): 판 전체 손익 ÷ 매매 한 번에 건 돈(1R)의 평균.
    v5.532 — 전엔 매매별 R을 더해 저장해서 돈은 벌었는데 R은 마이너스인 판이 있었다. 두 번 이상 산 판만 다시 계산하고, 재료가 없으면 저장값 그대로."""
    old, pct, risk = rec.get("result_r"), rec.get("result_pct"), {}
    try:
        for i, b in enumerate(rec.get("buys") or []):
            w, t = b.get("w"), b.get("t")                     # v5.515 앞 기록은 w·t가 없다 — 살 때마다 전액, 매수 하나가 매매 하나
            k = i if t is None else t
            risk[k] = risk.get(k, 0.0) + (1.0 if w is None else w) * (1 - b["stop"] / b["entry"])
    except (KeyError, TypeError, ZeroDivisionError):
        return old
    tot = sum(risk.values())
    if old is None or pct is None or len(risk) < 2 or tot <= 0:
        return old
    return round(pct / 100 / (tot / len(risk)), 2)
