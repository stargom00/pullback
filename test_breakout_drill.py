"""v5.425 일봉 돌파 연습 — breakout_drill(문제 찾기) + 서버(답 숨김·기록) + drill.html 순수 함수(node).
실데이터: test_fixtures/track_doosan_034020_20261202.json.gz(두산에너빌리티 일봉)."""
import gzip
import json
import os
import random
import shutil
import subprocess

import pytest

import breakout_drill as bd

HERE = os.path.dirname(os.path.abspath(__file__))
BARS = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt", encoding="utf-8"))


def test_find_breaks_real():
    br = bd.find_breaks(BARS)
    assert len(br) >= 5
    for t in br:
        r, lo = bd.resistance(BARS, t)
        assert BARS[t][4] > r >= BARS[t - 1][4]                      # 그날 종가로 처음 넘음
        assert all(b[4] <= r for b in BARS[t - bd.GAP:t])
        assert lo <= r * (1 - bd.MIN_DEPTH)
        assert bd.MIN_HISTORY <= t < len(BARS) - bd.AFTER


def test_make_problem_hides_answer_window():
    t = bd.find_breaks(BARS)[0]
    p = bd.make_problem(BARS, t, random.Random(3))
    assert bd.SHOW_BEFORE <= p["start"] <= bd.PRIOR_MAX == 360 and bd.LEAD[0] <= p["break_at"] - p["start"] <= bd.LEAD[1]
    assert len(p["bars"]) == p["break_at"] + bd.AFTER + 1 and len(p["bars"][0]) == 5   # 날짜 없음
    assert p["bars"][p["break_at"]][3] > p["resistance"]


@pytest.fixture
def srv(monkeypatch, tmp_path):
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "DRILL_LOG_PATH", str(tmp_path / "drill_log.json"))
    monkeypatch.setattr(app, "_drill_pool", lambda: [{"ticker": "034020.KS", "name": "두산에너빌리티"}])
    monkeypatch.setattr(app, "_drill_bars", lambda t: BARS)
    from fastapi.testclient import TestClient
    return app, TestClient(app.app)


def test_new_reveal_log(srv):
    app, c = srv
    j = c.get("/api/drill/new").json()
    assert j["ok"] and set(j) == {"ok", "id", "bars", "start", "mode"}                         # 종목·날짜·저항은 안 준다
    import re
    raw = json.dumps(j, ensure_ascii=False)
    assert "두산" not in raw and not re.search(r"\d{4}-\d{2}-\d{2}", raw)
    rv = c.get(f"/api/drill/reveal/{j['id']}").json()
    assert rv["name"] == "두산에너빌리티" and rv["break_date"] in {b[0] for b in BARS}
    body = {"id": j["id"], "entry": 100, "stop": 97, "result_r": 1.5, "note": "x", "name": "가짜"}
    assert c.post("/api/drill/log", json=body).json()["ok"]
    assert c.post("/api/drill/log", json=body).status_code == 409
    it = c.get("/api/drill/log").json()["items"][-1]
    assert it["name"] == "두산에너빌리티" and it["result_r"] == 1.5                      # 이름은 화면 값이 아니라 서버 답
    assert c.get("/api/drill/reveal/nope").status_code == 404


def test_no_unconfirmed_bar(monkeypatch):
    import app
    monkeypatch.setattr(app, "confirmed_through_kr", lambda: "2026-11-30")
    import pandas as pd
    idx = pd.to_datetime(["2026-11-28", "2026-11-30", "2026-12-01"])
    df = pd.DataFrame({"Open": [1, 1, 1], "High": [2, 2, 2], "Low": [1, 1, 1], "Close": [1.5] * 3, "Volume": [10] * 3}, index=idx)
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df)
    assert [b[0] for b in app._drill_bars("x")] == ["2026-11-28", "2026-11-30"]


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-"], input=blk + "\nconsole.log(JSON.stringify(" + expr + "));", capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_stop_and_r():
    # [open, high, low, close, vol]
    assert _node("[stopFill([100,105,98,103,1],97), stopFill([100,105,96,103,1],97), stopFill([95,99,94,98,1],97)]") == [None, 97, 95]
    assert _node("resultR(100, 97, [{frac:0.5, px:106},{frac:0.5, px:97}], null)") == pytest.approx(0.5)
    assert _node("resultR(100, 97, [{frac:0.5, px:106}], 103)") == pytest.approx(1.5)
    assert _node("[nearestBelow([90,95,110],100), nearestAbove([90,95,110],100), rrTo(100,97,106)]") == [95, 110, 2]
    assert _node("volRatio([[0,0,0,0,10],[0,0,0,0,10],[0,0,0,0,30]],2,2)") == 3


