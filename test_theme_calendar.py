"""v5.504 섹터 달력 — 뽑는 규칙, 기록 보존, 저장·API, 화면 함수(node)."""
import asyncio
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import app
import theme_calendar as tc

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "static", "calendar.html"), encoding="utf-8").read()


def bk(i, name, tk):
    return {"id": i, "name": name, "members": [{"ticker": t, "name": "이름" + t} for t in tk]}


def test_day_record_rules():
    q = {"A": (100, 29.9), "B": (900, 30.1), "C": (60, 12), "D": (49, 25), "E": (500, 9.9), "F": (80, 11), "G": (70, 10), "H": (300, 21)}
    big = bk("nv_1", "큰테마", list("ABCEF") + [f"x{i}" for i in range(9)])
    q.update({f"x{i}": (10, 0) for i in range(9)})
    small = bk("nv_2", "보안주(정보)", list("ABCDE"))
    r = tc.day_record([big, small, bk("nv_3", "하나뿐", ["G", "E"]), bk("nv_4", "시총 상위", ["A", "B"])], q, {"A": "에이"}, {"A": 50, "B": 50, "C": 20})
    assert [s["name"] for s in r["sectors"]] == ["보안주"]                       # 괄호 뗌 · 겹치는 큰테마(4²/14) 뺌 · 후보 1개뿐·시총 묶음 뺌
    s = r["sectors"][0]
    assert [m["t"] for m in s["lead"]] == ["B", "A", "C"] and s["n_hot"] == 3 and s["score"] == 1.8      # 상한가끼리는 거래대금 순, 49억·9.9%는 후보 아님
    assert s["lead"][1]["n"] == "에이" and s["mult"] == round(1609 / 120, 1)
    assert [m["t"] for m in r["solo"]] == ["H"]
    assert tc.day_record([small], q, {})["sectors"][0]["mult"] is None


def test_own_basket_name_and_min_score():
    q = {t: (100, 15) for t in "ABCDEF"} | {f"y{i}": (10, 0) for i in range(60)}
    own = bk("tb2_x", "내바구니", list("ABCDE") + ["y1", "y2"])                 # 25/7=3.57
    nv = bk("nv_9", "네이버", list("ABCDE"))                                    # 5
    assert tc.day_record([nv, own], q, {})["sectors"][0]["name"] == "내바구니"
    own2 = bk("tb2_x", "내바구니", list("ABCDE") + [f"y{i}" for i in range(20)])   # 1.0 < 3
    got = tc.day_record([nv, own2], q, {})["sectors"]
    assert [s["name"] for s in got] == ["네이버"]
    assert tc.day_record([bk("nv_1", "넓은", ["A", "B"] + [f"y{i}" for i in range(39)])], q, {})["sectors"] == []     # 4/41 < 0.1


def test_real_december():
    """실데이터(2026-12, 사진에 섹터가 또렷하게 읽힌 날) — 규칙이 바뀌면 드러나게."""
    fx = json.load(open(os.path.join(HERE, "test_fixtures", "theme_calendar_202612.json"), encoding="utf-8"))
    for d, want in {"2026-12-07": "보안", "2026-12-14": "보안", "2026-12-22": "우주항공", "2026-12-23": "희토류"}.items():
        r = tc.day_record(fx["baskets"], {t: tuple(v) for t, v in fx["days"][d].items()}, {})
        names = [s["name"] for s in r["sectors"]]
        assert any(n.startswith(want) for n in (names if d == "2026-12-22" else names[:1])), (d, names)      # 12-22는 우주항공이 3등으로 나온다


def test_board_merge_runs():
    days = [f"d{i:02d}" for i in range(23)]
    ser = {t: {d: (100e8, None if i == 0 else 12.0) for i, d in enumerate(days)} for t in "AB"}
    b = tc.board([bk("nv_1", "가", ["A", "B"])], ser, {}, "d22", 100, {"A": 29.0})
    assert sorted(b) == ["d20", "d21", "d22"] and b["d21"]["back"] and "back" not in b["d22"]
    assert b["d22"]["sectors"][0]["lead"][0]["chg"] == 29.0 and b["d21"]["sectors"][0]["lead"][0]["chg"] == 12.0
    old = {"d21": {"sectors": [], "solo": []}, "d22": {"sectors": [], "solo": []}}
    m = tc.merge(old, b, "d22")
    assert m["d21"]["sectors"] == [] and m["d22"]["sectors"] and "d20" in m


def _r(i, mult, med=5.0, name=None, tops="ABC"):
    return {"id": i, "name": name or i, "mult": mult, "chg_med": med, "value_eok": 500, "n": 5,
            "top": [{"ticker": t, "name": t, "value_eok": 9, "chg": 7.0} for t in tops]}


