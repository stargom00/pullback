"""v5.469 모의투자 — mock_invest 순수 함수(합성 일봉) + 서버 작업(가짜 시세) + mock.html JS(node).
정의: docs/lowpoint_paper_portfolio.md. 숫자는 백테스트 스크립트와 같아야 한다(사본이 어긋나면 FAIL)."""
import json
import os
import re
import shutil
import subprocess

import pandas as pd
import pytest

import mock_invest as mi

HERE = os.path.dirname(os.path.abspath(__file__))
CAL = ["2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"]


def _df(rows, pre=30, base=1000.0, vol=1_000_000):
    """rows = {day: (o,h,l,c)} — 앞에 pre개 평평한 봉(12-11이 마지막)을 붙인다."""
    idx = list(pd.bdate_range(end="2026-12-11", periods=pre))
    data = [(base, base, base, base, vol)] * pre
    for d, (o, h, lo, c) in sorted(rows.items()):
        idx.append(pd.Timestamp(d))
        data.append((o, h, lo, c, vol))
    return pd.DataFrame(data, index=pd.DatetimeIndex(idx), columns=["Open", "High", "Low", "Close", "Volume"]).astype(float)


def _rec(code, base_price=1000.0, label="2026-12-11", base_date="2026-12-11", name=None):
    return {"id": f"w_week_{label}_{code}", "tf": "week", "label": label, "base_date": base_date, "base_price": base_price,
            "code": code, "name": name or code, "market": "KOSDAQ", "mkt": "KR"}


def _run(recs, dfs, through, state=None, liquid=lambda p: True, **kw):
    st = state or mi.new_state("2026-12-11", "2026-12-17T20:30:00+09:00")
    mi.register(st, recs, "now")
    mi.prep(st, dfs, set(), liquid)
    mi.advance(st, dfs, CAL, through, **kw)
    return st


def test_constants_match_backtest_script():
    src = open(os.path.join(HERE, "scripts", "measurements", "2026-11-10_lowpoint_portfolio_backtest.py"), encoding="utf-8").read()
    for name in ("TARGET", "GAP_SKIP", "BUY_SLIP", "SELL_COST", "TURNOVER_DAYS", "DEDUP_DAYS"):
        m = re.search(rf"^{name} = ([0-9.]+)", src, re.M)
        assert m and float(m.group(1)) == float(getattr(mi, name)), name
    assert mi.ACCOUNTS["A"]["n"] == int(re.search(r"^PRIMARY_N = (\d+)", src, re.M).group(1))
    assert mi.ACCOUNTS["A"]["frac"] == 1 / (2 * mi.ACCOUNTS["A"]["n"])          # 백테스트 1차 = 1/(2N)
    assert "p[\"first_px\"] * 0.5" in src and mi.ADD_AT == 0.5


def test_buy_next_open_integer_shares_and_take_profit():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1020, 990, 1010), "2026-12-15": (1010, 1060, 1005, 1055)})}
    st = _run([_rec("A.KQ")], dfs, "2026-12-14")
    a = st["accounts"]["A"]
    p = a["pos"]["w_week_2026-12-11_A.KQ"]
    assert p["first_px"] == pytest.approx(1002.0) and p["shares"] == 499            # floor(500,000 / 1002)
    assert a["cash"] == 10_000_000 - round(499 * 1002.0) and p["paid"] == round(499 * 1002.0)
    assert a["curve"][-1][1] == a["cash"] + 499 * 1010
    mi.advance(st, dfs, CAL, "2026-12-15")
    c = a["closed"][0]
    target = 1002.0 * 1.05
    assert not a["pos"] and c["exit_day"] == "2026-12-15" and c["tdays"] == 2
    assert c["got"] == round(499 * target * (1 - 0.0025)) and c["pnl"] == c["got"] - c["paid"] and c["pnl"] > 0
    assert [e["t"] for e in c["events"]] == ["buy", "sell"] and c["events"][1]["basis"] == "daily"
    assert a["cash"] == 10_000_000 + c["pnl"] and st["accounts"]["C"]["closed"][0]["pnl"] == c["pnl"]


def test_gap_open_above_target_sells_at_open():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1000, 1000, 1000), "2026-12-15": (1100, 1120, 1090, 1100)})}
    st = _run([_rec("A.KQ")], dfs, "2026-12-15")
    assert st["accounts"]["A"]["closed"][0]["events"][1]["px"] == 1100.0


