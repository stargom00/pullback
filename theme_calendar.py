"""v5.504 섹터 달력 — 날마다 주도 섹터 3개와 그 안의 주도주(순수 함수, 네트워크·파일 없음).

사용자 2026-12-25, 손으로 쓴 달력 사진(하루 칸에 섹터와 주도주 이름·등락률)을 보내며 "달력을 만들어서 매일 주도주와 섹터를 한눈에 볼수잇게해줘".
- 주도주 후보 = 그날 +10% 이상 오르고 거래대금 50억 이상인 종목.
- 섹터 점수 = 후보 수² ÷ 섹터 종목 수 (많이 나왔고, 그 섹터에 몰려 나왔을수록 큼). 후보 2개 이상 · 점수 0.1 이상만.
  거래대금 순이나 배수 순으로도 뽑아 봤는데(2026-12 17거래일) 대형 테마나 종목 몇 개짜리 테마가 앞에 와서, 사진의 손글씨와 이 점수가 가장 많이 겹쳤다.
- 같은 종목들이 여러 테마에 걸리면 하나만 남긴다(앞쪽 5종목 중 2개 이상 겹침). 내 바구니 점수가 60% 이상이면 내 바구니 이름을 쓴다.
- 10%·50억·0.1·60%·20%는 전부 Claude 어림값. 표시 전용 · 측정 전."""
from __future__ import annotations

import re
import statistics

HOT_CHG, HOT_EOK, MIN_HOT, MIN_SCORE = 10.0, 50.0, 2, 0.1
SOLO_CHG, N_SOLO = 20.0, 3
N_SECTOR, N_LEAD = 3, 6
DUP_OF, DUP, OWN_KEEP = 5, 2, 0.6
LIMIT = 29.0
WIN = 20
KEEP_DAYS, BACK, FULL_MIN = 250, 100, 40
_SKIP = ("신규상장", "지수", "시총", "배당", "밸류업", "지주사")      # 무슨 이야기로 올랐는지 말해 주지 않는 묶음


def short(name: str) -> str:
    """'보안주(정보)' → '보안주' — 달력 칸이 좁아 괄호 설명을 뗀다."""
    return re.sub(r"\s*\([^)]*\)?", "", name).strip() or name


def _order(m: dict):
    return (-min(m["chg"], LIMIT), -m["eok"])      # 상한가끼리는 거래대금 큰 순


def day_record(baskets: list, quotes: dict, names: dict, usual: "dict | None" = None) -> dict:
    """quotes = {티커: (거래대금 억, 등락률 %)} → {sectors, solo}. usual = {티커: 평소 거래대금 억}(없으면 배수 None)."""
    cand = []
    for b in baskets:
        if any(w in b["name"] for w in _SKIP):
            continue
        ms = [{"t": m["ticker"], "eok": quotes[m["ticker"]][0], "chg": quotes[m["ticker"]][1]} for m in b["members"] if m["ticker"] in quotes]
        hot = sorted([m for m in ms if m["chg"] >= HOT_CHG and m["eok"] >= HOT_EOK], key=_order)
        if len(hot) < MIN_HOT or len(hot) ** 2 / len(ms) < MIN_SCORE:
            continue
        u = sum((usual or {}).get(m["t"], 0.0) for m in ms)
        v = sum(m["eok"] for m in ms)
        cand.append({"id": b["id"], "name": short(b["name"]), "n": len(ms), "n_hot": len(hot), "score": len(hot) ** 2 / len(ms), "eok": round(v),
                     "mult": round(v / u, 1) if u else None, "med": round(statistics.median(m["chg"] for m in ms), 1), "hot": hot})
    cand.sort(key=lambda s: (-s["score"], -sum(m["eok"] for m in s["hot"]), s["id"]))
    out, used = [], []

    def same(a, b):
        return len({m["t"] for m in a["hot"][:DUP_OF]} & {m["t"] for m in b["hot"][:DUP_OF]}) >= DUP
    for s in cand:
        if len(out) == N_SECTOR:
            break
        if any(same(s, x) for x in used):
            continue
        used.append(s)
        own = s if not s["id"].startswith("nv_") else next(
            (x for x in cand if not x["id"].startswith("nv_") and x["score"] >= OWN_KEEP * s["score"] and same(x, s) and not any(same(x, y) for y in used[:-1])), s)
        if own is not s:
            used.append(own)
        out.append(own)
    shown = {m["t"] for s in out for m in s["hot"]}
    solo = sorted([{"t": t, "eok": e, "chg": c} for t, (e, c) in quotes.items() if c >= SOLO_CHG and e >= HOT_EOK and t not in shown], key=_order)[:N_SOLO]

    def row(m):
        return {"t": m["t"], "n": names.get(m["t"], m["t"]), "chg": round(m["chg"], 1), "eok": round(m["eok"])}
    return {"sectors": [{**{k: s[k] for k in ("id", "name", "n", "n_hot", "eok", "mult", "med")}, "score": round(s["score"], 2),
                         "lead": [row(m) for m in s["hot"][:N_LEAD]]} for s in out], "solo": [row(m) for m in solo]}


def board(baskets: list, series: dict, names: dict, upto: str, back: int, screen: "dict | None" = None) -> dict:
    """series = {티커: {날짜: (거래대금 원, 등락률 % | None)}}(theme_money.member_series) → {날짜: day_record}.
    screen = {티커: 화면 등락률}: upto 날에만 쓴다(통합 일봉 등락률은 애프터마켓이 섞여 화면과 몇 %p 다르다)."""
    days = sorted({d for s in series.values() for d in s if d <= upto})
    out = {}
    for k in range(max(WIN, len(days) - back), len(days)):
        d, prev = days[k], days[k - WIN:k]
        q = {}
        for t, s in series.items():
            if d in s:
                c = (screen or {}).get(t, s[d][1]) if d == upto else s[d][1]
                if c is not None:
                    q[t] = (s[d][0] / 1e8, c)
        usual = {t: sum(series[t].get(p, (0.0, None))[0] for p in prev) / WIN / 1e8 for t in q}
        out[d] = day_record(baskets, q, names, usual)
        if d != upto:
            out[d]["back"] = True          # 지금 테마 구성으로 되짚은 날
    return out


def merge(stored: dict, fresh: dict, day: str) -> dict:
    """이미 적힌 날은 그대로 두고, 없는 날과 오늘(day)만 새로 넣는다."""
    out = {**fresh, **stored, **({day: fresh[day]} if day in fresh else {})}
    return {d: out[d] for d in sorted(out)[-KEEP_DAYS:]}


def runs(days: dict) -> dict:
    """{날짜: {섹터 이름: 며칠째}} — 기록된 거래일이 이어지는 동안 상위 3에 든 날 수."""
    out, prev = {}, {}
    for d in sorted(days):
        prev = {s["name"]: prev.get(s["name"], 0) + 1 for s in days[d]["sectors"]}
        out[d] = prev
    return out
