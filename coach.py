"""v5.541 코치 한 줄 — 되풀이해서 빠지는 것과 잘하고 있는 것을 기록에서 세어 매일 하나씩 보여 준다(순수 함수, 네트워크·파일 없음).
사용자 2026-12-29 "내가 계속 습득힐수있게 체계적으로 정리하고 나에게 적용시켜줘. 내가 놓치는건 반복해서 지적해주고 잘하고잇는건 힌번 더 알려줘사
더 잘하게해줘. 너무 어려운건 시간이 걸리니까 서서히 익힐 수 있게 우리시스템에 녹이면 더 좋음".

- 습관은 매매일지·원픽·수업 기록에서 저절로 센다. 기록으로 셀 수 없는 것(공시를 봤나)은 밤 근거 체크가 coach_notes.json에 적는다.
- 되풀이 = 최근 5번 중 2번 이상 빠짐. 잘하는 것 = 끝에서 3번 이상 이어서 지킴. 숫자는 Claude 판단(잰 값 아님).
- 하루에 지적 하나, 칭찬 하나만(날마다 돌아가며). 이익이 났는지는 안 본다 — 지킨 행동만 센다.
- STEPS = 새로 배우는 것. 두 주에 하나씩만 연다."""
from __future__ import annotations

import re
from datetime import date, timedelta

import diary
import study

LAST, RECENT, MISS_MIN, GOOD_MIN, TOP = 10, 5, 2, 3, 3
RULE_FROM = "2026-12-30"               # 한 번에 잃을 돈 규칙을 정한 다음 거래일 — 그 전에 산 것은 안 센다
PICK_FROM = "2026-12-22"
_SELL = re.compile(r"(?:절반|매도|팔|목표|익절|나머지)[^\n]{0,15}?\d[\d,]{2,}|\d[\d,]{2,}\s*원?[^\n]{0,8}(?:매도|팔|목표|익절)")      # 가격이 같이 있어야 파는 자리
SOLD_BY_PLAN = {"목표 도달", "계획대로"}

HABITS = {      # id: (이름, 빠졌을 때 할 일, 가는 곳)
    "target": ("파는 자리 적기", "일지에서 손절 아래 '파는 가격' 칸을 채워요.", "/diary"),
    "stop": ("손절 자리 적기", "틀렸다고 볼 종가를 사기 전에 적어요.", "/chart"),
    "risk": ("잃을 돈 한도 지키기", "손절까지 거리를 먼저 보고 살 수량을 정해요.", "/plan"),
    "raise": ("절반 팔고 손절 올리기", "절반을 팔았으면 그날 손절을 새 저점 아래로 올려요.", "/diary"),
    "why": ("산 이유 적기", "왜 이 종목이고 왜 오늘인지 한 줄로 적어요.", "/diary"),
    "calm": ("충동으로 안 사기", "계획에 없던 종목은 하루 지나고 다시 봐요.", "/diary"),
    "pick": ("매일 원픽 고르기", "장이 끝나면 한 종목과 틀린 자리를 적어요.", "/pick"),
    "study": ("그날 수업 듣기", "11시에 수업 하나, 답은 세 줄이면 돼요.", "/study"),
}

