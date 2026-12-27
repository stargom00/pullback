"""v5.526 눌림 판단 — pull_note.py(순수) · /api/pull-notes · static/pulls.html(node).
사보타주(PYTHONDONTWRITEBYTECODE=1, 전부 FAIL 확인 후 원복): 늦은 판단도 세기 / 첫 판단을 쓰기 / 되짚은 날도 사건으로 / 매도 비용 빼먹기 / 확정 봉 자르기 제거 / 화면 이유 esc 제거."""
import asyncio
import json
import os
import re
import shutil
import subprocess

import pandas as pd
import pytest

import app
import pull_note as pn

ROOT = os.path.dirname(os.path.abspath(__file__))
OPEN = lambda d: d not in ("2027-01-01",) and pd.Timestamp(d).dayofweek < 5      # noqa: E731
E = {"day": "2026-12-31", "t": "000910.KS", "n": "유니온", "sector": "희토류", "lv": 0.5}


def N(at, v="buy", code="000910", why="거래량 줄면서"):
    return {"at": at, "code": code, "n": "유니온", "verdict": v, "why": why, "src": "bot"}


def test_definition_is_registered_one():
    assert (pn.FIRST, pn.BUY, pn.SELL, pn.HORIZONS, pn.NEED) == ("2026-12-28", 0.002, 0.0045, (5, 20), 100)
    src = open(os.path.join(ROOT, "scripts/measurements/sector_pull_forward.py"), encoding="utf-8").read()
    assert "from pull_note import" in src and "def outcome" not in src
    o = {"a1": 100, "a2": 100, "a3": 110}
    r = pn.outcome(o, {"a1": 1, "a2": 105, "a3": 120}, "a1", 2)
    assert r[:2] == ("a2", "a3") and abs(r[2] - (120 * 0.9955 / 100.2 - 1) * 100) < 1e-9 and pn.outcome(o, o, "a1", 3) is None


def test_attach_window_and_last_wins():
    assert pn.cutoff("2026-12-31", OPEN) == "2027-01-04T09:00"                           # 휴장·주말을 건너뛴다
    notes = [N("2026-12-31T08:59:59", "no"), N("2026-12-31T10:00:00", "no"), N("2027-01-03T22:00:00", "buy", why="둘째"), N("2027-01-04T09:00:00", "no"),
             N("2026-12-31T11:00:00", code="111111")]
    rows, rest = pn.attach([E], notes, OPEN)
    assert rows[0]["note"]["verdict"] == "buy" and rows[0]["note"]["why"] == "둘째"
    assert [(x["at"], x["late"]) for x in rest] == [("2026-12-31T08:59:59", True), ("2027-01-04T09:00:00", True), ("2026-12-31T11:00:00", False)]


def test_new_events_skip_backfilled_and_before_first():
    pull = [{"t": "1.KS", "n": "가", "sector": "s", "start": "x", "ev": 0.5}, {"t": "2.KS", "n": "나", "sector": "s", "start": "x", "ev": "again"}]
    days = {"2026-12-24": {"pull": pull}, "2026-12-28": {"pull": pull}, "2026-12-29": {"pull": pull, "back": True}, "2026-12-30": {}, "2026-12-31": {"pull": pull}}
    seen, ev = pn.new_events(days, ["2026-12-31"])
    assert seen == ["2026-12-28", "2026-12-29"] and [(e["day"], e["n"], e["lv"]) for e in ev] == [("2026-12-28", "가", 0.5)]


def test_stats_and_clean():
    d = lambda r, k: {"ret": r, "ex": r - k}      # noqa: E731
    s = pn.stats([{"note": {"verdict": "buy"}, "d5": d(4, 1)}, {"note": {"verdict": "no"}, "d5": d(-2, 1), "d20": d(1, 0)}, {"note": None, "d5": d(1, 1)}])
    assert s["events"] == 3 and s["judged"] == 2 and s["d5"]["all"] == {"n": 3, "ret": 1.0, "ex": 0.0, "up": 2} and s["d5"]["buy"]["ret"] == 4 and s["d5"]["no"]["ex"] == -3
    assert s["d20"]["buy"] == {"n": 0, "ret": None, "ex": None, "up": 0}
    assert pn.clean({"verdict": "?"})[0] is None and pn.clean({"verdict": "no", "why": " a\n b " + "x" * 999})[0]["why"].startswith("a b x") and len(pn.clean({"verdict": "no", "why": "x" * 999})[0]["why"]) == 300


class _Req:
    def __init__(self, b):
        self.b = b

    async def json(self):
        return self.b


def _j(co):
    r = asyncio.run(co)
    return r.status_code, json.loads(r.body)


@pytest.fixture
def srv(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "PULL_NOTES_PATH", str(tmp_path / "p.json"))
    day = app._last_kr_trading_day(app.datetime.now(app.KST).strftime("%Y-%m-%d"))
    pull = [{"t": "000910.KS", "n": "유니온", "sector": "NI", "start": day, "ev": 0.5}]
    monkeypatch.setattr(app, "_theme_cal_load", lambda: {day: {"sectors": [], "solo": [], "starts": [], "pull": pull}})
    monkeypatch.setattr(app, "_theme_cal_state_load", lambda: {"day": day, "track": [{"t": "000910.KS", "n": "유니온", "sector": "NI", "close": 2840, "base": 2100, "peak": 3630, "depth": 0.5}]})
    monkeypatch.setattr(app, "_theme_cal_now_blocking", lambda d: None)
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": "000910.KS", "name": "유니온"} if q in ("유니온", "000910") else {"error": "종목을 찾지 못했어"})
    return day


