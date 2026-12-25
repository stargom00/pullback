"""v5.422 알림 종목판 — alert_board 순수 함수 + 엔드포인트 + board.html JS(node)."""
import json
import os
import shutil
import subprocess

import pytest

import alert_board as ab

HERE = os.path.dirname(os.path.abspath(__file__))


def test_norm_sym():
    assert ab.norm_sym("030530.KS") == "030530"
    assert ab.norm_sym("KRX:0013V0") == "0013V0"
    assert ab.norm_sym("nasdaq:aapl") == "AAPL"
    assert ab.norm_sym("BRK.B") == "BRK.B"
    assert ab.norm_sym("") is None and ab.norm_sym("삼성전자") is None and ab.norm_sym("12345") is None


def test_tv_symbol():
    ex = {"AAPL": "NASDAQ", "KO": "N", "SPY": "P"}
    assert ab.tv_symbol("000660", ex) == "KRX:000660"
    assert ab.tv_symbol("AAPL", ex) == "NASDAQ:AAPL"
    assert ab.tv_symbol("KO", ex) == "NYSE:KO"
    assert ab.tv_symbol("SPY", ex) == "AMEX:SPY"
    assert ab.tv_symbol("ZZZZ", ex) == "ZZZZ"                     # 거래소 모름 → 심볼만
    assert ab.tv_symbol("BRK.B", {"BRK.B": "N"}) == "NYSE:BRKB"


def test_label_of():
    assert ab.label_of("🔥 <b>조용하던 종목 거래대금 폭발</b>\n원익홀딩스") == "조용하던 종목 거래대금 폭발"
    assert ab.label_of("") == "알림"


def test_add_alerts_dedup_and_trim():
    log = []
    assert ab.add_alerts(log, [{"sym": "030530.KS", "name": "원익홀딩스"}, {"sym": "KRX:030530"}, {"sym": "bad!"}],
                         "거래대금 폭발", "2026-12-12T10:00:00+09:00") == 1
    assert ab.add_alerts(log, [{"sym": "030530"}], "거래대금 폭발", "2026-12-12T11:00:00+09:00") == 0   # 같은 날 같은 알림
    assert ab.add_alerts(log, [{"sym": "030530"}], "120일선 돌파", "2026-12-12T20:20:00+09:00") == 1    # 다른 알림은 따로
    log.append({"sym": "OLD", "name": "", "label": "x", "at": "2026-10-01T00:00:00+09:00", "day": "2026-10-01"})
    assert [x["sym"] for x in ab.trim_log(log, "2026-12-13")] == ["030530", "030530"]


def test_sections_priority_and_merge():
    log = []
    ab.add_alerts(log, [{"sym": "000660", "name": "SK하이닉스"}, {"sym": "030530", "name": "원익홀딩스"}], "A알림", "2026-12-11T10:00:00+09:00")
    ab.add_alerts(log, [{"sym": "030530", "name": "원익홀딩스"}], "B알림", "2026-12-11T12:00:00+09:00")
    ab.add_alerts(log, [{"sym": "030530", "name": "원익홀딩스"}, {"sym": "AAPL", "name": "AAPL"}], "C알림", "2026-12-12T09:00:00+09:00")
    ab.add_alerts(log, [{"sym": "111111", "name": "옛날"}], "D알림", "2026-12-01T09:00:00+09:00")   # 남길 날 밖
    secs = ab.sections(log, manual=[{"sym": "247540", "name": "에코프로비엠"}],
                       watch=[{"sym": "000660.KS", "name": "SK하이닉스", "memo": "눌림"}],
                       holdings=[{"sym": "247540.KQ", "name": "에코프로비엠"}],
                       keep_days=["2026-12-12", "2026-12-11"])
    # 직접 추가(247540)는 보유와 겹쳐 비고, 12-11은 000660(관찰)·030530(12-12가 먼저)이 빠져 비어 섹션이 없다
    assert [s["title"] for s in secs] == ["보유", "관찰", "12-12 알림"]
    flat = [i["sym"] for s in secs for i in s["items"]]
    assert len(flat) == len(set(flat)) and "111111" not in flat
    assert secs[1]["items"][0]["memo"] == "눌림"
    assert secs[2]["items"][0]["sym"] == "030530" and secs[2]["items"][0]["labels"] == ["C알림"]