STEPS = [      # 두 주에 하나. from = 시작하는 날
    {"from": "2026-12-29", "t": "장 끝나고 돈 몰린 곳 묶기", "do": "거래대금 1,000억 이상이면서 15% 이상 오른 종목을 섹터끼리 묶어요. 두 개 넘게 모인 섹터만 이유를 찾아요.", "href": "/top30"},
    {"from": "2027-01-11", "t": "사기 전 세 칸 채우기", "do": "손절, 파는 자리, 손익비. 세 칸이 비면 안 사요.", "href": "/chart"},
    {"from": "2027-01-25", "t": "진짜 수혜 가리기", "do": "무엇이 막혔나, 누가 대신 만드나, 계약인가 약속인가, 매출의 몇 %인가. 네 가지를 물어요.", "href": "/lynch"},
    {"from": "2027-02-08", "t": "자랑하는 표 의심하기", "do": "고가로 센 표는 종가로 다시 세요. 12월 23일 90종목은 고가로 87개, 종가로 46개가 플러스였어요.", "href": "/pulls"},
    {"from": "2027-02-22", "t": "내 매매 나눠 보기", "do": "돌파와 눌림 중 어디서 벌고 어디서 잃는지 나눠 봐요.", "href": "/diary"},
    {"from": "2027-03-08", "t": "시장이 좋을 때와 나쁠 때", "do": "지수가 20일선 위일 때와 아래일 때 내 결과를 견줘요.", "href": "/diary"},
]


def _trades(recs: list) -> list:
    ts = [r for r in recs if r.get("kind") != "note" and not diary.calc(r).get("error")]
    return sorted(ts, key=lambda r: (min(b["d"] for b in r["buys"]), r["id"]))


def has_sell(r: dict, has_target: set) -> bool:
    """파는 자리를 정했나 — 일지의 파는 가격, 이어진 계획의 팔 자리, 글에 적은 가격, 또는 판 이유가 "목표 도달·계획대로"."""
    return bool(r.get("target") or r.get("plan_id") in has_target or _SELL.search(r.get("buy_why") or "") or SOLD_BY_PLAN & set(r.get("sell_reasons") or []))


def open_todo(src: dict) -> dict:
    """v5.542 아직 들고 있는 종목 중 지금 고칠 수 있는 것 {습관: [이름]}. 다 판 종목은 고칠 것이 없으니 여기 안 나온다."""
    has_target = {p["id"] for p in src.get("plans") or [] if p.get("targets")}
    out: dict = {"target": [], "stop": [], "raise": [], "why": []}
    for r in _trades(src.get("diary") or []):
        if not diary.calc(r)["open_qty"]:
            continue
        s0, sold = r.get("stop0") or r.get("stop"), bool(r["sells"])
        for k, bad in (("target", not has_sell(r, has_target)), ("stop", not s0), ("raise", sold and s0 and (r.get("stop") or 0) <= s0), ("why", not str(r.get("buy_why") or "").strip())):
            if bad:
                out[k].append(r["name"])
    return out


def marks(src: dict, today: str, limit: int, trading) -> dict:
    """습관마다 지켰나 목록(오래된 순). src = {diary, plans, picks, study} — None이면 그 습관은 뺀다. trading(날짜) → 거래일인가."""
    out = {k: [] for k in HABITS}
    has_target = {p["id"] for p in src.get("plans") or [] if p.get("targets")}
    for r in _trades(src.get("diary") or []):
        s0 = r.get("stop0") or r.get("stop")
        out["target"].append(has_sell(r, has_target))
        out["stop"].append(bool(s0))
        out["why"].append(bool(str(r.get("buy_why") or "").strip()))
        if r.get("buy_mood"):
            out["calm"].append(r["buy_mood"] != 1)
        if s0 and r["mkt"] == "KR" and min(b["d"] for b in r["buys"]) >= RULE_FROM:
            out["risk"].append(sum(max(0, b["px"] - s0) * b["qty"] for b in r["buys"]) <= limit)
        c = diary.calc(r)
        if r["sells"] and s0 and (c["open_qty"] or len({x["d"] for x in r["sells"]}) > 1):
            out["raise"].append((r.get("stop") or 0) > s0)
    y = date.fromisoformat(today) - timedelta(days=1)
    back = [(y - timedelta(days=i)).isoformat() for i in range(20, -1, -1)]
    if src.get("picks") is not None:
        out["pick"] = [d in src["picks"] for d in back if d >= PICK_FROM and trading(d)]
    if src.get("study") is not None:
        out["study"] = [str(n) in src["study"] for d in back if (n := study.lesson_on(d))]
    return {k: v[-LAST:] for k, v in out.items()}


