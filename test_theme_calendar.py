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
    assert tc.runs(m) == {"d20": {"가": 1}, "d21": {}, "d22": {"가": 1}} and tc.runs(b)["d22"] == {"가": 3}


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
    assert "보안주" in msg and "화면" in msg and "계산 10일" in msg
    assert app._theme_cal_load()["2026-12-24"]["sectors"][0]["lead"][0]["chg"] == 15.0
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: _quotes("2026-12-28"))
    j = json.loads(asyncio.run(app.theme_calendar_api()).body)
    assert j["ym"] == "2026-12" and j["days"]["2026-12-28"]["live"] and j["closed"] == ["2026-12-25", "2026-12-31"] and j["runs"]["2026-12-28"]["보안주"] == 11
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
const J={today:'2026-12-28',first:'2026-12-01',closed:['2026-12-25'],days:{'2026-12-21':{sectors:[S('보안')],solo:[]},'2026-12-22':{sectors:[S('보안')],solo:[]},'2026-12-23':{sectors:[S('보안'),S('로봇')],solo:[]},'2026-12-24':{sectors:[],solo:[L('혼자',25)]}}};
const f=freq(J.days);
console.log(JSON.stringify([weeks('2026-12'),weeks('2026-08')[0],f,cell('2026-12-23',J,f,'2026-12-23','보안'),cell('2026-12-23',J,f,null,'원전'),cell('2026-12-25',J,f),cell('2026-12-24',J,f),cell('2026-12-18',J,f),cell('2026-12-30',J,f),cell(null,J,f),sideHtml('2026-12-23',J.days['2026-12-23'],{'보안':3})]))"""
    o = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert o[0][0] == [None, "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"] and len(o[0]) == 5 and o[0][4][3] == "2026-12-31" and o[0][4][4] is None
    assert o[1][0] == "2026-08-03" and o[2] == [["보안", 3]]
    assert "--sc:var(--s0)" in o[3] and 'aria-pressed="true"' in o[3] and "dim" not in o[3] and "&lt;b&gt;<i> +30%</i><i>, 나 +12%</i>" in o[3] and " dim" in o[4]
    assert "휴장" in o[5] and "섹터 없이 혼자 +25%" in o[6] and "기록 전" in o[7] and "기록 전" not in o[8] and "c e" in o[9]
    assert "12월 23일 수요일" in o[10] and "3일째" in o[10] and "KRX:000001" in o[10] and "1.2조" in o[10] and "2.5배" in o[10]
