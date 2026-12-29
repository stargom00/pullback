"""v5.492 매매일지(/diary) — 번 돈 계산 · 저장 규칙(rev·삭제 로그) · 사진 · 보유 연결 · 화면 함수(node).
사보타주(2026-12-22, FAIL 확인 후 원복): 매도 원가를 산 가격 단순평균으로 · 보유보다 많이 팔기 검사 제거 · 409 규칙 우회 · 미장을 원화 합계에 섞기."""
import asyncio
import json
import os
import shutil
import subprocess

import pytest

import app
import diary

SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "diary.html"), encoding="utf-8").read()
T = "2026-12-22"
leg = lambda d, px, q: {"d": d, "px": px, "qty": q}          # noqa: E731


def base(**k):
    return {"code": "005930", "name": "삼성전자", "buys": [leg("2026-12-01", "10,000", "10")], "sells": [], **k}


def test_calc_moving_average():
    r = {"buys": [leg("2026-12-01", 100, 10), leg("2026-12-10", 200, 10)], "sells": [leg("2026-12-05", 150, 5), leg("2026-12-15", 200, 15)]}
    c = diary.calc(r)
    # 5주는 100에서 +250. 남은 5@100 + 10@200 = 2500 → 15주를 200에 = 3000 → +500
    assert [round(s["pnl"], 6) for s in c["sold"]] == [250, 500] and c["open_qty"] == 0 and c["avg"] is None and round(c["pct"], 2) == 25.0
    assert "많아요" in diary.calc({"buys": [leg("2026-12-10", 1, 5)], "sells": [leg("2026-12-09", 1, 5)]})["error"]      # 사기 전에 팔 수 없다
    assert diary.calc({"buys": [leg(T, 1, 5)], "sells": [leg(T, 2, 5)]})["pnl"] == 5                                      # 같은 날은 산 것부터
    assert diary.calc({"buys": [leg(T, 1, .1), leg(T, 1, .2)], "sells": [leg(T, 2, .3)]})["open_qty"] == 0               # 소수점 주식


def test_clean():
    rec, err = diary.clean(base(buy_mood=5, buy_reasons=["정배열", "없는것"], sell_mood=1, sell_why="x", photos=["a" * 24, "../etc"], stop="9,500"), T)
    assert not err and rec["mkt"] == "KR" and rec["buys"][0]["px"] == 10000 and rec["stop"] == 9500 and rec["buy_reasons"] == ["정배열"]
    assert rec["photos"] == ["a" * 24] and rec["sell_mood"] is None and rec["sell_why"] == ""            # 안 팔았으면 판 이유도 없다
    assert diary.clean(base(code="NVDA", name="NVIDIA"), T)[0]["mkt"] == "US"
    for bad in (base(code=""), base(name=""), base(buys=[]), base(buys=[leg("", 1, 1)]), base(buys=[leg("2026-12-23", 1, 1)]), base(buys=[leg(T, "", 1)]),
                base(buys=[leg(T, "nan", 1)]), base(buys=[leg(T, 1, -1)]), base(stop="abc"), base(sells=[leg(T, 1, 11)]), base(code="<b>")):
        assert diary.clean(bad, T)[1], bad


class Req:
    def __init__(self, b, raw=None):
        self.b, self.raw, self.headers, self.client = b, raw, {}, None

    async def json(self):
        return self.b

    async def body(self):
        return self.raw


def _c(co):
    r = asyncio.run(co)
    return r.status_code, json.loads(r.body)


@pytest.fixture
def store(tmp_path, monkeypatch):
    for k, v in (("DIARY_PATH", "diary.json"), ("DIARY_DELETE_LOG_PATH", "del.log"), ("DIARY_PHOTO_DIR", "ph"), ("LP_TRADES_PATH", "lp.json"), ("HELD_MANUAL_PATH", "h.json"), ("POSITIONS_PATH", "p.json")):
        monkeypatch.setattr(app, k, str(tmp_path / v))
    return tmp_path


