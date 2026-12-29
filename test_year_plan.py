"""v5.540 2027년 1억 플랜 판 — 횟수·R·단계·한도, 화면(node), 라우트."""
import asyncio
import json
import os
import shutil
import subprocess

import pytest

import app
import year_plan as yp

ROOT = os.path.dirname(os.path.abspath(__file__))


def rec(i, day="2027-01-05", buy=10000, sell=None, stop=9500, qty=10, end="2027-01-06", mkt="KR", why="섹터", **k):
    return {"id": i, "code": "005930", "name": f"종목{i}", "mkt": mkt, "buys": [{"d": day, "px": buy, "qty": qty}],
            "sells": [{"d": end, "px": sell, "qty": qty}] if sell else [], "stop": stop, "stop0": stop, "buy_why": why, **k}


def test_real_open_position_before_year():
    """2026-12-28 일지의 한국항공우주(9주, 평균 108,078, 손절 101,900) — 걸린 돈 약 5만 6천 원, 한도 3만 원 넘음. 2027년 횟수엔 안 든다."""
    r = {**rec(1, "2026-12-23", 109367, None, 101900, 6), "name": "한국항공우주"}
    r["buys"].append({"d": "2026-12-28", "px": 105500, "qty": 3})
    b = yp.board([r, {"id": 9, "kind": "note", "text": "글"}], "2026-12-29")
    h = b["hold"][0]
    assert round(h["avg"]) == 108078 and 55_500 < h["risk"] < 55_700 and h["over"] and not b["started"]
    assert (b["n_done"], b["n_open"], b["limit"], b["stage"], b["all"]["avg_r"]) == (0, 0, 30_000, 1, None)


def test_r_and_planned():
    a = yp.trade(rec(1, sell=11000))
    assert a["r"] == 2 and a["pnl"] == 10000 and a["planned"] and a["end"] == "2027-01-06"
    assert yp.trade(rec(1, sell=11000, stop=None))["r"] is None and yp.trade(rec(1, sell=11000, stop=10500))["r"] is None      # 손절 없음 · 매수가 위
    assert not yp.trade(rec(1, why=" "))["planned"] and yp.trade(rec(1, why="", plan_id=3))["planned"]
    moved = yp.trade({**rec(1, sell=11000), "stop": 10800})                      # 손절을 올려도 R의 기준은 처음 손절
    assert moved["r"] == 2
    assert yp.trade({**rec(1), "stop": 10800})["open_risk"] == 0


def test_stage_needs_full_block_and_noTop():
    good = [rec(i, sell=10250) for i in range(30)]
    assert yp.board(good[:29], "2027-03-01")["stage"] == 1
    b = yp.board(good, "2027-03-01")
    assert b["stage"] == 2 and b["limit"] == 60_000 and b["now"]["ok"]
    lucky = [rec(0, sell=30000)] + [rec(i, sell=9900) for i in range(1, 30)]
    w = yp.board(lucky, "2027-03-01")
    assert w["all"]["avg_r"] > 0 and w["stage"] == 1 and w["now"]["miss"] == ["가장 크게 번 하나를 빼면 플러스가 아님"]
    late = [rec(100 + i, sell=10250, end="2027-02-20") for i in range(30)]       # 첫 30번은 실패, 다음 30번이 통과
    assert yp.board(lucky + late, "2027-03-01")["stage"] == 2
    lazy = [rec(i, sell=10250, why="" if i < 7 else "x") for i in range(30)]
    assert yp.board(lazy, "2027-03-01")["stage"] == 1
    assert yp.board([rec(i, sell=10250, stop=None if i == 3 else 9500) for i in range(30)], "2027-03-01")["stage"] == 1


def test_month_cut_and_us_kept_apart():
    loss = rec(1, sell=9000, qty=300)                                            # −300,000
    b = yp.board([loss], "2027-01-20")
    assert b["month"] == -300_000 and b["cut"] and b["limit"] == 15_000
    assert not yp.board([loss], "2027-02-01")["cut"]                             # 달이 바뀌면 되돌아온다
    us = yp.board([rec(1, sell=9000, qty=300, mkt="US")], "2027-01-20")
    assert us["month"] == 0 and us["n_done"] == 1 and us["all"]["avg_r"] == -2


def _node(page, start, end, expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    s = open(os.path.join(ROOT, "static", page), encoding="utf-8").read()
    r = subprocess.run(["node", "-"], input=s[s.index(start):s.index(end)] + f"\nconsole.log(JSON.stringify({expr}))", capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr[-500:]
    return json.loads(r.stdout)


def test_board_html():
    f = lambda b: _node("plan.html", "// ── 순수 함수(", "// ── 순수 함수 끝", "yearHtml(%s)" % json.dumps({**b, "bench": {"ret": 1.25}}))      # noqa: E731
    before = f(yp.board([{**rec(1, "2026-12-23", 10000, None, 9000, 50), "name": "<b>x"}, rec(2, "2026-12-23", stop=None)], "2026-12-29"))
    assert "1월 4일" in before and "0 / 100번" in before and "50,000원, 한도 넘음" in before and "손절을 안 적음" in before and "<b>x" not in before and "평균 손익" not in before
    run = f(yp.board([rec(1, sell=9000, qty=100)], "2027-01-20"))
    assert "1 / 100번" in run and "−2.00R" in run and "200,000원 남음" in run and "+1.3%" in run and "−100,000원" in run


def test_chart_limit_note():
    f = lambda c, m="KR", lim=30000: _node("chart.html", "// ── 순수 함수", "// ── 순수 함수 끝", "limitNote(%s,'%s',%s)" % (json.dumps(c), m, json.dumps(lim)))      # noqa: E731
    assert "4주까지" in f({"risk": 6178, "loss": 55602}) and "한 주도 많아요" in f({"risk": 40000, "loss": 80000})
    assert f({"risk": 1000, "loss": 30000}) == "" and f({"risk": 6178, "loss": 55602}, "US") == "" and f({"risk": 6178, "loss": 55602}, "KR", None) == ""


def test_route(monkeypatch, tmp_path):
    p = tmp_path / "d.json"
    p.write_text(json.dumps([rec(1)]))
    monkeypatch.setattr(app, "DIARY_PATH", str(p))
    monkeypatch.setattr(app, "_year_bench", lambda: None)
    j = json.loads(asyncio.run(app.year_plan_api()).body)
    assert j["ok"] and j["seed"] == 6_000_000 and "/api/year-plan" in app._BOT_READ_EXACT_PATHS
    assert [r.methods for r in app.app.routes if getattr(r, "path", "") == "/api/year-plan"] == [{"GET"}]