def habits(mk: dict) -> list:
    out = []
    for k, v in mk.items():
        if len(v) < 2:
            continue
        streak = next((i for i, ok in enumerate(reversed(v)) if not ok), len(v))
        miss = sum(not ok for ok in v[-RECENT:])
        name, tip, href = HABITS[k]
        kind = "miss" if miss >= MISS_MIN else "good" if streak >= GOOD_MIN else "grow"
        out.append({"id": k, "name": name, "tip": tip, "href": href, "n": len(v), "ok": sum(v), "miss": miss, "of": min(len(v), RECENT), "streak": streak, "kind": kind,
                    "say": f"최근 {min(len(v), RECENT)}번 중 {miss}번 빠짐" if kind == "miss" else f"{streak}번 이어서 지킴" if streak else f"{len(v)}번 중 {sum(v)}번 지킴"})
    return out


def view(src: dict, notes: list, today: str, limit: int, trading) -> dict:
    hs, todo = habits(marks(src, today, limit, trading)), open_todo(src)
    for h in hs:
        if h["id"] in todo:                                   # 거래 습관: 지금 고칠 종목이 있으면 그 이름, 없으면 다음 매수 때 할 일
            h["now"] = todo[h["id"]]
            if h["kind"] == "miss":
                h["say"] = f"{', '.join(h['now'])}에 아직 없음" if h["now"] else "다음에 살 때부터"
    nt = [{"id": "note", "name": x["name"], "tip": x["tip"], "href": "/company", "kind": x["kind"], "miss": x["n"], "streak": x["n"], "say": f"근거 체크 {x['n']}번"}
          for x in notes if x.get("kind") in ("miss", "good") and x.get("n", 0) >= MISS_MIN]
    order = list(HABITS)
    rank = lambda h: (order.index(h["id"]) if h["id"] in order else len(order))      # noqa: E731
    miss = sorted((h for h in hs + nt if h["kind"] == "miss"), key=lambda h: (not h.get("now"), -h["miss"], rank(h)))[:TOP]
    miss = [h for h in miss if h.get("now")] or miss      # 지금 들고 있는 종목에서 고칠 것이 있으면 그것부터
    good = sorted((h for h in hs + nt if h["kind"] == "good"), key=lambda h: (-h["streak"], rank(h)))[:TOP]
    n = date.fromisoformat(today).toordinal()
    now = max((i for i, s in enumerate(STEPS) if s["from"] <= today), default=0)
    return {"focus": miss[n % len(miss)] if miss else None, "praise": good[n % len(good)] if good else None, "habits": hs, "notes": nt,
            "steps": [{**s, "state": "done" if i < now else "now" if i == now else "next"} for i, s in enumerate(STEPS)]}


STRONG_EOK, STRONG_PCT = 1000, 15      # 사용자가 보낸 스레드 글(2026-12-29 "거래대금 1000억 이상, 상승률 15% 이상인 종목을 찾아 같은 섹터끼리 묶어라")의 숫자 그대로


def strong(rows: list) -> dict:
    """tag가 붙은 시세 줄 → {n, groups: [{name, rows}], solo}. 한 종목은 가장 많이 모인 섹터 하나에만. 두 개 이상 모인 섹터만 묶음."""
    left, groups = sorted(rows, key=lambda r: -r["value"]), []
    while True:
        by: dict = {}
        for r in left:
            for t in (r.get("tag") or {}).get("themes") or []:
                by.setdefault(t, []).append(r)
        best = max(by.items(), key=lambda kv: (len(kv[1]), sum(r["value"] for r in kv[1])), default=None)
        if not best or len(best[1]) < 2:
            break
        groups.append({"name": best[0], "rows": best[1]})
        left = [r for r in left if r not in best[1]]
    return {"n": len(rows), "groups": groups, "solo": left}