def test_store_rules(store):
    st, j = _c(app.diary_put(1, Req({"record": base(), "base_rev": None})))
    assert st == 200 and j["record"]["rev"] == 1 and j["record"]["calc"]["open_qty"] == 10
    held = app._held_items()
    assert [(h["code"], h["avg_price"], h["sources"]) for h in held] == [("005930", 10000.0, ["일지"])]
    sold = base(sells=[leg("2026-12-22", 11000, 10)])
    assert _c(app.diary_put(1, Req({"record": sold, "base_rev": 1})))[1]["record"]["calc"]["pnl"] == 10000
    assert app._held_items() == []                                              # 다 팔면 보유에서 빠진다
    st, j = _c(app.diary_put(1, Req({"record": base(), "base_rev": 1})))        # 낡은 화면
    assert st == 409 and j["code"] == "conflict" and len(_c(app.diary_list())[1]["records"][0]["sells"]) == 1
    assert _c(app.diary_put(2, Req({"record": base(buys=[]), "base_rev": None})))[0] == 400
    assert _c(app.diary_delete(1, Req(None)))[1]["deleted"] == 1 and "삼성전자" in (store / "del.log").read_text(encoding="utf-8")
    st, j = _c(app.diary_put(1, Req({"record": base(), "base_rev": 2})))
    assert st == 409 and j["code"] == "gone" and _c(app.diary_list())[1]["records"] == []


def test_notes(store):
    ok = {"kind": "note", "d": T, "tag": "복기", "text": " 급하게\n샀다 ", "code": "005930", "name": "삼성전자", "photos": ["a" * 24, "x"]}
    n, err = diary.clean_note(ok, T)
    assert not err and n["text"] == "급하게\n샀다" and n["mkt"] == "KR" and n["photos"] == ["a" * 24] and n["kind"] == "note"
    m = diary.clean_note({"d": T, "text": "그냥", "tag": "<b>"}, T)[0]
    assert (m["tag"], m["code"], m["name"], m["mkt"]) == ("메모", "", "", "")
    for bad in ({"text": " "}, {"d": "2026-12-23"}, {"d": ""}, {"code": "<b>"}, {"name": ""}, {"text": "가" * 5001}):
        assert diary.clean_note({**ok, "photos": [], **bad}, T)[1], bad                # 긴 글을 몰래 자르지 않고 알린다
    assert _c(app.diary_put(1, Req({"record": base(), "base_rev": None})))[0] == 200
    st, j = _c(app.diary_put(2, Req({"record": {**ok, "d": "2026-12-01"}, "base_rev": None})))
    assert st == 200 and j["record"]["rev"] == 1 and "calc" not in j["record"]
    v = _c(app.diary_list())[1]
    assert [r["id"] for r in v["records"]] == [1] and [r["id"] for r in v["notes"]] == [2] and v["note_tags"] == diary.NOTE_TAGS
    assert [h["code"] for h in app._held_items()] == ["005930"]                         # 글은 보유가 아니다
    assert _c(app.diary_put(2, Req({"record": {**ok, "d": "2026-12-01", "text": "고침"}, "base_rev": 9})))[0] == 409
    assert _c(app.diary_delete(2, Req(None)))[1]["deleted"] == 2 and "급하게" in (store / "del.log").read_text(encoding="utf-8")


def test_broken_file_is_not_overwritten(store):
    (store / "diary.json").write_text("{깨짐", encoding="utf-8")
    assert _c(app.diary_put(1, Req({"record": base(), "base_rev": None})))[0] == 500 and _c(app.diary_list())[0] == 500
    assert (store / "diary.json").read_text(encoding="utf-8") == "{깨짐"


def test_photo(store):
    st, j = _c(app.diary_photo_post(Req(None, b"\xff\xd8\xff" + b"x" * 50)))
    assert st == 200 and asyncio.run(app.diary_photo_get(j["id"])).status_code == 200
    assert _c(app.diary_photo_post(Req(None, b"<svg onload=1>")))[0] == 400 and _c(app.diary_photo_post(Req(None, b"\xff\xd8\xff" + b"x" * app.DIARY_PHOTO_MAX)))[0] == 413
    assert _c(app.diary_photo_get("../../diary"))[0] == 404


