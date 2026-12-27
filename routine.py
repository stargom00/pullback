"""v5.527~529 오늘 할 일 — 하루 루틴 한 목록(순수 함수, 네트워크·파일 없음).
사용자 2026-12-27 "매일 스케쥴로 내가 뭘해야하는지 테스크를 만들어봐" → "글로 장황하게 써있어서 정리가 안됨" → "아니 많은건 괜찮아. 내가
해야할일들을 정리가 안되서 자꾸 놓치는거야 … 공부도 넣었어? 적은양을 하지말고 체크리스트처럼 내가 꾸준히 할수잇는 시스템을 만들어야돼".

- 양을 줄이거나 접지 않는다. 세 묶음(아침 · 공부 · 장 끝나고) 전부 보이고, 이름은 짧게, 설명 글은 안 붙인다.
- 저절로 체크: auto = 그날 기록이 있으면 끝, open = 그 화면을 열면 끝, check = 손으로.
- 홈(/hub) · 페이지 아래 이어가기 줄(ui.js) · 얼마냐봇이 이 목록 하나를 같이 쓴다. 바꿀 때는 여기만. 분(min)·판 수는 Claude 어림값.
- 시간은 접속 기록(07~17시 KST)에 맞췄다. 18시 뒤 할 일은 없다."""
from __future__ import annotations

from datetime import date, timedelta

import study

DRILL_N = 5
KEEP_DAYS = 400
PRE_END, POST_FROM = 570, 930          # 09:30 · 15:30


def _t(id_, short, href, mins, by, need=1):
    return {"id": id_, "short": short, "href": href, "min": mins, "by": by, "need": need}


LESSON = _t("study", "오늘의 수업", "/study", 20, "auto")
DRILL = _t("drill", f"돌파 연습 {DRILL_N}판", "/drill", 25, "auto", DRILL_N)
REPLAY = _t("replay", "1분봉 1판", "/replay", 10, "auto")
DIARY = _t("diary", "일지 한 줄", "/diary", 5, "auto")
TRACK = _t("track", "내 선 정리", "/track", 7, "open")
WEEK = _t("week", "눌림 채점표", "/pulls", 7, "check")
EXTRA = {1: _t("company", "회사 하나 보기", "/company", 7, "open"), 2: TRACK, 3: _t("watch", "관찰종목 정리", "/watch", 5, "open"), 4: WEEK}


def blocks(day: str, trading: bool) -> list:
    wd = date.fromisoformat(day).weekday()
    lesson = [LESSON] if study.lesson_on(day) else []
    if trading:
        return [
            {"key": "pre", "title": "아침", "when": "8:00", "tasks": [
                _t("idx", "지수 먼저 보기", "/market#leaders", 2, "open"), _t("cal", "강했던 섹터", "/market#calendar", 2, "open"),
                _t("think", "기사 하나", "/lynch", 6, "auto"), _t("cands", "볼 종목 3개", "/screen#tmr", 5, "open")]},
            {"key": "study", "title": "공부", "when": "11:00", "tasks": lesson + [DRILL, REPLAY] + ([EXTRA[wd]] if wd in EXTRA else [])},
            {"key": "post", "title": "장 끝나고", "when": "3:40", "tasks": [
                _t("top30", "돈 몰린 곳", "/market#top30", 3, "open"), _t("pulls", "눌림 판단", "/pulls", 5, "auto"),
                _t("pick", "원픽 고르기", "/pick", 10, "auto"), DIARY]}]
    if wd == 5:
        ts = lesson + [DRILL, REPLAY, _t("report", "주간 실험 결과", "/mock", 5, "check"), {**DIARY, "short": "이번 주 돌아보기"}]
    elif wd == 6:
        ts = [_t("late", "밀린 수업 따라잡기", "/study", 20, "auto"), _t("nextweek", "다음 주 섹터 하나", "/market#calendar", 5, "open"), TRACK]
    else:
        ts = lesson + [DRILL, REPLAY, DIARY]
    return [{"key": "study", "title": "토요일" if wd == 5 else "일요일" if wd == 6 else "쉬는 날", "when": "11:00", "tasks": ts}]


