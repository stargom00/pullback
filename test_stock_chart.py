"""v5.530 종목 한 화면 /chart — trade_plan.py · stock_chart.py(순수) · /api/plans · 연결(일지·봇·근거 체크) · 화면 순수 함수(node).
사용자 "시스템이 모두 연결되게 해야되는걸 잊지마. 그게 제일 중요해" → 연결마다 테스트 하나씩."""
import asyncio
import json
import os
import re
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

import app
import check_feed as cf
import stock_chart as sc
import trade_plan as tp

ROOT = os.path.dirname(os.path.abspath(__file__))
HTML = open(os.path.join(ROOT, "static/chart.html"), encoding="utf-8").read()
UI = open(os.path.join(ROOT, "static/ui.js"), encoding="utf-8").read()
PLAN = {"code": "053300", "buys": [{"px": 9000, "w": 50}, {"px": "8,000", "w": 50}], "stop": 7000, "targets": [{"px": 14000, "w": 50}, {"px": 12000, "w": 50}], "budget": "3,000,000", "why": " 눌림 "}


class _Req:
    headers, client = {}, None

    def __init__(self, b=None):
        self.b = b

    async def json(self):
        return self.b


def _j(co):
    r = asyncio.run(co)
    return r.status_code, json.loads(r.body)


@pytest.fixture
def store(monkeypatch, tmp_path):
    for k in ("PLANS_PATH", "PLANS_DELETE_LOG_PATH", "DIARY_PATH", "TRACK_LINES_PATH", "WATCH_LIST_PATH", "ONE_PICK_PATH", "PULL_NOTES_PATH", "CHECK_FEED_PATH", "STUDY_LOG_PATH"):
        monkeypatch.setattr(app, k, str(tmp_path / f"{k}.json"))
    (tmp_path / "TRACK_LINES_PATH.json").write_text("[]")
    monkeypatch.setattr(app, "_stock_find_blocking", lambda q: {"ok": True, "code": q, "name": "한국정보인증", "mkt": "KR", "ticker": q + ".KQ"} if q == "053300" else {"ok": False, "error": "없음"})
    return tmp_path


def _trade(rid, plan_id, buys, sells=(), stop=7000):
    leg = lambda L: [{"d": d, "px": p, "qty": q} for d, p, q in L]      # noqa: E731
    return _j(app.diary_put(rid, _Req({"record": {"code": "053300", "name": "한국정보인증", "buys": leg(buys), "sells": leg(sells), "stop": stop, "plan_id": plan_id}, "base_rev": None if rid not in _trade.rev else _trade.rev[rid]})))


_trade.rev = {}


def _bot():
    return [(x["label"], x["p1"][1]) for x in _j(app.track_lines_list(0))[1]["lines"] if x.get("plan")]


def test_clean():
    v, e = tp.clean(PLAN)
    assert e is None and [x["px"] for x in v["buys"]] == [9000, 8000] and [x["px"] for x in v["targets"]] == [12000, 14000] and v["budget"] == 3e6 and v["why"] == "눌림"
    for bad in ({"buys": []}, {"stop": None}, {"stop": 8000}, {"targets": [{"px": 9000, "w": 1}]}, {"budget": "많이"}, {"buys": [{"px": 0, "w": 1}]}, {"buys": [{"px": 9, "w": 0}]}, {"buys": [{"px": 9, "w": 1}] * 5}):
        assert tp.clean({**PLAN, **bad})[1], bad
    assert tp.clean({**PLAN, "fib": [["2026-12-01", 5], ["2026-12-09", 9]]})[0]["fib"] and tp.clean({**PLAN, "fib": [["x", 5]]})[0]["fib"] is None


