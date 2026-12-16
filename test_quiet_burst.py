"""v5.415 조용하던 종목 거래대금 폭발 — 실데이터(naver 2026-12-08 19시: 이글루·삼성전자·KODEX 200·빅웨이브)."""
import asyncio
import gzip
import json
import os

import pandas as pd

import quiet_burst as qb

FX = json.load(gzip.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_fixtures", "quiet_burst_20261208.json.gz"), "rt"))
DAY = "2026-12-08"


def df_of(t):
    d = FX["dfs"][t]
    return pd.DataFrame({k: d[k] for k in ("Open", "High", "Low", "Close", "Volume")}, index=pd.to_datetime(d["index"]))


def test_avg_excludes_today_and_needs_20():
    df = df_of("067920.KQ")
    a, n = qb.avg_turnover_eok(df, DAY)
    prev = df[df.index < DAY].tail(20)
    assert n == 20 and a == (prev.Close * prev.Volume).mean() / 1e8
    assert 50 < a < 60                                             # 이글루 평소 약 56억
    with_today = df[df.index <= DAY].tail(20)
    assert a != (with_today.Close * with_today.Volume).mean() / 1e8   # 오늘(폭발한 날)을 평균에 넣지 않는다
    assert qb.avg_turnover_eok(df.head(15), DAY) == (None, 15)      # 20봉 미만 → 판단 안 함


def test_candidates_and_bursts_real():
    rows = FX["rows"]
    c = qb.candidates(rows, DAY)
    assert sorted(r["code"] for r in c) == ["005930", "067920"]     # ETF(KODEX 200) 제외, 빅웨이브(495억) 미달
    avgs = {r["code"]: qb.avg_turnover_eok(df_of(r["ticker"]), DAY)[0] for r in c}
    assert avgs["005930"] > qb.QUIET_EOK                             # 삼성전자는 평소에도 큼 → 제외
    b = qb.bursts(c, avgs)
    assert [x["name"] for x in b] == ["이글루"] and b[0]["value_eok"] == 1216 and b[0]["ratio"] > 10
    assert qb.candidates(rows, "2026-12-07") == []                   # 날짜가 다른 시세는 안 쓴다
    assert qb.bursts(c, {"067920": None}) == []                      # 평균 못 낸 종목은 빼고 조용히 넘어가지 않게 호출부가 n_short를 센다


def test_threshold_edges():
    r = {"code": "x", "ticker": "x.KQ", "name": "x", "value_mil": 100000, "close": 1, "chg_pct": 0, "is_stock": True, "date": DAY}
    assert qb.candidates([r], DAY) == [r]                            # 정확히 1000억 = 포함
    assert qb.candidates([{**r, "value_mil": 99999}], DAY) == []
    assert len(qb.bursts([r], {"x": 100.0})) == 1 and qb.bursts([r], {"x": 100.01}) == []


def test_app_route_and_log(monkeypatch, tmp_path):
    import app
    assert "/api/quiet-burst" in app._BOT_READ_EXACT_PATHS
    monkeypatch.setattr(app, "QUIET_BURST_PATH", str(tmp_path / "qb.json"))
    for k, f in (("EARLY_MONEY_PATH", "em.json"), ("NAVER_THEMES_PATH", "nt.json"), ("THEME_BASKETS_PATH", "tb.json"),
                 ("THEME_BASKETS_SEEDED_PATH", "seeded.json"), ("WATCH_LIST_PATH", "wl.json")):      # v5.458 초반·예열이 읽고 쓰는 파일
        monkeypatch.setattr(app, k, str(tmp_path / f))
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: (FX["rows"], {"total": 4, "failed_pages": 0}))
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=60: df_of(t))
    app._qb_rows_cache.update(at=0, rows=None)
    app._qb_avg_cache.clear()
    j = json.loads(asyncio.run(app.quiet_burst_api()).body)
    assert j["ok"] and j["day"] == DAY and [x["name"] for x in j["rows"]] == ["이글루"] and j["n_candidates"] == 2
    first = j["today"][0]["first_seen"]
    j2 = json.loads(asyncio.run(app.quiet_burst_api()).body)
    assert j2["today"][0]["first_seen"] == first                     # 처음 잡힌 시각은 유지
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: ([], {"total": 0, "failed_pages": 2}))
    app._qb_rows_cache.update(at=0, rows=None)
    e = json.loads(asyncio.run(app.quiet_burst_api()).body)
    assert e["ok"] is False and "시세 0건" in e["error"]                # 조용한 빈 결과가 아니라 이유가 보이는 실패


SABOTAGE = """
1. 평균에 오늘 포함(< → <=) → test_avg_excludes_today_and_needs_20 FAIL
2. ETF 제외 빼기 → test_candidates_and_bursts_real FAIL
3. 조용함 문턱 > → >= → test_threshold_edges FAIL
4. 시세 0건 분기 제거 → test_app_route_and_log FAIL
"""
