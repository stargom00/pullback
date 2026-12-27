"""v5.530 매매 계획 — 차트(/chart)에서 짠 계획 한 건(순수 함수, 네트워크·파일 없음).
사용자 2026-12-27 트레이딩뷰 차트를 넣은 매매 앱 화면을 보내며 "니가 이걸해주면 매매일지나 매매계획짜기가 더 수월해줄거같은데" →
"일단 만들어서 보여줘봐. 시스템이 모두 연결되게 해야되는걸 잊지마. 그게 제일 중요해. 각자가 따로놀면 아무의미없음."

이어지는 길: 계획(plans.json) → 산 뒤 매매일지 기록(diary의 plan_id) → 계획과 실제 비교 → 밤 근거 체크.
                └ alert_lines → /api/track-lines?prices=0 → 얼마냐봇이 살 자리·손절·팔 자리 접근과 종가를 알린다.
- 상태는 저장하지 않고 일지에서 읽는다(계획 → 보유 → 끝). 저장하는 상태는 '버림'뿐 — 두 곳에 적으면 어긋난다.
- 손익비·평균 단가 계산은 화면(chart.html calcPlan) 한 곳. 여기는 검증과 연결만."""
from __future__ import annotations

import re

MAX_BUYS, MAX_TARGETS, MAX_WHY = 4, 3, 2000


def _num(v) -> "float | None":
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if 0 < x < 1e12 else None


def _legs(raw, name: str, cap: int) -> "tuple[list, str | None]":
    if not isinstance(raw, list) or len(raw) > cap:
        return [], f"{name}는 {cap}개까지예요"
    out = []
    for i, x in enumerate(raw):
        px, w = _num((x or {}).get("px")), _num((x or {}).get("w"))
        if px is None:
            return [], f"{i + 1}번째 {name} 가격을 넣어 주세요"
        if w is None or w > 100:
            return [], f"{i + 1}번째 {name} 비중은 1~100 사이로 넣어 주세요"
        out.append({"px": px, "w": w})
    return out, None


def _fib(raw) -> "list | None":
    if not (isinstance(raw, list) and len(raw) == 2):
        return None
    out = []
    for p in raw:
        if not (isinstance(p, list) and len(p) == 2 and re.fullmatch(r"\d{4}-\d\d-\d\d", str(p[0])) and _num(p[1])):
            return None
        out.append([str(p[0]), _num(p[1])])
    return out


def clean(b: dict) -> "tuple[dict | None, str | None]":
    """화면이 보낸 계획 → 저장할 모양(종목 칸은 서버가 채운다). (값, 오류)."""
    buys, e1 = _legs(b.get("buys"), "살 자리", MAX_BUYS)
    targets, e2 = _legs(b.get("targets") or [], "팔 자리", MAX_TARGETS)
    if e1 or e2:
        return None, e1 or e2
    if not buys:
        return None, "살 자리를 하나는 정해 주세요"
    buys.sort(key=lambda x: -x["px"])
    targets.sort(key=lambda x: x["px"])
    stop = _num(b.get("stop"))
    if stop is None:
        return None, "손절 자리를 정해 주세요. 틀렸다고 인정할 가격이에요"
    if stop >= buys[-1]["px"]:
        return None, "손절은 가장 낮은 살 자리보다 아래여야 해요"
    if targets and targets[0]["px"] <= buys[0]["px"]:
        return None, "팔 자리는 가장 높은 살 자리보다 위여야 해요"
    budget = None
    if str(b.get("budget") or "").strip():
        budget = _num(b.get("budget"))
        if budget is None:
            return None, "쓸 돈은 숫자로 넣어 주세요"
    return {"buys": buys, "stop": stop, "targets": targets, "budget": budget, "why": str(b.get("why") or "").strip()[:MAX_WHY],
            "fib": _fib(b.get("fib")), "dropped": bool(b.get("dropped"))}, None


def view(p: dict, trades: list) -> dict:
    """계획 + 이어진 일지 기록들(calc 포함) → state와 실제. 일지가 여럿이면 가장 최근 것."""
    t = max((r for r in trades if r.get("plan_id") == p["id"]), key=lambda r: r["id"], default=None)
    out = {**p, "state": "버림" if p.get("dropped") else "계획", "trade": None}
    if t:
        c = t["calc"]
        out["state"] = "보유" if c.get("open_qty") else "끝"
        out["trade"] = {"id": t["id"], "avg": c.get("buy_avg"), "open_qty": c.get("open_qty"), "stop": t.get("stop"), "stop0": t.get("stop0") or t.get("stop"),
                        "sells": [{"d": s["d"], "px": s["px"], "pct": s["pct"]} for s in c.get("sold") or []], "pct": c.get("pct"), "n_buys": len(t.get("buys") or [])}
    return out


def alert_lines(views: list) -> list:
    """살아 있는 계획의 가격 → 봇이 이미 읽는 '내 선' 모양의 수평선(저장 안 함). 산 뒤의 손절은 봇 보유 알림이 일지에서 읽으므로 뺀다."""
    out = []
    for p in views:
        if p["state"] not in ("계획", "보유"):
            continue
        held = p["trade"]["n_buys"] if p["trade"] else 0
        L = [(f"b{i}", f"계획 {i}차 살 자리", x["px"]) for i, x in enumerate(p["buys"], 1) if i > held]
        if not held:
            L.append(("s", "계획 손절", p["stop"]))
        else:
            L += [(f"t{i}", f"계획 {i}차 팔 자리", x["px"]) for i, x in enumerate(p["targets"], 1)]
        why = p.get("why", "").replace("\n", " ")[:120]
        out += [{"id": f"plan_{p['id']}_{k}_{px:g}", "ticker": p["ticker"], "name": p["name"], "label": lab, "kind": "flat", "scale": "linear",
                 "p1": ["2020-01-01", px], "p2": ["2030-01-01", px], "note": why, "status": "추적", "plan": p["id"]} for k, lab, px in L]
    return out


def feed(p: "dict | None") -> "dict | None":
    """밤 근거 체크 줄에 붙일 계획 요약."""
    return p and {k: p.get(k) for k in ("buys", "stop", "targets", "why")}
