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
EMPTY = {"picks": {}, "pull_notes": [], "pull_empty": [], "diary": [], "drill": [], "replay": [], "lynch": []}
DAYS = [("2026-12-28", True), ("2026-12-29", True), ("2026-12-30", True), ("2026-12-31", True), ("2027-01-08", True), ("2027-01-02", False), ("2027-01-03", False), ("2027-01-01", False)]


def _tasks(day, trading, src=EMPTY, checks=None):
    return {t["id"]: t for b in rt.view(day, trading, src, checks or {}) for t in b["tasks"]}


def test_every_day_is_small_and_links_exist():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    scr, mkt = (open(os.path.join(ROOT, "static", f), encoding="utf-8").read() for f in ("screen.html", "market.html"))
    for d, tr in DAYS:
        ts = _tasks(d, tr)
        assert 2 <= len(ts) <= 9 and sum(t["min"] for t in ts.values()) <= 65 and 1 <= sum(t["core"] for t in ts.values()) <= 3, d
        for t in ts.values():
            p, _, h = t["href"].partition("#")
            assert p in paths, t
            if h:
                assert (f'data-t="{h}"' in scr) if p == "/screen" else (f'data-src="/{h}?embed=1"' in mkt), t
            assert HUB.count(f'class="tl" href="{t["href"]}"') == 1, t["href"]          # 할 일의 화면은 첫 화면 아이콘에도 있다
            assert "—" not in t["title"] + t["how"]
    core = [t["id"] for t in _tasks("2026-12-28", True).values() if t["core"]]
    assert core == ["pulls", "pick", "diary"]


def test_auto_done_from_records():
    d = "2026-12-28"
    src = {**EMPTY, "picks": {d: {}}, "diary": [{"kind": "note", "d": "2026-12-27", "updated_at": d}], "drill": [{"saved_at": d + "T10"}] * 2, "lynch": [{"read_at": d + "T08:00"}],
           "pull_notes": [{"at": "2026-12-24T16:00:00"}], "replay": [{}]}
    t = _tasks(d, True, src)
    assert t["pick"]["done"] and t["think"]["done"] and not t["diary"]["done"] and not t["pulls"]["done"] and not t["replay"]["done"]
    assert (t["drill"]["done"], t["drill"]["got"]) == (False, 2)
    assert _tasks(d, True, {**src, "drill": src["drill"] + [{"saved_at": d}]})["drill"]["done"]
    assert _tasks(d, True, {**src, "diary": [{"id": 1, "updated_at": d + "T16"}]})["diary"]["done"] and _tasks(d, True, {**src, "pull_empty": [d]})["pulls"]["done"]
    u = _tasks(d, True, {**src, "picks": None})["pick"]
    assert u["unknown"] and not u["done"] and not _tasks(d, True, {**src, "picks": None}, {"pick": "x"})["pick"]["unknown"]
    s = rt.score(rt.view(d, True, src, {"cal": "x"}))
    assert (s["done"], s["total"], s["core_done"], s["core"]) == (3, 9, 1, 3)
    w = rt.week(d, lambda x: date.fromisoformat(x).weekday() < 5, src, {"2026-12-27": {"nextweek": "x"}})
    assert [x["d"] for x in w] == [(date(2026, 12, 28) - timedelta(days=i)).isoformat() for i in range(6, -1, -1)] and w[-2]["core_done"] == 1 and w[-1]["done"] == 2


class _Req:
    def __init__(self, b):
        self.b = b

    async def json(self):
        return self.b


def _j(co):
    r = asyncio.run(co)
    return r.status_code, json.loads(r.body)


def test_api(monkeypatch, tmp_path):
    for k, f in (("ROUTINE_LOG_PATH", "r"), ("ONE_PICK_PATH", "o"), ("DIARY_PATH", "d"), ("DRILL_LOG_PATH", "dr"), ("REPLAY_LOG_PATH", "re"), ("LYNCH_CHECKS_PATH", "l"), ("PULL_NOTES_PATH", "p")):
        monkeypatch.setattr(app, k, str(tmp_path / f"{f}.json"))
    monkeypatch.setattr(app, "_kr_trading", lambda d: True)
    c, j = _j(app.routine_get())
    assert c == 200 and j["score"]["done"] == 0 and len(j["week"]) == 7 and j["errors"] == []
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


def test_hub_functions_in_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = HUB[HUB.index("// ── 순수 함수("):HUB.index("// ── 순수 함수 끝")]
    d = "2026-12-28"

    def J(m, src=EMPTY, checks=None, trading=True):
        b = rt.view(d, trading, src, checks or {})
        return {"min": m, "trading": trading, "blocks": b, "score": rt.score(b), "week": rt.week(d, lambda x: True, src, {})}
    allc = {t: "x" for t in _tasks(d, True)}
    post = {"top30": 1, "pulls": 1, "pick": 1, "diary": 1}
    a = [J(480), J(569), J(570), J(930), J(1000, checks=post), J(1000, checks=allc), J(600, trading=False), J(1000, {**EMPTY, "picks": {d: 1}, "drill": [{"saved_at": d}]}, {"cal": 1})]
    js = blk + f"\nconst A={json.dumps(a, ensure_ascii=False)};console.log(JSON.stringify([A.map(curBlock),todoHtml(A[7],false),todoHtml(A[5],true),dueHrefs(A[3])]))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    cur, h, full, due = json.loads(r.stdout)
    assert cur == ["pre", "pre", "study", "post", "study", "post", "study", "post"]
    assert h.count("<details") == 3 and h.count(" open>") == 1 and '<details data-b="post" open>' in h and "1/3" in h and h.count('aria-checked="true"') == 2 and h.count('data-auto="1"') == 1
    assert full.count(" open>") == 3 and "다 했어요" in full and due == ["/market#top30", "/pulls", "/pick", "/diary"]
    assert re.search(r'<a href="/market#calendar" data-go="cal" data-by="open">', h) and unquote(due[0]) == "/market#top30"