def test_plan_to_diary_to_compare_to_bot(store, capsys):
    """계획 → 봇 알림 → 일지(plan_id) → 상태·비교 → 산 뒤 잠김 → 다 팔면 알림 끝 → 밤 근거 체크에 계획이 같이 간다."""
    assert _bot() == []
    c, j = _j(app.plan_put(77, _Req({"record": PLAN})))
    assert c == 200 and j["record"]["rev"] == 1 and j["record"]["ticker"] == "053300.KQ"
    assert _bot() == [("계획 1차 살 자리", 9000), ("계획 2차 살 자리", 8000), ("계획 손절", 7000)]
    ln = [x for x in _j(app.track_lines_list(0))[1]["lines"] if x.get("plan")][0]
    import track_lines as tl
    assert ln["note"] == "눌림" and abs(tl.line_value(ln, "2026-12-28") - 9000) < 1e-6
    assert not [x for x in _j(app.track_lines_list(1))[1]["lines"] if x.get("plan")]                     # 내 선 화면엔 안 섞인다
    assert _j(app.plan_put(77, _Req({"record": PLAN})))[0] == 409                                           # rev 없이 덮어쓰기 금지
    assert _j(app.plan_put(77, _Req({"record": {**PLAN, "why": "고침"}, "base_rev": 1})))[1]["record"]["rev"] == 2
    c, j = _trade(5, 77, [("2026-12-23", 9100, 100)])
    assert c == 200 and j["record"]["plan_id"] == 77
    p = _j(app.plans_get())[1]["plans"][0]
    assert p["state"] == "보유" and p["trade"]["avg"] == 9100 and p["trade"]["n_buys"] == 1
    assert _bot() == [("계획 2차 살 자리", 8000), ("계획 1차 팔 자리", 12000), ("계획 2차 팔 자리", 14000)]        # 산 뒤 손절은 봇 보유 알림이 일지에서 읽는다
    assert "이미 산 계획" in _j(app.plan_put(77, _Req({"record": PLAN, "base_rev": 2})))[1]["error"]
    _trade.rev[5] = 1
    assert _trade(5, 77, [("2026-12-23", 9100, 100)], [("2026-12-24", 12000, 100)])[0] == 200
    _trade.rev.clear()
    p = _j(app.plans_get())[1]["plans"][0]
    assert p["state"] == "끝" and p["trade"]["sells"][0]["px"] == 12000 and _bot() == []
    asyncio.run(app._maybe_check_feed())
    row = next(json.loads(x[len(cf.TAG):]) for x in capsys.readouterr().out.splitlines() if x.startswith(cf.TAG) and '"kind": "trade"' in x)
    assert row["plan"]["stop"] == 7000 and row["plan"]["why"] == "고침" and len(row["plan"]["buys"]) == 2


def test_drop_delete_and_broken_file(store):
    _j(app.plan_put(1, _Req({"record": PLAN})))
    assert _j(app.plan_put(1, _Req({"record": {**PLAN, "dropped": True}, "base_rev": 1})))[0] == 200 and _bot() == []
    assert _j(app.plans_get())[1]["plans"][0]["state"] == "버림"
    assert _j(app.plan_delete(1, _Req()))[1]["deleted"] == 1 and _j(app.plans_get())[1]["plans"] == []
    assert _j(app.plan_put(2, _Req({"record": {**PLAN, "code": "없는것"}})))[0] == 400
    open(app.PLANS_PATH, "w").write("{깨짐")
    assert _j(app.plan_put(3, _Req({"record": PLAN})))[0] == 500 and open(app.PLANS_PATH).read() == "{깨짐"
    j = _j(app.track_lines_list(0))[1]
    assert j["ok"] and j["lines"] == []                                                                       # 계획이 깨져도 봇의 선 알림은 산다
    assert app._is_bot_read_path("GET", "/api/plans") and not app._is_token_writable_path("PUT", "/api/plans/1")


def _df(n=300):
    i = pd.bdate_range("2025-10-01", periods=n)
    c = pd.Series(100 + np.sin(np.arange(n) / 9) * 10 + np.arange(n) * .1, index=i)
    return pd.DataFrame({"Open": c - 1, "High": c + 2, "Low": c - 2, "Close": c, "Volume": 1000.0})


