"""v5.527 오늘 할 일 — routine.py(순수) · /api/routine · 홈의 순수 함수(node).
사보타주(PYTHONDONTWRITEBYTECODE=1, 전부 FAIL 확인 후 원복): 판 수 안 세기 / 못 읽은 기록을 0건으로 / 저절로 체크를 손으로 풀기 / 날짜를 화면이 정하기 / 지금 묶음 시각."""
import asyncio
import json
import os
import re
import shutil
import subprocess
from datetime import date, timedelta
from urllib.parse import unquote

import pytest

import app
import routine as rt

ROOT = os.path.dirname(os.path.abspath(__file__))
HUB = open(os.path.join(ROOT, "static/hub.html"), encoding="utf-8").read()
EMPTY = {"picks": {}, "pull_notes": [], "pull_empty": [], "diary": [], "drill": [], "replay": [], "lynch": [], "study": {}}
DAYS = [("2026-12-28", True), ("2026-12-29", True), ("2026-12-30", True), ("2026-12-31", False), ("2027-01-07", True), ("2027-01-08", True), ("2027-01-02", False), ("2027-01-03", False), ("2027-01-01", False), ("2027-02-02", True)]


def _tasks(day, trading, src=EMPTY, checks=None):
    return {t["id"]: t for b in rt.view(day, trading, src, checks or {}) for t in b["tasks"]}


def test_every_day_has_study_and_links_exist():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    scr, mkt = (open(os.path.join(ROOT, "static", f), encoding="utf-8").read() for f in ("screen.html", "market.html"))
    for d, tr in DAYS:
        ts = _tasks(d, tr)
        assert 3 <= len(ts) <= 12 and sum(t["min"] for t in ts.values()) <= 110, d
        assert ("study" in ts) == (rt.study.lesson_on(d) is not None) and ("drill" in ts or "late" in ts), d      # 공부가 없는 날은 없다
        for t in ts.values():
            p, _, h = t["href"].partition("#")
            assert p in paths, t
            if h:
                assert (f'data-t="{h}"' in scr) if p == "/screen" else (f'data-src="/{h}?embed=1"' in mkt), t
            assert HUB.count(f'class="tl" href="{t["href"]}"') == 1, t["href"]          # 할 일의 화면은 첫 화면 아이콘에도 있다
            assert len(t["short"]) <= 11
    assert [b["key"] for b in rt.blocks("2026-12-28", True)] == ["pre", "study", "post"] and not app._kr_trading("2027-01-01")


def test_auto_done_from_records():
    d = "2026-12-28"
    src = {**EMPTY, "picks": {d: {}}, "diary": [{"kind": "note", "d": "2026-12-27", "updated_at": d}], "drill": [{"saved_at": d + "T10"}] * 4, "lynch": [{"read_at": d + "T08:00"}],
           "pull_notes": [{"at": "2026-12-24T16:00:00"}], "replay": [{}], "study": {"2": {}}}
    t = _tasks(d, True, src)
    assert t["pick"]["done"] and t["think"]["done"] and not t["diary"]["done"] and not t["pulls"]["done"] and not t["replay"]["done"] and not t["study"]["done"]
    assert (t["drill"]["done"], t["drill"]["got"]) == (False, 4)
    assert _tasks(d, True, {**src, "drill": src["drill"] + [{"saved_at": d}]})["drill"]["done"]
    assert _tasks(d, True, {**src, "diary": [{"id": 1, "updated_at": d + "T16"}]})["diary"]["done"] and _tasks(d, True, {**src, "pull_empty": [d]})["pulls"]["done"]
    assert _tasks("2026-12-29", True, src)["study"]["done"]                                            # 2번 = 화요일 수업
    sun = "2027-01-03"
    assert not _tasks(sun, False, src)["late"]["done"] and _tasks(sun, False, {**src, "study": {str(i): {} for i in range(1, 7)}})["late"]["done"]
    u = _tasks(d, True, {**src, "picks": None})["pick"]
    assert u["unknown"] and not u["done"] and not _tasks(d, True, {**src, "picks": None}, {"pick": "x"})["pick"]["unknown"]
    s = rt.score(rt.view(d, True, src, {"cal": "x"}))
    assert (s["done"], s["total"]) == (3, 11)
    w = rt.week(d, lambda x: date.fromisoformat(x).weekday() < 5, src, {"2026-12-27": {"nextweek": "x"}})
    assert [x["d"] for x in w] == [(date(2026, 12, 28) - timedelta(days=i)).isoformat() for i in range(6, -1, -1)] and w[-1]["done"] == 2


