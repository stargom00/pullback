"""v5.501 오늘 돈이 몰린 곳 — 거래대금 상위 30을 섹터로 묶고, 누가 먼저 움직였는지·다음 3거래일을 따라간다(순수 함수, 네트워크·파일 없음).

사용자 2026-12-24 스레드 글(goldbulls_investor · s_siik04) 캡처를 보내며 "관련내용 정리해서 업데이트하고, 현재 정보와 비교한 뒤 더 나은 방법을 찾아".
글의 방법: 거래대금 상위 30 중 오른 종목을 섹터로 묶기 → 종목 수·거래대금 큰 섹터 → 그 안 거래대금 상위 3종목 분봉을 나란히(누가 먼저 ·
나머지는 언제 · 고점에서 같이 밀렸나) → 상승 이유와 종가 기록 → 3거래일 거래대금 추적. 대형주는 늘 상위라 "논외"로 본다고 함.
더한 것(Claude): 대형주를 사람이 빼는 대신 **평소(앞 20거래일 평균)보다 더 들어온 돈**으로 섹터를 줄 세운다. 글의 순서(종목 수 → 금액)도 같이 남겨 비교한다.
20거래일·3배·+3%·절반 도달·30분은 전부 Claude 어림값. 표시 전용 · 측정 전(docs/top30_track.md)."""
from __future__ import annotations

import re

TOP = 30
USUAL_N, USUAL_MIN = 20, 5
SOLO_X = 3.0            # 혼자 튄 종목: 평소의 이 배수 이상
MOVE_MIN = 3.0          # 장중 최고 상승이 이보다 작으면 "먼저 움직임"을 안 따진다(%)
FADE_MIN = 30           # 먼저 움직인 종목의 고점 뒤 몇 분을 보나
N_SECTOR, N_STOCK, FOLLOW = 3, 3, 3
KEEP_DAYS = 120


def usual(series: list, day: str) -> "float | None":
    """series = [(날짜, 종가, 거래대금 억)] 오래된 순 → day **전** 20거래일 평균. 5일이 안 되면 None(신규상장)."""
    v = [x[2] for x in series if x[0] < day and x[2] > 0][-USUAL_N:]
    return sum(v) / len(v) if len(v) >= USUAL_MIN else None


def pick(rows: list, day: str) -> list:
    """그날 시세 줄 → 거래대금 상위 30(ETF·우선주 제외)."""
    s = [r for r in rows if r.get("is_stock") and r.get("date") == day and str(r["code"]).endswith("0")]
    s.sort(key=lambda r: -(r["value_mil"] or 0))
    return [{"rank": i, "code": r["code"], "ticker": r["ticker"], "name": r["name"], "chg": r["chg_pct"], "close": r["close"],
             "value": r["value_mil"] / 100} for i, r in enumerate(s[:TOP], 1)]


def sectors(rows: list) -> dict:
    """rows = pick 줄 + usual·themes → {by_extra, by_size, solo, fresh}. 오른 종목만 묶는다. 한 종목이 여러 섹터에 들 수 있다."""
    up = [r for r in rows if (r["chg"] or 0) > 0]
    g: dict = {}
    for r in up:
        for t in r.get("themes") or []:
            g.setdefault(t, []).append(r)
    out = []
    for name, ms in g.items():
        hot = [m for m in ms if m["usual"] and m["value"] > m["usual"]]
        out.append({"name": name, "n": len(ms), "value": sum(m["value"] for m in ms), "n_hot": len(hot),
                    "extra": sum(m["value"] - m["usual"] for m in hot),
                    "members": [m["code"] for m in sorted(ms, key=lambda m: -m["value"])],
                    "top": [m["code"] for m in sorted(hot, key=lambda m: -m["value"])[:N_STOCK]],
                    "size_top": [m["code"] for m in sorted(ms, key=lambda m: -m["value"])[:N_STOCK]]})
    ex = sorted([s for s in out if s["n_hot"] >= 2], key=lambda s: -s["extra"])
    grouped = {c for s in ex for c in s["members"]}
    return {"by_extra": ex, "by_size": sorted([s for s in out if s["n"] >= 2], key=lambda s: (-s["n"], -s["value"])),
            "solo": [r["code"] for r in up if r["usual"] and r["value"] >= SOLO_X * r["usual"] and r["code"] not in grouped],
            "fresh": [r["code"] for r in rows if r["usual"] is None]}


def _mins(hm: str) -> int:
    return int(hm[:2]) * 60 + int(hm[2:])


def move(bars: list, prev: "float | None") -> "dict | None":
    """정규장 1분봉 [[hhmm, o, h, l, c, v]] → 그날 최고 상승폭의 절반에 처음 닿은 시각(half), 고점 시각, 고점→마지막 종가 %.
    시가부터 절반을 넘었으면 gap=True. 최고 상승이 +3%가 안 되면 half None."""
    if not bars or not prev:
        return None
    hi = max(b[2] for b in bars)
    pk = next(b[0] for b in bars if b[2] == hi)
    gain = (hi / prev - 1) * 100
    out = {"gain": gain, "peak": pk, "fade": (bars[-1][4] / hi - 1) * 100, "half": None, "gap": False}
    if gain >= MOVE_MIN:
        line = prev * (1 + gain / 200)
        out["half"] = next(b[0] for b in bars if b[2] >= line)
        out["gap"] = bars[0][1] >= line
    return out