def test_payload_and_marks():
    app._lp_watch_mod()
    df = _df()
    d, w, m = (sc.payload(df, t) for t in "DWM")
    assert len(d["bars"]) == 300 and d["bars"][-1][0] == str(df.index[-1].date()) and all(len(v) == 300 for v in d["ind"].values())
    assert d["ind"]["ma20"][18] is None and abs(d["ind"]["ma20"][-1] - df.Close.tail(20).mean()) < 1e-3
    wk = df[df.index >= pd.Timestamp(w["bars"][-2][0]) + pd.Timedelta(days=1)]
    assert w["bars"][-1][1] == wk.Open.iloc[0] and w["bars"][-1][2] == wk.High.max() and w["bars"][-1][4] == wk.Close.iloc[-1] and w["bars"][-1][5] == wk.Volume.sum()
    for x in (d, w, m):
        t = [b[0] for b in x["bars"]] + x["future"]
        assert t == sorted(set(t)), x["tf"]                                                                   # 차트 부품은 날짜가 겹치거나 뒤집히면 멈춘다
    days = [b[0] for b in w["bars"]]
    mk = sc.marks([{"buys": [{"d": df.index[-9].strftime("%Y-%m-%d"), "px": 10, "qty": 1}, {"d": df.index[-9].strftime("%Y-%m-%d"), "px": 20, "qty": 3}, {"d": "2001-01-01", "px": 1, "qty": 1}], "sells": []}], days)
    assert len(mk) == 1 and mk[0]["px"] == 17.5 and mk[0]["t"] in days and mk[0]["t"] >= df.index[-9].strftime("%Y-%m-%d")


def test_chart_api_gathers_everything(store, monkeypatch):
    df = _df()
    df.iloc[50, :4] = 0                                                                                       # naver 거래정지일 모양
    monkeypatch.setattr(app, "_STOCK_BARS_CACHE", {})
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df)
    d0 = str(df.index[-5].date())
    rec = {"id": "tl_a", "ticker": "053300.KQ", "name": "x", "label": "수평선", "scale": "linear", "p1": [str(df.index[5].date()), 110], "p2": [str(df.index[9].date()), 110], "status": "추적"}
    (store / "TRACK_LINES_PATH.json").write_text(json.dumps([rec, {**rec, "id": "b", "ticker": "005930.KS"}]))
    (store / "WATCH_LIST_PATH.json").write_text(json.dumps([{"ticker": "053300", "name": "한국정보인증", "memo": "m"}]))
    (store / "DIARY_PATH.json").write_text(json.dumps([{"id": 1, "code": "053300", "name": "n", "mkt": "KR", "buys": [{"d": d0, "px": 120, "qty": 2}], "sells": [], "stop": 100},
                                                       {"id": 2, "kind": "note", "d": d0, "tag": "복기", "text": "글", "code": "053300"}]))
    (store / "ONE_PICK_PATH.json").write_text("{깨짐")
    j = app._stock_chart_blocking("053300", "D")
    m = j["mine"]
    assert j["ok"] and len(j["bars"]) == 299 and j["atr"] and [x["id"] for x in m["lines"]] == ["tl_a"] and len(m["lines"][0]["values"]) == 299 + sc.FUTURE and None not in m["lines"][0]["values"]
    assert abs(app._stock_chart_blocking("053300", "M")["prev"] - df.Close.iloc[-2]) < 1e-9
    assert m["watch"]["memo"] == "m" and m["marks"][0]["t"] == d0 and m["notes"][0]["text"] == "글" and j["errors"] == ["원픽"]      # 하나가 깨져도 나머지는 보인다
    x = _j(app.my_stocks_api())[1]
    assert x["errors"] == ["원픽"] and x["items"][0] == {"code": "053300", "name": "n", "badges": ["보유", "관찰", "내 선"], "avg": 120.0}
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: None)
    app._STOCK_BARS_CACHE.clear()
    assert not app._stock_chart_blocking("053300", "D")["ok"]


