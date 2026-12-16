"""v5.450 테마 돈 흐름 — 테마 바구니별로 그날 거래대금이 평소보다 얼마나 쏠렸나 (순수 함수).

사용자 2026-12-15 "테마란을 홈에 하나 만들어서 매일 돈이 어디로 몰리는지 상황을 볼수있게 해줘 … 오늘 테마별 돈이 쏠린 순서대로 매일 쌓이게 기록을 남겨줘."

- 테마 = 테마 바구니. 그날 거래대금 = 구성 종목의 종가 × 거래량 합(근사 — 실제 거래대금과 몇 % 차이, quiet_burst와 같은 근사).
- **쏠림(mult) = 그날 거래대금 ÷ 앞선 WIN(20)거래일 평균.** 순위는 이 배수 큰 순 — 절대 금액으로 줄 세우면 반도체가 늘 1위라 "어디로 새로 몰리나"가 안 보인다.
- 같이 적는 것: 거래대금(억), 구성 종목 등락률 가운데 값, +10% 이상·상한가(+29% 이상) 종목 수, 거래대금 큰 종목 3개.
- 등락률은 통합 일봉 종가끼리 나눈 값이라 증권사 화면(전일 정규장 종가 기준)과 몇 %p 다를 수 있다.
- 숫자(20일·10%·29%)는 AI 어림값. 표시 전용 · 측정 전.
"""
import statistics

WIN = 20            # 평소 = 앞선 이 거래일 수의 평균
BACK = 30           # 한 번 만들 때 뒤로 채우는 날 수
KEEP_DAYS = 250
BIG_UP, LIMIT_UP = 10.0, 29.0
TOP_N = 3


def member_series(df):
    """일봉 → {날짜: (거래대금 원, 등락률 % 또는 None)}. 종가·거래량이 없는 봉은 뺀다."""
    out, prev = {}, None
    for i, c, v in zip(df.index, df["Close"], df["Volume"]):
        c, v = float(c), float(v)
        if not (c > 0) or v != v:
            continue
        out[str(i)[:10]] = (c * max(v, 0.0), None if prev is None else (c / prev - 1) * 100)
        prev = c
    return out


def basket_day(basket: dict, series: dict, days: list, k: int):
    """days[k]의 한 줄. 앞선 WIN일이 없거나 평소 거래대금이 0이면 mult None. 그날 봉 있는 종목이 없으면 None."""
    d = days[k]
    rows = []
    for m in basket["members"]:
        s = series.get(m["ticker"])
        if s and d in s:
            rows.append((m, s[d]))
    if not rows:
        return None
    value = sum(v for _m, (v, _c) in rows)
    prev = days[max(0, k - WIN):k]
    base = None
    if len(prev) == WIN:
        base = sum(sum((series.get(m["ticker"]) or {}).get(p, (0.0, None))[0] for m in basket["members"]) for p in prev) / WIN
    chgs = [c for _m, (_v, c) in rows if c is not None]
    top = sorted(rows, key=lambda r: -r[1][0])[:TOP_N]
    return {"id": basket["id"], "name": basket["name"], "value_eok": round(value / 1e8, 1), "avg_eok": None if base is None else round(base / 1e8, 1),
            "mult": round(value / base, 2) if base else None, "chg_med": round(statistics.median(chgs), 2) if chgs else None,
            "n": len(rows), "n_up10": sum(c >= BIG_UP for c in chgs), "n_limit": sum(c >= LIMIT_UP for c in chgs),
            "top": [{"ticker": m["ticker"], "name": m.get("name") or m["ticker"], "value_eok": round(v / 1e8, 1), "chg": None if c is None else round(c, 2)}
                    for m, (v, c) in top]}


def rank(rows: list) -> list:
    """쏠림 큰 순(배수 없는 줄은 뒤, 그 안에선 거래대금 큰 순). rank는 배수 있는 줄에만."""
    rows = sorted(rows, key=lambda r: (r["mult"] is None, -(r["mult"] or 0), -r["value_eok"]))
    n = 0
    for r in rows:
        if r["mult"] is not None:
            n += 1
            r["rank"] = n
        else:
            r["rank"] = None
    return rows


def board(baskets: list, dfs: dict, upto: str, back: int = BACK) -> dict:
    """{날짜: [줄…]} — upto까지의 마지막 back 거래일. 거래일 = 종목 일봉에 한 번이라도 나온 날."""
    series = {t: member_series(df) for t, df in dfs.items() if df is not None and len(df)}
    days = sorted({d for s in series.values() for d in s if d <= upto})
    out = {}
    for k in range(max(0, len(days) - back), len(days)):
        rows = [r for r in (basket_day(b, series, days, k) for b in baskets) if r]
        if rows:
            out[days[k]] = rank(rows)
    return out