def test_flows_and_attach():
    import theme_money as tm
    D = [f"d{i:02d}" for i in range(40)]
    hot = {8, 12, 22, 33}                                       # 8→12→22(사이 9일 조용 = 이어짐) → 33(사이 10일 조용 = 새 흐름)
    rows = {d: [_r("x", 4.0 if i in hot else 1.0), _r("y", 4.0 if i == 2 else 1.0)] for i, d in enumerate(D)}
    f = tc.flows(rows)
    assert f["d08"]["x"] == {"since": "d08", "n": 1, "hit": True, "gap": 0} and f["d10"]["x"]["n"] == 3 and f["d22"]["x"]["n"] == 15
    assert f["d31"]["x"]["n"] == 24 and "x" not in f["d32"] and f["d33"]["x"] == {"since": "d33", "n": 1, "hit": True, "gap": 0}
    assert all("y" not in v for v in f.values())                # 앞 기록 5일이 안 되면 시작으로 안 본다
    pd_ = lambda k: [rows[x] for x in D[:k]]                    # 알림봇 신호와 같은 날·같은 첫 신호인지
    for k in hot:
        g = tm.signals(rows[D[k]], pd_(k), D[:k])[0]
        assert (g["since"] or D[k]) == f[D[k]]["x"]["since"] and (g["nth"] == 1) == (f[D[k]]["x"]["n"] == 1), k
    rec = {"sectors": [{"id": "x", "name": "엑스", "lead": [{"t": "A"}, {"t": "B"}]}, {"id": "q", "name": "큐", "lead": []}], "solo": []}
    day = [_r("x", 4), _r("겹침", 9, tops="ABZ"), _r("새테마(설명)", 8, tops="KLM"), _r("새테마2", 5, tops="KLN"), _r("시총 상위", 9, tops="UVW"), _r("오래됨", 9, tops="PQR")]
    fl = {r["id"]: {"since": "d", "n": 1} for r in day} | {"x": {"since": "d01", "n": 4, "hit": True, "gap": 0}, "오래됨": {"since": "c", "n": 3}}
    a = tc.attach(rec, day, fl)
    assert a["sectors"][0]["flow"] == {"since": "d01", "n": 4} and "flow" not in a["sectors"][1] and [s["name"] for s in a["starts"]] == ["새테마"]
    lv = tc.live_flow({"x": {"since": "a", "n": 4, "gap": 9}, "z": {"since": "b", "n": 2, "gap": 8}, "w": {"since": "c", "n": 7, "gap": 9}}, [_r("x", 4), _r("n", 4)], "t")
    assert lv == {"x": {"since": "a", "n": 5}, "z": {"since": "b", "n": 3}, "n": {"since": "t", "n": 1}}


def _env(monkeypatch, tmp_path, now="2026-12-28T10:00:00+09:00"):
    monkeypatch.setattr(app, "THEME_CAL_PATH", str(tmp_path / "c.json"))
    monkeypatch.setattr(app, "_theme_cal_now", {"at": 0.0, "date": None, "rec": None})
    monkeypatch.setattr(app, "_theme_cal_state", {"error": None, "at": 0.0})
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [])
    monkeypatch.setattr(app, "_naver_themes_load", lambda: {"themes": THEMES})
    real = app.datetime

    class DT(real):
        @classmethod
        def now(cls, tz=None):
            return real.fromisoformat(now)
    monkeypatch.setattr(app, "datetime", DT)


THEMES = [{"no": 1, "name": "보안주(정보)", "members": [{"ticker": f"00000{i}.KQ", "name": f"종목{i}"} for i in range(3)]}]


def _quotes(day, n=1200):
    return [{"code": f"{i:06d}", "ticker": f"{i:06d}.KQ", "name": f"종목{i}", "value_mil": 20000, "chg_pct": 15.0 if i < 3 else 0.5, "close": 1, "date": day,
             "is_stock": True} for i in range(n)], {"failed_pages": 0}


def test_save_and_api(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: _quotes("2026-12-24"))
    idx = pd.bdate_range(end="2026-12-24", periods=30)
    df = pd.DataFrame({"Close": [10000.0 * 1.11 ** i for i in range(30)], "Volume": 1e7}, index=idx)
    msg = app._theme_cal_save("2026-12-24", {t["ticker"]: df for t in THEMES[0]["members"]}, THEMES)
    saved = json.load(open(app.THEME_CAL_PATH, encoding="utf-8"))
    assert saved["state"]["day"] == "2026-12-24" and all("starts" in r and "pull" in r for r in saved["days"].values()) and "track" in saved["state"]
    assert "보안주" in msg and "화면" in msg and "계산 10일" in msg
    assert app._theme_cal_load()["2026-12-24"]["sectors"][0]["lead"][0]["chg"] == 15.0
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: _quotes("2026-12-28"))
    j = json.loads(asyncio.run(app.theme_calendar_api()).body)
    assert j["ym"] == "2026-12" and j["days"]["2026-12-28"]["live"] and j["closed"] == ["2026-12-25", "2026-12-31"]
    assert "2026-12-28" not in app._theme_cal_load()                            # 장중 값은 저장하지 않는다
    monkeypatch.setattr(app, "_theme_cal_now", {"at": 0.0, "date": None, "rec": None})
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: _quotes("2026-12-24"))      # 시세 날짜가 어제면 오늘 칸은 비운다
    assert "2026-12-28" not in json.loads(asyncio.run(app.theme_calendar_api()).body)["days"]


