"""v5.529 한 달 공부 — study.py(순수) · /api/study · 화면 순수 함수(node) · 밤 체크로 넘기는 줄."""
import asyncio
import json
import os
import shutil
import subprocess
from datetime import date

import pytest

import app
import check_feed as cf
import study as st

SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static/study.html"), encoding="utf-8").read()


def test_calendar_and_content():
    assert len(st.LESSONS) == 24 and len(st.WEEKS) == 4
    days = [st.day_of(n) for n in range(1, 25)]
    assert days[0] == "2026-12-28" and days[5] == "2027-01-02" and days[6] == "2027-01-04" and days[-1] == "2027-01-23"
    assert all(date.fromisoformat(d).weekday() != 6 and st.lesson_on(d) == i for i, d in enumerate(days, 1))
    assert [st.lesson_on(d) for d in ("2026-12-27", "2027-01-03", "2027-01-24", "2027-01-25")] == [None] * 4
    paths = {getattr(r, "path", None) for r in app.app.routes}
    for x in st.LESSONS:
        assert x["href"].split("#")[0] in paths and len(x["do"]) == 3 and len(x["chk"]) == 3 and len(x["say"]) == 2, x["t"]
        assert all(c not in json.dumps(x, ensure_ascii=False) for c in "—–;"), x["t"]
        assert max(map(len, x["say"] + x["do"] + x["chk"])) <= 62, x["t"]


def test_late_and_hidden_check():
    a = {"1": {"text": "x"}, "9": {"text": "미리"}}
    assert st.late("2026-12-28", {}) == [] and st.late("2026-12-31", a) == [2, 3]
    v = st.view("2026-12-30", a)
    assert [x["state"] for x in v[:4]] == ["done", "late", "today", "next"] and v[8]["state"] == "done"
    assert v[0]["chk"] and all(x["chk"] is None for x in v if not x["answer"])      # 답을 쓰기 전엔 안 보인다
    assert st.clean({"n": 1, "text": " 짧 "})[2] and st.clean({"n": 25, "text": "길게 씁니다"})[2] and st.clean({"n": True, "text": "길게 씁니다"})[2] and st.clean({"n": 3, "text": " 길게 씁니다 "}) == (3, "길게 씁니다", None)


class _Req:
    def __init__(self, b):
        self.b = b

    async def json(self):
        return self.b


def _j(co):
    r = asyncio.run(co)
    return r.status_code, json.loads(r.body)


def test_api(monkeypatch, tmp_path):
    p = str(tmp_path / "s.json")
    monkeypatch.setattr(app, "STUDY_LOG_PATH", p)
    assert _j(app.study_get())[1]["done"] == 0 and _j(app.study_answer(_Req({"n": 1, "text": ""})))[0] == 400 and not os.path.exists(p)
    assert _j(app.study_answer(_Req({"n": 1, "text": "처음 쓴 답"})))[1]["lessons"][0]["chk"]
    j = _j(app.study_answer(_Req({"n": 1, "text": "고친 답이에요"})))[1]
    a = j["lessons"][0]["answer"]
    assert (a["text"], a["first"], j["done"]) == ("고친 답이에요", "처음 쓴 답", 1)
    row = cf.study_row(1, a)
    assert (row["kind"], row["title"], row["text"]) == ("study", "지수부터 보기", "고친 답이에요") and len(cf.lines([row], "2020", "d")) == 2
    open(p, "w").write("[]")
    assert _j(app.study_answer(_Req({"n": 2, "text": "저장되면 안 됨"})))[0] == 500 and open(p).read() == "[]"
    assert app._is_bot_read_path("GET", "/api/study") and not app._is_token_writable_path("POST", "/api/study/answer")


def test_page_in_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    mk = lambda day, a: {"day": day, "weeks": st.WEEKS, "lessons": st.view(day, a), **st.summary(day, a)}      # noqa: E731
    A = {"text": "<b>답", "first": "옛 답"}
    c = [mk("2026-12-27", {}), mk("2026-12-30", {"1": A}), mk("2026-12-30", {"1": A, "3": A}), mk("2027-01-03", {str(i): A for i in range(1, 7)}), mk("2027-02-01", {str(i): A for i in range(1, 25)})]
    js = blk + f"\nconst C={json.dumps(c, ensure_ascii=False)};console.log(JSON.stringify([C.map(pickN),C.map(topText),listHtml(C[1],3),lessonHtml(C[1].lessons[0],null),lessonHtml(C[1].lessons[1],'쓰던 글')]))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    n, top, ls, done, new = json.loads(r.stdout)
    assert n == [1, 3, 2, 7, 24] and "미리 해도 돼요" in top[0] and "밀린 수업 1개" in top[1] and "24/24" in top[4]
    assert ls.count("data-n=") == 24 and ls.count("밀림") == 1 and ls.count(">오늘<") == 1
    assert "&lt;b&gt;답" in done and "견줘 보기. 내 답에" in done and "옛 답" in done and "쓰던 글" in new and "견줘 보기. 내 답에" not in new
