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
    monkeypatch.setattr(app, "FLOW_TRACK_PATH", str(tmp_path / "ft.json"))
    monkeypatch.setattr(app, "FLOW_MONTH_PATH", str(tmp_path / "fm.json"))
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
    assert snap["v"] == sf.SNAP_V == 7 and len(snap["steady"]) <= 20 and snap["steady_meta"]["days"] == 6 and [x["name"] for x in snap["surge"]][:3] == ["쿠콘", "HD한국조선해양", "알멕"]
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
    js = ("const esc=s=>String(s);let FLOW={};" + _fn(src, "eok") + _fn(src, "trackLine") + _fn(src, "surgeHTML")
          + f"console.log(JSON.stringify([surgeHTML({json.dumps(lst, ensure_ascii=False)},{json.dumps(meta)}),surgeHTML([],{json.dumps(meta)}),"
            f"surgeHTML(undefined,undefined),surgeHTML([],{json.dumps({**meta, 'universe': 'baskets_only'})})]))")
    a, b, c, d = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert "첫날 3" in a and "이어짐 2" in a and a.index("쿠콘") < a.index("코나아이") and "3번째" in a and "/company?q=294570" in a and "시총 1,000억↑ 1290/1300종목" in a
    assert "이 날은 없음" in b and c == "" and "바구니 종목만" in d
    assert src.count("surgeHTML(FLOW._surge,FLOW._surge_meta)") == 1


# ── v5.456 만기일 + 터진 뒤 추적 ─────────────────────────────────────
import flow_surge_track as ft  # noqa: E402

ITD = lambda d: app.is_trading_day("kr", d)  # noqa: E731


def test_expiry_kind():
    assert ft.expiry_kind("2026-12-10", ITD) == "선물옵션 동시만기일" and ft.expiry_kind("2026-09-10", ITD) == "선물옵션 동시만기일"
    assert ft.expiry_kind("2026-11-12", ITD) == "옵션 만기일" and ft.expiry_kind("2026-10-08", ITD) == "옵션 만기일"
    assert ft.expiry_kind("2026-12-11", ITD) is None and ft.expiry_kind("2026-12-03", ITD) is None and ft.expiry_kind("2026-12-17", ITD) is None
    # 두 번째 목요일이 휴장이면 직전 거래일
    closed = lambda d: d != "2026-12-10" and ITD(d)
    assert ft.expiry_kind("2026-12-09", closed) == "선물옵션 동시만기일" and ft.expiry_kind("2026-12-10", closed) is None


def test_track_sync_real():
    ev, n_new, n_fill = ft.sync([], FLOWS, NAMES, "2026-12-15", ITD)
    by = {(e["day"], e["name"], e["who_ko"]): e for e in ev}
    sl = by[("2026-12-11", "에스엘", "기관")]
    assert sl["nth"] == 1 and sl["close"] == 50400.0 and sl["expiry"] is None and sl.get("d5") is None        # 12-11 뒤 2거래일뿐 — 아직 못 채운다
    assert by[("2026-12-14", "에스엘", "기관")]["nth"] == 2 and n_new == len(ev) and all(e["day"] >= "2026-12-02" for e in ev)
    # 12-07 코나아이(기관 첫날): 5거래일 뒤 = 12-14. 8종목뿐이라 시장 값(30종목 이상)을 못 내 채우지 않는다
    k = by[("2026-12-07", "코나아이", "기관")]
    assert k.get("d5") is None and n_fill == 0
    # 다시 돌려도 사건이 늘지 않는다
    ev2, n2, _ = ft.sync(ev, FLOWS, NAMES, "2026-12-15", ITD)
    assert n2 == 0 and len(ev2) == len(ev)
    # 뒤의 줄은 쓰지 않는다(12-11까지만 보면 12-14·12-15 사건이 없다)
    ev3, _, _ = ft.sync([], FLOWS, NAMES, "2026-12-11", ITD)
    assert max(e["day"] for e in ev3) == "2026-12-11"


def _mk(n_stocks=40):
    """손으로 만든 창: 종목 40개 × 16거래일. s0만 11번째 날(d10)에 기관이 크게 산다. 그 뒤 s0는 +10%, 나머지는 +2%."""
    days = [f"2026-11-{d:02d}" for d in range(15, 31)]            # 두 번째 목요일(11-12 옵션 만기일)을 피한 날짜 — 겹치면 사건이 만기 묶음으로 간다
    fl = {}
    for i in range(n_stocks):
        rows = []
        for j, d in enumerate(days):
            close = 10000.0 * (1 + (0.02 if i else 0.10) * max(0, j - 10) / 5)
            rows.append({"date": d, "foreign": 0, "organ": 1000 if not (i == 0 and j == 10) else 800000, "individual": 0, "close": close, "volume": 1, "foreign_hold_pct": 1.0})
        fl[f"s{i}"] = rows
    return days, fl