def test_gap_skip_and_processed_day_never_redone():
    dfs = {"A.KQ": _df({"2026-12-14": (1050, 1100, 1050, 1100)})}                    # 시가 = 기준가 × 1.05 → 패스
    st = _run([_rec("A.KQ")], dfs, "2026-12-14")
    assert st["accounts"]["A"]["sig"]["w_week_2026-12-11_A.KQ"] == "gap_skip" and not st["accounts"]["A"]["pos"]
    snap = json.dumps(st, sort_keys=True)
    dfs["A.KQ"] = _df({"2026-12-14": (1000, 1100, 1000, 1100)})                      # 시세가 나중에 바뀌어도 지난 날은 그대로
    assert mi.advance(st, dfs, CAL, "2026-12-14")["days"] == [] and json.dumps(st, sort_keys=True) == snap


def test_slots_full_priority_by_turnover():
    recs, dfs = [], {}
    for i in range(12):
        code = f"S{i:02d}.KQ"
        recs.append(_rec(code))
        dfs[code] = _df({"2026-12-14": (1000, 1010, 995, 1000)}, vol=1_000_000 * (i + 1))
    st = _run(recs, dfs, "2026-12-14")
    a, c = st["accounts"]["A"], st["accounts"]["C"]
    assert len(a["pos"]) == 10 and len(c["pos"]) == 12
    missed = sorted(sid for sid, v in a["sig"].items() if v == "slots_full")
    assert missed == ["w_week_2026-12-11_S00.KQ", "w_week_2026-12-11_S01.KQ"]       # 거래대금 작은 둘이 밀린다
    assert mi.summary(st, "A")["missed"] == {"slots_full": 2}


def test_regular_high_blocks_after_market_touch():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1000, 1000, 1000), "2026-12-15": (1000, 1100, 1000, 1010),
                        "2026-12-16": (1010, 1100, 1010, 1090)})}
    seen = []

    def reg_high(code, day):
        seen.append(day)
        return 1040.0 if day == "2026-12-15" else None                              # 12-15는 정규장 1,040뿐(목표 1,052.1)

    st = _run([_rec("A.KQ")], dfs, "2026-12-15", reg_high=reg_high)
    p = st["accounts"]["A"]["pos"]["w_week_2026-12-11_A.KQ"]
    assert p["otc_touch"] == "2026-12-15" and not st["accounts"]["A"]["closed"]
    mi.advance(st, dfs, CAL, "2026-12-16", reg_high=reg_high)                         # 분봉 못 받음 → 일봉 고가로 인정 + 표시
    assert st["accounts"]["A"]["closed"][0]["events"][-1]["basis"] == "daily" and "2026-12-16" in seen
    st2 = _run([_rec("A.KQ")], dfs, "2026-12-15", reg_high=lambda c, d: 1060.0)
    assert st2["accounts"]["A"]["closed"][0]["events"][-1]["basis"] == "regular"


def test_add_at_minus_50_then_trim_at_avg_then_take_profit():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1000, 1000, 1000), "2026-12-15": (700, 700, 480, 500),
                        "2026-12-16": (600, 760, 600, 750), "2026-12-17": (900, 1060, 900, 1050)})}
    st = _run([_rec("A.KQ")], dfs, "2026-12-15")
    a = st["accounts"]["A"]
    p = a["pos"]["w_week_2026-12-11_A.KQ"]
    assert p["shares"] == 998 and p["add"]["px"] == pytest.approx(501.0) and p["adds"] == 1
    mi.advance(st, dfs, CAL, "2026-12-16")
    avg = (1002.0 + 501.0) / 2
    assert p["shares"] == 499 and p["add"] is None and p["events"][-1] == {"t": "trim", "day": "2026-12-16", "px": avg, "sh": 499,
                                                                              "amt": round(499 * avg * 0.9975)}
    mi.advance(st, dfs, CAL, "2026-12-17")
    c = a["closed"][0]
    assert [e["t"] for e in c["events"]] == ["buy", "add", "trim", "sell"] and c["adds"] == 1
    assert c["got"] == round(499 * avg * 0.9975) + round(499 * 1002.0 * 1.05 * 0.9975) and c["pnl"] == c["got"] - c["paid"]
    assert a["cash"] == 10_000_000 + c["pnl"]


def test_no_bar_day_keeps_last_close_and_counts_day():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1010, 990, 1005), "2026-12-16": (1005, 1010, 1000, 1008)})}   # 12-15 거래 없음
    st = _run([_rec("A.KQ")], dfs, "2026-12-15")
    p = st["accounts"]["A"]["pos"]["w_week_2026-12-11_A.KQ"]
    assert p["last"] == 1005 and p["last_day"] == "2026-12-14" and p["tdays"] == 2
    assert st["accounts"]["A"]["curve"][-1][1] == st["accounts"]["A"]["cash"] + 499 * 1005