def test_api_add_and_get(srv):
    c, j = _j(app.pull_notes_get())
    assert c == 200 and j["today"]["day"] == srv and j["today"]["rows"][0]["close"] == 2840 and j["today"]["rows"][0]["sector"] == "네트워크 구축"
    assert _j(app.pull_notes_add(_Req({"q": "유니온", "verdict": "x"})))[0] == 400 and _j(app.pull_notes_add(_Req({"q": "없음", "verdict": "buy"})))[0] == 400
    assert not os.path.exists(app.PULL_NOTES_PATH)                                       # 거절은 아무것도 안 쓴다
    for _ in range(2):                                                                   # 두 번 눌려도 한 줄
        c, j = _j(app.pull_notes_add(_Req({"q": "유니온", "verdict": "buy", "why": "거래량 줄면서 눌림", "src": "bot"})))
        assert c == 200 and j["note"]["n"] == "유니온" and j["note"]["src"] == "bot"
    _j(app.pull_notes_add(_Req({"q": "000910", "verdict": "no"})))
    assert len(app._pull_notes_load()["notes"]) == 2                                     # 고치지 않고 더한다
    with open(app.PULL_NOTES_PATH, "w") as f:
        f.write("[]")
    assert _j(app.pull_notes_add(_Req({"q": "유니온", "verdict": "buy"})))[0] == 500 and open(app.PULL_NOTES_PATH).read() == "[]"      # 못 읽으면 덮지 않는다


def test_fill_uses_confirmed_bars_only(srv, monkeypatch):
    idx = pd.bdate_range("2026-12-28", periods=8)
    df = pd.DataFrame({"Open": 100.0, "Close": [100.0, 101, 102, 103, 104, 110, 120, 130], "Volume": 1}, index=idx)
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df)
    monkeypatch.setattr(app, "_theme_cal_load", lambda: {"2026-12-28": {"pull": [{"t": "000910.KS", "n": "유니온", "sector": "s", "start": "x", "ev": 0.5}]}})
    d = lambda i: str(idx[i].date())      # noqa: E731
    app._pull_notes_blocking(d(4))
    assert "d5" not in app._pull_notes_load()["events"][0]                               # 5일째 봉이 아직 확정 전
    _msg, ok = app._pull_notes_blocking(d(5))
    e = app._pull_notes_load()["events"]
    assert ok and len(e) == 1 and e[0]["d5"]["sell"] == d(5) and "d20" not in e[0]


def test_paths_and_scheduler():
    assert app._is_bot_read_path("GET", "/api/pull-notes") and app._is_token_writable_path("POST", "/api/pull-notes/add") and not app._is_token_writable_path("POST", "/api/pull-notes")
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_update_pull_notes()") == 1 and src.count('_daily_backup(PULL_NOTES_PATH, "pull_notes"') == 1
    assert {"/pulls", "/api/pull-notes", "/api/pull-notes/add"} <= {getattr(r, "path", None) for r in app.app.routes}
    hub = open(os.path.join(ROOT, "static/hub.html"), encoding="utf-8").read()
    assert hub.count('href="/pulls"') == 1


def test_page_functions_in_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(ROOT, "static/pulls.html"), encoding="utf-8").read()
    blk = re.search(r"// ── 순수 함수\(.*?// ── 순수 함수 끝", src, re.S).group(0)
    e = {**E, "until": "2027-01-04T09:00", "note": {"verdict": "no", "why": "<i>", "at": "2026-12-31T10:00:00"}, "close": 2840, "base": 2100, "peak": 3630, "d5": {"ret": -1.23, "kodex": 2, "ex": -3.23}}
    t = {"day": "2026-12-31", "until": "2027-01-04T09:00", "rows": [e], "live": False}
    st = pn.stats([{**e, "d5": e["d5"]}])
    js = blk + f"\nconst e={json.dumps(e, ensure_ascii=False)},t={json.dumps(t, ensure_ascii=False)};console.log(JSON.stringify([openNow(t,'2027-01-04T08:59:59'),openNow(t,'2027-01-04T09:00:00'),todayRow(e,0,true,null),todayRow(e,0,false,null),evHtml(e),evHtml({{...e,note:null}}),statHtml({json.dumps(st)},'2026-12-28'),statHtml({{events:0}},'2026-12-28'),topText({{today:t,now:'2027-01-01T00:00:00',first:'2026-12-28'}}),topText({{today:{{...t,day:'2026-12-24'}},now:'2026-12-27T00:00:00',first:'2026-12-28'}})]))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o[:2] == [True, False] and "&lt;i&gt;" in o[2] and "<i>" not in o[2] and 'data-v="no" aria-pressed="true"' in o[2] and "data-v" not in o[3]
    assert "-1.2%" in o[4] and "20일째 기다리는 중" in o[4] and "판단 안 적음" in o[5] and "0/100건" in o[6] and "12월 28일 종목부터 쌓여요" in o[7]
    assert "1월 4일 아침 9시까지" in o[8] and "연습" not in o[8] and "연습" in o[9]