def test_track_fill_and_summary():
    days, fl = _mk()
    ev, n_new, n_fill = ft.sync([], fl, {}, days[-1], lambda d: True)
    assert n_new == 1 and n_fill == 1 and ev[0]["ticker"] == "s0" and ev[0]["day"] == days[10] and ev[0]["nth"] == 1
    e = ev[0]
    assert (e["d5"], e["b5"], e["x5"], e["date5"]) == (10.0, 2.0, 8.0, days[15]) and e.get("d10") is None                # 10일 뒤는 아직
    s = ft.summary(ev)
    assert s["first"]["events"] == 1 and s["first"]["5"] == {"n": 1, "x_med": 8.0, "d_med": 10.0, "x_pos_pct": 100.0} and s["first"]["10"]["n"] == 0
    assert s["first_fwd"]["events"] == 0 and s["ready"] is False and s["review_min"] == 100                              # 등록일(12-15) 전 사건은 판정 묶음에 안 든다
    later = [{**e, "day": "2026-12-16"}, {**e, "day": "2026-12-17", "expiry": "옵션 만기일"}, {**e, "day": "2026-12-18", "nth": 2}]
    s2 = ft.summary(later)
    assert s2["first_fwd"]["events"] == 1 and s2["expiry"]["events"] == 1 and s2["more"]["events"] == 1
    # 시장 값을 낼 종목이 30개 미만이면 채우지 않는다
    d2, fl2 = _mk(20)
    ev2, _, f2 = ft.sync([], fl2, {}, d2[-1], lambda d: True)
    assert f2 == 0 and ev2[0].get("d5") is None
    # 사건일이 창 밖으로 밀리면 lost
    old = [{**e, "day": "2026-10-01", "d5": None, "x5": None}]
    ft.fill(old, fl)
    assert old[0].get("lost") is True and old[0]["d5"] is None


def test_track_wiring_and_api(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "SECTOR_FLOW_PATH", str(tmp_path / "sf.json"))
    monkeypatch.setattr(app, "FLOW_TRACK_PATH", str(tmp_path / "ft.json"))
    monkeypatch.setattr(app, "FLOW_MONTH_PATH", str(tmp_path / "fm.json"))
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [{"id": "x", "name": "x", "status": "추적", "members": [{"ticker": SL, "name": "에스엘"}, {"ticker": "005930.KS", "name": "삼성전자"}]}])
    monkeypatch.setattr(app.naver_kr, "fetch_investor_trend", lambda t, days=20: RAW.get(t))
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set(NAMES))
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: ([{"ticker": t, "name": n, "is_stock": True} for t, n in NAMES.items()], {}))
    app._sector_flow_build_blocking("2026-12-15")
    snap = app._sector_flow_load()["2026-12-15"]
    assert snap["surge_meta"]["expiry"] is None and snap["surge_track"]["first"]["events"] >= 4 and snap["surge_track"]["registered_on"] == "2026-12-15"
    ev = app._flow_track_load()
    assert any(e["name"] == "에스엘" and e["day"] == "2026-12-11" for e in ev)
    from fastapi.testclient import TestClient
    c = TestClient(app.app)
    j = c.get("/api/flow-surge/track?limit=3").json()
    assert j["ok"] and j["n"] == len(ev) and len(j["events"]) == 3 and j["events"][0]["day"] == "2026-12-15" and j["summary"]["review_min"] == 100
    sj = c.get("/api/sector-flow").json()
    assert "expiry_today" in sj and len(sj["today"]) == 10
    assert "/api/flow-surge/track" in app._BOT_READ_EXACT_PATHS
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert src.count("fst.sync(_flow_track_load(), parsed, names, day, _itd)") == 1


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_track_html():
    src = open(os.path.join(ROOT, "static", "leaders.html"), encoding="utf-8").read()
    days, fl = _mk()
    ev, _, _ = ft.sync([], fl, {}, days[-1], lambda d: True)
    ev = [{**ev[0], "day": "2026-12-16", "name": "가나"}, {**ev[0], "day": "2026-12-10", "name": "만기", "expiry": "선물옵션 동시만기일", "nth": None, "d5": None, "x5": None}]
    t = ft.summary(ev)
    meta = {"universe": "mcap1000", "n": 1300, "n_ok": 1290, "rule": {"mult": 7.0, "min_eok": 30.0}, "expiry": "선물옵션 동시만기일"}
    js = ("const esc=s=>String(s);let FLOW={_track:" + json.dumps(t) + "};" + "".join(_fn(src, n) for n in ("eok", "trackLine", "trackRows", "surgeHTML"))
          + f"console.log(JSON.stringify([trackLine({json.dumps(t)}),trackRows({json.dumps(ev, ensure_ascii=False)}),surgeHTML([],{json.dumps(meta, ensure_ascii=False)}),trackLine(null)]))")
    a, b, c, d = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert "2026-12-15 뒤 사건 1건" in a and "5일 뒤 1건 — 시장 대비 가운데 +8%p · 플러스 100%" in a and "10일 뒤 아직 0건" in a and "100건 전엔 결론 없음" in a
    assert "가나" in b and '<td class="n up">+10</td><td class="n up">+8</td>' in b and "만기</span>" in b and "첫날" in b and b.count('<td class="n mut">—</td>') >= 4
    assert "이 날은 선물옵션 동시만기일" in c and "만기 청산" in c and "📒 추적" in c and d == ""
