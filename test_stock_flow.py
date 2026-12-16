"""v5.454 한 종목 수급 — /api/stock-flow + stock_compare.flow_sums. 실데이터: 에스엘 005850 naver trend 20거래일(12-15까지)."""
import gzip
import json
import os

import app
import stock_compare as sc

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "investor_trend_sl_20261215.json.gz"), "rt", encoding="utf-8"))["rows"]
ROWS = sc.parse_flow_rows(RAW)


def test_flow_sums_real():
    assert len(ROWS) == 20 and ROWS[-1]["date"] == "2026-12-15" and ROWS[-1]["organ"] == 180519 and ROWS[-1]["foreign"] == -180557
    s = sc.flow_sums(ROWS)
    last5 = ROWS[-5:]
    assert s["5"]["n"] == 5 and s["20"]["n"] == 20
    assert s["5"]["organ"] == round(sum(r["organ"] * r["close"] for r in last5) / 1e8, 1) and s["5"]["organ"] > 0 > s["5"]["foreign"]
    assert s["20"]["foreign"] == round(sum(r["foreign"] * r["close"] for r in ROWS) / 1e8, 1)
    short = sc.flow_sums(ROWS[-3:])
    assert short["5"]["n"] == 3 and short["20"]["n"] == 3 and short["5"] == short["20"]          # 줄이 모자라면 있는 만큼 — n에 드러난다


def test_api(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": "005850.KS", "name": "에스엘", "candidates": ["에스엘에스바이오"]} if q else {"error": "종목명이나 코드를 넣어 줘"})
    monkeypatch.setattr(app.naver_kr, "fetch_investor_trend", lambda t, days=20: RAW)
    c = TestClient(app.app)
    j = c.get("/api/stock-flow?q=에스엘").json()
    assert j["ok"] and j["ticker"] == "005850.KS" and j["name"] == "에스엘" and j["candidates"] == ["에스엘에스바이오"]
    assert len(j["rows"]) == 10 and j["rows"][-1]["date"] == "2026-12-15" and j["days"] == 20 and j["to"] == "2026-12-15"
    assert j["sums"]["5"]["n"] == 5 and j["foreign_hold"]["last"] == 14.39 and j["foreign_hold"]["first"] > j["foreign_hold"]["last"]
    assert c.get("/api/stock-flow").json() == {"ok": False, "error": "종목명이나 코드를 넣어 줘"}
    monkeypatch.setattr(app.naver_kr, "fetch_investor_trend", lambda t, days=20: None)
    assert "받지 못했어" in c.get("/api/stock-flow?q=x").json()["error"]                              # 못 받음과 빈 것을 구분한다
    monkeypatch.setattr(app.naver_kr, "fetch_investor_trend", lambda t, days=20: [])
    assert "수급 줄이 없어" in c.get("/api/stock-flow?q=x").json()["error"]
    assert "/api/stock-flow" in app._BOT_READ_EXACT_PATHS
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    body = src[src.index("async def stock_flow_api"):src.index('@app.get("/company")')]
    assert "_write" not in body and "open(" not in body                                             # 읽기 전용
