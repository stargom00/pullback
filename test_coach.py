"""v5.541 코치 한 줄 — 습관 세기, 하루 하나, 두 주에 하나, 1,000억 묶음, 화면(node)."""
import asyncio
import json
import os
import shutil
import subprocess

import pytest

import app
import coach

ROOT = os.path.dirname(os.path.abspath(__file__))
TR = lambda d: __import__("datetime").date.fromisoformat(d).weekday() < 5      # noqa: E731


def rec(i, day="2027-01-05", why="섹터", stop=9500, sells=(), mood=4, qty=10, **k):
    return {"id": i, "code": "005930", "name": "가", "mkt": "KR", "buys": [{"d": day, "px": 10000, "qty": qty}], "sells": [{"d": d, "px": 11000, "qty": q} for d, q in sells],
            "stop": stop, "stop0": stop, "buy_why": why, "sell_why": "", "buy_mood": mood, **k}


def by(v):
    return {h["id"]: h for h in v["habits"]}


def test_marks_from_records():
    ds = [rec(1, why="눌림"), rec(2, why="절반은 11,000에 매도"), rec(3, plan_id=7, why="x"), rec(4, plan_id=8, why="x"), rec(5, stop=None, mood=1), {"id": 9, "kind": "note"}]
    mk = coach.marks({"diary": ds, "plans": [{"id": 7, "targets": [{"px": 1}]}, {"id": 8, "targets": []}], "picks": None, "study": None}, "2027-01-08", 30000, TR)
    assert mk["target"] == [False, True, True, False, False] and mk["stop"] == [True] * 4 + [False] and mk["calm"][-1] is False and mk["pick"] == [] == mk["study"]
    assert mk["risk"] == [True] * 4 and coach.marks({"diary": [rec(1, qty=100)]}, "2027-01-08", 30000, TR)["risk"] == [False]
    assert coach.marks({"diary": [rec(1, "2026-12-23", qty=100)]}, "2027-01-08", 30000, TR)["risk"] == []      # 규칙 전에 산 것은 안 센다


def test_raise_stop_after_half():
    f = lambda **k: coach.marks({"diary": [rec(1, **k)]}, "2027-01-20", 30000, TR)["raise"]      # noqa: E731
    half = (("2027-01-06", 5),)
    assert f(sells=half) == [False] and f(sells=half) and f(sells=(("2027-01-06", 10),)) == []                 # 한 번에 다 판 것은 해당 없음
    r = {**rec(1, sells=half), "stop": 10200}
    assert coach.marks({"diary": [r]}, "2027-01-20", 30000, TR)["raise"] == [True]


def test_kinds_and_daily_rotation():
    ds = [rec(i, why="" if i % 2 else "x", stop=None if i < 2 else 9500) for i in range(6)]
    v = coach.view({"diary": ds, "picks": {}, "study": {}}, [], "2027-01-08", 30000, TR)
    h = by(v)
    assert h["target"]["kind"] == "miss" and h["stop"]["kind"] == "good" and h["stop"]["streak"] == 4 and h["target"]["say"] == "가, 가, 가, 가, 가, 가에 아직 없음"
    sold = [{**r, "sells": [{"d": "2027-01-06", "px": 9900, "qty": 10}]} for r in ds]      # 들고 있는 것이 없으면 되풀이를 돌아가며
    names = {coach.view({"diary": sold, "picks": {}, "study": {}}, [], f"2027-01-{d:02d}", 30000, TR)["focus"]["name"] for d in range(6, 9)}
    assert len(names) == 3                                                               # 되풀이 셋을 날마다 돌아가며
    empty = coach.view({"diary": [], "picks": None, "study": None}, [], "2027-01-08", 30000, TR)
    assert empty["focus"] is None and empty["praise"] is None
    assert coach.view({"diary": []}, [{"kind": "miss", "name": "공시", "tip": "t", "n": 3}, {"kind": "miss", "name": "한 번", "tip": "t", "n": 1}], "2027-01-08", 30000, TR)["focus"]["name"] == "공시"


def test_steps_one_at_a_time():
    st = lambda d: [s["state"] for s in coach.view({"diary": []}, [], d, 30000, TR)["steps"]]      # noqa: E731
    assert st("2026-12-29") == ["now"] + ["next"] * 5 and st("2027-01-11")[:3] == ["done", "now", "next"]


def test_strong_groups_real_day():
    """2026-12-29 실제 여덟 종목 — 한 종목은 한 묶음에만(금액 큰 섹터가 먼저), 나머지는 혼자."""
    R = lambda n, v, *t: {"code": n, "name": n, "value": v, "chg": 20, "tag": {"themes": list(t)}}      # noqa: E731
    s = coach.strong([R("제논", 5920), R("한화솔루션", 3355, "태양광"), R("인터엑스", 2881, "로봇"), R("서진시스템", 2355, "반도체 장비·소재", "ESS"), R("데스틴파워", 2261, "ESS"),
                      R("스피어", 1331, "우주항공"), R("HD현대에너지솔루션", 1217, "태양광", "ESS"), R("OCI홀딩스", 1211, "태양광")])
    assert [(g["name"], len(g["rows"])) for g in s["groups"]] == [("ESS", 3), ("태양광", 2)] and [r["name"] for r in s["solo"]] == ["제논", "인터엑스", "스피어"] and s["n"] == 8