def test_order_and_missed():
    d = "2026-12-28"
    v = lambda ck=None, tr=True: rt.view(d, tr, EMPTY, ck or {})      # noqa: E731
    pre, st, post = (["idx", "cal", "think", "cands"], ["study", "drill", "replay"], ["top30", "pulls", "pick", "diary"])
    assert rt.order(v(), 569, True) == pre + st and rt.order(v(), 570, True) == st + pre and rt.order(v(), 930, True) == post + st + pre
    assert rt.order(v({"study": 1, "idx": 1}), 929, True) == st[1:] + pre[1:]
    assert rt.missed(v({"cal": 1}), 570, True) == ["idx", "think", "cands"] and rt.missed(v(), 569, True) == [] and rt.missed(v(None, False), 1000, False) == []
    assert rt.order(rt.view("2026-12-31", False, EMPTY, {}), 480, False) == ["study", "drill", "replay", "diary"]


class _Req:
    def __init__(self, b):
        self.b = b

    async def json(self):
        return self.b


def _j(co):
    r = asyncio.run(co)
    return r.status_code, json.loads(r.body)


def test_api(monkeypatch, tmp_path):
    for k, f in (("ROUTINE_LOG_PATH", "r"), ("ONE_PICK_PATH", "o"), ("DIARY_PATH", "d"), ("DRILL_LOG_PATH", "dr"), ("REPLAY_LOG_PATH", "re"), ("LYNCH_CHECKS_PATH", "l"), ("PULL_NOTES_PATH", "p"), ("STUDY_LOG_PATH", "s")):
        monkeypatch.setattr(app, k, str(tmp_path / f"{f}.json"))
    monkeypatch.setattr(app, "_kr_trading", lambda d: True)
    monkeypatch.setattr(rt, "blocks", lambda d, t, f=rt.blocks: f("2026-12-28", True))
    c, j = _j(app.routine_get())
    assert c == 200 and j["score"]["done"] == 0 and j["order"] and j["course"]["total"] == 24 and len(j["week"]) == 7 and j["errors"] == []
    today = j["day"]
    assert _j(app.routine_check(_Req({"id": "없는것", "on": True})))[0] == 404 and not os.path.exists(app.ROUTINE_LOG_PATH)
    c, j = _j(app.routine_check(_Req({"id": "cal", "on": True, "day": "2020-01-01"})))
    assert c == 200 and j["score"]["done"] == 1 and list(app._routine_log_load()["days"]) == [today]                # 날짜는 서버가
    assert _j(app.routine_check(_Req({"id": "cal", "on": False})))[1]["score"]["done"] == 0
    with open(app.ONE_PICK_PATH, "w") as f:
        json.dump({"records": {today: {"day": today}}}, f)
    j = _j(app.routine_check(_Req({"id": "pick", "on": False})))[1]
    assert next(t for b in j["blocks"] for t in b["tasks"] if t["id"] == "pick")["done"]                           # 기록이 있으면 안 풀린다
    with open(app.DRILL_LOG_PATH, "w") as f:
        f.write("{깨짐")
    j = _j(app.routine_get())[1]
    assert j["errors"] == ["돌파 연습"] and next(t for b in j["blocks"] for t in b["tasks"] if t["id"] == "drill")["unknown"]
    with open(app.ROUTINE_LOG_PATH, "w") as f:
        f.write("[]")
    assert _j(app.routine_check(_Req({"id": "cal"})))[0] == 500 and open(app.ROUTINE_LOG_PATH).read() == "[]"
    assert app._is_bot_read_path("GET", "/api/routine") and not app._is_token_writable_path("POST", "/api/routine/check")