def test_js_round_r_multi_trades():
    """v5.434 — 한 판에 두 번 산 사용자 판(포바이포 2026-12-14): 5,488 매수·5,133 손절 → 5,162 다시 매수(손절 5,133) → 15,935·18,837 절반씩 매도."""
    t = "[{entry:5488, stop0:5133, sells:[{frac:1, px:5133}]}, {entry:5162, stop0:5133, sells:[{frac:0.5, px:15935},{frac:0.5, px:18837}]}]"
    pnl = (5133 / 5488 - 1) + (0.5 * (15935 / 5162 - 1) + 0.5 * (18837 / 5162 - 1))
    assert _node(f"roundR({t}, null)") == pytest.approx(pnl / (((1 - 5133 / 5488) + (1 - 5133 / 5162)) / 2))      # v5.532 판 손익 ÷ 평균 1R
    assert _node(f"roundPct({t})") == pytest.approx((5133 / 5488 - 1) * 100 + (0.5 * (15935 / 5162 - 1) + 0.5 * (18837 / 5162 - 1)) * 100)
    # 옛 식(버그): 매도를 한 줄로 쌓고 마지막 진입가로 계산 → -1R. 새 식이 이 값이 아니어야 한다.
    assert _node("resultR(5162, 5133, [{frac:1, px:5133},{frac:0.5, px:15935},{frac:0.5, px:18837}], null)") == pytest.approx(-1)
    # 들고 있는 마지막 매매만 지금 종가로 평가, 매수 없으면 null, 한 번 매매는 resultR과 같다
    assert _node("roundR([{entry:100, stop0:97, sells:[{frac:1, px:97}]}, {entry:100, stop0:95, sells:[]}], 110)") == pytest.approx(.07 / .04)
    assert _node("[roundR([], null), roundPct([])]") == [None, None]
    assert _node("roundR([{entry:100, stop0:97, sells:[{frac:0.5, px:106},{frac:0.5, px:97}]}], null)") == pytest.approx(0.5)
    # 옛 기록 판별: buys 없고 매도 비중 합 > 1
    assert _node("[oldMulti({trades:[{frac:1},{frac:0.5},{frac:0.5}]}), oldMulti({trades:[{frac:0.5},{frac:0.5}]}), oldMulti({buys:[{}], trades:[{frac:1},{frac:1}]})]") == [True, False, False]


# ── v5.428 B 추세 눌림 ────────────────────────────────────────
def test_rsi_wilder_matches_js_and_dips_real():
    c = [b[4] for b in BARS]
    rsi = bd.rsi_wilder(c)
    js = _node("rsiSeries(%s,14)" % json.dumps([[0, 0, 0, x, 0] for x in c[:300]]))
    assert rsi[13] is None and all(abs(a - b) < 1e-6 for a, b in zip(rsi[14:300], js[14:300]))
    dips = bd.find_dips(BARS)
    assert len(dips) >= 1
    for t in dips:
        assert rsi[t] < 30 <= rsi[t - 1]
        ma = lambda i: sum(c[i - 119:i + 1]) / 120
        assert ma(t) > ma(t - 20)
    p = bd.make_dip_problem(BARS, dips[0], random.Random(2))
    assert p["resistance"] is None and len(p["bars"]) == p["break_at"] + bd.AFTER + 1