def test_notes_file_and_routes(monkeypatch, tmp_path):
    n = json.load(open(os.path.join(ROOT, "coach_notes.json"), encoding="utf-8"))["items"]
    assert n and all(x["kind"] in ("miss", "good") and x["name"] and x["tip"] and isinstance(x["n"], int) for x in n)
    for k, f in (("DIARY_PATH", "d.json"), ("PLANS_PATH", "p.json"), ("ONE_PICK_PATH", "o.json"), ("STUDY_LOG_PATH", "s.json"), ("LYNCH_CHECKS_PATH", "l.json"), ("DRILL_LOG_PATH", "r.json"), ("REPLAY_LOG_PATH", "e.json"), ("ROUTINE_LOG_PATH", "t.json")):
        monkeypatch.setattr(app, k, str(tmp_path / f))
    (tmp_path / "d.json").write_text(json.dumps([rec(1), rec(2)]))
    j = json.loads(asyncio.run(app.coach_api()).body)
    assert j["ok"] and by(j)["target"]["kind"] == "miss"
    r = json.loads(asyncio.run(app.routine_get()).body)
    assert r["ok"] and r["coach"]["focus"] and r["coach"]["step"]["t"]
    monkeypatch.setattr(app, "COACH_NOTES_PATH", str(tmp_path / "none.json"))
    r = json.loads(asyncio.run(app.routine_get()).body)
    assert r["ok"] and r["coach"] is None                                                # 코치가 실패해도 할 일은 나온다
    assert {"/api/coach", "/api/strong-today"} <= set(app._BOT_READ_EXACT_PATHS)


def _node(page, expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    s = open(os.path.join(ROOT, "static", page), encoding="utf-8").read()
    r = subprocess.run(["node", "-"], input=("" if "function esc" in s[s.index("// ── 순수 함수"):] else "const esc=x=>String(x??'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');\n") + s[s.index("// ── 순수 함수"):s.index("// ── 순수 함수 끝")] + f"\nconsole.log(JSON.stringify({expr}))", capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-500:]
    return json.loads(r.stdout)


def test_screens():
    v = coach.view({"diary": [rec(i) for i in range(4)]}, [], "2027-01-08", 30000, TR)
    h = _node("hub.html", "coachHtml(%s)" % json.dumps({"focus": v["focus"], "praise": v["praise"]}))
    assert "오늘 챙길 것" in h and "파는 자리 적기" in h and "잘하는 것" in h and _node("hub.html", "coachHtml(null)") == ""
    b = _node("study.html", "coachBox(%s)" % json.dumps(v))
    assert "또 빠짐" in b and "4번 이어서 지킴" in b and b.count("<li") == 6 and b.count('class="now"') == 1
    t = _node("top30.html", "strongHtml(%s)" % json.dumps({"day": "2026-12-29", **coach.strong([{"code": "1", "name": "<b>", "value": 3000, "chg": 20, "tag": {"themes": ["태양광"]}}, {"code": "2", "name": "나", "value": 2000, "chg": 18, "tag": {"themes": ["태양광"]}}])}))
    assert "태양광 2개" in t and "<b></a>" not in t and "오늘은 없어요" in _node("top30.html", 'strongHtml({day:"d",n:0,groups:[],solo:[]})')


def test_sold_out_trade_is_not_nagged():
    """2026-12-29 실제 두 거래: 한국정보인증(다 팔고 '목표 도달·계획대로'라고 적음)과 한국항공우주(9주 보유)."""
    cert = {"id": 1, "code": "053300", "name": "한국정보인증", "mkt": "KR", "stop": 8700, "stop0": 8700, "buy_mood": 3, "sell_why": "1차 매도구간", "sell_reasons": ["목표 도달", "계획대로"],
            "buy_why": "1차에서 너무 많은 물량을 판것 같다.", "buys": [{"d": "2026-12-16", "px": 9040, "qty": 94}, {"d": "2026-12-24", "px": 9960, "qty": 10}],
            "sells": [{"d": "2026-12-21", "px": 10140, "qty": 56}, {"d": "2026-12-22", "px": 10920, "qty": 8}, {"d": "2026-12-28", "px": 10070, "qty": 40}]}
    kai = {"id": 2, "code": "047810", "name": "한국항공우주", "mkt": "KR", "stop": 101900, "stop0": 101900, "buy_mood": 4, "buy_why": "저점에서 지지확인(3바닥)확인 후 진입. 20, 60선 위", "buys": [{"d": "2026-12-23", "px": 108078, "qty": 9}], "sells": []}
    src = {"diary": [cert, kai], "plans": []}
    assert coach.marks(src, "2026-12-29", 30000, TR)["target"] == [True, False]
    assert coach.open_todo(src) == {"target": ["한국항공우주"], "stop": [], "raise": [], "why": []}
    assert coach.open_todo({"diary": [cert, {**kai, "target": 120000}]})["target"] == []
    old = {**cert, "sell_reasons": [], "id": 3}                                          # 파는 자리 없이 판 옛 거래 둘 — 되풀이로는 세지만 종목 이름은 안 부른다
    h = by(coach.view({"diary": [old, {**old, "id": 4}]}, [], "2026-12-29", 30000, TR))["target"]
    assert h["kind"] == "miss" and h["now"] == [] and h["say"] == "다음에 살 때부터"
    v = coach.view({"diary": [old, kai]}, [{"kind": "miss", "name": "공시", "tip": "t", "n": 9}], "2026-12-29", 30000, TR)
    assert by(v)["target"]["say"] == "한국항공우주에 아직 없음"
