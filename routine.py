"""v5.527~528 오늘 할 일 — 하루 루틴 한 목록(순수 함수, 네트워크·파일 없음).
사용자 2026-12-27 "매일 스케쥴로 내가 뭘해야하는지 테스크를 만들어봐. 만들어놓은게 많아서 헷갈리고있어 … 매일 루틴을 만들어서 나에게 보여줘. 만들어놓은걸 어떻게 공부하고 활용해야할지 연구해봐".

- 시간은 최근 7일 접속 기록에 맞췄다: 07~17시(KST)에만 열었고 15~16시가 가장 많다. 18시 뒤엔 거의 안 열어서 저녁 할 일은 없다(봇만 정리해 보낸다).
- 하루 세 묶음(장 시작 전 · 장 끝나고 · 공부), 바쁜 날은 ★ 세 개만. 셋 다 "먼저 판단하고 나중에 답을 받는" 일이다.
- v5.528(2026-12-27 "글로 장황하게 써있어서 정리가 안됨 … 쉽게 루틴을 이어갈 수 잇는 효과적인 방법"): 화면·봇에는 ★ 세 개(core)만 짧은 이름(short)으로, 장 끝나고 한 자리에서 이어서. 나머지는 "시간 남으면"에 접는다.
- 되도록 저절로 체크된다: auto = 그날 기록이 있으면 끝, open = 그 화면을 열면 끝, check = 손으로.
- 홈(/hub)과 얼마냐봇이 이 목록 하나를 같이 쓴다. 할 일을 바꿀 때는 여기만. 분(min)·판 수는 Claude 어림값."""
from __future__ import annotations

from datetime import date, timedelta

DRILL_N = 3
KEEP_DAYS = 400


SHORT = {"pulls": "눌림 판단", "pick": "원픽 고르기", "diary": "일지 한 줄", "drill": f"돌파 연습 {DRILL_N}판", "replay": "1분봉 1판", "company": "회사 하나 보기", "track": "내 선 정리",
         "week": "채점표 보기", "cal": "강했던 섹터", "think": "기사 하나", "cands": "볼 종목 3개", "top30": "돈 몰린 곳", "report": "주간 결과 읽기", "nextweek": "다음 주 섹터 하나"}


def _t(id_, title, how, href, mins, by, core=False, need=1):
    return {"id": id_, "short": SHORT[id_], "title": title, "how": how, "href": href, "min": mins, "by": by, "core": core, "need": need}


PULLS = _t("pulls", "눌림 종목에 살 만함 / 아님", "이유 한 줄까지. 결과는 5일 뒤 저절로 채점돼요", "/pulls", 5, "auto", True)
PICK = _t("pick", "오늘의 원픽 하나", "근거와 틀렸다고 볼 가격을 적어요. 밤에 Claude가 근거를 따져요", "/pick", 10, "auto", True)
DIARY = _t("diary", "일지 한 줄", "매매가 없었으면 오늘 배운 것 한 줄", "/diary", 5, "auto", True)
DRILL = _t("drill", f"돌파 연습 {DRILL_N}판", "사기 전에 손절부터 정해요", "/drill", 15, "auto", need=DRILL_N)
REPLAY = _t("replay", "1분봉 훈련 1판", "멈추고 다음 봉을 먼저 말해 봐요", "/replay", 10, "auto")
STUDY = {0: REPLAY,
         1: _t("company", "모르는 주도주 회사 하나 보기", "뭐 해서 돈 버는지 한 문장으로", "/company", 7, "open"),
         2: _t("track", "내 선 점검", "가격이 멀어진 선은 지우고, 가까운 선만 남겨요", "/track", 7, "open"),
         3: REPLAY,
         4: _t("week", "이번 주 채점표 보기", "내 판단과 결과가 갈린 종목 하나를 골라 이유 찾기", "/pulls", 10, "open")}


