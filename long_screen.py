"""v5.474 조건검색 · 장투(중장기, 국장) — 사용자 2026-12-20 책 4.4 장투(중장기) 사진(Figure 108.1~108.6, p.273~277).

책: "장투 검색기는 중장기 추세가 이제 막 전환되려고 하거나 최소 단기적으로 횡보하고 있는 자리 포착에 초점." 키움 조건식
A and C and E and F and L and G(일봉, 단순 이평):
  A 5봉전 240 < 120 < 60 (장기 정배열)           → 최근 장기 이평이 정배열로 자리 잡은 흐름(출력이 적으면 60<20<5로 바꾸기도)
  C 99봉전 120 < 240 < 500 (그때는 역배열)       → 과거엔 역배열 — 가장 기본이자 핵심
  E 0봉전 5일선·20일선이 5% 이내로 붙어 있음     → 정배열 장기선 위에서 단기 변동성이 크지 않게
  F 0봉전 60일선·120일선이 10% 이내               → E와 같은 뜻(출력이 적으면 해제 — 화면 토글)
  L 299봉 안에서 전봉 대비 거래량 500% 이상 5회↑ → 바닥에서 강한 거래량의 흔적(돈이 들어온 흔적). "500%" = 전봉의 5배로 읽음(해석)
  G 종가 1,500원 이상                              → 동전주는 장기적으로 좋지 않다
대상: 우선주·거래정지·ETF·ETN·스팩 제외(정리매매·불성실공시는 표시가 없어 못 뺀다). 일봉 검색기라 하루 한 번(KR 종가 확정 뒤).

읽는 법 정보(표시 전용 — 판정에 안 씀, 책 p.276~277):
  230일선 위/아래 · 최근 1년(250봉) 최대 거래량 봉 = 기준봉 후보(날짜·양봉·몸통이 꼬리보다 긴가·그날 230선을 넘었나·발바닥 = 시가)
  · 지금 종가가 그 발바닥 위인가. 측정 전 — 걸렸다고 오른다는 뜻이 아니다."""
from __future__ import annotations

A_MA = (240, 120, 60)       # Figure 108.1 (5봉전)
A_AGO = 5
C_MA = (120, 240, 500)      # Figure 108.2 (99봉전, 역배열)
C_AGO = 99
E_PAIR, E_PCT = (5, 20), 5.0       # Figure 108.3
F_PAIR, F_PCT = (60, 120), 10.0    # Figure 108.4
L_WINDOW, L_X, L_TIMES = 299, 5.0, 5   # Figure 108.5 — 500% = 5배(해석)
G_MIN_CLOSE = 1500          # Figure 108.6
LONG_MA = 230               # 책 p.276 이평 230선
BASE_LOOKBACK = 250         # 책 "최근 1년 사이 대비 기록적인 거래량" — 1년 = 250거래일(AI 어림)
MIN_BARS = C_AGO + max(C_MA)      # 599 — 99봉전 500일선이 있어야 C를 본다
_EPS = 1e-9


def _sma(xs: list, n: int, end: int):
    if end - n + 1 < 0:
        return None
    return sum(xs[end - n + 1:end + 1]) / n


def _near(a, b, pct) -> tuple:
    if not a or not b:
        return None, False
    d = abs(a / b - 1) * 100
    return round(d, 2), d <= pct + _EPS


def check(bars: list) -> dict | None:
    """확정 일봉 [(YYYY-MM-DD, o, h, l, c, v), …] 시간순 → 판정 + 읽는 법 정보. MIN_BARS(599)보다 짧으면 None."""
    if len(bars) < MIN_BARS:
        return None
    o = [float(b[1]) for b in bars]
    h = [float(b[2]) for b in bars]
    l = [float(b[3]) for b in bars]
    c = [float(b[4]) for b in bars]
    v = [float(b[5]) for b in bars]
    last = len(bars) - 1
    a = [_sma(c, n, last - A_AGO) for n in A_MA]
    a_ok = a[0] < a[1] < a[2]
    cc = [_sma(c, n, last - C_AGO) for n in C_MA]
    c_ok = cc[0] < cc[1] < cc[2]
    e_d, e_ok = _near(_sma(c, E_PAIR[0], last), _sma(c, E_PAIR[1], last), E_PCT)
    f_d, f_ok = _near(_sma(c, F_PAIR[0], last), _sma(c, F_PAIR[1], last), F_PCT)
    lo = max(1, last - L_WINDOW + 1)
    spikes = [i for i in range(lo, last + 1) if v[i - 1] > 0 and v[i] >= v[i - 1] * L_X - _EPS]
    l_ok = len(spikes) >= L_TIMES
    g_ok = c[last] >= G_MIN_CLOSE
    core = a_ok and c_ok and e_ok and l_ok and g_ok
    ma230 = _sma(c, LONG_MA, last)
    w0 = max(0, last - BASE_LOOKBACK + 1)
    bi = max(range(w0, last + 1), key=lambda i: (v[i], i))       # 같으면 최근 봉
    rng = h[bi] - l[bi]
    body = abs(c[bi] - o[bi])
    m230_b = _sma(c, LONG_MA, bi)
    m230_prev = _sma(c, LONG_MA, bi - 1) if bi > 0 else None
    return {"a": a_ok, "c": c_ok, "e": e_ok, "f": f_ok, "l": l_ok, "g": g_ok, "ok": core, "ok_f": core and f_ok,
            "e_pct": e_d, "f_pct": f_d, "spikes": len(spikes), "last_spike": bars[spikes[-1]][0] if spikes else None,
            "now": {"date": bars[last][0], "close": c[last], "ma230": round(ma230, 2) if ma230 else None,
                    "above_230": None if ma230 is None else c[last] > ma230,
                    "vs_base_open_pct": round((c[last] / o[bi] - 1) * 100, 1) if o[bi] > 0 else None},
            "base": {"date": bars[bi][0], "ago": last - bi, "open": o[bi], "high": h[bi], "close": c[bi], "vol": v[bi],
                     "bull": c[bi] > o[bi], "body_gt_wick": rng > 0 and body > (rng - body) + _EPS,
                     "crossed_230": (m230_b is not None and m230_prev is not None and c[bi] > m230_b and c[bi - 1] <= m230_prev)}}
