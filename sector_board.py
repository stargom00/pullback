"""v5.543 섹터 한 표 — "오늘 터진 곳"과 "계속 강한 곳"을 같은 줄에 나란히(순수 함수, 네트워크·파일 없음).
사용자 2026-12-29 "주도섹터 페이지랑, 달력에서 보이는 그날의 주요 섹터가 달라 … 지금 중복되는 부분이 많은데, 전체적으로 통합이 잘안되는거같아" → 정리안에 "일단 그렇게 해봐".

새 순위나 새 숫자를 만들지 않는다. 이미 있는 정의를 한 줄에 모을 뿐이다.
- 오늘 순서 = 섹터 달력 3개(theme_calendar.day_record)를 그 순서대로 맨 앞에, 나머지는 같은 점수(크게 오른 종목 수² ÷ 종목 수)·같으면 돈 배수 순.
  달력은 같은 종목이 겹친 섹터를 하나로 줄이므로, 점수가 높은데 달력에 없는 줄에는 dup(누구와 겹쳤나)을 붙인다.
- 흐름 순서 = 주도 섹터 판(leaders.rank_baskets)의 순위 그대로. 단계 = theme_stage. 수급 = sector_flow.
- 내 바구니가 아닌데 달력에 뜬 네이버 테마는 오늘 값만 있는 줄(own=False)로 넣는다. 표시 전용 · 측정 전."""
from __future__ import annotations

import theme_calendar as tc

N_HEAD = 3            # 머리글에 부르는 섹터 수(달력과 같은 3)
N_BOTH = 5            # "둘 다"는 각 순서 앞 5개 안(leaders.LEAD_TOP과 같은 5)


def _hot(b: dict, quotes: dict) -> dict:
    ms = [m["ticker"] for m in b["members"] if m["ticker"] in quotes]
    hot = {t for t in ms if quotes[t][1] >= tc.HOT_CHG and quotes[t][0] >= tc.HOT_EOK}
    return {"n": len(ms), "n_hot": len(hot), "score": len(hot) ** 2 / len(ms) if ms and len(hot) >= tc.MIN_HOT else 0.0, "hot": hot}


def board(baskets: list, quotes: dict, cal: "dict | None", money: list, snap: "dict | None", flow: "dict | None", names: dict) -> dict:
    """baskets = 내 바구니, quotes = {티커: (거래대금 억, 등락률 %)}, cal = 그날 달력 기록, money = theme_money.live 줄, snap = 주도 섹터 판, flow = 섹터 수급 판."""
    mon = {r["id"]: r for r in money or []}
    lead = {b["id"]: b for b in (snap or {}).get("baskets") or []}
    fl = {b["id"]: b for b in (flow or {}).get("baskets") or []}
    secs = (cal or {}).get("sectors") or []
    pos = {s["id"]: i for i, s in enumerate(secs)}
    cal_hot = {s["id"]: {m["t"] for m in s["lead"]} for s in secs}
    rows = []
    for b in baskets:
        h, m, t, f = _hot(b, quotes), mon.get(b["id"]) or {}, lead.get(b["id"]) or {}, fl.get(b["id"])
        top = sorted(h["hot"], key=lambda x: -quotes[x][1])[:5]
        dup = None if b["id"] in pos or not h["score"] else next((s["name"] for s in secs if len(h["hot"] & cal_hot[s["id"]]) >= tc.DUP), None)
        cf = next((s.get("flow") for s in secs if s["id"] == b["id"]), None) or next(({"since": None, "n": 1} for s in (cal or {}).get("starts") or [] if s["id"] == b["id"]), None)
        rows.append({"id": b["id"], "name": b["name"], "own": True, "n": h["n"], "n_hot": h["n_hot"], "_s": h["score"], "mult": m.get("mult"), "eok": m.get("value_eok"), "med": m.get("chg_med"),
                     "hot": [{"code": x.split(".")[0], "name": names.get(x, x), "chg": quotes[x][1]} for x in top], "dup": dup, "signal": cf,
                     "ret5": t.get("ret5"), "ret20": t.get("ret20"), "ret60": t.get("ret60"), "above50": t.get("above50"), "rank_flow": t.get("rank"), "stage": t.get("stage"),
                     "lead_days": t.get("lead_days") or 0, "leaders": [{"code": str(x["ticker"]).split(".")[0], "name": x["name"], "rs": x.get("rs"), "ret20": x.get("ret20")} for x in t.get("leaders") or []],
                     "money5": f and f.get("fo5"), "money20": f and f.get("fo20")})
    for s in secs:
        if s["id"] not in {r["id"] for r in rows}:
            rows.append({"id": s["id"], "name": s["name"], "own": False, "n": s["n"], "n_hot": s["n_hot"], "_s": s["score"], "mult": s.get("mult"), "eok": s.get("eok"), "med": s.get("med"),
                         "hot": [{"code": m["t"].split(".")[0], "name": m["n"], "chg": m["chg"]} for m in s["lead"][:5]], "dup": None, "signal": s.get("flow"), "ret5": None, "ret20": None, "ret60": None,
                         "above50": None, "rank_flow": None, "stage": None, "lead_days": 0, "leaders": [], "money5": None, "money20": None})
    rows.sort(key=lambda r: (pos.get(r["id"], 99), -r["_s"], -(r["mult"] or 0)))
    for i, r in enumerate(rows, 1):
        r["rank_today"] = i
        del r["_s"]
    flow_order = [r for r in sorted((r for r in rows if r["rank_flow"]), key=lambda r: r["rank_flow"])]
    a, z = rows[:N_BOTH], flow_order[:N_BOTH]
    return {"rows": rows, "today": [r["name"] for r in (rows[:len(secs)] if cal else rows[:N_HEAD]) if r["n_hot"]], "steady": [r["name"] for r in flow_order[:N_HEAD]],
            "both": [r["name"] for r in a if r["n_hot"] and r["id"] in {x["id"] for x in z}]}