def test_register_stale_dup_us_month_and_frozen_discovery():
    recs = [_rec("A.KQ"), _rec("B.KQ"), _rec("C.KQ", base_date="2026-12-09"),
            {**_rec("U"), "mkt": "US"}, {**_rec("M.KQ"), "tf": "month", "id": "w_month_x"},
            _rec("OLD.KQ", label="2026-12-04", base_date="2026-12-04")]
    st = mi.new_state("2026-12-11", "t0")
    added = mi.register(st, recs, "t0")
    assert sorted(added) == ["w_week_2026-12-11_A.KQ", "w_week_2026-12-11_B.KQ", "w_week_2026-12-11_C.KQ"]
    assert st["signals"]["w_week_2026-12-11_C.KQ"]["skip"] == "stale"
    recs[0]["base_price"] = 9999.0                                                   # 관찰 레코드가 나중에 바뀌어도 발견가는 그대로
    assert mi.register(st, recs + [_rec("A.KQ", label="2026-12-18", base_date="2026-12-18")], "t1") == ["w_week_2026-12-18_A.KQ"]
    assert st["signals"]["w_week_2026-12-11_A.KQ"]["base_price"] == 1000.0 and st["signals"]["w_week_2026-12-11_A.KQ"]["found_at"] == "t0"
    assert st["signals"]["w_week_2026-12-18_A.KQ"]["skip"] == "dup"                  # 7일 뒤 같은 종목


def test_prep_illiquid_no_data_and_late_signal():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1000, 1000, 1000)}), "B.KQ": _df({"2026-12-14": (1000, 1000, 1000, 1000)})}
    st = mi.new_state("2026-12-11", "t0")
    mi.register(st, [_rec("A.KQ"), _rec("B.KQ"), _rec("X.KQ")], "t0")
    out = mi.prep(st, dfs, {"X.KQ"}, lambda pre: float(pre["Close"].iloc[-1]) > 0 and pre is not None and len(pre) == 30 and False)
    assert out == {"illiquid": 2, "no_data": 1}
    st = mi.new_state("2026-12-11", "t0")
    mi.advance(st, {}, CAL, "2026-12-14")                                             # 신호 없이 하루가 먼저 지나감
    mi.register(st, [_rec("A.KQ")], "t1")
    mi.prep(st, dfs, set(), lambda p: True)
    mi.advance(st, dfs, CAL, "2026-12-15")
    assert st["accounts"]["A"]["sig"]["w_week_2026-12-11_A.KQ"] == "late" and st["accounts"]["C"]["sig"]["w_week_2026-12-11_A.KQ"] == "late"
    assert st["accounts"]["B"]["sig"]["w_week_2026-12-11_A.KQ"] == "waiting"         # 다이버전스 계좌는 앞으로의 신호를 기다린다
    assert mi.summary(st, "A")["missed"] == {"late": 2 - 1}


