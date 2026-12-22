"""v5.486 스캘핑 걸린 뒤 기록 — 걸린 종목이 10분·30분 뒤 어떻게 됐는지(순수 함수, 네트워크·파일 없음).

사용자 2026-12-22 "스캘핑 종목이 지금 계속오는중인데, 여기서 옥석을 가리는 방법은 뭐야? 경험으로 내가 만들어야되나?" → "걸린 종목마다
10분·30분 뒤 얼마나 오르고 빠졌는지 자동으로 기록" 제안에 "응". 정의·읽는 규칙은 docs/scalp_track.md에 결과를 보기 전에 고정.

그날 처음 걸린 1분(first_at)만 센다. 산 값 = 걸린 1분의 **2분 뒤** 봉 시가 — 서버 훑기 + 알림이 1~2분 걸려서 그보다 빨리는 못 산다.
표시·측정 전용 — 알림이나 검색 판정에 쓰지 않는다. 숫자(2분·±2%·구간 경계·20거래일) 전부 AI 어림값."""
from __future__ import annotations

ENTRY_DELAY_MIN = 2      # 걸린 분 + 2분 봉 시가에 산 것으로
HORIZONS = (10, 30)      # 사용자 동의한 "10분·30분"
TOUCH_PCT = 2.0          # 30분 안 +2%와 −2% 중 무엇이 먼저였나(−2% = 책 모의투자 SC 손절과 같은 값)
LAST_HM = "1519"         # 15:20부터 동시호가 — 그 전에 끝나는 구간만 잰다
COST_PCT = 0.45          # 왕복 비용 = 매수 슬리피지 0.2 + 매도 0.25(book_mock과 같은 값)
MIN_DAYS = 20            # 이 거래일 전엔 결론 없음

# (키, 이름, [(이름표, 아래, 위)]) — 아래 ≤ 값 < 위. 결과를 보기 전에 정한 구간(docs/scalp_track.md)
GROUPS = [
    ("value", "걸릴 때 거래대금", [("30억 미만", 0, 30), ("30~100억", 30, 100), ("100~300억", 100, 300), ("300억 이상", 300, 1e12)]),
    ("tmin", "걸린 시각", [("9:00~9:10", 540, 550), ("9:10~10:00", 550, 600), ("10~14시", 600, 840), ("14시 이후", 840, 1e6)]),
    ("wick", "걸린 봉 윗꼬리", [("30% 미만", 0, 30), ("30~50%", 30, 50), ("50% 이상", 50, 101)]),
    ("chg", "걸릴 때 등락률", [("+3~8%", 3, 8), ("+8~15%", 8, 15), ("+15% 이상", 15, 1e6)]),
    ("g", "1분 거래량 배수", [("2~3배", 2, 3), ("3~5배", 3, 5), ("5배 이상", 5, 1e12)]),
    ("off", "그날 고점까지", [("고점(0%)", 0, 1e-9), ("0~3%", 1e-9, 3), ("3% 이상", 3, 1e6)]),
]


def _min(hm: str) -> int:
    return int(hm[:2]) * 60 + int(hm[2:4])


def _r(v, n=2):
    return None if v is None else round(float(v), n)


def record(hit: dict, bars: list) -> dict:
    """걸린 종목 하나 + 그날 compact 1분봉 [[hhmm,o,h,l,c,v], …] → 기록 한 줄. 못 재면 why에 이유(조용히 빼지 않는다)."""
    at = hit.get("first_at") or ""
    out = {"code": hit["code"], "name": hit.get("name") or hit["code"], "at": at, "why": None}
    i = next((k for k, b in enumerate(bars) if b[0] == at), None)
    if i is None:
        return {**out, "why": "no_bar"}
    b, reg = bars[i], [x for x in bars[:i + 1] if x[0] >= "0900"]
    rng, day_high = b[2] - b[3], max(x[2] for x in reg)
    prev = bars[i - 1] if i else None
    out.update(value=_r(sum(x[4] * x[5] for x in bars[:i + 1]) / 1e8, 1), tmin=_min(at), chg=hit.get("first_chg"),
               wick=_r((b[2] - max(b[1], b[4])) / rng * 100, 1) if rng > 0 else 0.0,
               g=_r(b[5] / prev[5]) if prev and prev[5] > 0 else None, off=_r((day_high / b[4] - 1) * 100))
    t0 = _min(at) + ENTRY_DELAY_MIN
    after = [x for x in bars[i + 1:] if _min(x[0]) >= t0 and x[0] <= LAST_HM]
    if not after or _min(after[0][0]) > t0 + HORIZONS[0]:
        return {**out, "why": "no_entry"}                         # 장 끝 무렵 · 거래정지로 살 봉이 없음
    px, t_in = after[0][1], _min(after[0][0])
    out.update(entry_at=after[0][0], entry=px)
    for h in HORIZONS:
        end = t_in + h
        if end - 1 > _min(LAST_HM):
            out[f"m{h}"] = None                                   # 구간이 동시호가에 걸림
            continue
        w = [x for x in after if _min(x[0]) < end]
        out[f"m{h}"] = {"ret": _r((w[-1][4] / px - 1) * 100), "up": _r((max(x[2] for x in w) / px - 1) * 100),
                        "dn": _r((min(x[3] for x in w) / px - 1) * 100)}
    if out[f"m{HORIZONS[-1]}"] is not None:
        out["first"] = "none"
        for x in after:
            if _min(x[0]) >= t_in + HORIZONS[-1]:
                break
            if x[3] <= px * (1 - TOUCH_PCT / 100):                # 같은 1분에 둘 다면 불리한 쪽
                out["first"] = "dn"
                break
            if x[2] >= px * (1 + TOUCH_PCT / 100):
                out["first"] = "up"
                break
    return out


def _stat(rows: list) -> dict:
    a, b = [r["m10"]["ret"] for r in rows if r.get("m10")], [r for r in rows if r.get("m30")]
    r30 = [r["m30"]["ret"] for r in b]
    n = len(b)

    def pct(k):
        return round(sum(r.get("first") == k for r in b) / n * 100) if n else None
    return {"n": n, "ret10": _r(sum(a) / len(a)) if a else None, "ret30": _r(sum(r30) / n) if n else None,
            "win30": round(sum(v > COST_PCT for v in r30) / n * 100) if n else None, "up_first": pct("up"), "dn_first": pct("dn"),
            "best30": _r(sum(r["m30"]["up"] for r in b) / n) if n else None, "worst30": _r(sum(r["m30"]["dn"] for r in b) / n) if n else None}


def summary(days: dict) -> dict:
    """{날짜: {"rows": […]}} → 전체·구간별 표. 구간에 못 넣은(값 없는) 줄 수는 miss로 드러낸다."""
    rows = [r for d in days.values() for r in d["rows"]]
    ok = [r for r in rows if not r["why"] and r.get("m30")]
    why = {}
    for r in rows:
        k = r["why"] or (None if r.get("m30") else "late")
        if k:
            why[k] = why.get(k, 0) + 1
    groups = []
    for key, name, bins in GROUPS:
        cells = [{"label": lb, **_stat([r for r in ok if r.get(key) is not None and lo <= r[key] < hi])} for lb, lo, hi in bins]
        groups.append({"key": key, "name": name, "cells": cells, "miss": len(ok) - sum(c["n"] for c in cells)})
    return {"days": len(days), "min_days": MIN_DAYS, "ready": len(days) >= MIN_DAYS, "total": len(rows), "skipped": why,
            "all": _stat(ok), "groups": groups, "cost": COST_PCT, "delay": ENTRY_DELAY_MIN, "touch": TOUCH_PCT}