def blocks(day: str, trading: bool) -> list:
    wd = date.fromisoformat(day).weekday()
    if trading:
        return [
            {"key": "pre", "title": "장 시작 전", "when": "8:00~9:00", "tasks": [
                _t("cal", "어제 강했던 섹터 보기", "맨 위 섹터와 주도주 두 개만 기억해요", "/market#calendar", 2, "open"),
                _t("think", "기사 하나 읽고 내 생각 한 줄", "답을 보기 전에 어떤 종목이 떠오르는지 먼저", "/lynch", 6, "auto"),
                _t("cands", "오늘 볼 종목 3개 정하기", "3개만. 나머지는 안 봐도 돼요", "/screen#tmr", 5, "open")]},
            {"key": "post", "title": "장 끝나고", "when": "15:40~17:00", "tasks": [
                _t("top30", "오늘 돈이 몰린 곳 보기", "1위 섹터가 왜 올랐는지 한마디로", "/market#top30", 3, "open"), PULLS, PICK, DIARY]},
            {"key": "study", "title": "공부", "when": "아무 때나", "tasks": [DRILL, STUDY.get(wd, REPLAY)]}]
    if wd == 5:
        return [{"key": "study", "title": "토요일", "when": "아무 때나", "tasks": [
            {**DIARY, "title": "이번 주 돌아보기 한 줄", "how": "되풀이한 실수 하나만 골라요"},
            _t("report", "주간 실험 결과 읽기", "오후 1시 반쯤 Claude 앱으로 와요", "/mock", 5, "check"), DRILL]}]
    if wd == 6:
        return [{"key": "study", "title": "일요일", "when": "아무 때나", "tasks": [
            _t("nextweek", "다음 주에 볼 섹터 하나 고르기", "며칠째 이어지는지 보고 하나만", "/market#calendar", 5, "open", True), STUDY[2]]}]
    return [{"key": "study", "title": "장 쉬는 날", "when": "아무 때나", "tasks": [DRILL, REPLAY, DIARY]}]


def evidence(day: str, src: dict) -> dict:
    """그날 기록이 몇 건인지 {할 일 id: 수}. src = {picks: {날: 기록}, pull_notes, diary, drill, replay, lynch} — 못 읽은 것은 None(셀 수 없음)."""
    on = lambda v: str(v or "")[:10] == day      # noqa: E731
    n = lambda key, f: None if src.get(key) is None else sum(bool(f(x)) for x in src[key])      # noqa: E731
    return {"pick": None if src.get("picks") is None else int(day in src["picks"]),
            "pulls": 1 if day in (src.get("pull_empty") or ()) else n("pull_notes", lambda x: on(x.get("at"))),      # 새로 닿은 종목이 없던 날은 할 일이 없다
            "diary": n("diary", lambda x: x.get("d") == day if x.get("kind") == "note" else on(x.get("updated_at"))),
            "drill": n("drill", lambda x: on(x.get("saved_at"))),
            "replay": n("replay", lambda x: on(x.get("saved_at"))),
            "think": n("lynch", lambda x: on(x.get("read_at")))}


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


def score(bl: list) -> dict:
    ts = [t for b in bl for t in b["tasks"]]
    core = [t for t in ts if t["core"]]
    return {"done": sum(t["done"] for t in ts), "total": len(ts), "core_done": sum(t["done"] for t in core), "core": len(core),
            "min_left": sum(t["min"] for t in ts if not t["done"])}


def week(day: str, is_trading, src: dict, log: dict, n: int = 7) -> list:
    d0 = date.fromisoformat(day)
    out = []
    for i in range(n - 1, -1, -1):
        d = (d0 - timedelta(days=i)).isoformat()
        out.append({"d": d, **score(view(d, is_trading(d), src, log.get(d) or {}))})
    return out


def can_check(day: str, trading: bool, id_: str) -> bool:
    return any(t["id"] == id_ for b in blocks(day, trading) for t in b["tasks"])