def test_sections_label_merge_same_day():
    log = []
    ab.add_alerts(log, [{"sym": "030530"}], "A", "2026-12-11T10:00:00+09:00")
    ab.add_alerts(log, [{"sym": "030530"}], "B", "2026-12-11T12:00:00+09:00")
    secs = ab.sections(log, [], [], [], ["2026-12-11"])
    assert secs == [{"title": "12-11 알림", "kind": "alert", "items": [{"sym": "030530", "name": "030530", "labels": ["A", "B"], "day": "2026-12-11"}]}]


def test_tv_txt():
    secs = [{"title": "보유", "items": [{"sym": "000660"}]}, {"title": "12-12 알림", "items": [{"sym": "AAPL"}, {"sym": "0013V0"}]}]
    assert ab.tv_txt(secs, {"AAPL": "NASDAQ"}) == "###보유,KRX:000660,###12-12 알림,NASDAQ:AAPL,KRX:0013V0"


# ── 엔드포인트 ─────────────────────────────────────────────
@pytest.fixture
def srv(monkeypatch, tmp_path):
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "ALERT_BOARD_PATH", str(tmp_path / "alert_board.json"))
    monkeypatch.setattr(app, "WATCH_LIST_PATH", str(tmp_path / "watch.json"))
    # v5.510 보유 = 매매일지에서 안 판 것 + 직접 넣은 보유. 옛 추추일지·저점 기록·토스 잔고에만 있는 종목은 들어오면 안 된다.
    def f(name, obj):
        (tmp_path / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return str(tmp_path / name)
    buy = {"d": "2026-12-21", "px": 100, "qty": 10}
    monkeypatch.setattr(app, "DIARY_PATH", f("diary.json", [
        {"id": "a", "code": "247540", "name": "에코프로비엠", "mkt": "KR", "buys": [buy], "sells": []},
        {"id": "b", "code": "005930", "name": "삼성전자", "mkt": "KR", "buys": [buy], "sells": [{**buy, "d": "2026-12-22"}]},
        {"id": "n", "kind": "note", "text": "메모", "date": "2026-12-22"}]))
    monkeypatch.setattr(app, "HELD_MANUAL_PATH", f("held.json", [{"ticker": "027360", "name": "아주IB투자", "avg_price": 1}]))
    monkeypatch.setattr(app, "LP_TRADES_PATH", f("lp.json", [{"code": "407400.KQ", "name": "꿈비", "mkt": "KR", "buyPrice": 1}]))
    monkeypatch.setattr(app, "POSITIONS_PATH", f("pos.json", {"positions": [{"ticker": "CMI", "name": "커민스", "market": "US"}]}))
    monkeypatch.setattr(app, "load_journal", lambda: [{"ticker": "012330.KS", "name": "현대모비스", "status": "entered"}])
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": "030530.KS", "name": "원익홀딩스"} if "원익" in q else {"error": "없음"})
    monkeypatch.setattr(app, "_AB_US_EXCH", {"AAPL": "NASDAQ"})
    from fastapi.testclient import TestClient
    return app, TestClient(app.app)


def test_log_manual_list_txt(srv):
    app, c = srv
    r = c.post("/api/alert-board/log", json={"label": "거래대금 폭발", "items": [{"sym": "000660.KS", "name": "SK하이닉스"}, {"sym": "AAPL"}]}).json()
    assert r["ok"] and r["added"] == 2
    assert c.post("/api/alert-board/log", json={"items": "x"}).status_code == 400
    assert c.post("/api/alert-board/manual", json={"q": "원익홀딩스", "action": "add"}).json()["sym"] == "030530"
    assert c.post("/api/alert-board/manual", json={"q": "없는회사", "action": "add"}).status_code == 404
    assert c.post("/api/alert-board/manual", json={"q": "msft", "action": "add"}).json()["sym"] == "MSFT"
    assert c.post("/api/alert-board/manual", json={"q": "MSFT", "action": "remove"}).json()["ok"]
    j = c.get("/api/alert-board").json()
    assert j["ok"] and j["layout"] == "0zrxNaq0"
    titles = [s["title"] for s in j["sections"]]
    assert titles[:3] == ["매일 보기", "보유", "직접 추가"] and titles[3].endswith("알림")
    assert [i["tv"] for i in j["sections"][0]["items"]] == [d["tv"] for d in ab.DAILY_DEFAULT]
    assert [i["sym"] for i in j["sections"][1]["items"]] == ["027360", "247540"]   # 다 판 것·옛 일지·토스·저점 기록은 아님
    assert [i["labels"] for i in j["sections"][1]["items"]] == [["직접"], ["일지"]]
    txt = c.get("/api/alert-board/tv.txt")
    assert 'filename="Daily_' in txt.headers["content-disposition"]
    assert txt.status_code == 200 and "attachment" in txt.headers["content-disposition"]
    assert txt.text.startswith("###매일 보기,KRX:KOSPI,KRX:KOSDAQ,NASDAQ:IXIC,BINANCE:BTCUSDT.P,")
    assert "CME_MINI:NQ1!,###보유,KRX:027360,KRX:247540,###직접 추가,KRX:030530,###" in txt.text
    assert txt.text.endswith("KRX:000660,NASDAQ:AAPL")


def test_log_is_token_writable():
    import app
    assert "/api/alert-board/log" in app._TOKEN_WRITABLE_EXACT_PATHS
    assert "/api/alert-board/manual" not in app._TOKEN_WRITABLE_EXACT_PATHS     # 직접 추가는 로그인한 화면에서만


# ── board.html JS ─────────────────────────────────────────
def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "board.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_tvlink_spark():
    assert _node("tvLink('030530','0zrxNaq0')") == "https://www.tradingview.com/chart/0zrxNaq0/?symbol=KRX%3A030530"
    assert _node("tvLink('BRK.B','L')") == "https://www.tradingview.com/chart/L/?symbol=BRKB"
    assert _node("sparkPath([1,2],10,10)") == "M1.0 8.0 L9.0 2.0"
    assert _node("[pctChg([100,110],1),pctChg([100],1)]") == [pytest.approx(10.0), None]


def test_keep_days_counts_trading_days_keeps_weekend(monkeypatch):
    import app
    log = [{"day": d} for d in ("2026-12-13", "2026-12-12", "2026-12-07", "2026-12-04", "2026-12-03")]
    # 2026-12-13(일) 기준 최근 KR 거래일 5개 = 12-11·10·09·08·07 → 12-07 이후 알림은 주말 것도 남는다
    assert app._ab_keep_days("2026-12-13", log) == ["2026-12-13", "2026-12-12", "2026-12-07"]


# ── v5.424 지난 알림 채우기 · 관찰 이름 ───────────────────────────
def test_backfill_real_leaders_and_scopes():
    import gzip
    snap = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "leaders_20261127.json.gz"), "rt", encoding="utf-8"))
    d = snap["day"]
    turnover = {d: [{"rank": i, "code": f"{i:06d}", "name": f"T{i}"} for i in range(20, 0, -1)]}
    quiet = {d: [{"code": "030530", "ticker": "030530.KS", "name": "원익홀딩스"}]}
    jobs = ab.backfill([d, "2026-11-26"], quiet, {}, {d: snap}, turnover)
    labels = [j[1] for j in jobs]
    assert labels == ["조용하던 종목 거래대금 폭발", "주도 섹터 대장", "거래대금 상위 10"] and all(j[0] == d for j in jobs)
    lead = jobs[1][2]
    top5 = [b for b in snap["baskets"] if b.get("rank") and b["rank"] <= 5]
    assert len(lead) == sum(min(2, len(b.get("leaders") or [])) for b in top5) > 0
    assert all(ab.norm_sym(x["sym"]) for x in lead)
    assert [x["sym"] for x in jobs[2][2]] == [f"{i:06d}" for i in range(1, 11)]       # 순위순 상위 10만