def merge(stored: dict, fresh: dict, build_day: str, keep: int = KEEP_DAYS) -> dict:
    """기록에 더하기 — 없는 날은 넣고, 만든 날(build_day)은 새 값으로 바꾸고, 지난날엔 새로 생긴 테마 줄만 더해 순위를 다시 매긴다
    (지난날의 기존 줄은 그대로 둔다 — 나중에 바구니 종목을 바꿔도 그날 기록이 바뀌지 않게)."""
    out = dict(stored)
    for d, rows in fresh.items():
        if d not in out or d == build_day:
            out[d] = rows
            continue
        have = {r["id"] for r in out[d]}
        add = [r for r in rows if r["id"] not in have]
        if add:
            out[d] = rank([dict(r) for r in out[d]] + add)
    return {d: out[d] for d in sorted(out)[-keep:]}


def live(baskets: list, last_rows: list, quotes: dict) -> list:
    """장중 지금 — quotes = {티커: {"value_mil", "chg_pct"}}(화면 등락률·누적 거래대금). 평소 = 마지막 기록일의 avg_eok.
    장중 누적이라 장 초반엔 배수가 작게 나온다."""
    avg = {r["id"]: r.get("avg_eok") for r in last_rows or []}
    rows = []
    for b in baskets:
        ms = [(m, quotes[m["ticker"]]) for m in b["members"] if m["ticker"] in quotes]
        if not ms:
            continue
        value = sum(q["value_mil"] for _m, q in ms) / 100
        chgs = [q["chg_pct"] for _m, q in ms]
        base = avg.get(b["id"])
        top = sorted(ms, key=lambda r: -r[1]["value_mil"])[:TOP_N]
        rows.append({"id": b["id"], "name": b["name"], "value_eok": round(value, 1), "avg_eok": base, "mult": round(value / base, 2) if base else None,
                     "chg_med": round(statistics.median(chgs), 2), "n": len(ms), "n_up10": sum(c >= BIG_UP for c in chgs),
                     "n_limit": sum(c >= LIMIT_UP for c in chgs),
                     "top": [{"ticker": m["ticker"], "name": m.get("name") or m["ticker"], "value_eok": round(q["value_mil"] / 100, 1), "chg": q["chg_pct"]}
                             for m, q in top]})
    return rank(rows)


def history(days: dict, last: int = 20) -> dict:
    """최근 last일의 테마별 순위 표 — {"days": [...], "rows": [{id, name, ranks: [순위 또는 None…], mults: […]}]} (마지막 날 순위 순)."""
    ds = sorted(days)[-last:]
    names, order = {}, []
    for d in ds:
        for r in days[d]:
            names[r["id"]] = r["name"]
    if ds:
        order = [r["id"] for r in days[ds[-1]]] + [i for i in names if i not in {r["id"] for r in days[ds[-1]]}]
    idx = {d: {r["id"]: r for r in days[d]} for d in ds}
    return {"days": ds, "rows": [{"id": i, "name": names[i], "ranks": [(idx[d].get(i) or {}).get("rank") for d in ds],
                                  "mults": [(idx[d].get(i) or {}).get("mult") for d in ds]} for i in order]}


# ── v5.451 새로 불붙은 테마 ─────────────────────────────────────
# 사용자 2026-12-15 "초반에 12월 3일 이때 내가 알아야돼. 방법찾아봐" → "응. 알림은 봇으로도 보내주고, 홈에 만든 테마 페이지에서도 확인할 수 잇게해줘"
# 규칙(전부 AI 어림값 — 최근 63거래일 네이버 테마 263개를 돌려 보며 잡은 값, 성과 측정 전):
#   강한 날 = 쏠림 ≥ IGN_MULT · 구성 종목 등락률 가운데 값 ≥ IGN_CHG%(한 종목만 튄 날을 거른다) ·
#             테마 거래대금 ≥ IGN_MIN_EOK억 · 그날 봉 있는 종목 ≥ IGN_MIN_N.
#   새로 뜸 = 오늘이 강한 날이고, 직전 IGN_QUIET거래일(기록 있는 날) 안에 강한 날이 없었다.
#   처음엔 "직전 5일 쏠림이 모두 2배 미만"으로 잡았는데, 12-02 코나아이 혼자 튄 날(네이버 지역화폐 4.8배 · 가운데 0%)이
#   12-03(10.4배 · 가운데 +12%)을 가려서 버렸다 — 조용했는지는 "강한 날이 없었나"로 본다.
#   같은 종목들이 여러 테마에 걸려 한꺼번에 뜨므로, 쏠림 큰 순으로 보며 대표 3종목 중 IGN_DUP개 이상이 앞에서 고른 테마와 겹치면 "같이 뜬 테마"로 묶는다.
IGN_MULT, IGN_CHG, IGN_QUIET, IGN_MIN_PREV = 3.0, 3.0, 10, 5
IGN_MIN_EOK, IGN_MIN_N, IGN_DUP = 300.0, 3, 2