def test_div_account_buys_only_day_after_trigger():
    rows = {"2026-12-14": (1000, 1000, 950, 960), "2026-12-15": (960, 990, 955, 985), "2026-12-16": (990, 1000, 985, 995),
            "2026-12-17": (995, 1100, 990, 1090)}
    dfs = {"A.KQ": _df(rows), "G.KQ": _df({**rows, "2026-12-16": (1040, 1045, 1030, 1040)}), "N.KQ": _df(rows)}
    calls = []

    def div_entry(sl, base_date):                                                    # 12-15 종가에 첫 트리거(그날까지의 봉만 받는지 확인)
        last = str(sl.index[-1].date())
        calls.append(last)
        if last < "2026-12-15":
            return None
        return {"date": "2026-12-15", "close": 985.0, "b_date": "2026-12-14", "listed_ok": True}

    st = mi.new_state("2026-12-11", "t0")
    mi.register(st, [_rec("A.KQ"), _rec("G.KQ")], "t0")
    mi.prep(st, dfs, set(), lambda p: True)
    mi.advance(st, dfs, CAL, "2026-12-16", div_entry=div_entry, div_window=120)
    b = st["accounts"]["B"]
    p = b["pos"]["w_week_2026-12-11_A.KQ"]
    assert p["entry_day"] == "2026-12-16" and p["via"] == "div" and p["first_px"] == pytest.approx(990 * 1.002)
    assert b["sig"]["w_week_2026-12-11_G.KQ"] == "gap_skip"                          # 시가 1,040 ≥ 트리거 종가 985 × 1.05
    assert st["signals"]["w_week_2026-12-11_A.KQ"]["trig"]["date"] == "2026-12-15" and max(calls) == "2026-12-15"
    assert st["accounts"]["A"]["pos"]["w_week_2026-12-11_A.KQ"]["entry_day"] == "2026-12-14"   # 기본 계좌는 신호 다음 날
    v = mi.view(st)
    assert v["accounts"]["B"]["open"][0]["found"]["trig"]["date"] == "2026-12-15"
    assert v["accounts"]["A"]["open"][0]["found"]["trig"] is None                    # 기본 계좌 카드엔 다이버전스 줄이 없다
    # 창이 지나면 만료 · 상장 1년 안 되면 제외 · 트리거 날을 이미 지났으면 제외
    for kw, want in (({"div_entry": lambda sl, bd: None, "div_window": 1}, "expired"),
                     ({"div_entry": lambda sl, bd: {"date": str(sl.index[-1].date()), "close": 1.0, "listed_ok": False}}, "not_listed_1y"),
                     ({"div_entry": lambda sl, bd: {"date": "2026-12-12", "close": 1.0, "listed_ok": True}}, "trigger_past")):
        s2 = mi.new_state("2026-12-11", "t0")
        mi.register(s2, [_rec("N.KQ")], "t0")
        mi.prep(s2, dfs, set(), lambda p: True)
        mi.advance(s2, dfs, CAL, "2026-12-16", **kw)
        assert s2["accounts"]["B"]["sig"]["w_week_2026-12-11_N.KQ"] == want, want


def test_summary_view_and_bench():
    dfs = {"A.KQ": _df({"2026-12-14": (1000, 1020, 990, 1010), "2026-12-15": (1010, 1060, 1005, 1055)}),
           "B.KQ": _df({"2026-12-14": (1000, 1000, 900, 900), "2026-12-15": (900, 910, 880, 890)})}
    bench = {"2026-12-11": 800.0, "2026-12-14": 808.0, "2026-12-15": 792.0}
    st = _run([_rec("A.KQ", name="가"), _rec("B.KQ", name="나")], dfs, "2026-12-15", bench=bench)
    s = mi.summary(st, "A")
    a = st["accounts"]["A"]
    assert s["bench_pct"] == -1.0 and st["bench"][0] == ["2026-12-11", 800.0]         # 비교 출발점 = 시작 전날 종가
    assert s["closed"] == 1 and s["win_pct"] == 100 and s["slots"] == 1 and s["underwater"] == 1 and s["oldest_days"] == 2
    assert s["equity"] == a["cash"] + 499 * 890 and s["realized"] == a["closed"][0]["pnl"] and s["mdd_pct"] < 0
    assert s["unrealized"] == 499 * 890 - a["pos"]["w_week_2026-12-11_B.KQ"]["paid"]
    v = mi.view(st, {"w_week_2026-12-11_B.KQ": {"mine": True}})
    o = v["accounts"]["A"]["open"][0]
    assert o["name"] == "나" and o["tags"] == {"mine": True} and o["found"]["base_price"] == 1000.0 and o["target"] == pytest.approx(1052.1)
    assert v["accounts"]["A"]["closed"][0]["name"] == "가" and v["verdict_ready"] is False and v["days_done"] == 2
    assert v["accounts"]["B"]["summary"]["waiting"] == 2 and len(v["accounts"]["B"]["waiting"]) == 2
    json.dumps(v)


# ── 서버 작업(가짜 시세 — 네트워크 없음) ──────────────────────────────────────────────────────────
@pytest.fixture
def srv(monkeypatch, tmp_path):
    import app
    import naver_kr
    from datetime import datetime
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "MOCK_PATH", str(tmp_path / "mock_invest.json"))
    monkeypatch.setattr(app, "LP_WATCH_PATH", str(tmp_path / "lowpoint_watch.json"))
    monkeypatch.setattr(app, "_mock_liquid", lambda pre: True)
    monkeypatch.setattr(app, "_mock_tags", lambda: {})
    w = app._lp_watch_mod()
    monkeypatch.setattr(w, "fetch_minutes", lambda code, day: None)
    idx = _df({d: (800, 800, 800, 800) for d in CAL[1:]})
    monkeypatch.setattr(naver_kr, "fetch_index_history", lambda code, days=200: idx)
    store = {"A.KQ": _df({"2026-12-14": (1000, 1020, 990, 1010), "2026-12-15": (1010, 1020, 1005, 1015),
                          "2026-12-16": (1015, 1020, 1010, 1012)})}
    monkeypatch.setattr(naver_kr, "fetch_history", lambda code, days=730: store.get(code))
    app._rec_list_write(app.LP_WATCH_PATH, [_rec("A.KQ")])
    return app, store, datetime(2026, 12, 16, 21, 0, tzinfo=app.KST)