def test_mode_b_endpoint(srv):
    app, c = srv
    j = c.get("/api/drill/new?mode=b").json()
    assert j["ok"] and j["mode"] == "b"
    rv = c.get(f"/api/drill/reveal/{j['id']}").json()
    assert rv["mode"] == "b" and rv["resistance"] is None
    assert c.post("/api/drill/log", json={"id": j["id"], "result_r": None}).json()["ok"]
    assert c.get("/api/drill/log").json()["items"][-1]["mode"] == "b"
    assert c.get("/api/drill/new?mode=zzz").json()["mode"] == "a"


def test_js_lineval():
    assert _node("[lineVal(100,7), lineVal({x1:10,p1:100,x2:20,p2:120},25)]") == [100, 130]


def test_js_line_pct_rows():
    """v5.435 — 선까지 거리(%): 위 +, 아래 −. 추세선은 오늘 값."""
    assert _node("[pctFrom(110,100), pctFrom(95,100), pctFrom(null,100), pctFrom(90,0)]") == [pytest.approx(10), pytest.approx(-5), None, None]
    rows = _node("lineRows([95, 110, {x1:0,p1:80,x2:10,p2:90}], 20, 100)")
    assert [r["k"] for r in rows] == [1, 2, 0]                       # 위에서 아래로
    assert rows[1]["trend"] is True and rows[1]["v"] == pytest.approx(100) and rows[1]["pct"] == pytest.approx(0)
    assert rows[0]["pct"] == pytest.approx(10) and rows[2]["pct"] == pytest.approx(-5)
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert src.count("pct(pctFrom(") >= 2 and 'id="lineBox"' in src and "TIGHT_ATR" in src


def test_js_profit_won():
    """v5.436 — 수익금 = 수익률 합 × 한 번 매수 금액. 들고 있는 비중은 지금 종가로."""
    assert _node("roundPct([{entry:100, stop0:97, sells:[{frac:0.5, px:110}]}], 120)") == pytest.approx(15)
    assert _node("roundPct([{entry:100, stop0:97, sells:[{frac:0.5, px:110}]}], null)") == pytest.approx(5)
    assert _node("roundPct([{entry:100, stop0:97, sells:[{frac:1, px:97}]}, {entry:200, stop0:190, sells:[]}], 220)") == pytest.approx(7)
    assert _node("[wonOf(15, 1000000), wonOf(-3, 1000000), wonOf(null, 1000000), wonOf(5, 0)]") == [150000, -30000, None, None]
    assert _node("[fmtWon(150000), fmtWon(-30000), fmtWon(2300000), fmtWon(5000), fmtWon(null)]") == ["+15.0만 원", "−3.0만 원", "+230만 원", "+5,000원", "-"]
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert 'id="amt"' in src and "<th>수익금</th>" in src and 'id="moneyBox"' in src


def test_js_stop_by_close():
    """v5.437 — 종가 손절: 장중에 손절가를 찍어도 종가가 위면 안 판다. 아래로 끝나면 종가에 판다."""
    # [open, high, low, close, vol], 손절 97
    assert _node("[stopFillClose([100,105,96,98,1],97), stopFillClose([100,105,94,95,1],97), stopFillClose([100,105,97,97,1],97), stopFillClose([95,99,94,98,1],97), stopFillClose([100,101,99,100,1],null)]") == [None, 95, None, None, None]
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert src.count("byClose ? stopFillClose(b, S.pos.stop) : stopFill(b, S.pos.stop)") == 1
    assert '<option value="close">' in src and src.index('<option value="close">') < src.index('<option value="touch">')   # 기본 = 종가


def test_js_hold_days():
    """v5.440 — 보유 일수 = 산 날부터 마지막으로 판 날까지 봉 수. 다 안 판 매매는 null."""
    t = "[{at:10, sells:[{frac:1, at:11}]}, {at:12, sells:[{frac:0.5, at:15},{frac:0.5, at:20}]}, {at:30, sells:[{frac:0.5, at:31}]}, {at:40, sells:[]}]"
    assert _node(f"holdDays({t})") == [1, 8, None, None]
    assert _node(f"[holdSum({t}), holdSum([]), holdSum([{{at:5, sells:[{{frac:1, at:5}}]}}])]") == [9, None, 0]
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert "<th>보유</th>" in src and "hold_days: holdSum(S.trades)" in src and "거래일 보유" in src