def test_wiring():
    s = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert s.count("_theme_cal_save(day, dfs, themes)") == 2 and s.count('    "/api/theme-calendar",') == 1
    assert SRC.count('<script src="/static/ui.js?v=') == 1


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_js():
    esc = SRC[SRC.index("const esc="):SRC.index("// ── 순수 함수(")]
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    js = esc + blk + """
const L=(n,c)=>({t:'000001.KQ',n,chg:c,eok:12345}),S=(name)=>({name,n:5,n_hot:3,mult:2.5,lead:[L('<b>',29.96),L('나',12)]});
const J={today:'2026-12-28',first:'2026-12-01',closed:['2026-12-25'],days:{'2026-12-21':{sectors:[S('보안')],solo:[]},'2026-12-22':{sectors:[S('보안')],solo:[]},'2026-12-23':{sectors:[{...S('보안'),flow:{since:'2026-12-21',n:3}},{...S('로봇'),flow:{since:'2026-12-23',n:1}}],solo:[],starts:[{name:'희토류',mult:3.3,lead:[]}]},'2026-12-24':{sectors:[],solo:[L('혼자',25)]}}};
const f=freq(J.days);
console.log(JSON.stringify([weeks('2026-12'),weeks('2026-08')[0],f,cell('2026-12-23',J,f,'2026-12-23','보안'),cell('2026-12-23',J,f,null,'원전'),cell('2026-12-25',J,f),cell('2026-12-24',J,f),cell('2026-12-18',J,f),cell('2026-12-30',J,f),cell(null,J,f),sideHtml('2026-12-23',J.days['2026-12-23']),flow(null),flow({n:1}),cell('2026-12-23',J,f)]))"""
    o = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert o[0][0] == [None, "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"] and len(o[0]) == 5 and o[0][4][3] == "2026-12-31" and o[0][4][4] is None
    assert o[1][0] == "2026-08-03" and o[2] == [["보안", 3]]
    assert "--sc:var(--s0)" in o[3] and 'aria-pressed="true"' in o[3] and "dim" not in o[3] and "&lt;b&gt;<i> +30%</i><i>, 나 +12%</i>" in o[3] and " dim" in o[4]
    assert "휴장" in o[5] and "섹터 없이 혼자 +25%" in o[6] and "기록 전" in o[7] and "기록 전" not in o[8] and "c e" in o[9]
    assert "12월 23일 수요일" in o[10] and "12월 21일 신호 시작" in o[10] and "희토류<span class=\"fl go\">시작" in o[10] and o[11] == "" and "시작" in o[12]
    assert o[13].index("3일째") < o[13].index("보안") and 'class="dot">로봇' in o[13] and '<div class="st">시작 희토류' in o[13] and "KRX:000001" in o[10] and "1.2조" in o[10] and "2.5배" in o[10]


def test_live_flow_wiring(monkeypatch, tmp_path):
    _env(monkeypatch, tmp_path)
    row = _r("nv_1", 4.0, name="보안주(정보)", tops=["000000.KQ", "000001.KQ", "000002.KQ"])
    json.dump({"days": {}, "state": {"day": "2026-12-24", "flow": {"nv_1": {"since": "2026-12-22", "n": 3, "hit": True, "gap": 0}}}}, open(app.THEME_CAL_PATH, "w"))
    monkeypatch.setattr(app, "_theme_money_load", lambda: {"2026-12-24": []})
    monkeypatch.setattr(app, "_theme_wide_load", lambda: {"2026-12-24": [row]})
    monkeypatch.setattr(app, "_theme_money_live_blocking", lambda a, b: {"rows": [], "wide": [row], "date": "2026-12-28"})
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: _quotes("2026-12-28"))
    r = json.loads(asyncio.run(app.theme_calendar_api()).body)["days"]["2026-12-28"]
    assert r["sectors"][0]["flow"] == {"since": "2026-12-22", "n": 4}              # 금(12-25 휴장)·주말을 건너 다음 거래일
    json.dump({"days": {}, "state": {"day": "2026-12-23", "flow": {}}}, open(app.THEME_CAL_PATH, "w"))      # 하루 빠졌으면 세지 않는다
    assert "flow" not in app._theme_cal_live_flow({"sectors": [{"id": "nv_1", "name": "a", "lead": []}], "solo": []}, "2026-12-28")["sectors"][0]


def test_ko_names_and_bar_colors():
    rec = {"sectors": [{"id": "nv_1", "name": "NI"}, {"id": "a", "name": "보안"}], "solo": [], "starts": [{"id": "b", "name": "SI"}]}
    k = tc.ko(rec)
    assert [s["name"] for s in k["sectors"] + k["starts"]] == ["네트워크 구축", "보안", "시스템 구축"] and rec["sectors"][0]["name"] == "NI"
    assert "starts" not in tc.ko({"sectors": [], "solo": []})
    assert "#b0721a" not in SRC and SRC.count("--s1:#2c7fa8") == 1            # 막대 색에 주황 없음
