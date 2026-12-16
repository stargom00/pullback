"""v5.455 수급 터진 종목 — flow_surge.py + 섹터 수급 판 배선 + /api/stock-flow + leaders.html(node).
실데이터: test_fixtures/flow_surge_20261215.json.gz(naver trend 20거래일 8종목 — 에스엘·현대엘리베이터·쿠콘·코나아이·알멕·HD한국조선해양·삼성전자·NAVER)."""
import asyncio
import gzip
import json
import os
import shutil
import subprocess

import pytest

import app
import flow_surge as fs

app._lp_watch_mod()
import stock_compare as sc  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "flow_surge_20261215.json.gz"), "rt", encoding="utf-8"))
NAMES, RAW = FX["names"], FX["raw"]
FLOWS = {t: sc.parse_flow_rows(r) for t, r in RAW.items()}
SL = "005850.KS"


def _upto(d):
    return {t: [r for r in f if r["date"] <= d] for t, f in FLOWS.items()}


def _b(d):
    return [(x["name"], x["who_ko"], x["eok"], x["mult"], x["nth"], x["since"]) for x in fs.board(_upto(d), NAMES, d)]


def test_real_days():
    assert _b("2026-12-11") == [("현대엘리베이터", "기관", 215.7, 17.9, 1, None), ("에스엘", "기관", 106.2, 12.8, 1, None)]
    assert _b("2026-12-14") == [("현대엘리베이터", "기관", 218.3, 9.3, 2, "2026-12-11"), ("에스엘", "기관", 105.1, 7.7, 2, "2026-12-11")]
    d15 = _b("2026-12-15")
    assert [x[0] for x in d15] == ["쿠콘", "HD한국조선해양", "알멕", "코나아이", "현대엘리베이터"]              # 첫날이 앞(배수 큰 순), 이어짐이 뒤
    assert d15[3][4:] == (2, "2026-12-07") and d15[4][4:] == (3, "2026-12-11")
    assert all(x[0] not in ("삼성전자", "NAVER", "에스엘") for x in d15)                                     # 에스엘 12-15는 89억·3.9배 — 평소가 이미 올라 안 터진다
    assert _b("2026-12-10") == [] and fs.board(_upto("2026-12-15"), NAMES, "2026-12-16") == []             # 마지막 줄 날짜가 day가 아니면 없음(날짜 안 섞음)


def test_day_surge_gates():
    rows = [r for r in FLOWS[SL] if r["date"] <= "2026-12-11"]
    i = len(rows) - 1
    h = fs.day_surge(rows, i, "organ")
    assert h == {"eok": 106.2, "base_eok": 8.3, "mult": 12.8}
    base = sum(abs(r["organ"] * r["close"]) for r in rows[:i]) / i / 1e8
    assert round(base, 1) == 8.3                                                                           # 평소 = 앞 날들 |금액| 평균(오늘 제외)
    assert fs.day_surge(rows, i, "foreign") is None                                                        # 그날 외국인은 순매도
    sell = rows[:i] + [{**rows[i], "organ": -rows[i]["organ"]}]
    assert fs.day_surge(sell, i, "organ") is None                                                          # 크게 판 날은 터짐이 아니다
    small = rows[:i] + [{**rows[i], "organ": int(29.9e8 / rows[i]["close"])}]
    assert fs.day_surge(small, i, "organ") is None                                                         # 30억 미만
    m = rows[:i] + [{**rows[i], "organ": int(8.3e8 * 6.9 / rows[i]["close"])}]
    assert fs.day_surge(m, i, "organ") is None                                                             # 7배 미만
    assert fs.day_surge(rows[-(fs.MIN_BASE):], fs.MIN_BASE - 1, "organ") is None                            # 앞 날이 10일 미만 — 판단 안 함
    assert fs.day_surge(rows[-(fs.MIN_BASE + 1):], fs.MIN_BASE, "organ") is not None
    flat = [{**r, "organ": 0} for r in rows[:i]] + [rows[i]]
    assert fs.day_surge(flat, i, "organ") is None                                                          # 평소가 0이면 배수를 못 낸다


