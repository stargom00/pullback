"""v5.470 모의투자(플스포 돌려차기) — mock_invest 순수 함수(합성 일봉·가짜 상태) + 실제 fib_pullback.state 연결 + 서버 작업 + mock.html JS(node).
정의: docs/plspo_mock.md."""
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import mock_invest as mi

HERE = os.path.dirname(os.path.abspath(__file__))
CAL = ["2026-12-16", "2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"]
ST = {"stage": "눌림", "start": 1000.0, "peak": 2000.0, "start_date": "2026-11-20", "peak_date": "2026-12-10",
      "levels": {"0.382": 1618, "0.5": 1500, "0.618": 1382}, "close": 1600.0, "value_eok": 500}


def _df(rows, pre=10, base=1700.0):
    idx = list(pd.bdate_range(end="2026-12-16", periods=pre))
    data = [(base, base, base, base, 1e6)] * pre
    for d, (o, h, lo, c) in sorted(rows.items()):
        idx.append(pd.Timestamp(d))
        data.append((o, h, lo, c, 1e6))
    return pd.DataFrame(data, index=pd.DatetimeIndex(idx), columns=["Open", "High", "Low", "Close", "Volume"]).astype(float)


def _fib(plan):
    """plan = {day: [닿은 수준…]} → 그날 마지막 봉 날짜로 상태를 돌려주는 가짜 fib_state."""
    def f(d):
        day = str(d.index[-1].date())
        return {**ST, "today": plan.get(day, []), "close": float(d["Close"].iloc[-1])}
    return f


def _run(rows, plan, through, ctx=None, state=None, **kw):
    st = state or mi.new_state("2026-12-16", "t0")
    dfs = rows if isinstance(next(iter(rows.values())), pd.DataFrame) else {"A": _df(rows)}
    mi.advance(st, dfs, CAL, through, fib_state=_fib(plan), names={"A": "가"}, ctx=ctx or {"board": {"A", "B", "C", "D"}}, **kw)
    return st


