"""v5.525 근거 체크 재료 — 새로 쓰거나 고친 원픽·매매일지 거래·한 달 공부 답(v5.529)을 하루 한 번 로그에 한 줄씩 남긴다(순수 함수, 네트워크·파일 없음).
사용자 2026-12-26 "매일 원픽이랑 매매일지 근거를 네가 체크해줄수잇어?" — 밤 21:30 예약 작업(Claude)이 Railway 로그에서 이 줄을 읽어 차트와
견줘 의견을 보낸다. 예약 작업은 스캐너에 로그인할 수 없고(비밀번호를 맡기지 않는다) 맥은 꺼져 있을 수 있어서 로그로 건넨다.
글(근거)이 로그에 남는다 — 사용자 본인 Railway 프로젝트 안. 사진·메모(kind=note)는 안 남긴다. 0건인 날도 한 줄 남긴다(안 돈 것과 구분)."""
from __future__ import annotations

import json

RUN_HM = 21 * 60          # 21:00 KST — 20:10 확정 종가 뒤, 예약 작업(21:30) 앞(AI 판단)
TAG = "[check-feed]"
FIRST_DAYS = 3            # 처음 도는 날 되돌아볼 날 수


def due(state: dict, today: str, hm: int) -> bool:
    return not state or (state.get("day") != today and hm >= RUN_HM)


def _num(x):
    return int(x) if isinstance(x, float) and x == int(x) else x


def pick_row(r: dict) -> dict:
    return {"kind": "pick", **{k: _num(r.get(k)) for k in ("day", "code", "name", "reasons", "why", "wrong_px", "base", "updated_at")}}


def study_row(n: int, a: dict) -> dict:
    """v5.529 한 달 공부 답 — 밤 근거 체크가 수업의 질문·견줘 보기와 나란히 본다."""
    import study
    x = study.LESSONS[n - 1]
    return {"kind": "study", "n": n, "title": x["t"], "q": x["q"], "chk": x["chk"], "text": a["text"], "updated_at": a.get("updated_at")}


# v5.542 밤 근거 체크가 줄만 보고도 끝난 거래와 들고 있는 거래를 헷갈리지 않게 줄에 같이 적는다(사용자 2026-12-29 "이건 어제 정리했다고 매매일지에 썼는데")
CLOSED_GUIDE = "다 판 거래. 돌아보기만 하고 손절이나 파는 자리를 이제 적으라고 하지 않는다"
OPEN_GUIDE = "아직 들고 있는 거래. target = 일지의 파는 가격(없으면 null), stop = 손절"


def trade_row(r: dict, calc: dict, moods: list) -> dict:
    mood = lambda v: moods[v - 1] if isinstance(v, int) and 1 <= v <= len(moods) else None      # noqa: E731
    legs = lambda L: [[x["d"], _num(x["px"]), _num(x["qty"])] for x in L or []]                  # noqa: E731
    return {"kind": "trade", "id": r["id"], "code": r["code"], "name": r["name"], "buys": legs(r.get("buys")), "sells": legs(r.get("sells")),
            "stop": _num(r.get("stop")), "target": _num(r.get("target")), "closed": not calc.get("open_qty"),
            "guide": CLOSED_GUIDE if not calc.get("open_qty") else OPEN_GUIDE, "buy_mood": mood(r.get("buy_mood")), "buy_reasons": r.get("buy_reasons"), "buy_why": r.get("buy_why"),
            "sell_mood": mood(r.get("sell_mood")), "sell_reasons": r.get("sell_reasons"), "sell_why": r.get("sell_why"),
            "left": _num(calc.get("open_qty")), "avg": round(calc["avg"]) if calc.get("avg") and r.get("mkt") == "KR" else calc.get("avg"),
            "pnl": round(calc.get("pnl") or 0, 2), "pnl_pct": round(calc["pct"], 1) if calc.get("pct") is not None else None, "updated_at": r.get("updated_at")}


def lines(rows: list, since: str, today: str) -> list:
    """since(ISO 시각) 뒤에 바뀐 것만, 오래된 순. 마지막 줄은 늘 요약이다."""
    new = sorted((x for x in rows if str(x.get("updated_at") or "") > since), key=lambda x: x["updated_at"])
    return [f"{TAG} {json.dumps(x, ensure_ascii=False)}" for x in new] + [f"{TAG} {today} 끝: 새로 쓰거나 고친 것 {len(new)}건(전체 {len(rows)}건, {since} 뒤)"]


NEWS_MAX, NEWS_ITEMS, NEWS_CHARS = 6, 4, 220      # 하루에 소식을 찾을 종목 수 · 종목마다 글 수 · 글 길이(어림값)


def news_targets(rows: list, since: str) -> list:
    """v5.537 이번에 새로 쓰거나 고친 원픽·거래의 종목(겹치면 하나). 국내는 이름, 해외는 티커로 찾는다."""
    out = []
    for x in sorted((x for x in rows if x["kind"] in ("pick", "trade") and str(x.get("updated_at") or "") > since), key=lambda x: x["updated_at"], reverse=True):
        q = x.get("name") if str(x.get("code") or "")[:1].isdigit() else x.get("code")
        if q and q not in out:
            out.append(q)
    return out[:NEWS_MAX]


def news_line(q: str, d: dict) -> str:
    """텔레그램 공개 채널 글(tele_search) — 남의 주장이다. 못 읽은 것과 글이 없는 것을 구분해 남긴다."""
    if not d.get("ok"):
        return f"{TAG} {json.dumps({'kind': 'news', 'q': q, 'error': d.get('error')}, ensure_ascii=False)}"
    items = [{"at": r["at"][5:16], "ch": r["channel"], "also": len(r["also"]), **({"unsure": True} if r["unsure"] else {}), "text": " ".join(r["text"].split())[:NEWS_CHARS]} for r in d["items"][:NEWS_ITEMS]]
    return f"{TAG} {json.dumps({'kind': 'news', 'q': q, 'n7': d['n7'], 'n_read': d['n_read'], 'items': items}, ensure_ascii=False)}"
