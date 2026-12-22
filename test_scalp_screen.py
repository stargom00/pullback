"""v5.473 조건검색 · 스캘핑/단타 — 책 Figure 94.1~94.6 조건. 실데이터 픽스처(naver marketValue 원본 줄 · 꿈비 1분봉)로 고정."""
import gzip
import json
import os
import shutil
import subprocess

import pytest

import app
import minute_bank as mb
import scalp_screen as ss

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = [tuple(x) for x in json.load(gzip.open(os.path.join(HERE, "test_fixtures", "naver_marketvalue_rows_20261215.json.gz"), "rt"))]
KUMBI = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "kumbi_20261006_minutes.json.gz"), "rt"))
SRC = open(os.path.join(HERE, "static", "screen.html"), encoding="utf-8").read()


def test_book_values():
    # 책 그림 값 그대로(B 0.5% · G 2배 · C 3% · D 3봉 평균 · 이평 5·20·60). D의 1.5배는 해석 — 화면에 적혀 있어야 한다
    assert (ss.B_MIN_PCT, ss.G_MIN_X, ss.C_MIN_PCT, ss.D_AVG_DAYS, ss.MA) == (0.5, 2.0, 3.0, 3, (5, 20, 60))
    assert ss.D_MIN_X == 1.5 and "1.5배" in SRC and "해석" in SRC and "못 씀" in SRC


def test_parse_live_real_rows():
    live = ss.parse_live(PAGES)
    assert "005930" in live
    s = live["005930"]
    assert s["ticker"] == "005930.KS" and s["close"] == 171600 and s["chg_pct"] == -2.22 and s["vol"] == 8692223
    assert s["value_eok"] == pytest.approx(15079.9, abs=0.2)


def test_is_target_excludes():
    base = dict(PAGES[0][1])
    assert ss.is_target(base)
    assert not ss.is_target({**base, "stockName": "삼성전자우"})
    assert not ss.is_target({**base, "stockName": "현대차2우B"})
    assert not ss.is_target({**base, "stockEndType": "etf"})
    assert not ss.is_target({**base, "stockName": "KODEX 200"})
    assert not ss.is_target({**base, "tradeStopType": {"name": "STOP"}})
    assert ss.is_target({**base, "stockName": "우리금융지주"})          # '우'로 시작하는 보통주는 그대로


def test_daily_and_day_check():
    days = [f"2026-12-{d:02d}" for d in range(1, 30)] + [f"2027-01-{d:02d}" for d in range(1, 40)]
    rows = [(d, 100 + i, 1000) for i, d in enumerate(days[:61])]        # 오르는 종가 → 정배열
    today = days[61]
    rows.append((today, 999, 1))                                        # 오늘 잠정 봉은 빠져야 한다
    ctx = ss.daily_ctx(rows, today)
    assert ctx["avg3_vol"] == 1000 and len(ctx["closes"]) == 59 and ctx["closes"][-1] == 160
    ok = ss.day_check({"chg_pct": 3.0, "vol": 1500, "close": 165}, ctx)
    assert ok["c_ok"] and ok["d_x"] == 1.5 and ok["d_ok"] and ok["h_ok"] is True
    no = ss.day_check({"chg_pct": 2.99, "vol": 1499, "close": 100}, ctx)
    assert not no["c_ok"] and not no["d_ok"] and no["h_ok"] is False
    assert ss.daily_ctx(rows[:2], today) is None                         # 앞 3거래일이 없으면 판단 안 함
    assert ss.day_check({"chg_pct": 5, "vol": 9, "close": 1}, None)["d_ok"] is None


def test_minute_pairs_real_kumbi():
    bars = mb.compact(KUMBI["minutes"]["2026-10-06"], "2026-10-06")
    hits = []
    for k in range(3, len(bars) + 1):                                   # 1분씩 늘려 가며 폴링한 것처럼
        for p in ss.minute_pairs(bars[:k]):
            if p["ok"]:
                hits.append(p["at"])
    assert hits, "꿈비 10-06 하루에 B·G 동시 충족 분이 한 번도 없으면 판정이 이상하다"
    for at in set(hits):                                               # 걸린 분은 정의를 실제로 만족한다
        i = [b[0] for b in bars].index(at)
        p, c = bars[i - 1], bars[i]
        assert (c[4] / p[4] - 1) * 100 >= 0.5 and (p[5] == 0 or c[5] / p[5] >= 2.0)
    assert all("0900" <= at <= "1530" for at in hits)


def test_minute_pairs_shapes():
    bars = [["0901", 100, 100, 100, 100, 10], ["0902", 100, 101, 100, 100.5, 20], ["0903", 100, 101, 100, 100.6, 5]]
    p = ss.minute_pairs(bars)
    assert [(x["at"], x["ok"], x["forming"]) for x in p] == [("0902", True, False), ("0903", False, True)]
    assert ss.minute_pairs(bars[:1]) == []
    edge = [["0901", 100, 100, 100, 100, 10], ["0902", 100, 100, 100, 100.49, 30]]
    assert ss.minute_pairs(edge)[0]["ok"] is False                     # 0.49%는 안 된다


