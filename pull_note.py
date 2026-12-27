"""v5.526 눌림 판단 — 📐 섹터 눌림 알림 종목에 "살 만함 / 아님"과 이유 한 줄을 적고, 5·20거래일째 결과와 견준다(순수 함수, 네트워크·파일 없음).
사용자 2026-12-26 "일단 그냥 보내줘. 내가 보고 판단할께. 시간을 더 쌓아야할것 같아" → 12-27 텔레그램에서 바로 쓰기에 "응 그리고 홈에도 페이지를 만들까? 어차피 기록을 할거고 결과를 받을거잖아".

- 사건 = 섹터 달력의 그날 확정 종가 눌림(0.382·0.5·0.618). 서버가 그날 적은 것만 — 되짚어 채운 날(back)은 빈 날로 둔다.
- 판단은 더하기만 한다. 고치고 싶으면 새로 적고, 닿은 날 09:00 ~ 다음 거래일 09:00 사이의 마지막 판단 하나만 그 사건에 붙는다.
- 결과 정의는 docs/sector_pull_forward.md(등록 2026-12-26) 그대로 — 숫자를 바꾸면 새로 등록한다. 측정 스크립트도 outcome을 여기서 가져간다.
표시·기록 전용. 과거 검증은 기각 3/3(docs/sector_signal_fib.md) — 매수 신호가 아니다."""
from __future__ import annotations

from datetime import datetime, timedelta

FIRST, BUY, SELL, HORIZONS, NEED, NEED_V = "2026-12-28", 0.002, 0.0045, (5, 20), 100, 30
VERDICTS = {"buy": "살 만함", "no": "아님"}
CUT = "09:00"
WHY_MAX = 300


def outcome(o: dict, c: dict, day: str, n: int) -> "tuple | None":
    """닿은 날 다음 봉 시가 매수 → 산 날을 1일째로 센 n일째 종가. (매수일, 매도일, 수익률 %) 또는 아직이면 None."""
    ds = [d for d in sorted(o) if d > day]
    if len(ds) < n:
        return None
    return ds[0], ds[n - 1], (c[ds[n - 1]] * (1 - SELL) / (o[ds[0]] * (1 + BUY)) - 1) * 100


def fill(e: dict, o: dict, c: dict, ko: dict, kc: dict) -> bool:
    """사건에 d5·d20을 채운다(이미 있으면 그대로). 바뀌었으면 True."""
    hit = False
    for n in HORIZONS:
        r = None if f"d{n}" in e else outcome(o, c, e["day"], n)
        if r and r[0] in ko and r[1] in kc:
            k = (kc[r[1]] / ko[r[0]] - 1) * 100
            e[f"d{n}"] = {"buy": r[0], "sell": r[1], "ret": round(r[2], 2), "kodex": round(k, 2), "ex": round(r[2] - k, 2)}
            hit = True
    return hit


def new_events(days: dict, done: list) -> "tuple[list, list]":
    """섹터 달력 {날짜: 기록} → (새로 본 날, 그날 사건들). FIRST 앞·이미 본 날·pull이 아직 없는 날은 건너뛴다."""
    seen, out = [], []
    for d in sorted(days):
        if d < FIRST or d in done or ("pull" not in days[d] and not days[d].get("back")):
            continue
        seen.append(d)
        if not days[d].get("back"):
            out += [{"day": d, "t": e["t"], "n": e["n"], "sector": e["sector"], "start": e.get("start"), "lv": e["ev"]}
                    for e in days[d]["pull"] if isinstance(e["ev"], (int, float))]
    return seen, out


def clean(b: dict) -> "tuple[dict | None, str | None]":
    v = b.get("verdict")
    if v not in VERDICTS:
        return None, "살 만함인지 아님인지 골라 줘"
    return {"verdict": v, "why": " ".join(str(b.get("why") or "").split())[:WHY_MAX], "src": "bot" if b.get("src") == "bot" else "web"}, None


def is_repeat(notes: list, new: dict) -> bool:
    """같은 종목·판단·이유가 60초 안에 또 오면 두 번 눌린 것."""
    return any(x["code"] == new["code"] and x["verdict"] == new["verdict"] and x["why"] == new["why"]
               and 0 <= (datetime.fromisoformat(new["at"]) - datetime.fromisoformat(x["at"])).total_seconds() < 60 for x in notes[-20:])


def cutoff(day: str, is_trading) -> str:
    """판단이 세어지는 마지막 시각(이 시각부터 늦음) — 다음 거래일 09:00."""
    d = datetime.strptime(day, "%Y-%m-%d")
    for _ in range(20):
        d += timedelta(days=1)
        if is_trading(d.strftime("%Y-%m-%d")):
            return f"{d:%Y-%m-%d}T{CUT}"
    raise ValueError(f"20일 안에 거래일이 없음: {day}")


def attach(events: list, notes: list, is_trading) -> "tuple[list, list]":
    """→ (사건 + note, 어느 사건에도 안 붙은 판단 + late). at은 KST ISO라 글자로 견준다."""
    used, rows = set(), []
    for e in events:
        code, end = e["t"].split(".")[0], cutoff(e["day"], is_trading)
        mine = [i for i, x in enumerate(notes) if x["code"] == code and f"{e['day']}T{CUT}" <= x["at"] < end]
        used.update(mine)
        last = max(mine, key=lambda i: notes[i]["at"], default=None)
        rows.append({**e, "until": end, "note": None if last is None else {k: notes[last][k] for k in ("verdict", "why", "at", "src")}})
    codes = {}
    for e in events:
        codes.setdefault(e["t"].split(".")[0], []).append(e["day"])
    rest = [{**x, "late": any(d <= x["at"][:10] for d in codes.get(x["code"], []))} for i, x in enumerate(notes) if i not in used]
    return rows, rest


def stats(rows: list) -> dict:
    def s(v):
        k = len(v)
        return {"n": k, "ret": round(sum(x["ret"] for x in v) / k, 2) if k else None, "ex": round(sum(x["ex"] for x in v) / k, 2) if k else None,
                "up": sum(x["ret"] > 0 for x in v)}
    out = {"events": len(rows), "judged": sum(bool(r["note"]) for r in rows), "need": NEED, "need_v": NEED_V}
    for n in HORIZONS:
        g = [r for r in rows if f"d{n}" in r]
        out[f"d{n}"] = {"all": s([r[f"d{n}"] for r in g]), **{v: s([r[f"d{n}"] for r in g if r["note"] and r["note"]["verdict"] == v]) for v in VERDICTS}}
    return out