def test_longer_practice_v5466():
    """사용자 2026-12-17 "다음날 누르는게 너무 짧아 … 더 늘려줘" — 한 판 30 → 120 → 250봉(v5.531), 5일 넘기기."""
    assert bd.AFTER == 250 and bd.MORE_AFTER == 120
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert src.count('onclick="skipDays(5)"') == 1 and src.count("ev.key === 'ArrowUp'") == 1 and src.count("$('skipBtn').disabled") == 1
    i = src.index("function skipDays(n){")
    body = src[i:src.index("\n", i)]
    assert "S.cur >= S.maxCur" in body and "if (had && !S.pos) return" in body          # 끝에서 멈춤 · 손절에 걸린 날 멈춤
    # 문제 길이가 실제로 늘었다 — 픽스처 종목에서 돌파일 뒤 250봉이 다 들어간다
    c = bd.find_breaks(BARS)
    assert c and all(t < len(BARS) - 250 for t in c)
    import random
    p = bd.make_problem(BARS, c[0], random.Random(1))
    assert len(p["bars"]) - 1 - p["break_at"] == 250


def test_nav_buttons_above_variable_boxes_v5468():
    """넘기기 버튼은 높이가 변하는 칸(시세 표·손절폭 안내)보다 위에 — 아래에 두면 누를 때마다 자리가 바뀐다."""
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    nav = src.index('id="nextBtn"')
    assert src.index('<div class="side">') < src.index('id="navBox"') < nav < src.index('id="skipBtn"') < src.index('id="endBtn"')
    for vid in ('id="kv"', 'id="lineBox"', 'id="rrLb"', 'id="feed"'):
        assert nav < src.index(vid), vid


# ── v5.511 지난 연습 합계 = 모든 판 ─────────────────────────────
def test_totals_do_not_drop_old_rounds(srv):
    """사용자 2026-12-25: 합계 −6만 원에서 +14만 원을 더했는데 −33만 원이 됐다. 원인 = 최근 50판만 더해서 옛 판(+41만 원)이 빠짐."""
    app, c = srv
    rest = [{"id": f"r{i}", "result_r": -0.1, "result_pct": -1.0} for i in range(47)] + [{"id": "skip1", "result_r": None}, {"id": "skip2", "result_r": None}]
    app._rec_list_write(app.DRILL_LOG_PATH, [{"id": "old", "result_r": 3.0, "result_pct": 41.0}] + rest)
    before = c.get("/api/drill/log").json()["items"]
    assert len(before) == 50 and _node(f"wonOf(drillTotals({json.dumps(before)}).sumP, 1e6)") == -60000
    assert c.post("/api/drill/log", json={"id": "new", "result_r": 1.0, "result_pct": 14.0}).json()["ok"]
    after = c.get("/api/drill/log").json()["items"]
    assert len(after) == 51
    assert _node(f"wonOf(drillTotals({json.dumps(after)}).sumP, 1e6)") == 80000                      # −6 + 14 = +8
    assert _node(f"wonOf(drillTotals({json.dumps(after[-50:])}).sumP, 1e6)") == -330000              # 옛 화면이 보여 준 값


def test_log_keeps_more_than_500(srv):
    app, c = srv
    app._rec_list_write(app.DRILL_LOG_PATH, [{"id": str(i), "result_r": None} for i in range(500)])
    assert c.post("/api/drill/log", json={"id": "x"}).json()["count"] == 501
    assert len(c.get("/api/drill/log").json()["items"]) == 501