def strong(r: dict) -> bool:
    m = r.get("mult")
    return (m is not None and m >= IGN_MULT and (r.get("chg_med") if r.get("chg_med") is not None else -1) >= IGN_CHG
            and (r.get("value_eok") or 0) >= IGN_MIN_EOK and (r.get("n") or 0) >= IGN_MIN_N)


def _marks(rows: list) -> tuple:
    """(강한 날인 테마 id 집합, 쏠림이 계산된 테마 id 집합)"""
    return {r["id"] for r in rows if strong(r)}, {r["id"] for r in rows if r.get("mult") is not None}


def _group(hits: list) -> list:
    hits = sorted(hits, key=lambda r: -r["mult"])
    out = []
    for r in hits:
        tk = {t["ticker"] for t in r.get("top") or []}
        host = next((o for o in out if len(tk & {t["ticker"] for t in o.get("top") or []}) >= IGN_DUP), None)
        if host:
            host["also"].append(r["name"])
        else:
            out.append({**r, "also": []})
    return out


def _signals(today_rows: list, marks: list, days: list = None) -> list:
    """marks = 앞 날들의 _marks(오래된 → 최근), days = 그 날짜들(since 표시용).
    v5.452 몇 번째 신호인지: 한 흐름 = 강한 날 사이가 IGN_QUIET거래일 이상 비지 않는 동안. nth = 그 흐름에서 오늘이 몇 번째 강한 날인지(1 = 첫 신호),
    since = 그 흐름의 첫 신호 날짜. 기록이 모자라 흐름의 시작을 끝까지 못 거슬러 올라갔으면 nth_open = True("n번째 이상").
    첫 신호(nth 1)는 그 테마의 직전 IGN_QUIET일 안 기록이 IGN_MIN_PREV일 이상일 때만 낸다(조용했는지 모르면 판단 안 함)."""
    first, more = [], []
    for r in today_rows or []:
        if not strong(r):
            continue
        tid, nth, gap, since, opened = r["id"], 1, 0, None, True
        for k in range(len(marks) - 1, -1, -1):
            if tid in marks[k][0]:
                nth, gap, since = nth + 1, 0, (days[k] if days else None)
            else:
                gap += 1
                if gap >= IGN_QUIET:
                    opened = False
                    break
        if nth == 1:
            if sum(tid in m[1] for m in marks[-IGN_QUIET:]) < IGN_MIN_PREV:
                continue
            first.append({**r, "nth": 1, "since": None, "nth_open": False})
        else:
            more.append({**r, "nth": nth, "since": since, "nth_open": opened})
    return _group(first) + _group(more)


def signals(today_rows: list, prev_days: list, days: list = None) -> list:
    """그날(또는 장중 지금)의 신호 전부 — 첫 신호가 앞, 이어지는 신호(2번째 이상)가 뒤. 각 묶음 안에선 쏠림 큰 순."""
    out = _signals(today_rows, [_marks(rows) for rows in prev_days], days)
    return [{**s, **money(s, prev_days, days)} for s in out]


LEADER_FADE = 50     # v5.459 대장 거래대금이 이 흐름에서 가장 컸던 날의 이 % 아래인데 오르는 중이면 표시(AI 어림값)


def _excess(r) -> float:
    return max(0.0, (r.get("value_eok") or 0.0) - (r.get("avg_eok") or 0.0))