def test_find_order(monkeypatch):
    kr = {"db": {"ticker": "012030.KS", "name": "DB", "candidates": ["DB하이텍"]}, "tem": {"ticker": "000001.KQ", "name": "아이TEM"}}
    monkeypatch.setattr(app, "_compare_resolve", lambda q: kr.get(q.lower(), {"error": "x"}))
    monkeypatch.setattr(app, "_diary_us_name", lambda q: {"TEM": "Tempus AI", "DB": "Deutsche Bank"}.get(q))
    f = app._diary_find_blocking
    assert (f("DB")["mkt"], f("tem")["name"], f("없는이름")["ok"], f("ZZZZ")["ok"]) == ("KR", "Tempus AI", False, False)


def test_wiring():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/diary", "/api/diary", "/api/diary/{rid}"} <= paths and [p for p in app._BOT_READ_EXACT_PATHS if p.startswith("/api/diary")] == ["/api/diary/week"]      # 봇엔 숫자 요약만(v5.512)
    s = open(app.__file__, encoding="utf-8").read()
    assert s.count('_daily_backup(DIARY_PATH, "diary"') == 2
    assert ".ph label{position:relative" in SRC and ".tl label.gh{position:relative" in SRC and "overflow:clip" in SRC    # v5.496 숨긴 입력이 창을 밀지 않게
    assert SRC.count('onclick="save()"') == 2                                    # 위·아래 저장
    assert "line-clamp" not in SRC                                               # 일지는 접지 않는다(사용자 2026-12-23)
    assert SRC.count("prompt(") == 0 and SRC.count("confirm(") == 0


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_screen_functions():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    a = {"mkt": "KR", "name": "가", "buys": [leg("2026-11-30", 100, 10)], "sells": [leg("2026-12-01", 110, 10)], "buy_reasons": ["정배열"]}
    b = {"mkt": "US", "name": "B", "buys": [leg("2026-12-01", 10, 1)], "sells": [leg("2026-12-01", 5, 1)], "buy_reasons": ["정배열"]}
    o = {"mkt": "KR", "name": "나", "buys": [leg("2026-12-02", 100, 1)], "sells": [], "buy_reasons": ["정배열"]}
    for r in (a, b, o):
        r["calc"] = diary.calc(r)
    js = blk + f"const R={json.dumps([a, b, o])};console.log(JSON.stringify([byDay(R),sum(R,'2026-12','KR'),sum(R,'2026-11','KR'),sum(R,null,'US'),group(R,r=>r.buy_reasons),grid('2026-12').slice(0,3),grid('2026-12').length,shiftYm('2026-12',1),shiftYm('2026-01',-1),short(1234567,'KR'),short(-4500,'KR'),short(-35.5,'US'),short(12345678,'KR'),money(-1200,'KR'),pct(-0.04)]))"
    d, dec, nov, us, g, g3, gl, n1, p1, s1, s2, s3, s4, m, pz = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert d["2026-12-01"] == {"pnl": {"KR": 100, "US": -5}, "buys": 1, "sells": 2} and d["2026-12-02"]["pnl"] == {}
    assert (dec["pnl"], round(dec["pct"], 6), dec["n"], dec["win"]) == (100, 10, 1, 1) and nov["n"] == 0 and nov["pct"] is None and us["pnl"] == -5
    assert g == [{"k": "정배열", "n": 2, "win": 1, "avg": -20}]                  # 안 판 기록은 안 센다
    assert g3 == [None, None, "2026-12-01"] and gl == 35 and (n1, p1) == ("2027-01", "2025-12")
    assert (s1, s2, s3, s4, m) == ("+123만", "-4,500", "-$35.5", "+1,235만", "-1,200원") and pz == "0.0%"


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_feed_shows_everything_of_month():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    r = {"id": 1, "mkt": "KR", "name": "가", "buys": [leg("2026-11-30", 100, 10), leg("2026-12-03", 90, 10)], "sells": [leg("2026-12-03", 110, 5), leg("2026-12-09", 120, 15)]}
    r["calc"] = diary.calc(r)
    T0 = 1796698800000                                                          # 2026-12-08 12:00 KST
    D = 86400000
    r["id"] = T0 - 8 * D                                                        # 11-30에 만든 옛 기록: 12-03 줄은 시각을 모른다
    r["sells"][1]["at"] = r["calc"]["sold"][1]["at"] = T0 + D                   # 12-09 12:00에 적은 매도
    notes = [{"id": T0 + D - 5, "d": "2026-12-09"}, {"id": T0 + D + 5, "d": "2026-12-09"}, {"id": T0, "d": "2026-12-03"}, {"id": 8, "d": "2026-11-01"}]
    js = blk + f"const F=feed([{json.dumps(r)}],{json.dumps(notes)},'2026-12');console.log(JSON.stringify([F.map(x=>[x.d,x.items.map(i=>i.n?i.n.id-{T0}:[i.buys.length,i.sold.length,i.last,when(i.t,x.d)])]),when({T0},'2026-12-08'),when({T0},'2026-12-03'),when(8,'2026-12-03'),legT({{id:{T0}}},[{{}}],'2026-12-08')-{T0}]))"
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out[0] == [["2026-12-09", [D + 5, [0, 1, True, "12:00"], D - 5]], ["2026-12-03", [0, [1, 1, False, ""]]]]
    assert out[1:] == ["12:00", "12월 8일에 씀", "", 0]


