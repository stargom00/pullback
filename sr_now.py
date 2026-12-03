"""v5.409 지지·저항 지금 — 확정 일봉으로 '지금' 위·아래 지지·저항 구간과 최근 돌파·이탈을 계산(순수 함수, 표시 전용).

사용자 2026-12-03 "지나간거말고 지금 현재 상태로 지지와 저항, 그리고 돌파를 알수있게" — 책(지지·저항 장, 사진 19장) 규칙을 기계로:
  ① 지지·저항은 기준봉(압도 거래량 봉)의 꼬리에서 — 윗꼬리(몸통 위~고가) = 위에서 팔린 자리, 아랫꼬리(저가~몸통 아래) = 받친 자리
  ② 선이 아니라 폭 — 10% 넘으면 '넓음'(책: 최대 10% 안팎·보통 5%) → 분봉으로 좁히라는 표시
  ③ 돌파 = 종가가 구간 위로, 거래량 ≥ 그 구간 기준봉의 절반(책 규칙 4 — 측정 docs/breakout_volume_half.md 진행 중)
  ④ 메워지지 않은 갭 = 매물 없는 구간, 갭 끝이 지지·저항
숫자 출처 — 책 원문: VOL_HALF 0.5, WIDE_PCT 10. AI(Claude) 어림값(측정·웹 근거 없음, 재검토 대상): LOOKBACK 250봉,
REF_MULT 2(20일 평균 거래량의 2배 이상 = 압도 거래량), MAX_REFS 12, RECENT 5봉, NEAR 3개, HOLD_PCT 3(돌파 뒤 유지 판정 구간 −3% = 추적 장부 NEAR_PCT).
내부 요구 봉 수: 22(20일 평균 + 비교 봉 2개). 판정·순위 어디에도 넣지 말 것.
"""
from __future__ import annotations

LOOKBACK = 250
REF_MULT = 2.0
MAX_REFS = 12
WIDE_PCT = 10.0
VOL_HALF = 0.5
RECENT = 5
NEAR = 3
HOLD_PCT = 3.0
MIN_BARS = 22


def _bars(df):
    d = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    return [(str(i.date()) if hasattr(i, "date") else str(i), float(r.Open), float(r.High), float(r.Low), float(r.Close), float(r.Volume))
            for i, r in zip(d.index, d.itertuples())]


def ref_bars(bars, end):
    """bars[:end] 안(최근 LOOKBACK봉) 기준봉 — 거래량 ≥ 직전 20봉 평균 × REF_MULT, 거래량 큰 순 MAX_REFS개."""
    lo = max(20, end - LOOKBACK)
    out = []
    for k in range(lo, end):
        avg = sum(b[5] for b in bars[k - 20:k]) / 20
        if avg > 0 and bars[k][5] >= avg * REF_MULT:
            out.append((k, bars[k][5] / avg))
    out.sort(key=lambda x: -bars[x[0]][5])
    return out[:MAX_REFS]


def zones(bars, end):
    """기준봉 꼬리 구간들 [{lo, hi, refs:[(날짜, 거래량, 배수)], vol, kind}] — 겹치면 합친다."""
    raw = []
    for k, mult in ref_bars(bars, end):
        d, o, h, l, c, v = bars[k]
        top, bot = max(o, c), min(o, c)
        if h > top:
            raw.append([top, h, [(d, v, round(mult, 1))], v, "윗꼬리"])
        if bot > l:
            raw.append([l, bot, [(d, v, round(mult, 1))], v, "아랫꼬리"])
    raw.sort(key=lambda z: z[0])
    merged = []
    for z in raw:
        if merged and z[0] <= merged[-1][1]:
            m = merged[-1]
            m[1] = max(m[1], z[1]); m[2] += z[2]; m[3] = max(m[3], z[3])
            if z[4] not in m[4]:
                m[4] = m[4] + "·" + z[4]
        else:
            merged.append(list(z))
    return [{"lo": z[0], "hi": z[1], "refs": sorted(z[2], key=lambda r: -r[1]), "vol": z[3], "kind": z[4]} for z in merged]