def test_won_matches_share_account():
    """한 판 수익금이 실제 계좌처럼 주식 수로 센 값(살 때마다 100만 원어치)과 같은가 — 나눠 팔기·여러 번 사기 무작위 200판."""
    rnd, rounds, want = random.Random(511), [], []
    for _ in range(200):
        trades, cash = [], 0.0
        for _ in range(rnd.randint(1, 4)):
            e = rnd.uniform(1000, 90000); left, sells, shares = 1.0, [], 1e6 / e
            for k in range(rnd.randint(1, 4)):
                f = left if k == 3 else left / 2
                sells.append({"frac": f, "px": e * rnd.uniform(0.7, 2)}); left -= f
            if left:
                sells.append({"frac": left, "px": e * rnd.uniform(0.7, 2)})
            cash += sum(shares * s["frac"] * s["px"] for s in sells) - 1e6
            trades.append({"entry": e, "stop0": e * 0.95, "sells": sells})
        rounds.append(trades); want.append(cash)
    got = _node(f"{json.dumps(rounds)}.map(t => wonOf(roundPct(t), 1e6))")
    assert all(abs(g - w) <= 1 for g, w in zip(got, want))


# ── v5.514 종목마다 R ─────────────────────────────
def test_risk_info_real():
    import diary
    B = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt"))
    bars = [list(b[-5:]) for b in B][:200] if not isinstance(B, dict) else None
    assert bars and len(bars) == 200
    want = diary.atr([("d", b[1], b[2], b[3]) for b in bars])["atr"]                       # 매매일지 ATR과 같은 값
    assert abs(_node(f"atrAt({json.dumps(bars)},199)") - want) < 1e-6 * want
    assert _node(f"atrAt({json.dumps(bars)},13)") is None
    r = _node("riskInfo(5820,5760,150,1e6)")                                               # 한싹 실제 판: −1.0%, ATR보다 좁음
    assert round(r["pct"], 2) == -1.03 and r["won"] == 10309 and r["tight"] and r["r1"] == 5880 and r["r2"] == 5940
    assert not _node("riskInfo(100,90,10,1e6)")["tight"]                                    # 딱 1배는 좁음 아님
    assert _node("riskInfo(100,100,5,1e6)") is None and _node("riskInfo(100,NaN,5,1e6)") is None
    assert [round(v, 6) for v in _node("stopPcts({buys:[{entry:100,stop:95},{entry:200,stop:180}]})")] == [-5, -10] and _node("stopPcts({entry:null})") == []


# ── v5.515 나눠 사기 ─────────────────────────────
def test_trade_calc_scaling():
    # 100만 중 30만 @3940(손절 3500) + 30만 @4200(손절 3500) → 3500에 전부 손절이면 딱 −1R
    ev = [{"buy": 1, "px": 3940, "w": .3, "stop": 3500}, {"buy": 1, "px": 4200, "w": .3, "stop": 3500}, {"px": 3500, "f": 1}]
    c = _node(f"tradeCalc({json.dumps(ev)})")
    sh = 300000 / 3940 + 300000 / 4200
    assert c["avg"] == pytest.approx(600000 / sh) and c["pnl"] * 1e6 == pytest.approx(sh * 3500 - 600000) and c["r"] == pytest.approx(-1) and c["q"] == pytest.approx(0)
    # 전액 한 번 = 옛 계산과 같다(비중이 작아도 R은 같다)
    old = "{entry:100, stop0:97, sells:[{frac:0.5, px:106},{frac:0.5, px:97}]}"
    for w in (1, .3):
        t = {"sells": [], "ev": [{"buy": 1, "px": 100, "w": w, "stop": 97}, {"px": 106, "f": .5}, {"px": 97, "f": 1}]}
        a, b, p, q = _node(f"[roundR([{json.dumps(t)}]), roundR([{old}]), roundPct([{json.dumps(t)}]), roundPct([{old}])]")
        assert a == pytest.approx(b) and p == pytest.approx(q * w)