def evidence(day: str, src: dict) -> dict:
    """그날 기록이 몇 건인지 {할 일 id: 수}. src = {picks: {날: 기록}, pull_notes, diary, drill, replay, lynch, study} — 못 읽은 것은 None(셀 수 없음)."""
    on = lambda v: str(v or "")[:10] == day      # noqa: E731
    n = lambda key, f: None if src.get(key) is None else sum(bool(f(x)) for x in src[key])      # noqa: E731
    st = src.get("study")
    return {"pick": None if src.get("picks") is None else int(day in src["picks"]),
            "pulls": 1 if day in (src.get("pull_empty") or ()) else n("pull_notes", lambda x: on(x.get("at"))),      # 새로 닿은 종목이 없던 날은 할 일이 없다
            "diary": n("diary", lambda x: x.get("d") == day if x.get("kind") == "note" else on(x.get("updated_at"))),
            "drill": n("drill", lambda x: on(x.get("saved_at"))),
            "replay": n("replay", lambda x: on(x.get("saved_at"))),
            "think": n("lynch", lambda x: on(x.get("read_at"))),
            "study": None if st is None else int(str(study.lesson_on(day)) in st),      # 늦게 써도 그날 수업이 채워진다
            "late": None if st is None else int(not study.late(day, st))}


def view(day: str, trading: bool, src: dict, checks: dict) -> list:
    """화면·봇용 묶음 — 할 일마다 done, got(기록 수). checks = 손으로·열어서 체크한 {id: 시각}. 기록을 못 읽은 할 일은 unknown."""
    ev, out = evidence(day, src), []
    for b in blocks(day, trading):
        ts = []
        for t in b["tasks"]:
            got = ev.get(t["id"]) if t["by"] == "auto" else None
            ts.append({**t, "got": got, "done": t["id"] in checks or (got or 0) >= t["need"], "unknown": t["by"] == "auto" and got is None and t["id"] not in checks})
        out.append({**b, "tasks": ts})
    return out


def order(bl: list, minute: int, trading: bool) -> list:
    """지금부터 할 차례(안 끝난 할 일 id). 지금 시간의 묶음 → 공부 → 놓친 아침. 장이 안 끝났으면 '장 끝나고'는 아직 없다."""
    want = ("pre" if minute < PRE_END else "post" if minute >= POST_FROM else "study") if trading else "study"
    keys = [want] + [k for k in ("study", "pre", "post") if k != want and not (k == "post" and trading and minute < POST_FROM)]
    return [t["id"] for k in keys for b in bl if b["key"] == k for t in b["tasks"] if not t["done"]]


def missed(bl: list, minute: int, trading: bool) -> list:
    """때가 지났는데 안 한 할 일 id(아침 묶음만 때가 정해져 있다)."""
    return [t["id"] for b in bl if b["key"] == "pre" and trading and minute >= PRE_END for t in b["tasks"] if not t["done"]]


def score(bl: list) -> dict:
    ts = [t for b in bl for t in b["tasks"]]
    return {"done": sum(t["done"] for t in ts), "total": len(ts), "min_left": sum(t["min"] for t in ts if not t["done"])}


def week(day: str, is_trading, src: dict, log: dict, n: int = 7) -> list:
    d0 = date.fromisoformat(day)
    out = []
    for i in range(n - 1, -1, -1):
        d = (d0 - timedelta(days=i)).isoformat()
        out.append({"d": d, **score(view(d, is_trading(d), src, log.get(d) or {}))})
    return out


def can_check(day: str, trading: bool, id_: str) -> bool:
    return any(t["id"] == id_ for b in blocks(day, trading) for t in b["tasks"])