def test_leg_time_kept():
    L = [{**leg(T, 1, 1), "at": 1796698800000}, {**leg(T, 1, 1), "at": 0}, {**leg(T, 1, 1), "at": "x"}]
    assert [x.get("at") for x in diary.clean(base(buys=L), T)[0]["buys"]] == [1796698800000, None, None]


def test_atr():
    bars = [("2026-01-%02d" % i, 110, 100, 105) for i in range(1, 16)]
    assert diary.atr(bars[:14]) is None and diary.atr(bars)["atr"] == 10
    up = diary.atr(bars + [("2026-01-16", 150, 140, 145)])                    # 갭: 어제 종가 105 → 고가 150 = 45
    assert abs(up["atr"] - (10 * 13 + 45) / 14) < 1e-9 and up["day"] == "2026-01-16" and abs(up["pct"] - up["atr"] / 145 * 100) < 1e-9


def test_atr_uses_only_bars_before_buy_day(monkeypatch):
    import pandas as pd
    idx = pd.bdate_range("2026-11-02", "2026-12-23")
    df = pd.DataFrame({"Open": 100.0, "High": 105.0, "Low": 95.0, "Close": 100.0, "Volume": 1.0}, index=idx)
    df.loc["2026-12-22":, "High"] = 500.0                                     # 산 날과 그 뒤는 크게 튀어도 안 섞인다
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df.copy())
    monkeypatch.setattr(app, "_DIARY_ATR_CACHE", {})
    r = app._diary_atr_blocking("005930", "2026-12-22")
    assert r["ok"] and r["day"] == "2026-12-21" and abs(r["atr"] - 10) < 1e-6
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: None)
    assert app._diary_atr_blocking("000660", "2026-12-22")["ok"] is False and len(app._DIARY_ATR_CACHE) == 1      # 실패는 캐시하지 않는다
    assert _c(app.diary_atr("<b>", "2026-12-22"))[0] == 400 and _c(app.diary_atr("005930", "x"))[0] == 400


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_stop_distance():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    js = blk + """const x=stopDist(109766,'101,900',5246,3);console.log(JSON.stringify([x,distT(x,'KR'),stopDist(100,'',5,1),stopDist(null,90,5,1),distT(stopDist(100,90,null,0),'KR'),distT(stopDist(100,101,5,1),'KR'),tick(101897,'KR'),tick(3563,'KR'),tick(12.349,'US'),tick(200000,'KR')]))"""
    x, t, n1, n2, t2, t3, k1, k2, k3, k4 = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert round(x["pct"], 1) == -7.2 and round(x["x"], 2) == 1.5 and x["pnl"] == -23598 and t == "-7.2%, ATR 1.5배, 깨지면 -23,598원"
    assert n1 is None and n2 is None and t2 == "-10.0%" and t3 == "평균 매수가보다 위" and [k1, k2, k3, k4] == [101800, 3560, 12.34, 200000]


