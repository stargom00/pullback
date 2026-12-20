"""v5.474 조건검색 · 스윙(단기, 국장) — 사용자 2026-12-20 "조건검색식을 홈에 만들어줘. 스캘핑단타, 스윙, 장투 세 카테고리고"
→ 스윙 사진(책 4.3 스윙(단기) · Figure 104.1~104.4, p.265~272)을 보냄.

책: "단기 스윙 타점은 일봉상 기준봉을 직접 활용한다 — 검색기는 기준봉을 찾으려는 도구." 키움 조건식 B and F and G and H(일봉):
  B 거래량 이평 배열 단순 60 < 20 < 5  → 단기적으로 거래량이 꾸준한 종목
  F 최근 5봉 이내 20봉 신고거래량 발생 → 최근 강한 거래량의 흔적(= 기준봉 후보)
  G 20봉전 종가 대비 0봉전 종가 +5% 이상 → 앞선 매물대가 없는 상황에서 기준봉이 나오면 좋다(출력이 적으면 해제 — 화면 토글)
  H 이평 이격도: 종가(1일 이평 = 일봉 자체)가 단순 5일선에 ±2% 이내 → 검색기의 핵심(종가가 5일선에 다가온 때)
대상: 우선주·거래정지·ETF·ETN 제외(정리매매는 표시가 없어 못 뺀다). 장이 안 열려도 되는 검색기라 서버는 KR 종가 확정(20:10) 뒤 하루 한 번 돈다.

기준봉 정보(표시 전용 · 책 p.267~272의 읽는 법을 화면에 붙이기 위한 값 — 판정에 안 씀):
  기준봉 = 최근 5봉 안에서 20봉 신고거래량이 난 봉 중 가장 최근 것. 머리 = 고가(1차 목표), 발바닥 = 시가(방어 진입·지지),
  몸통 절반 = (시가+종가)/2(공격 진입·손절 높이). 눌림 거래량 = 기준봉 뒤 봉들의 최대 거래량 ÷ 기준봉 거래량(책: 1/2 이하여야).
  윗꼬리 비율 = (고가 − max(시가,종가)) ÷ (고가 − 저가) — 책 Figure 106 "윗꼬리를 살짝 남기는 모호한 형태면 발바닥까지 기다린다".
  230일선 위 = 책 "기준봉이 장기 이평 230선을 돌파하면 장투(중장기) 전략" — 230봉이 없으면 None.
측정 전 — 걸렸다고 오른다는 뜻이 아니다."""
from __future__ import annotations

VMA = (5, 20, 60)          # Figure 104.1 거래량 이평 단순 5·20·60
NEW_HIGH_VOL_N = 20        # Figure 104.2 20봉 신고거래량
WITHIN = 5                 # Figure 104.2 최근 5봉 이내
G_LOOKBACK = 20            # Figure 104.3 20봉전 종가 대비
G_MIN_PCT = 5.0            # Figure 104.3 +5% 이상
MA_NEAR = 5                # Figure 104.4 장기 이평 5(단순), 단기 이평 1 = 종가
NEAR_PCT = 2.0             # Figure 104.4 2% 이내 근접(98~102%)
PULL_VOL_MAX = 0.5         # 책 p.268 "거래량은 기준봉에 붙은 수치의 최대 1/2 이하" — 표시 칩 기준
LONG_MA = 230              # 책 p.272 장기 이평 230
MIN_BARS = max(VMA[-1], NEW_HIGH_VOL_N + WITHIN, G_LOOKBACK + 1, MA_NEAR)   # 60 — 이보다 짧으면 판단 안 함
_EPS = 1e-9


def _sma(xs: list, n: int, end: int):
    """xs[end-n+1 .. end] 단순 평균(end 포함). 봉이 모자라면 None."""
    if end + 1 < n:
        return None
    s = xs[end - n + 1:end + 1]
    return sum(s) / n


def check(bars: list) -> dict | None:
    """확정 일봉 [(YYYY-MM-DD, o, h, l, c, v), …] 시간순 → 조건 판정 + 기준봉 정보. 봉이 MIN_BARS보다 적으면 None.
    반환 {b, f, g, h, ok(B·F·H), ok_g(+G), g_pct, near_pct, vma, base{…}, now{…}}."""
    if len(bars) < MIN_BARS:
        return None
    o = [float(b[1]) for b in bars]
    h = [float(b[2]) for b in bars]
    l = [float(b[3]) for b in bars]
    c = [float(b[4]) for b in bars]
    v = [float(b[5]) for b in bars]
    last = len(bars) - 1
    vm = {n: _sma(v, n, last) for n in VMA}
    b_ok = vm[60] < vm[20] < vm[5]
    # F: 최근 5봉(0~4봉전) 중 그 봉의 거래량이 그 봉까지 20봉(자기 포함) 최고인 봉
    hits = [i for i in range(last - WITHIN + 1, last + 1) if i >= NEW_HIGH_VOL_N - 1
            and v[i] > 0 and v[i] >= max(v[i - NEW_HIGH_VOL_N + 1:i + 1]) - _EPS]
    f_ok = bool(hits)
    g_pct = (c[last] / c[last - G_LOOKBACK] - 1) * 100 if c[last - G_LOOKBACK] > 0 else None
    g_ok = g_pct is not None and g_pct >= G_MIN_PCT - _EPS
    ma5 = _sma(c, MA_NEAR, last)
    near = (c[last] / ma5 - 1) * 100 if ma5 else None
    h_ok = near is not None and abs(near) <= NEAR_PCT + _EPS
    out = {"b": b_ok, "f": f_ok, "g": g_ok, "h": h_ok, "ok": b_ok and f_ok and h_ok, "ok_g": b_ok and f_ok and h_ok and g_ok,
           "g_pct": None if g_pct is None else round(g_pct, 1), "near_pct": None if near is None else round(near, 2),
           "vma": {str(n): round(x) for n, x in vm.items()}, "base": None,
           "now": {"date": bars[last][0], "close": c[last], "ma5": round(ma5, 2) if ma5 else None}}
    if hits:
        i = hits[-1]
        body_top, body_bot = max(o[i], c[i]), min(o[i], c[i])
        rng = h[i] - l[i]
        after = v[i + 1:]
        half = (o[i] + c[i]) / 2
        ma230 = _sma(c, LONG_MA, last)
        out["base"] = {"date": bars[i][0], "ago": last - i, "open": o[i], "high": h[i], "low": l[i], "close": c[i], "vol": v[i],
                       "bull": c[i] > o[i], "chg_pct": round((c[i] / c[i - 1] - 1) * 100, 1) if i > 0 and c[i - 1] > 0 else None,
                       "upper_wick": round((h[i] - body_top) / rng, 2) if rng > 0 else 0.0, "half": round(half, 2),
                       "pull_vol_x": round(max(after) / v[i], 2) if after else None,
                       "pull_ok": (max(after) <= v[i] * PULL_VOL_MAX + _EPS) if after else None}
        cl = c[last]
        out["now"].update(
            vs_head_pct=round((cl / h[i] - 1) * 100, 1),
            zone=("발바닥 아래" if cl < o[i] - _EPS else "몸통 절반 아래" if cl < half - _EPS else
                  "머리 위" if cl > h[i] + _EPS else "몸통 절반 위"),
            under_ma5=bool(ma5) and cl < ma5 - _EPS,
            above_230=None if ma230 is None else cl > ma230)
    return out