def sync(codes: list, bars: dict, prev: dict) -> dict:
    """나란히 비교 — {first, order:[{code, half, gap, lag, peak, gain, fade, after}]}. after = 먼저 움직인 종목의 고점 뒤 30분 등락 %.
    같은 분에 닿은 종목이 둘 이상이면 first는 None(누가 먼저인지 1분봉으로는 못 가린다)."""
    mv = {c: move(bars.get(c), prev.get(c)) for c in codes}
    ok = sorted([c for c in codes if mv[c] and mv[c]["half"]], key=lambda c: mv[c]["half"])
    first = ok[0] if ok and (len(ok) == 1 or mv[ok[0]]["half"] < mv[ok[1]]["half"]) else None
    lead = first or (ok[0] if ok else None)
    t0 = _mins(mv[lead]["peak"]) if lead else None
    rows = []
    for c in ok + [c for c in codes if c not in ok]:
        m, after = mv[c], None
        if m and t0 is not None and _mins(bars[c][-1][0]) >= t0 + FADE_MIN:
            a = [b for b in bars[c] if _mins(b[0]) <= t0]
            z = [b for b in bars[c] if _mins(b[0]) <= t0 + FADE_MIN]
            after = (z[-1][4] / a[-1][4] - 1) * 100 if a else None
        rows.append({"code": c, **(m or {}), "miss": m is None, "after": after,
                     "lag": _mins(m["half"]) - _mins(mv[lead]["half"]) if m and m["half"] else None})
    return {"first": first, "peak": mv[lead]["peak"] if lead else None, "order": rows}


def follow(series: list, day: str, through: str) -> "dict | None":
    """다음 3거래일 — {value0, close0, days:[{d, keep(그날 대비 거래대금 %), chg(그날 종가 대비 %)}]}. through까지 확정된 봉만."""
    base = next((x for x in series if x[0] == day), None)
    if not base or not base[1] or not base[2]:
        return None
    nx = [x for x in series if day < x[0] <= through][:FOLLOW]
    return {"days": [{"d": d, "keep": v / base[2] * 100, "chg": (c / base[1] - 1) * 100} for d, c, v in nx]}


def _median(v: list) -> "float | None":
    s = sorted(v)
    n = len(s)
    return None if not n else s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def compare(days: dict, first_day: str) -> dict:
    """글의 순서(종목 수 → 금액) 1위 섹터 vs 평소보다 순서 1위 섹터 — 대표 3종목의 3거래일 뒤 수익률 가운데 값을 날마다 견준다.
    두 순서의 1위가 같은 날은 same으로만 센다."""
    pairs, same = [], 0
    for d in sorted(days):
        r = days[d]
        if d < first_day or not r.get("final") or not r["sec"]["by_extra"] or not r["sec"]["by_size"]:
            continue
        a, b = r["sec"]["by_size"][0], r["sec"]["by_extra"][0]
        if a["name"] == b["name"]:
            same += 1
            continue
        fw = r.get("follow") or {}

        def m(codes):
            v = [fw[c]["days"][FOLLOW - 1]["chg"] for c in codes if fw.get(c) and len(fw[c]["days"]) >= FOLLOW]
            return _median(v) if len(v) == len(codes) else None
        x, y = m(a["size_top"]), m(b["top"])
        if x is not None and y is not None:
            pairs.append({"day": d, "size": x, "extra": y})
    return {"n": len(pairs), "same": same, "size": _median([p["size"] for p in pairs]), "extra": _median([p["extra"] for p in pairs]),
            "extra_better": sum(p["extra"] > p["size"] for p in pairs), "first_day": first_day}


_WHY = re.compile(r"강세|급등|상승|상한가|신고가|폭등|질주|껑충|불기둥|뛰|치솟|들썩|↑")
_MARKET = re.compile(r"코스피|코스닥|시황|검색 종목")


def news(rows: list, name: str, day: str) -> "dict | None":
    """그날 기사 중 제목에 종목 이름과 오름을 말하는 낱말이 함께 든 가장 이른 것. 없으면 None — 엉뚱한 기사를 이유로 붙이지 않는다
    (2026-12-24 현대차에 "제주형 모빌리티" 기사가 붙던 것을 배포 전에 고침). 낱말 목록은 Claude가 고른 것."""
    d = day.replace("-", "")
    c = [r for r in rows or [] if str(r.get("datetime") or "").replace("-", "").startswith(d) and name in (r.get("title") or "")
         and _WHY.search(r["title"]) and not _MARKET.search(r["title"])]
    return min(c, key=lambda r: r["datetime"]) if c else None