def money(sig: dict, prev_days: list, days: list = None) -> dict:
    """v5.458 들어온 돈 — 사용자 2026-12-16 "테마주는 초반 거래량 거래대금(들어온돈) 이 중요해. 이 테마주가 얼마만큼 지속될것인지를 알수있어."
    excess_eok = 그날 거래대금 − 평소(20일 평균), top1_pct = 거래대금 1위 종목이 차지하는 비율(한 종목 쏠림인지).
    이어지는 신호(since가 있을 때)는 첫 신호 날과 견준다: first_eok(첫날 거래대금) · keep_pct(오늘 ÷ 첫날) · cum_excess_eok(첫 신호부터 오늘까지
    평소보다 더 들어온 돈 합) · first_leader(첫날 거래대금 1위 종목) · leader_changed. 첫날 줄을 못 찾으면 그 칸들은 None."""
    top = sig.get("top") or []
    v = sig.get("value_eok") or 0.0
    out = {"excess_eok": round(_excess(sig), 1), "top1_pct": round(top[0]["value_eok"] / v * 100) if top and v and top[0].get("value_eok") else None,
           "first_eok": None, "keep_pct": None, "cum_excess_eok": None, "first_leader": None, "leader_changed": None,
           "leader_keep_pct": None, "leader_fade": None}
    since = sig.get("since")
    if not since or not days or since not in days:
        return out
    k0 = days.index(since)
    mine = [next((r for r in rows if r["id"] == sig["id"]), None) for rows in prev_days[k0:]]
    first = mine[0]
    if not first or not first.get("value_eok"):
        return out
    ft = (first.get("top") or [{}])[0]
    # v5.459 대장 거래대금 유지 — 플스포 15강 "대장주는 주가가 상승하는 과정에서 거래대금이 증가하는 것이 정상 … 상승하는데 거래대금이 감소하면 의심"
    # (사용자 2026-12-16 내 아이디어 6번에 "쉬운건 지금하고"). 오늘 대장(거래대금 1위)이 이 흐름의 앞 날들 대표 종목 줄에 있었을 때만 잰다.
    if top and top[0].get("ticker"):
        seen = [x["value_eok"] for r in mine if r for x in (r.get("top") or []) if x.get("ticker") == top[0]["ticker"] and x.get("value_eok")]
        if seen and top[0].get("value_eok") is not None:
            lk = round(top[0]["value_eok"] / max(seen) * 100)
            out.update(leader_keep_pct=lk, leader_fade=bool((top[0].get("chg") or 0) > 0 and lk < LEADER_FADE))
    out.update(first_eok=first["value_eok"], keep_pct=round(v / first["value_eok"] * 100),
               cum_excess_eok=round(sum(_excess(r) for r in mine if r) + _excess(sig), 1), first_leader=ft.get("name"),
               leader_changed=(bool(top) and ft.get("ticker") is not None and top[0].get("ticker") != ft.get("ticker")) if ft else None)
    return out


def ignite(today_rows: list, prev_days: list) -> list:
    """첫 신호만(= 새로 뜬 테마). today_rows = 그날 줄, prev_days = 그 앞 날들의 줄 목록(오래된 → 최근)."""
    return [s for s in signals(today_rows, prev_days) if s["nth"] == 1]


def signal_history(days: dict, last: int = 20, first_only: bool = False) -> list:
    """최근 last일의 날짜별 신호 — [{day, items}] (최근 → 과거, 없는 날은 뺀다)."""
    ds = sorted(days)
    marks = [_marks(days[d]) for d in ds]
    out = []
    for k in range(len(ds) - 1, max(len(ds) - 1 - last, -1), -1):
        prev = [days[x] for x in ds[:k]]
        items = [{**s, **money(s, prev, ds[:k])} for s in _signals(days[ds[k]], marks[:k], ds[:k])]
        if first_only:
            items = [i for i in items if i["nth"] == 1]
        if items:
            out.append({"day": ds[k], "items": items})
    return out


def ignite_history(days: dict, last: int = 20) -> list:
    return signal_history(days, last, first_only=True)


def slim(rows: list, keep_top: float = 1.5) -> list:
    """네이버 테마 260여 개를 날마다 쌓으면 파일이 커져, 쏠림이 keep_top 미만인 줄은 대표 종목을 떼고 저장한다."""
    return [r if (r.get("mult") or 0) >= keep_top else {k: v for k, v in r.items() if k != "top"} for r in rows]


WIDE_KEEP = 60          # 네이버 테마 기록 보관 일수(강한 날 판정엔 직전 IGN_QUIET일만 쓴다)
WIDE_TOP = 15


def wide_baskets(themes: list) -> list:
    """네이버 테마 목록 → 바구니 모양(id = nv_번호). 종목이 IGN_MIN_N개 미만인 테마는 뺀다."""
    return [{"id": f"nv_{t['no']}", "name": t["name"], "members": t["members"]} for t in themes if len(t.get("members") or []) >= IGN_MIN_N]


def join_days(own: dict, wide: dict) -> dict:
    """내 바구니 기록 + 네이버 테마 기록을 날짜별로 이어 붙인다(새로 뜬 테마는 둘을 같이 본다)."""
    return {d: (own.get(d) or []) + (wide.get(d) or []) for d in sorted(set(own) | set(wide))}