def test_job_runs_saves_and_api(srv):
    app, store, now = srv
    assert app._mock_target_day(now) == "2026-12-16"
    assert app._mock_target_day(now.replace(hour=18)) == "2026-12-15"               # 20:10 전 — 오늘 봉은 아직
    assert app._mock_target_day(now.replace(day=20)) == "2026-12-18"                # 일요일 → 금요일
    msg = app._mock_job_blocking(now)
    st = app._mock_load()
    assert st["processed_through"] == "2026-12-16" and "(3일)" in msg and st["blocked"] is None
    assert st["accounts"]["A"]["pos"]["w_week_2026-12-11_A.KQ"]["tdays"] == 3
    from fastapi.testclient import TestClient
    j = TestClient(app.app).get("/api/mock").json()
    assert j["ok"] and j["ready"] and j["accounts"]["A"]["summary"]["slots"] == 1 and j["bench"][0][0] == "2026-12-11"
    assert "/api/mock" in app._BOT_READ_EXACT_PATHS and TestClient(app.app).get("/mock").status_code == 200
    writes = [r for r in app.app.routes if getattr(r, "path", "").startswith("/api/mock") and (getattr(r, "methods", set()) - {"GET", "HEAD"})]
    assert writes == []                                                             # 쓰기 경로 없음(봇 읽기 조건)


def test_job_blocks_when_held_quote_fails(srv):
    app, store, now = srv
    app._mock_job_blocking(now.replace(day=14))
    del store["A.KQ"]                                                               # 보유 종목 시세 실패
    msg = app._mock_job_blocking(now)
    st = app._mock_load()
    assert "멈춤" in msg and st["processed_through"] == "2026-12-14" and st["blocked"]["codes"] == ["A.KQ"]
    assert len(st["accounts"]["A"]["curve"]) == 1                                   # 빈 봉으로 다음 날을 만들지 않았다


def test_api_before_first_run(srv):
    app, _, _ = srv
    from fastapi.testclient import TestClient
    j = TestClient(app.app).get("/api/mock").json()
    assert j == {"ok": True, "ready": False, "running": False, "note": j["note"]}


# ── mock.html 순수 함수(node) ────────────────────────────────────────────────────────────────────
def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "mock.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_format_and_timeline():
    assert _node("[won(12400.4),pct(3.254),pct(-1,1),pct(null),cls(1),cls(-1),cls(0),md('2026-12-14'),man(10046980),man(46980)]") == \
        ["12,400", "+3.25%", "-1.0%", "—", "up", "dn", "", "12-14", "1,005만", "4.7만"]
    tl = _node("timeline({label:'2026-12-11',base_date:'2026-12-11',base_price:1000,trig:{date:'2026-12-15',close:985}},"
               "[{t:'buy',day:'2026-12-16',px:992,sh:5,amt:4960},{t:'sell',day:'2026-12-17',px:1041.6,sh:5,amt:5195,basis:'daily'}])")
    assert [x["label"] for x in tl] == ["발견", "다이버전스+양봉", "매수", "익절"] and tl[0]["px"] == 1000
    assert tl[3]["note"].startswith("일봉 고가") and tl[2]["note"] == ""
    assert _node("tagChips({mine:true,setup:'bottom',dbl:2,stir:true,div_day:true,themes:['엔터']},'div').map(x=>x[0])") == \
        ["다이버전스 진입", "실제 보유 중", "바닥형", "두 배 조건 2/2", "일봉 준비", "일봉 다이버전스", "#엔터"]
    assert _node("tagChips(null,'next_open')") == []


def test_js_curve_paths():
    cp = _node("curvePaths([['a',100],['b',110],['c',105]],[['z',50],['a',50],['b',45]],100,100,50)")
    assert cp["a"].startswith("M6.0 ") and cp["a"].count("L") == 2 and cp["b"].count("L") == 1     # 지수 없는 날은 선을 끊는다
    assert _node("curvePaths([['a',100]],[],100,100,50)") is None


def test_hub_links_mock_page():
    hub = open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()
    page = open(os.path.join(HERE, "static", "mock.html"), encoding="utf-8").read()
    assert hub.count('href="/mock"') == 1 and page.count('<script src="/static/ui.js?v=') == 1 and "data-ui-help" in page