def gaps(bars, end):
    """메워지지 않은 갭(최근 LOOKBACK봉). 위로 뜬 갭 = 아래 지지, 아래로 뜬 갭 = 위 저항."""
    out = []
    for k in range(max(1, end - LOOKBACK), end):
        ph, pl, h, l = bars[k - 1][2], bars[k - 1][3], bars[k][2], bars[k][3]
        after = bars[k + 1:end]
        if l > ph and all(b[3] > ph for b in after):
            out.append({"lo": ph, "hi": min([l] + [b[3] for b in after]), "date": bars[k][0], "dir": "up"})
        elif h < pl and all(b[2] < pl for b in after):
            out.append({"lo": max([h] + [b[2] for b in after]), "hi": pl, "date": bars[k][0], "dir": "down"})
    return out


def _zone_row(z, close, side):
    dist = (z["lo"] / close - 1) * 100 if side == "res" else (z["hi"] / close - 1) * 100
    width = (z["hi"] / z["lo"] - 1) * 100 if z["lo"] > 0 else None
    r0 = z["refs"][0]
    return {"lo": z["lo"], "hi": z["hi"], "dist_pct": dist, "width_pct": width, "wide": width is not None and width > WIDE_PCT,
            "kind": z["kind"], "ref_date": r0[0], "ref_vol": z["vol"], "ref_mult": r0[2], "n_refs": len(z["refs"])}


def events(bars):
    """최근 RECENT봉 안 돌파(전날 종가 ≤ 구간 위끝 < 종가)·이탈(전날 종가 ≥ 구간 아래끝 > 종가) — 그 봉 이전 기준봉으로 만든 구간 기준.
    한 봉에서 방향마다 하나만(거래량 가장 큰 구간)."""
    n = len(bars)
    out = []
    for k in range(max(MIN_BARS, n - RECENT), n):
        pc, c, v = bars[k - 1][4], bars[k][4], bars[k][5]
        best = {}                       # 한 봉이 여러 구간을 넘으면 거래량 가장 큰(매물 가장 많은) 구간 하나만 — 같으면 더 먼 구간
        for z in zones(bars, k):
            if pc <= z["hi"] < c:
                kind = "돌파"
            elif pc >= z["lo"] > c:
                kind = "이탈"
            else:
                continue
            key = (z["vol"], z["hi"] if kind == "돌파" else -z["lo"])
            if kind not in best or key > best[kind][0]:
                best[kind] = (key, z)
        for kind, (_, z) in best.items():
            ratio = v / z["vol"] if z["vol"] > 0 else None
            after = [b[4] for b in bars[k + 1:]]
            if kind == "돌파":
                holding = all(x >= z["hi"] * (1 - HOLD_PCT / 100) for x in after)
            else:
                holding = all(x <= z["lo"] * (1 + HOLD_PCT / 100) for x in after)
            out.append({"date": bars[k][0], "kind": kind, "lo": z["lo"], "hi": z["hi"], "ref_date": z["refs"][0][0],
                        "ratio": ratio, "vol_ok": ratio is not None and ratio >= VOL_HALF, "days_ago": n - 1 - k,
                        "holding": holding})
    out.sort(key=lambda e: (e["days_ago"], e["kind"]))
    return out


def analyze(df) -> dict:
    """df = 확정 일봉(정제 끝). 지금(마지막 봉) 기준 위 저항 NEAR개·아래 지지 NEAR개·걸친 구간·갭·최근 돌파/이탈."""
    bars = _bars(df) if df is not None else []
    if len(bars) < MIN_BARS:
        return {"error": f"일봉 {len(bars)}개 — {MIN_BARS}개 미만이라 계산하지 않아"}
    n, close = len(bars), bars[-1][4]
    zs = zones(bars, n)
    res = sorted([z for z in zs if z["lo"] > close], key=lambda z: z["lo"])[:NEAR]
    sup = sorted([z for z in zs if z["hi"] < close], key=lambda z: -z["hi"])[:NEAR]
    inside = [z for z in zs if z["lo"] <= close <= z["hi"]]
    gs = gaps(bars, n)
    return {"date": bars[-1][0], "close": close,
            "resistance": [_zone_row(z, close, "res") for z in res],
            "support": [_zone_row(z, close, "sup") for z in sup],
            "inside": [_zone_row(z, close, "res") for z in inside],
            "gaps_above": sorted([g for g in gs if g["lo"] > close], key=lambda g: g["lo"])[:2],
            "gaps_below": sorted([g for g in gs if g["hi"] < close], key=lambda g: -g["hi"])[:2],
            "events": events(bars),
            "params": {"lookback": LOOKBACK, "ref_mult": REF_MULT, "vol_half": VOL_HALF, "wide_pct": WIDE_PCT, "recent": RECENT}}
