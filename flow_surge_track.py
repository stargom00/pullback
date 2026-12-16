"""v5.456 수급 터진 종목 — 터진 뒤를 추적 + 선물옵션 만기일 표시.
사용자 2026-12-16 ("선물옵션 만기일 12-10엔 67건이 떴어…"를 가리키며) "이건 따로 알림을 붙여줘. 선물옵션 만기일이라는걸알려줘."
            ("7배·30억은 내 어림값이고 터진 뒤 실제로 올랐는지는 잰 적 없어"를 가리키며) "이걸 추적해"

추적(정의는 결과를 보기 전에 docs/flow_surge_forward_track.md에 고정 — 앞으로 쌓이는 기록, 결론은 거기 적은 표본 수 전엔 내지 않는다):
  사건 = flow_surge.board의 한 줄(그날 · 종목 · 투자자). 기준가 = 사건일 종가(naver trend closePrice — 수정주가 아님: 증자·분할이 끼면 틀어진다).
  dN = 사건일에서 N거래일 뒤 종가 ÷ 기준가 − 1 (N = 5·10).  bN = 같은 두 날짜를 가진 범위 안 모든 종목의 같은 값 가운데 값(시장).  xN = dN − bN.
  naver trend가 20거래일뿐이라, 서버가 오래 꺼져 사건일이 창 밖으로 밀리면 그 값은 영영 못 채운다(lost).
만기일: 코스피200 옵션 = 매월 두 번째 목요일, 3·6·9·12월은 선물과 겹치는 동시만기. 휴장이면 직전 거래일. 순수 함수(거래일 판정은 인자로 받는다).
"""
from __future__ import annotations

import statistics
from datetime import date, timedelta

import flow_surge as fs

HORIZONS = (5, 10)
KEEP_EVENTS = 5000
REGISTERED_ON = "2026-12-15"   # 이 날까지의 사건은 정의를 정할 때 이미 결과 일부(5일 뒤 35건)를 본 것 — 판정 묶음(first_fwd)에서 뺀다
REVIEW_MIN = 100          # 첫날 사건(만기일 제외)이 이만큼 쌓이기 전엔 결론을 내지 않는다(AI 어림값)


def expiry_kind(day: str, is_trading_day) -> "str | None":
    """day(YYYY-MM-DD)가 옵션 만기일이면 '선물옵션 동시만기일'(3·6·9·12월) 또는 '옵션 만기일', 아니면 None."""
    y, m, _d = (int(x) for x in day.split("-"))
    first = date(y, m, 1)
    thu = first + timedelta(days=(3 - first.weekday()) % 7 + 7)          # 두 번째 목요일
    for _ in range(10):
        if is_trading_day(thu.isoformat()):
            break
        thu -= timedelta(days=1)
    if thu.isoformat() != day:
        return None
    return "선물옵션 동시만기일" if m in (3, 6, 9, 12) else "옵션 만기일"


def _key(e):
    return f"{e['day']}|{e['ticker']}|{e['who']}"


def window_days(flows: dict) -> list:
    """범위 안 종목들의 줄에서 가장 흔한 날짜 열(오름차순) — 거래정지 종목의 빠진 날에 흔들리지 않게 가장 긴 것을 쓴다."""
    best = max((rows for rows in flows.values() if rows), key=len, default=[])
    return [r["date"] for r in best]


def new_events(flows: dict, names: dict, days: list, is_trading_day, have: set) -> list:
    """days(판단할 날들)의 터진 종목을 사건으로 — 이미 있는 것(have = 키 집합)은 빼고. 지난날은 그날까지로 자른 줄로 다시 판정한다(그날 본 것과 같게)."""
    out = []
    for d in days:
        cut = {t: [r for r in rows if r["date"] <= d] for t, rows in flows.items() if rows}
        for x in fs.board(cut, names, d):
            for who, ko, eok, mult in [(x["who"], x["who_ko"], x["eok"], x["mult"])] + \
                                      ([(k, o["who_ko"], o["eok"], o["mult"]) for k, o in [(next(w for w, n in fs.WHO if n == x["other"]["who_ko"]), x["other"])]] if x.get("other") else []):
                e = {"day": d, "ticker": x["ticker"], "name": x["name"], "who": who, "who_ko": ko, "eok": eok, "mult": mult,
                     "nth": x["nth"] if who == x["who"] else None, "close": x["close"], "expiry": expiry_kind(d, is_trading_day)}
                if _key(e) not in have:
                    out.append(e)
    return out