def test_backfill_once_and_watch_names(srv, monkeypatch):
    app, c = srv
    d = app._ab_trading_days_back("2026-12-13")[0]
    monkeypatch.setattr(app, "QUIET_BURST_PATH", os.path.join(os.path.dirname(app.ALERT_BOARD_PATH), "qb.json"))
    monkeypatch.setattr(app, "MA120_BREAK_PATH", os.path.join(os.path.dirname(app.ALERT_BOARD_PATH), "none.json"))
    with open(app.QUIET_BURST_PATH, "w") as f:
        json.dump({d: [{"code": "030530", "name": "원익홀딩스"}]}, f)
    monkeypatch.setattr(app, "_leaders_load", lambda: {})
    monkeypatch.setattr(app, "_turnover_rank_load", lambda: {})
    assert "종목 1개" in app._ab_backfill_blocking()
    assert app._ab_backfill_blocking() == "이미 채움"
    # 관찰: 이름이 코드인 KR만 naver 이름으로
    app._rec_list_write(app.WATCH_LIST_PATH, [{"ticker": "295310", "name": "295310"}, {"ticker": "053300", "name": "한국정보인증"},
                                              {"ticker": "CMI", "name": "CMI"}])
    monkeypatch.setattr(app.naver_kr, "fetch_basic", lambda code: {"name": "에이치브이엠", "suffix": ".KQ"})
    assert "1개 채움" in app._watch_fill_names_blocking()
    names = [x["name"] for x in app._rec_list_load(app.WATCH_LIST_PATH)]
    assert names == ["에이치브이엠", "한국정보인증", "CMI"]
    r = c.post("/api/watch-list/upsert", json={"ticker": "247540"}).json()
    assert r["item"]["name"] == "에이치브이엠"