def test_both_and_names():
    rows = [r for r in FLOWS[SL] if r["date"] <= "2026-12-11"]
    both = rows[:-1] + [{**rows[-1], "foreign": rows[-1]["organ"] * 3}]
    b = fs.board({SL: both, "x": []}, {}, "2026-12-11")
    assert len(b) == 1 and b[0]["both"] and b[0]["name"] == SL and b[0]["other"]["who_ko"] in ("기관", "외국인") and b[0]["mult"] >= b[0]["other"]["mult"]


def test_build_wiring_and_api(monkeypatch, tmp_path):
    import sector_flow as sf
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "SECTOR_FLOW_PATH", str(tmp_path / "sf.json"))
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [{"id": "x", "name": "x", "status": "추적", "members": [{"ticker": SL, "name": "에스엘"}, {"ticker": "005930.KS", "name": "삼성전자"}]}])
    calls = []

    def trend(t, days=20):
        calls.append(t)
        return RAW.get(t)

    monkeypatch.setattr(app.naver_kr, "fetch_investor_trend", trend)
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set(NAMES) | {"069500.KS", "999999.KS"})
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: ([{"ticker": t, "name": n, "is_stock": True} for t, n in NAMES.items()]
                                                                    + [{"ticker": "069500.KS", "name": "KODEX 200", "is_stock": False}], {}))
    msg = app._sector_flow_build_blocking("2026-12-15")
    assert "수급 터진 종목 5개(첫날 3)" in msg and "범위 mcap1000 8/8" in msg
    assert sorted(calls) == sorted(NAMES) and "069500.KS" not in calls and "999999.KS" not in calls        # ETF·시세 목록에 없는 종목은 안 받는다
    snap = app._sector_flow_load()["2026-12-15"]
    assert snap["v"] == sf.SNAP_V == 3 and [x["name"] for x in snap["surge"]][:3] == ["쿠콘", "HD한국조선해양", "알멕"]
    assert snap["surge_meta"]["universe"] == "mcap1000" and snap["surge_meta"]["rule"]["mult"] == 7.0 and snap["n_tickers"] == 2   # 섹터 합계는 바구니 종목만
    # 시총 목록을 못 받으면 바구니 종목만 — 판에 남는다
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set())
    calls.clear()
    msg = app._sector_flow_build_blocking("2026-12-15")
    assert "범위 baskets_only 2/2" in msg and sorted(calls) == sorted([SL, "005930.KS"])
    assert app._sector_flow_load()["2026-12-15"]["surge_meta"]["universe"] == "baskets_only"
    # /api/stock-flow — 에스엘: 마지막 날(12-15)은 안 터졌고, 최근 10일 안에 12-11·12-14가 터진 날
    from fastapi.testclient import TestClient
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": SL, "name": "에스엘"})
    j = TestClient(app.app).get("/api/stock-flow?q=에스엘").json()
    assert j["surge"] == [] and [(d["date"], d["who_ko"], d["mult"]) for d in j["surge_days"]] == [("2026-12-11", "기관", 12.8), ("2026-12-14", "기관", 7.7)]


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_surge_html():
    src = open(os.path.join(ROOT, "static", "leaders.html"), encoding="utf-8").read()
    lst = fs.board(_upto("2026-12-15"), NAMES, "2026-12-15")
    meta = {"universe": "mcap1000", "n": 1300, "n_ok": 1290, "rule": {"mult": 7.0, "min_eok": 30.0}}
    js = ("const esc=s=>String(s);" + _fn(src, "eok") + _fn(src, "surgeHTML")
          + f"console.log(JSON.stringify([surgeHTML({json.dumps(lst, ensure_ascii=False)},{json.dumps(meta)}),surgeHTML([],{json.dumps(meta)}),"
            f"surgeHTML(undefined,undefined),surgeHTML([],{json.dumps({**meta, 'universe': 'baskets_only'})})]))")
    a, b, c, d = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert "첫날 3" in a and "이어짐 2" in a and a.index("쿠콘") < a.index("코나아이") and "3번째" in a and "/company?q=294570" in a and "시총 1,000억↑ 1290/1300종목" in a
    assert "이 날은 없음" in b and c == "" and "바구니 종목만" in d
    assert src.count("surgeHTML(FLOW._surge,FLOW._surge_meta)") == 1