# ── v5.512 봇 알림용 보유 · 처음 손절 · 주간 요약 ─────────────────────
def test_first_stop_survives_moves():
    r = {"stop": 95}; diary.keep_first_stop(r, None, "2026-12-01")
    assert (r["stop0"], r["stop0_d"]) == (95, "2026-12-01")
    same = {"stop": 94}; diary.keep_first_stop(same, r, "2026-12-01")
    assert same["stop0"] == 94                                                     # 그날 고친 건 고쳐 쓴 것
    up = {"stop": 105}; diary.keep_first_stop(up, r, "2026-12-03")
    assert (up["stop0"], up["stop0_d"]) == (95, "2026-12-01")                      # 나중에 올리면 처음 값 유지
    gone = {"stop": None}; diary.keep_first_stop(gone, up, "2026-12-04")
    assert gone["stop0"] == 95
    old = {"stop": 101}; diary.keep_first_stop(old, {"stop": 98}, "2026-12-03")     # stop0이 없던 옛 기록
    assert old["stop0"] == 98
    none = {"stop": None}; diary.keep_first_stop(none, None, "2026-12-03")
    assert "stop0" not in none


def test_positions_and_week():
    recs = [{"id": 1, "code": "047810", "name": "한국항공우주", "mkt": "KR", "buys": [leg("2026-12-15", 100, 10)], "sells": [leg("2026-12-22", 120, 5)], "stop": 110, "stop0": 90, "buy_mood": 1},
            {"id": 2, "code": "027360", "name": "아주IB투자", "mkt": "KR", "buys": [leg("2026-12-22", 50, 4)], "sells": [], "stop": None, "buy_mood": 1},
            {"id": 3, "code": "BRK.B", "name": "Berkshire", "mkt": "US", "buys": [leg("2026-12-10", 10, 1)], "sells": [leg("2026-12-26", 8, 1)], "stop": 9},
            {"id": 4, "kind": "note", "d": T, "text": "x"}]
    p = diary.positions(recs)
    assert [(x["ticker"], x["entry"], x["stop"], x["stop0"], x["shares"]) for x in p] == [("047810", 100, 110, 90, 5), ("027360", 50, None, None, 4)]
    w = diary.week(recs, "2026-12-21", "2026-12-26")
    assert (w["n"], w["wins"], w["losses"], w["impulse"]) == (2, 1, 1, 1) and w["pnl"] == {"KR": 100, "US": -2}      # 원화·달러 따로, 12-15 매수는 밖
    assert w["hold"] == ["한국항공우주", "아주IB투자"] and [round(x["pct"]) for x in w["rows"]] == [20, -20]
    assert diary.week(recs, "2026-12-23", "2026-12-25")["n"] == 0