def _ret(rows: list, d0: str, n: int):
    """rows에서 d0 뒤 n번째 줄의 (날짜, 종가 ÷ d0 종가 − 1). d0가 없거나 아직 n줄이 안 지났으면 None."""
    i = next((k for k, r in enumerate(rows) if r["date"] == d0), None)
    if i is None or i + n >= len(rows) or not rows[i]["close"]:
        return None
    return rows[i + n]["date"], rows[i + n]["close"] / rows[i]["close"] - 1


def fill(events: list, flows: dict) -> int:
    """아직 비어 있는 dN·bN·xN을 채운다(제자리 수정). 반환 = 이번에 채운 칸 수. 사건일이 창 밖이면 lost = True."""
    base_cache, n_filled = {}, 0
    days = window_days(flows)
    for e in events:
        rows = flows.get(e["ticker"]) or []
        for n in HORIZONS:
            if e.get(f"d{n}") is not None:
                continue
            got = _ret(rows, e["day"], n)
            if not got:
                if days and e["day"] < days[0]:
                    e["lost"] = True
                continue
            d1, r = got
            if (e["day"], d1) not in base_cache:
                vals = []
                for rr in flows.values():
                    a = next((x for x in rr or [] if x["date"] == e["day"]), None)
                    b = next((x for x in rr or [] if x["date"] == d1), None)
                    if a and b and a["close"]:
                        vals.append(b["close"] / a["close"] - 1)
                base_cache[(e["day"], d1)] = (statistics.median(vals), len(vals)) if len(vals) >= 30 else (None, len(vals))
            b, nb = base_cache[(e["day"], d1)]
            if b is None:
                continue                                  # 시장 값을 낼 종목이 모자라면 채우지 않는다(다음에 다시)
            e[f"d{n}"], e[f"b{n}"], e[f"x{n}"], e[f"date{n}"] = round(r * 100, 2), round(b * 100, 2), round((r - b) * 100, 2), d1
            n_filled += 1
    return n_filled


def _stat(es: list, n: int) -> dict:
    xs = [e[f"x{n}"] for e in es if e.get(f"x{n}") is not None]
    ds = [e[f"d{n}"] for e in es if e.get(f"d{n}") is not None]
    return {"n": len(xs), "x_med": round(statistics.median(xs), 2) if xs else None, "d_med": round(statistics.median(ds), 2) if ds else None,
            "x_pos_pct": round(100 * sum(x > 0 for x in xs) / len(xs), 1) if xs else None}


def summary(events: list) -> dict:
    """묶음별 결과 — first_fwd(등록 뒤의 첫날, 만기일 제외)가 판정 묶음, first는 등록 전에 본 것까지 합친 참고. xN = 시장(범위 가운데 값) 대비 초과 수익 %p."""
    groups = {"first_fwd": [e for e in events if e.get("nth") == 1 and not e.get("expiry") and e["day"] > REGISTERED_ON],
              "first": [e for e in events if e.get("nth") == 1 and not e.get("expiry")],
              "more": [e for e in events if (e.get("nth") or 0) > 1 and not e.get("expiry")],
              "expiry": [e for e in events if e.get("expiry")],
              "first_organ": [e for e in events if e.get("nth") == 1 and not e.get("expiry") and e["who"] == "organ"],
              "first_foreign": [e for e in events if e.get("nth") == 1 and not e.get("expiry") and e["who"] == "foreign"]}
    out = {k: {"events": len(v), **{str(n): _stat(v, n) for n in HORIZONS}} for k, v in groups.items()}
    out["review_min"] = REVIEW_MIN
    out["registered_on"] = REGISTERED_ON
    out["ready"] = out["first_fwd"]["10"]["n"] >= REVIEW_MIN
    return out


def sync(stored: list, flows: dict, names: dict, day: str, is_trading_day) -> tuple:
    """판을 만들 때 한 번 — 창 안에서 판단할 수 있는 날들의 사건을 더하고(처음 돌 땐 최근 10거래일이 한꺼번에 들어온다) 결과를 채운다.
    반환 (events, 새 사건 수, 채운 칸 수). day보다 뒤의 줄은 쓰지 않는다."""
    flows = {t: [r for r in rows if r["date"] <= day] for t, rows in flows.items() if rows}
    days = [d for d in window_days(flows)[fs.MIN_BASE:] if d <= day]
    events = list(stored)
    add = new_events(flows, names, days, is_trading_day, {_key(e) for e in events})
    events += add
    n = fill(events, flows)
    events.sort(key=lambda e: (e["day"], e["ticker"], e["who"]))
    return events[-KEEP_EVENTS:], len(add), n