def test_merge_and_pick():
    live = {"A": {"name": "가", "ticker": "A.KQ", "chg_pct": 5, "value_eok": 10}, "B": {"name": "나", "ticker": "B.KQ", "chg_pct": 4, "value_eok": 99}}
    chk = {"A": {"c_ok": True, "d_ok": True, "d_x": 2, "h_ok": True}, "B": {"c_ok": True, "d_ok": None, "d_x": None, "h_ok": None}}
    t, n = ss.pick_minute_targets(live, chk)
    assert t == ["A"] and n == 1                                        # D를 못 잰 종목은 1분봉을 안 본다
    hits = {}
    pair = {"at": "0931", "b_pct": 0.8, "g_x": 3.0, "px": 1000}
    ss.merge_hits(hits, "A", live["A"], chk["A"], pair, "0932")
    ss.merge_hits(hits, "A", live["A"], chk["A"], pair, "0933")          # 같은 분은 한 번
    ss.merge_hits(hits, "A", live["A"], chk["A"], {**pair, "at": "0940", "px": 1100}, "0941")
    h = hits["A"]
    assert (h["first_at"], h["first_px"], h["count"], h["last_at"], h["px"]) == ("0931", 1000, 2, "0940", 1100)


def test_routes_and_home():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/screen", "/api/scalp"} <= paths
    assert open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read().count('href="/screen"') == 1
    assert "asyncio.create_task(_scalp_loop())" in open(os.path.join(HERE, "app.py"), encoding="utf-8").read()


def test_page_pure_functions():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    def fn(name):
        i = SRC.index("function " + name + "("); j = SRC.index("{", i); d = 0
        for k in range(j, len(SRC)):
            d += (SRC[k] == "{") - (SRC[k] == "}")
            if d == 0:
                return SRC[i:k + 1]
    js = "".join(fn(n) for n in ("esc", "tagHtml", "hm", "isEarly", "sgn", "keep", "statText", "hitHtml")) + """
const h={code:'407400',name:'꿈비<b>',first_at:'0905',last_at:'0940',count:3,first_px:2000,px:2100,chg_pct:7.5,b_pct:0.8,g_x:3.1,d_x:2.4,h_ok:true,value_eok:120};
const s={day:'2026-12-18',stat:{at:'15:30',stocks:2410,c:180,cd:150,minute:120,daily_pending:0,minute_fail:2}};
console.log(JSON.stringify([hitHtml(h),keep(h,{onlyH:true}),keep({...h,h_ok:false},{onlyH:true}),keep(h,{hideEarly:true}),
  keep({...h,first_at:'0910'},{hideEarly:true}),statText(s),statText({day:null})]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    hh = out[0]
    assert "09:05" in hh and "&lt;b&gt;" in hh and "장초" in hh and "정배열" in hh and "3번 · 마지막 09:40" in hh and "걸린 뒤 +5.0%" in hh
    assert 'href="/company?q=407400"' in hh                              # ui.js가 이름 = 차트 · 칩 = 종목으로 바꾼다
    assert out[1:5] == [True, False, False, True]
    assert "넘친 30개는 못 봄" in out[5] and "1분봉 실패 2" in out[5] and "기록이 없어" in out[6]


def test_tick_end_to_end(monkeypatch, tmp_path):
    """서버 한 번 훑기를 실제 순서대로 — 전 종목(실데이터 줄) → C·D → 1분봉(꿈비 실데이터) → 기록 파일."""
    from datetime import datetime
    import pandas as pd
    row = dict(PAGES[0][1])
    row.update(itemCode="999990", stockName="꿈비", fluctuationsRatio="6.10", closePriceRaw="2045",
               accumulatedTradingVolumeRaw="3000000", accumulatedTradingValueRaw="6000000000")
    pages = [("KOSDAQ", row)] + PAGES
    monkeypatch.setattr(app.naver_kr, "fetch_market_pages", lambda *a, **k: (pages, {"total": len(pages), "failed_pages": 0}))
    idx = pd.bdate_range(end="2026-10-02", periods=80)
    daily = pd.DataFrame({"Open": 1900.0, "High": 1950.0, "Low": 1850.0, "Close": [1800.0 + i for i in range(80)], "Volume": 1_000_000.0}, index=idx)
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=130: daily if t.startswith("999990") else None)
    lw = app._lp_watch_mod()
    monkeypatch.setattr(lw, "fetch_minutes", lambda c, d: KUMBI["minutes"]["2026-10-06"])
    monkeypatch.setattr(app, "SCALP_PATH", str(tmp_path / "scalp.json"))
    app._scalp_daily.update(day=None, ctx={})
    msg = app._scalp_tick_blocking(datetime(2026, 10, 6, 15, 31, tzinfo=app.KST))
    data = json.load(open(tmp_path / "scalp.json", encoding="utf-8"))
    st = data["days"]["2026-10-06"]["stat"]
    assert st["c"] >= 1 and st["cd"] == 1 and st["minute"] == 1 and st["minute_fail"] == 0, (msg, st)
    hits = data["days"]["2026-10-06"]["hits"]
    # 15:31 한 번 훑기 = 마지막 두 쌍만 본다 — 꿈비 그날 마지막 분이 조건을 만족하는지에 따라 0 또는 1건, 걸리면 내용이 맞아야 한다
    for h in hits.values():
        assert h["name"] == "꿈비" and h["d_x"] == 3.0 and h["first_at"] <= "1530"
    assert "꿈비" in msg or "오늘 걸림 0" in msg
    assert st["daily_fail"] == 1                                       # 엔키화이트햇(+3.85%) 일봉 없음 → 1분봉 안 봄, 실패로 센다