def test_put_keeps_first_stop_and_bot_reads(store):
    T0 = app.datetime.now(app.KST).strftime("%Y-%m-%d")
    st, j = _c(app.diary_put(77, Req({"record": base(stop="9000")})))
    assert st == 200 and j["record"]["stop0"] == 9000 and j["record"]["stop0_d"] == T0
    recs = app._rec_list_load(app.DIARY_PATH); recs[0]["stop0_d"] = "2026-12-01"; app._rec_list_write(app.DIARY_PATH, recs)
    st, j = _c(app.diary_put(77, Req({"record": base(stop="10500"), "base_rev": j["record"]["rev"]})))
    assert st == 200 and (j["record"]["stop"], j["record"]["stop0"]) == (10500, 9000)
    st, j = _c(app.watch_positions())
    assert j["count"] == 1 and j["positions"][0] == {"id": 77, "ticker": "005930", "name": "삼성전자", "mkt": "KR", "entry": 10000, "stop": 10500, "stop0": 9000, "shares": 10, "target": None}
    assert _c(app.diary_week("2026-12-01", "x"))[0] == 400 and _c(app.diary_week("2026-12-01", "2026-12-31"))[1]["hold"] == ["삼성전자"]
    assert "/api/diary/week" in app._BOT_READ_EXACT_PATHS and "/api/diary" not in app._BOT_READ_EXACT_PATHS      # 글·사진은 봇에 안 준다


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_r_now():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    out = subprocess.run(["node", "-e", blk + "console.log(JSON.stringify([rNow(100,90,120),rNow(100,90,95),rNow(100,105,120),rNow(100,null,120)]))"], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [2, -0.5, None, None]


# ── v5.522 날짜별 계산(사용자 2026-12-26 "날짜를 기준으로 계산해야돼" — 그날 화면의 실제 입력) ──
KICA = {"buys": [leg("2026-12-16", 8900, 20), leg("2026-12-16", 9020, 20), leg("2026-12-16", 9040, 40), leg("2026-12-24", 9960, 10)],
        "sells": [leg("2026-12-21", 10630, 20), leg("2026-12-21", 10140, 30), leg("2026-12-21", 10120, 6), leg("2026-12-22", 10920, 8)]}


def test_days():
    c = diary.calc(KICA)
    assert [(x["d"][8:], x["buy"], x["sell"], x["qty"], x["avg"] and round(x["avg"])) for x in c["days"]] == [
        ("16", 80, 0, 80, 9000), ("21", 0, 56, 24, 9000), ("22", 0, 8, 16, 9000), ("24", 10, 0, 26, 9369)]
    assert round(c["pnl"]) == 88880 and round(sum(x["pnl"] or 0 for x in c["days"])) == 88880      # 12-24에 다시 산 것은 앞의 번 돈을 안 바꾼다
    d = diary.calc({"buys": [leg("2026-12-01", 100, 10), leg("2026-12-10", 300, 5)], "sells": [leg("2026-12-05", 150, 10)]})
    assert d["avg"] == 300 and d["pnl"] == 500 and d["days"][1]["avg"] is None                    # 다 팔고 다시 사면 새 평균


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_form_result():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    out = subprocess.run(["node", "-e", blk + f"console.log(resT({json.dumps(diary.calc(KICA))},'KR',10010))"], capture_output=True, text=True, check=True).stdout
    assert "26주, 평균 9,369원" in out and "+88,880원 +15.4%" in out and "+6.8%" in out and "9,107" not in out and out.count("<tr>") == 5


# ── v5.523 쓰던 거래 보관 · 이미지/주문내역 붙여넣기(사용자 2026-12-26 "쓰다가 날아가버렸네 … 이미지 붙여넣을수있게") ──
TOSS = "한국정보인증\n12.24 구매 10주 주당 9,960원\n12.22 판매 8주 주당 10,920원\n12.21 판매 6주 주당 10,120원\n판매 30주 주당 10,140원\n판매 20주 주당 10,630원\n12.16 구매 54주 주당 9,040원\n구매 20주 주당 9,020원\n구매 20주 주당 8,900원"


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_parse_trades():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    js = blk + f"console.log(JSON.stringify([parseTrades({json.dumps(TOSS)},'2026-12-26'),parseTrades('12월 30일 매수 3주 1,000원','2026-01-05'),parseTrades('오늘 많이 샀다','2026-01-05')]))"
    a, b, c = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert a["name"] == "한국정보인증" and len(a["buys"]) == 4 and [x["d"][8:] for x in a["sells"]] == ["22", "21", "21", "21"]
    rec, err = diary.clean({"code": "053300", **a}, "2026-12-26")
    k = diary.calc(rec)
    assert not err and k["open_qty"] == 40 and round(k["open_cost"]) == 369779 and round(k["avg"]) == 9244      # 토스 화면: 40주 · 9,244원 · 369,778원
    assert b["buys"][0]["d"] == "2025-12-30" and not c["buys"] and not c["sells"]


def test_draft_and_paste_browser():
    pw = pytest.importorskip("playwright.sync_api")
    lst = {"ok": True, "today": "2026-12-26", "records": [], "notes": [], "note_tags": diary.NOTE_TAGS, "moods": diary.MOODS,
           "buy_reasons": diary.BUY_REASONS, "sell_reasons": diary.SELL_REASONS}
    puts, ups = [], []

    def h(route):
        if "://localhost/" not in route.request.url:
            return route.abort()
        q, u = route.request, route.request.url.split("localhost")[1]
        if not u.startswith(("/diary", "/api/")):
            return route.abort()
        if u.startswith("/diary"):
            return route.fulfill(content_type="text/html", body=SRC)
        if u == "/api/diary":
            return route.fulfill(json=lst)
        if u.startswith("/api/diary/find"):
            return route.fulfill(json={"ok": True, "code": "053300", "name": "한국정보인증", "mkt": "KR", "candidates": []})
        if u == "/api/diary/calc":
            rec, err = diary.clean({**q.post_data_json, "code": "000000", "name": "-"}, "2026-12-26")
            return route.fulfill(json={"ok": False, "error": err} if err else {"ok": True, "calc": diary.calc(rec)}, status=400 if err else 200)
        if u == "/api/diary/photo":
            ups.append(q.post_data_buffer[:2])
            return route.fulfill(json={"ok": True, "id": f"{len(ups):024x}"})
        if q.method == "PUT":
            r = q.post_data_json["record"]
            puts.append(r)
            r = {**diary.clean(r, "2026-12-26")[0], "id": r["id"]}
            return route.fulfill(json={"ok": True, "record": {**r, "rev": 1, "calc": diary.calc(r)}})
        return route.fulfill(json={"ok": False, "prices": {"053300": 10010}})

    img = """()=>new Promise(ok=>{const c=document.createElement('canvas');c.width=c.height=20;c.getContext('2d').fillRect(0,0,9,9);c.toBlob(b=>{const d=new DataTransfer();
      d.items.add(new File([b],'a.png',{type:'image/png'}));document.body.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,bubbles:true,cancelable:true}));ok()})})"""
    txt = "t=>{const d=new DataTransfer();d.setData('text/plain',t);document.body.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,bubbles:true,cancelable:true}))}"
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as e:      # 브라우저 미설치 환경
            pytest.skip(str(e)[:80])
        g = b.new_page(viewport={"width": 1100, "height": 900})
        errs = []
        g.on("pageerror", lambda e: errs.append(str(e)))
        g.route("**/*", h)
        g.goto("http://localhost/diary")
        g.click("text=+ 거래")
        g.evaluate(txt, TOSS)
        g.wait_for_function("document.getElementById('fRes').innerText.includes('40주, 평균 9,244원')")
        g.evaluate(img)
        g.wait_for_selector("#fPh img")
        assert ups == [b"\xff\xd8"]                                                    # JPEG로 줄여 올린다
        g.reload()                                                                      # 저장 전에 새로고침
        assert "한국정보인증" in g.inner_text("#drs") and "산 것 4줄, 판 것 4줄" in g.inner_text("#drs")
        g.click("text=이어서 쓰기")
        g.wait_for_function("document.getElementById('fRes').innerText.includes('40주, 평균 9,244원')")
        assert g.locator("#fPh img").count() == 1
        if os.environ.get("SHOT"):
            g.locator("#fPh").scroll_into_view_if_needed()
            g.screenshot(path=os.environ["SHOT"])
        g.click("#cx")
        assert not g.evaluate("document.getElementById('dlg').open") and g.locator("#drs .dr").count() == 1      # 닫아도 안 날아간다
        if os.environ.get("SHOT"):
            g.screenshot(path=os.environ["SHOT"] + "2.png")
        g.evaluate(img)                                                                 # 창이 닫혀 있으면 메모 칸에 붙는다
        g.wait_for_selector("#wr .ph img")
        g.click("text=이어서 쓰기")
        g.click("#sv")
        g.wait_for_function("!document.getElementById('dlg').open")
        assert len(puts) == 1 and len(puts[0]["buys"]) == 4 and len(puts[0]["photos"]) == 1
        assert g.locator("#drs .dr").count() == 0 and g.evaluate("localStorage.getItem('diaryTrades')") == "{}" and not errs
        b.close()


def test_sell_price_field():
    """v5.542 파는 가격 — 숫자, 손절보다 위. 봇에는 아직 안 판 기록만, 계획에서 온 것은 계획 알림이 대신."""
    import diary
    b = {"code": "047810", "name": "한국항공우주", "buys": [{"d": "2026-12-23", "px": 108078, "qty": 9}], "stop": "101,900", "target": "120,000"}
    r, e = diary.clean(b, "2026-12-29")
    assert e is None and r["target"] == 120000 and diary.clean({**b, "target": ""}, "2026-12-29")[0]["target"] is None
    assert "높아야" in diary.clean({**b, "target": "100000"}, "2026-12-29")[1] and "숫자" in diary.clean({**b, "target": "위"}, "2026-12-29")[1]
    r["id"] = 1
    assert diary.positions([r])[0]["target"] == 120000 and diary.positions([{**r, "plan_id": 3}])[0]["target"] is None
    assert diary.positions([{**r, "sells": [{"d": "2026-12-29", "px": 120000, "qty": 4}]}])[0]["target"] is None