def test_startup_runs_repair():
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    s = src[src.index("async def _start_scheduler"):]
    assert s[:s.index("\nasync def ") if "\nasync def " in s else len(s)].count("asyncio.create_task(_ab_startup_repair())") == 1



def test_daily_pinned_edit(srv):
    app, c = srv
    assert c.post("/api/alert-board/daily", json={"tv": "dxy", "action": "add"}).status_code == 400
    r = c.post("/api/alert-board/daily", json={"tv": "tvc:dxy", "name": "달러인덱스", "action": "add"}).json()
    assert r["daily"][-1] == {"tv": "TVC:DXY", "name": "달러인덱스"} and len(r["daily"]) == len(ab.DAILY_DEFAULT) + 1
    r = c.post("/api/alert-board/daily", json={"tv": "KRX:KOSDAQ", "action": "remove"}).json()
    assert "KRX:KOSDAQ" not in [x["tv"] for x in r["daily"]]
    j = c.get("/api/alert-board").json()
    assert j["sections"][0]["title"] == "매일 보기" and j["sections"][0]["items"][-1]["name"] == "달러인덱스"
    assert c.get("/api/alert-board/tv.txt").text.startswith("###매일 보기,KRX:KOSPI,NASDAQ:IXIC,")


def test_js_tvlink_full_symbol():
    assert _node("tvLink('CME_MINI:NQ1!','L')") == "https://www.tradingview.com/chart/L/?symbol=CME_MINI%3ANQ1!"