def J(m, src=EMPTY, checks=None, trading=True, d="2026-12-28"):
    b = rt.view(d, trading, src, checks or {})
    return {"ok": True, "min": m, "trading": trading, "blocks": b, "score": rt.score(b), "order": rt.order(b, m, trading), "missed": rt.missed(b, m, trading),
            "course": None if src["study"] is None else rt.study.summary(d, src["study"]), "week": rt.week(d, lambda x: True, src, {})}


def _node(js):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_hub_functions_in_node():
    blk = HUB[HUB.index("// ── 순수 함수("):HUB.index("// ── 순수 함수 끝")]
    d = "2026-12-28"
    allc = {t: "x" for t in _tasks(d, True)}
    a = [J(480), J(600, {**EMPTY, "drill": [{"saved_at": d}] * 2}, {"cal": 1}), J(1000, {**EMPTY, "picks": {d: 1}}, {"top30": 1}), J(1000, checks=allc), J(600, {**EMPTY, "study": None}), J(600, d="2026-12-31", trading=False)]
    h, due = _node(blk + f"\nconst A={json.dumps(a, ensure_ascii=False)};console.log(JSON.stringify([A.map(todoHtml),A.map(dueHrefs)]))")
    for x, j in zip(h, a):
        assert x.count("data-ck=") == j["score"]["total"] and "<details" not in x                       # 전부 보인다(접지 않는다)
    assert [x.count('class="go2">시작') for x in h] == [1, 1, 1, 0, 1, 1] and [x.count("놓침") for x in h] == [0, 3, 3 + 1, 0, 4, 0]
    assert "0/11" in h[0] and h[0].count('class="gr on"') == 1 and re.search(r'class="cur"><button[^>]*data-ck="idx"', h[0]) and re.search(r'class="cur"><button[^>]*data-ck="study"', h[1])
    assert "2/5" in h[1] and h[2].count('data-auto="1"') == 1 and re.search(r'class="cur"><button[^>]*data-ck="pulls"', h[2]) and "다 했어요!" in h[3]
    assert "1. 지수부터 보기" in h[0] and "0/24" in h[0] and "밀림 3" in h[5] and "못 읽었어요: 오늘의 수업" in h[4] and "한 달 공부" not in h[4]
    assert due[0] == ["/market#leaders", "/market#calendar", "/lynch", "/screen#tmr"] and due[2] == ["/pulls", "/diary"] and due[3] == []


def test_step_bar_in_node():
    ui = open(os.path.join(ROOT, "static/ui.js"), encoding="utf-8").read()
    fn = ui[ui.index("  function stepBar("):ui.index("  async function steps(")]
    d = "2026-12-28"
    c = [(J(480), "/market", "#leaders"), (J(480, checks={"idx": 1}), "/market", "#leaders"), (J(480), "/market", "#money"), (J(600), "/diary", ""), (J(940), "/diary", ""), (J(480), "/hub", ""), ({"ok": False}, "/pick", ""),
         (J(940, checks={t: 1 for t in _tasks(d, True)}), "/diary", ""), (J(600, checks={t: 1 for t in ("idx", "cal", "think", "cands", "study", "drill", "replay")}), "/study", ""), (J(600), "/study", "")]
    o = _node(fn + f"\nconsole.log(JSON.stringify({json.dumps(c, ensure_ascii=False)}.map(x=>stepBar(...x))))")
    assert o[0] == {"count": "0/11", "text": "지수 먼저 보기", "btn": "했어요", "check": "idx"} and o[1] == {"count": "1/11", "text": "지수 먼저 보기 끝", "btn": "다음: 강했던 섹터", "href": "/market#calendar"}
    assert o[2] is None and o[3] is None and o[4]["check"] == "diary" and o[5] is None and o[6] is None
    assert o[7]["text"] == "오늘 할 일 끝!" and o[7]["href"] == "/hub" and o[8]["text"] == "여기까지 끝" and o[9] is None            # 수업은 답을 써야 끝난다
    assert ui.count("if (!embed) steps();") == 1