def test_every_screen_leads_here():
    """모든 화면의 종목 칩과 아래 탭 → /chart, 일지·원픽은 계획을 이어받는다."""
    assert UI.count("c.className = 'ui-co'; c.href = '/chart?q='") == 2 and UI.count("['/chart', '종목',") == 1
    rd = lambda f: open(os.path.join(ROOT, "static", f), encoding="utf-8").read()      # noqa: E731
    assert rd("diary.html").count("await fromPlan(pl)") == 1 and rd("diary.html").count("${planL(r)}") == 2 and rd("pick.html").count("get('plan')") == 1
    assert HTML.count('href="/diary?plan=${P.id}"') == 2 and HTML.count('href="/pick?plan=${P.id}"') == 1 and "location.href='/chart?q='" in rd("hub.html")
    paths = {getattr(r, "path", None) for r in app.app.routes}
    for p in set(re.findall(r'href="(/[a-z]+)["?#$]', HTML)):
        assert p in paths, p
    assert "Apache" in open(os.path.join(ROOT, "static/vendor/lightweight-charts-LICENSE.txt")).read() and HTML.count("https://www.tradingview.com/\"") == 1


def test_page_functions_in_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = HTML[HTML.index("// ── 순수 함수("):HTML.index("// ── 순수 함수 끝")]
    held = {"buys": [{"px": 9000, "w": 50}, {"px": 8000, "w": 50}], "stop": 7000, "targets": [{"px": 12000, "w": 100}], "state": "끝",
            "trade": {"avg": 9000, "n_buys": 1, "stop": 6500, "stop0": 7000, "sells": [{"px": 6900, "pct": -23.3}]}}
    js = f"""
const P={{buys:[{{px:'9,000',w:50}},{{px:8000,w:50}},{{px:'',w:10}}],stop:7000,targets:[{{px:12000,w:50}},{{px:14000,w:50}}],budget:'1,000,000',why:'x'}};
const c=calcPlan(P,1000,'KR'),f=calcPlan({{...P,budget:null}},null,'KR'),H={json.dumps(held, ensure_ascii=False)};
console.log(JSON.stringify({{c,f,small:calcPlan({{...P,budget:100}},1,'KR'),none:calcPlan({{buys:[{{px:0,w:1}}]}}),notes:[planNotes(P,c),planNotes({{...P,why:' '}},{{...c,rr1:1.94,atrX:.6}}),planNotes(P,{{...c,rr1:1.96}}),planNotes(P,{{...c,rr1:null}})],
 snap:[snap(8843,'KR'),snap(1999.6,'KR'),snap(123456,'KR'),snap(187.456,'US')],sp:spread([100,105,300,299],28,320),low:spread([310,318],28,320),vs:vsHtml(H,'KR'),
 home:homeHtml([{{code:'1',name:'<b>',badges:['보유']}}]),mine:mineHtml({{mkt:'KR',mine:{{plans:[],trades:[],lines:[],picks:[],pulls:[],notes:[]}}}})}}))"""
    r = subprocess.run(["node", "-e", blk + js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    c = o["c"]
    assert c["qs"] == [55, 62] and c["qty"] == 117 and c["cost"] == 991000 and abs(c["avg"] - 991000 / 117) < 1e-6 and abs(c["loss"] - (991000 - 819000)) < 1e-6
    assert abs(c["rr1"] - (12000 - c["avg"]) / (c["avg"] - 7000)) < 1e-9 and abs(c["rrAll"] - (13000 - c["avg"]) / (c["avg"] - 7000)) < 1e-9 and abs(c["atrX"] - (c["avg"] - 7000) / 1000) < 1e-9
    assert abs(o["f"]["avg"] - 2 / (1 / 9000 + 1 / 8000)) < 1e-6 and o["f"]["loss"] is None and o["small"] == {"tooSmall": True} and o["none"] is None      # 같은 돈으로 나눠 사면 조화평균
    n = o["notes"]
    assert n[0] == [] and len(n[1]) == 3 and "1.9" in n[1][0] and n[2] == [] and "팔 자리가 없어요" in n[3][0]
    assert o["snap"] == [8840, 2000, 123500, 187.46]
    assert o["sp"][1] - o["sp"][0] >= 28 and o["sp"][2] - o["sp"][3] >= 28 and max(o["sp"]) <= 306 and o["low"] == [278, 306]
    assert "1차까지 평균 매수가" in o["vs"] and "+0.0%" not in o["vs"] and "처음보다 아래로" in o["vs"] and "계획한 손절보다 아래" in o["vs"]
    assert "&lt;b&gt;" in o["home"] and "아직 없어요" in o["mine"]