def test_scaling_matches_share_account():
    """무작위로 나눠 사고 나눠 판 200매매: 주식 수와 현금으로 따로 센 손익과 같은가(이동평균법이라도 다 팔면 손익은 하나뿐)."""
    rnd, trades, want = random.Random(515), [], []
    for _ in range(200):
        px, sh, cash, ev = rnd.uniform(1000, 90000), 0.0, 0.0, []
        for k in range(rnd.randint(2, 8)):
            px *= rnd.uniform(.85, 1.2)
            if k == 0 or rnd.random() < .5:
                w = rnd.uniform(.05, .3); sh += w * 1e6 / px; cash -= w * 1e6; ev.append({"buy": 1, "px": px, "w": w, "stop": px * .9})
            else:
                f = rnd.choice([.5, .3]); cash += sh * f * px; sh *= 1 - f; ev.append({"px": px, "f": f})
        px *= rnd.uniform(.85, 1.2); cash += sh * px; ev.append({"px": px, "f": 1})
        trades.append({"sells": [], "ev": ev}); want.append(cash)
    got = _node(f"{json.dumps(trades)}.map(t => wonOf(roundPct([t]), 1e6))")
    assert all(abs(g - w) <= 1 for g, w in zip(got, want))


def test_hold_days_scaled():
    assert _node("holdDays([{at:1, ev:[], closed:true, sells:[{frac:.5,at:4},{frac:1,at:9}]},{at:1, ev:[], closed:false, sells:[{frac:.5,at:4},{frac:.5,at:6}]}])") == [8, None]


def test_buy_button_never_disabled_while_playing():
    """v5.516 — 사용자 "종가매수 버튼이 계속 눌려야돼": 끝난 판에서만 꺼진다. 옛 금액(drill_amt)을 총액으로 이어받지 않는다."""
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert src.count("$('buyBtn').disabled =") == 1 and "$('buyBtn').disabled = S.over;" in src
    assert "getItem('drill_amt')" not in src and src.count("'drill_total'") == 2


# ── v5.532 내 돈 · R 부호 ─────────────────────────────
def _rand_rounds(n):
    """현금 안에서만 사는 무작위 판 n개 — 날마다 종가, 그날 매매, 주식 수로 따로 센 내 돈."""
    rnd, out = random.Random(532), []
    for _ in range(n):
        px, cash, sh, trades, bars, want = 10000.0, 1.0, 0.0, [], [], []
        for d in range(40):
            px *= rnd.uniform(.88, 1.14); bars.append([px, px, px, px, 1])
            if rnd.random() < .35 and cash > .01:
                w = min(cash, rnd.choice([.3, .5, 1]))
                if sh == 0:
                    trades.append({"ev": []})
                trades[-1]["ev"].append({"buy": 1, "px": px, "w": w, "stop": px * rnd.uniform(.8, .99), "at": d}); cash -= w; sh += w / px
            elif sh and rnd.random() < .4:
                f = rnd.choice([.5, 1]); trades[-1]["ev"].append({"px": px, "f": f, "at": d}); cash += sh * f * px; sh = 0.0 if f == 1 else sh * (1 - f)
            want.append((cash, cash + sh * px))
        out.append((trades, bars, want))
    return out


def test_money_matches_share_account_every_day():
    R = _rand_rounds(60)
    got = _node(json.dumps([[t, b] for t, b, _ in R]) + ".map(([t, b]) => [moneySeries(t, b, 0, b.length - 1), account(t, b[b.length - 1][3]).cash, account(t, b[b.length - 1][3]).total, roundR(t, b[b.length - 1][3]), roundPct(t, b[b.length - 1][3])])")
    n = 0
    for (t, b, want), (ser, cash, total, r, p) in zip(R, got):
        assert ser == pytest.approx([w[1] for w in want]) and cash == pytest.approx(want[-1][0], abs=1e-9) and total == pytest.approx(want[-1][1])
        if t:
            assert p == pytest.approx((total - 1) * 100, abs=1e-6) and r * (total - 1) >= 0      # R의 부호 = 돈의 부호
            n += len(t) > 1
    assert n > 20                                                                                # 여러 번 산 판이 실제로 섞여 있다


def test_r_sign_case_user_1228():
    """좁은 손절로 세 번 잃고 한 번 크게 번 판: 매매별 R 합은 마이너스인데 돈은 플러스 — 새 R은 플러스."""
    t = [{"ev": [{"buy": 1, "px": 100, "w": 1, "stop": 98, "at": 0}, {"px": 93, "f": 1, "at": 1}]} for _ in range(3)] + [{"ev": [{"buy": 1, "px": 100, "w": .79, "stop": 77, "at": 2}]}]
    each = _node(f"{json.dumps(t)}.map((x, k) => tradeCalc(x.ev, k === 3 ? 164 : null).r)")
    assert sum(each) < 0 and _node(f"roundR({json.dumps(t)}, 164)") > 0 and _node(f"account({json.dumps(t)}, 164).total") > 1