def test_touch_at_close_buys_next_open_one_third():
    rows = {"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 1650, 1590, 1640)}
    st = _run(rows, {"2026-12-17": [0.382]}, "2026-12-17")
    p_acct = st["accounts"]["P"]
    assert not p_acct["pos"] and [o["level"] for o in p_acct["orders"]] == [0.382]        # 닿은 날엔 주문만
    assert not st["accounts"]["L"]["orders"] and not st["accounts"]["W"]["orders"]         # 대장·관찰 자격 없음
    mi.advance(st, {"A": _df(rows)}, CAL, "2026-12-18", fib_state=_fib({}), ctx={"board": {"A"}})
    p = p_acct["pos"]["A"]
    px = 1600 * 1.002
    assert p["shares"] == int(10_000_000 * 0.20 / 3 / px) == 415 and p["bought"] == [0.382] and p["entry_day"] == "2026-12-18"
    assert p_acct["cash"] == 10_000_000 - round(415 * px) and p_acct["orders"] == []
    assert p_acct["curve"][-1][1] == p_acct["cash"] + 415 * 1640


def test_three_tranches_then_half_at_peak_then_ma5_exit():
    rows = {"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 1600, 1480, 1490), "2026-12-21": (1500, 1500, 1370, 1380),
            "2026-12-22": (1400, 2050, 1400, 2040), "2026-12-23": (2000, 2000, 1500, 1500), "2026-12-24": (1480, 1500, 1400, 1450)}
    plan = {"2026-12-17": [0.382], "2026-12-18": [0.5], "2026-12-21": [0.618]}
    st = _run(rows, plan, "2026-12-22")
    a = st["accounts"]["P"]
    p = a["pos"]["A"]
    assert p["bought"] == [0.382, 0.5, 0.618] and p["half_sold"] and [e["t"] for e in p["events"]] == ["buy", "buy", "buy", "half"]
    total = sum(e["sh"] for e in p["events"] if e["t"] == "buy")
    assert p["events"][3]["sh"] == total // 2 and p["events"][3]["px"] == 2000.0 and p["shares"] == total - total // 2
    assert a["orders"] == []                                                              # 12-22 종가 2,040은 5일선 위
    mi.advance(st, {"A": _df(rows)}, CAL, "2026-12-23", fib_state=_fib({}), ctx={"board": {"A"}})
    assert [(o["type"], o["kind"]) for o in a["orders"]] == [("sell", "exit")]            # 종가 1,500 < 5일선
    mi.advance(st, {"A": _df(rows)}, CAL, "2026-12-24", fib_state=_fib({"2026-12-24": [0.5]}), ctx={"board": {"A"}})
    c = a["closed"][0]
    assert not a["pos"] and c["how"] == "exit" and c["events"][-1]["px"] == 1480.0 and c["pnl"] == c["got"] - c["paid"]
    assert a["cash"] == 10_000_000 + c["pnl"] and a["orders"] == [] and a["done"] == ["A|2026-12-10"]   # 같은 눌림은 다시 안 산다


def test_stop_when_close_below_start_sells_all_next_open():
    rows = {"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 1600, 950, 980), "2026-12-21": (900, 2100, 900, 2050)}
    st = _run(rows, {"2026-12-17": [0.382]}, "2026-12-21")
    a = st["accounts"]["P"]
    c = a["closed"][0]
    assert c["how"] == "stop" and c["exit_day"] == "2026-12-21" and c["events"][-1]["px"] == 900.0 and c["pnl"] < 0 and c["r"] < -1
    assert mi.summary(st, "P")["stops"] == 1 and mi.summary(st, "P")["win_pct"] == 0


def test_buy_skipped_when_open_through_stop_or_peak_and_slots():
    for op, why in ((990, "below_start"), (2010, "above_peak")):
        rows = {"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (op, op + 5, op - 5, op)}
        st = _run(rows, {"2026-12-17": [0.5]}, "2026-12-18")
        assert not st["accounts"]["P"]["pos"] and mi.summary(st, "P")["missed"] == {why: 1}
    dfs = {c: _df({"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 1650, 1590, 1640)}) for c in "ABCD"}
    vals = {"A": 100, "B": 400, "C": 300, "D": 200}

    def fib(d):
        return {**ST, "today": [0.382] if str(d.index[-1].date()) == "2026-12-17" else []}
    st = mi.new_state("2026-12-16", "t0")
    real = {c: (lambda d, c=c: {**fib(d), "value_eok": vals[c]}) for c in dfs}
    for c, d in dfs.items():
        d.attrs["c"] = c
    mi.advance(st, dfs, CAL, "2026-12-18", fib_state=lambda d: real[d.attrs["c"]](d), ctx={"board": set("ABCD")})
    a = st["accounts"]["P"]
    assert sorted(a["pos"]) == ["B", "C", "D"] and [m["code"] for m in a["missed"].values()] == ["A"]   # 거래대금 작은 A가 밀린다
    assert mi.summary(st, "P")["missed"] == {"slots_full": 1} and mi.summary(st, "P")["slots"] == 3


def test_regular_high_blocks_after_market_touch():
    rows = {"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 2050, 1590, 1700), "2026-12-21": (1700, 2050, 1700, 1900)}
    st = _run(rows, {"2026-12-17": [0.382]}, "2026-12-18", reg_high=lambda c, d: 1900.0)
    p = st["accounts"]["P"]["pos"]["A"]
    assert p["otc_touch"] == "2026-12-18" and not p["half_sold"]
    mi.advance(st, {"A": _df(rows)}, CAL, "2026-12-21", fib_state=_fib({}), ctx={"board": {"A"}}, reg_high=lambda c, d: None)
    assert p["half_sold"] and p["events"][-1]["basis"] == "daily"


def test_eligibility_leader_and_watch():
    rows = {"2026-12-17": (1700, 1700, 1600, 1610)}
    ctx = {"board": set(), "watch": {"A": "2026-12-18"}, "leaders": [{"day": "2026-12-01", "code": "A", "theme": "로봇"}]}
    st = _run(rows, {"2026-12-17": [0.5]}, "2026-12-17", ctx=ctx)
    assert st["accounts"]["L"]["orders"][0]["theme"] == "로봇" and not st["accounts"]["P"]["orders"]
    assert not st["accounts"]["W"]["orders"]                                              # 관찰종목에 넣기 전의 신호는 안 산다
    assert mi._eligible("W", "A", "2026-12-18", ctx)[0] and not mi._eligible("L", "A", "2027-01-15", ctx)[0]   # 신호 뒤 30일까지
    assert not mi._eligible("L", "A", "2026-11-30", ctx)[0]


def test_processed_day_never_redone_and_bench():
    rows = {"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 1650, 1590, 1640)}
    st = _run(rows, {"2026-12-17": [0.382]}, "2026-12-18", bench={"2026-12-16": 800.0, "2026-12-17": 808.0, "2026-12-18": 792.0})
    snap = json.dumps(st, sort_keys=True)
    out = mi.advance(st, {"A": _df({"2026-12-17": (1, 1, 1, 1)})}, CAL, "2026-12-18", fib_state=_fib({}), ctx={"board": {"A"}})
    assert out["days"] == [] and json.dumps(st, sort_keys=True) == snap
    s = mi.summary(st, "P")
    assert s["bench_pct"] == -1.0 and st["bench"][0] == ["2026-12-16", 800.0] and st["days_done"] == 2
    v = mi.view(st)
    o = v["accounts"]["P"]["open"][0]
    assert o["name"] == "가" and o["to_peak_pct"] == pytest.approx(21.95) and o["to_stop_pct"] < 0 and v["verdict_ready"] is False
    json.dumps(v)


def test_real_fib_state_drives_orders():
    """가짜 상태가 아니라 실제 fib_pullback.state로 — 급등 뒤 0.5까지 눌린 날 주문이 생기는지(연결 확인)."""
    import sys
    sys.path.insert(0, os.path.join(HERE, "scripts", "screens"))
    import fib_pullback as fp
    closes = [1000.0] * 70 + [1000 + 100 * k for k in range(1, 11)] + [1900, 1800, 1700, 1600, 1490]
    vols = [1e5] * 70 + [1e6] * 15
    idx = pd.bdate_range(end="2026-12-17", periods=len(closes))
    df = pd.DataFrame({"Open": closes, "High": closes, "Low": closes, "Close": closes, "Volume": vols}, index=idx).astype(float)
    s = fp.state(df)
    assert s and s["stage"] == "눌림" and 0.5 in s["today"] and s["start"] == 1000.0 and s["peak"] == 2000.0
    st = mi.new_state("2026-12-16", "t0")
    mi.advance(st, {"X": df}, ["2026-12-16", "2026-12-17"], "2026-12-17", fib_state=fp.state, ctx={"board": {"X"}})
    o = st["accounts"]["P"]["orders"]
    assert [x["level"] for x in o] == [0.5] and o[0]["peak"] == 2000.0 and o[0]["start"] == 1000.0 and o[0]["levels"]["0.5"] == 1500


# ── 서버 작업(가짜 시세 — 네트워크 없음) ──────────────────────────────────────────────────────────
@pytest.fixture
def srv(monkeypatch, tmp_path):
    import app
    import naver_kr
    from datetime import datetime
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "MOCK_PATH", str(tmp_path / "mock_plspo.json"))
    monkeypatch.setattr(app, "MOCK_OLD_PATH", str(tmp_path / "mock_invest.json"))
    monkeypatch.setattr(app, "_mock_ctx", lambda: ({"board": {"A"}, "watch": {}, "leaders": []}, {"A": "가"}))
    monkeypatch.setattr(app._lp_watch_mod(), "fetch_minutes", lambda code, day: None)
    monkeypatch.setattr(app._fib_mod(), "state", _fib({"2026-12-17": [0.382]}))
    monkeypatch.setattr(naver_kr, "fetch_index_history", lambda code, days=200: _df({d: (800, 800, 800, 800) for d in CAL[1:]}))
    store = {"A": _df({"2026-12-17": (1700, 1700, 1600, 1610), "2026-12-18": (1600, 1650, 1590, 1640)})}
    monkeypatch.setattr(naver_kr, "fetch_history", lambda code, days=730: store.get(code))
    open(app.MOCK_OLD_PATH, "w").write("{}")
    return app, store, datetime(2026, 12, 18, 21, 0, tzinfo=app.KST)


def test_job_runs_deletes_old_and_api(srv):
    app, store, now = srv
    assert app._mock_target_day(now.replace(hour=18)) == "2026-12-17" and app._mock_target_day(now.replace(day=20)) == "2026-12-18"
    msg = app._mock_job_blocking(now)
    st = app._mock_load()
    assert st["processed_through"] == "2026-12-18" and "(2일)" in msg and not os.path.exists(app.MOCK_OLD_PATH)
    assert st["accounts"]["P"]["pos"]["A"]["bought"] == [0.382]
    from fastapi.testclient import TestClient
    j = TestClient(app.app).get("/api/mock").json()
    assert j["ok"] and j["ready"] and j["accounts"]["P"]["summary"]["slots"] == 1 and list(j["accounts"]) == ["L", "P", "W"]
    assert "/api/mock" in app._BOT_READ_EXACT_PATHS and TestClient(app.app).get("/mock").status_code == 200
    writes = [r for r in app.app.routes if getattr(r, "path", "").startswith("/api/mock") and (getattr(r, "methods", set()) - {"GET", "HEAD"})]
    assert writes == []


def test_job_blocks_when_held_quote_fails(srv):
    app, store, now = srv
    app._mock_job_blocking(now.replace(day=17))                                     # 12-17: 주문만 생김(대기 종목도 시세가 꼭 필요하다)
    del store["A"]
    msg = app._mock_job_blocking(now)
    st = app._mock_load()
    assert "멈춤" in msg and st["processed_through"] == "2026-12-17" and st["blocked"]["codes"] == ["A"]


def test_api_before_first_run(srv):
    app, _, _ = srv
    from fastapi.testclient import TestClient
    j = TestClient(app.app).get("/api/mock").json()
    assert j["ok"] and j["ready"] is False


# ── mock.html 순수 함수(node) ────────────────────────────────────────────────────────────────────
def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "mock.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_pure_functions():
    assert _node("[won(12400.4),pct(3.254),pct(-1,1),pct(null),cls(1),cls(-1),md('2026-12-14')]") == ["12,400", "+3.25%", "-1.0%", "—", "up", "dn", "12-14"]
    tl = _node("timeline({start:1000,peak:2000,start_date:'2026-11-20',peak_date:'2026-12-10',events:[{t:'buy',day:'2026-12-18',px:1603.2,sh:5,level:0.382},"
               "{t:'half',day:'2026-12-22',px:2000,sh:2,basis:'daily'},{t:'stop',day:'2026-12-24',px:900,sh:3}]})")
    assert [x["label"] for x in tl] == ["급등 꼭지", "매수 0.382", "절반 익절", "손절"] and "+100%" in tl[0]["note"] and tl[2]["note"].startswith("일봉 고가")
    assert _node("levelMarks({bought:[0.382,0.5],levels:{'0.382':1618,'0.5':1500,'0.618':1382}})") == [["0.382", True, 1618], ["0.5", True, 1500], ["0.618", False, 1382]]
    assert _node("[orderText({type:'buy',name:'가',level:0.5}),orderText({type:'sell',kind:'stop',name:'가'}),orderText({type:'sell',kind:'exit',name:'가'})]") == \
        ["가 0.5 매수", "가 손절", "가 5일선 정리"]
    cp = _node("curvePaths([['a',100],['b',110],['c',105]],[['z',50],['a',50],['b',45]],100,100,50)")
    assert cp["a"].count("L") == 2 and cp["b"].count("L") == 1 and _node("curvePaths([['a',100]],[],100,100,50)") is None


def test_hub_links_mock_page():
    hub = open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()
    page = open(os.path.join(HERE, "static", "mock.html"), encoding="utf-8").read()
    assert hub.count('href="/mock"') == 1 and page.count('<script src="/static/ui.js?v=') == 1 and "data-ui-help" in page
    assert "RSI" not in page and "저점 주봉" not in page                              # 옛 저점 계좌 문구가 남지 않았다


def test_waits_for_todays_pullback_board(srv, monkeypatch):
    """그날 눌림 추적 판이 없으면 그날 저녁엔 기다리고, 다음 날로 넘어가면 앞 판 후보로 진행한다."""
    import asyncio
    from datetime import datetime as real_dt
    app, store, now = srv
    calls = []
    monkeypatch.setattr(app, "_mock_job_blocking", lambda n: calls.append(n) or "ok")
    monkeypatch.setattr(app, "_mock_last_try", 0.0)

    class _DT(real_dt):
        cur = None
        @classmethod
        def now(cls, tz=None):
            return cls.cur
    _DT.cur = now
    monkeypatch.setattr(app, "datetime", _DT)
    board = {"days": {}}
    monkeypatch.setattr(app, "_fib_pullback_load", lambda: board["days"])
    board["days"] = {"2026-12-17": {}}
    asyncio.run(app._maybe_run_mock())
    assert calls == []                                                             # 12-18 판이 아직 없다 → 기다림
    board["days"]["2026-12-18"] = {}
    asyncio.run(app._maybe_run_mock())
    assert len(calls) == 1
    board["days"] = {"2026-12-17": {}}
    monkeypatch.setattr(app, "_mock_last_try", 0.0)
    _DT.cur = now.replace(day=19, hour=9)                                         # 다음 날(토) — 판이 끝내 없어도 진행
    asyncio.run(app._maybe_run_mock())
    assert len(calls) == 2
