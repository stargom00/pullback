"""v5.540 2027년 1억 플랜 판 — 매매일지(diary.json)로 몇 번째 매매인지·평균 R·이번 달 손실 한도를 센다(순수 함수, 네트워크·파일 없음).
사용자 2026-12-29 "나는 내년에 1억을 벌겠어. 플랜만들어" · "주식에 쓸돈 600만원" → 판을 만들지 묻자 "응". 문서 = 프로젝트 claude/2027_1억_플랜.md.

숫자 출처: 시드 600만 원·목표 1억 = 사용자. 30번·100번·80%·0.5%·1%·한 달 5%·한도 절반 = Claude 제안(측정 아님). 기록·표시 전용, 매수를 막지 않는다.
- 한 번 = 2027년에 처음 산 종목 기록 하나. 끝난 것(다 판 것)만 30번·100번에 센다.
- 1R = 산 것마다 (산 가격 − 처음 적은 손절 stop0) × 수량을 더한 돈. 손절을 안 적었거나 매수가 위면 R이 없고 "R 못 잼"으로 센다.
- 계획대로 = 차트 계획에서 왔거나(plan_id), 손절과 산 이유를 둘 다 적은 매매.
- 원 한도는 국내 종목만. 미국 종목은 R과 횟수에만 들어간다. 수수료·세금은 안 뺀다(diary.calc와 같음)."""
from __future__ import annotations

import diary

YEAR, SEED, GOAL = 2027, 6_000_000, 100_000_000
FIRST_DAY = "2027-01-04"                 # 2027년 첫 거래일
BLOCK, TOTAL, PLAN_MIN = 30, 100, 0.8
RISK1, RISK2 = 30_000, 60_000            # 시드의 0.5% · 1%
MONTH_LOSS = 300_000                     # 시드의 5%


def trade(r: dict) -> dict:
    """일지 기록 하나 → {first, end, pnl, r, planned, open_risk}. end = 다 판 날(안 끝났으면 None)."""
    c = diary.calc(r)
    s0 = r.get("stop0") or r.get("stop")
    one = sum((b["px"] - s0) * b["qty"] for b in r["buys"]) if s0 else 0
    done = not c["open_qty"]
    st = r.get("stop")
    return {"id": r["id"], "code": r["code"], "name": r["name"], "mkt": r["mkt"], "first": min(b["d"] for b in r["buys"]), "end": max(s["d"] for s in r["sells"]) if done else None,
            "pnl": c["pnl"], "r": c["pnl"] / one if done and one > 0 else None, "planned": bool(r.get("plan_id") or (s0 and str(r.get("buy_why") or "").strip())),
            "sold": [(x["d"], x["pnl"]) for x in c["sold"]], "qty": c["open_qty"], "avg": c["avg"],
            "open_risk": None if done or not st else max(0.0, (c["avg"] - st) * c["open_qty"])}


def block(ts: list) -> dict:
    """끝난 매매 묶음 → 횟수·평균 R·가장 크게 번 하나를 뺀 평균 R·계획 비율·통과 여부(30번이 찼을 때만)."""
    rs = [t["r"] for t in ts if t["r"] is not None]
    avg = sum(rs) / len(rs) if rs else None
    rest = sorted(rs)[:-1]
    no_top = sum(rest) / len(rest) if rest else None
    kept = sum(t["planned"] for t in ts) / len(ts) if ts else None
    full = len(ts) == BLOCK
    miss = [w for bad, w in ((not avg or avg <= 0, "평균 R이 플러스가 아님"), (no_top is None or no_top <= 0, "가장 크게 번 하나를 빼면 플러스가 아님"),
                             (kept is None or kept < PLAN_MIN, "계획대로 한 매매가 80% 미만"), (len(rs) < len(ts), "손절을 안 적어 R을 못 잰 매매가 있음")) if bad]
    return {"n": len(ts), "n_r": len(rs), "avg_r": avg, "no_top": no_top, "kept": kept, "full": full, "ok": full and not miss, "miss": miss if full else []}


def board(recs: list, today: str) -> dict:
    ts, bad = [], 0
    for r in recs:
        if r.get("kind") == "note":
            continue
        if diary.calc(r).get("error"):
            bad += 1
            continue
        ts.append(trade(r))
    y = [t for t in ts if t["first"] >= f"{YEAR}-01-01"]
    done = sorted((t for t in y if t["end"]), key=lambda t: (t["end"], t["id"]))
    blocks = [block(done[i:i + BLOCK]) for i in range(0, len(done), BLOCK)]
    passed = next((i for i, b in enumerate(blocks) if b["ok"]), None)      # 못 넘은 30번은 버리고 다음 30번으로 다시
    kr = [t for t in ts if t["mkt"] == "KR"]
    got = lambda pre: sum(p for t in kr for d, p in t["sold"] if d.startswith(pre))      # noqa: E731
    month = got(today[:7])
    base = RISK1 if passed is None else RISK2
    cut = today >= FIRST_DAY and month <= -MONTH_LOSS
    limit = base // 2 if cut else base
    hold = [{"id": t["id"], "code": t["code"], "name": t["name"], "qty": t["qty"], "avg": t["avg"], "risk": t["open_risk"], "over": t["open_risk"] is not None and t["open_risk"] > limit}
            for t in kr if not t["end"]]
    return {"year": YEAR, "seed": SEED, "goal": GOAL, "started": today >= FIRST_DAY, "first_day": FIRST_DAY, "n_done": len(done), "n_open": len(y) - len(done), "total": TOTAL, "block_n": BLOCK,
            "all": block(done), "now": blocks[-1] if blocks else block([]), "stage": 1 if passed is None else 2, "limit": limit, "cut": cut,
            "pnl": got(str(YEAR)), "month": month, "month_limit": MONTH_LOSS, "hold": hold, "bad": bad}