def test_round_r_server_same_as_screen():
    for t, b, _ in _rand_rounds(40):
        if not t:
            continue
        last = b[-1][3]; r, p = _node(f"[roundR({json.dumps(t)}, {last}), roundPct({json.dumps(t)}, {last})]")
        buys = [{"entry": e["px"], "stop": e["stop"], "w": e["w"], "t": k} for k, x in enumerate(t) for e in x["ev"] if e.get("buy")]
        got = bd.round_r({"result_r": -99 if len(t) > 1 else round(r, 2), "result_pct": p, "buys": buys})
        assert got == pytest.approx(r, abs=.006)
    assert bd.round_r({"result_r": None}) is None and bd.round_r({"result_r": 1.2, "result_pct": 3}) == 1.2          # 안 산 판 · 옛 판(buys 없음)
    assert bd.round_r({"result_r": -9, "result_pct": 7, "buys": [{"entry": 100, "stop": 97}, {"entry": 100, "stop": 95}]}) == 1.75      # w·t 없던 때


def test_log_get_recomputes_multi_buy(srv):
    app, c = srv
    app._rec_list_write(app.DRILL_LOG_PATH, [{"id": "a", "result_r": -5.92, "result_pct": 43.0, "buys": [{"entry": 100, "stop": 98, "w": 1, "t": 0}, {"entry": 100, "stop": 80, "w": 1, "t": 1}]}])
    assert c.get("/api/drill/log").json()["items"][0]["result_r"] == pytest.approx(3.91, abs=.01)
    assert app._rec_list_load(app.DRILL_LOG_PATH)[0]["result_r"] == -5.92          # 파일은 그대로


def test_buy_capped_by_cash_but_button_alive():
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    body = src[src.index("function doBuy(){"):src.index("function moveStop(){")]
    assert "w = rem;" in body and "현금이 없어" in body and body.index("w = rem;") < body.index("ev.push({buy: 1")
    assert src.index('id="navBox"') < src.index('id="moneyBox"')


def test_view_window_and_five_day_bars_v5544():
    """사용자 2026-12-30 "차트가 많아지니까 흐름을 보기힘들어" — 보는 날 수가 연습이 길어져도 늘지 않는다."""
    assert _node("[viewRange(150,120,null), viewRange(500,120,null), viewRange(50,120,null)]") == [[31, 150], [381, 500], [0, 50]]
    assert _node("[viewRange(500,120,300), viewRange(500,120,5), viewRange(500,120,900), viewRange(50,120,10)]") == [[181, 300], [0, 119], [381, 500], [0, 50]]
    bars = [[float(v) for v in b[-5:]] for b in BARS[-63:]]
    js = json.dumps(bars)
    g = _node(f"groupBars({js}, 0, 62, 31, 5)")
    assert [i for q in g for i in range(q["i0"], q["i1"] + 1)] == list(range(63))      # 빠지거나 겹치는 날 없음
    assert any(q["i0"] == 31 for q in g) and all(q["i1"] - q["i0"] == 4 for q in g[1:-1])
    for q in g:
        part = bars[q["i0"]:q["i1"] + 1]
        assert q["b"] == pytest.approx([part[0][0], max(b[1] for b in part), min(b[2] for b in part), part[-1][3], sum(b[4] for b in part)])
    assert _node(f"groupBars({js}, 0, 38, 31, 5)")[:-1] == [q for q in g if q["i1"] <= 38]      # 날이 지나도 지난 봉은 그대로
    assert _node(f"groupBars({js}, 0, 62, 31, 1).map(q => q.b)") == bars
    assert _node("(() => { const u = []; return [placeLabel(u,0,0,20,10), placeLabel(u,10,5,20,10), placeLabel(u,30,0,20,10)]; })()") == [True, False, True]
