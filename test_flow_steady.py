"""v5.459 꾸준히 사는 종목(연속 순매수). 실데이터: test_fixtures/flow_surge_20261215.json.gz · investor_trend_sl_20261215.json.gz."""
import gzip
import json
import os

import flow_surge as fsg

HERE = os.path.dirname(os.path.abspath(__file__))


def _rows(vals, key="foreign", other=0):
    return [{"date": f"2026-12-{i + 1:02d}", "foreign": v if key == "foreign" else other, "organ": v if key == "organ" else other,
             "individual": 0, "close": 10000, "volume": 1} for i, v in enumerate(vals)]


def test_streak_rules():
    s = fsg.streak(_rows([-5, 100, 200, 300]), "foreign")
    assert s == {"n": 3, "eok": round(600 * 10000 / 1e8, 1), "capped": False}
    assert fsg.streak(_rows([5, -100, -200]), "foreign")["n"] == -2                       # 이어서 판 날은 음수
    assert fsg.streak(_rows([100, 0, 200]), "foreign")["n"] == 1                          # 0주인 날에서 끊는다
    assert fsg.streak(_rows([100, 200, 0]), "foreign") == {"n": 0, "eok": 0.0, "capped": False}
    assert fsg.streak(_rows([1, 2, 3]), "foreign")["capped"] is True and fsg.streak([], "foreign") == {"n": 0, "eok": 0.0, "capped": False}


def test_steady_board():
    six = [1000] * 6
    flows = {"A.KS": _rows([-1] + six), "B.KS": _rows([-1] + [5000] * 5), "C.KS": _rows([-1] + six, "organ"),
             "D.KS": [dict(r, organ=2000) for r in _rows([-1] + six)], "E.KS": _rows([-1] + [90000] * 6)[:-1], "F.KS": None}
    out, cnt = fsg.steady(flows, {"A.KS": "가"}, "2026-12-07")
    assert [x["ticker"] for x in out] == ["D.KS", "A.KS", "C.KS"] and cnt == {"foreign": 2, "organ": 2, "both": 1}   # 둘 다가 앞 · 5일(B)·그날 줄 없는 E 제외
    assert out[0]["both"] and out[0]["eok"] == round((6000 + 14000) * 10000 / 1e8, 1) and out[1]["name"] == "가"
    assert out[1]["organ"]["n"] == 0 and out[2]["foreign"]["n"] == 0
    many = {f"{i:06d}.KS": _rows([-1] + [100000 * (i + 1)] * 6) for i in range(30)}
    top, c = fsg.steady(many, {}, "2026-12-07")
    assert len(top) == fsg.STEADY_KEEP and c["foreign"] == 30 and top[0]["ticker"] == "000029.KS"


def test_real_data_and_wiring():
    import app
    app._lp_watch_mod()
    import stock_compare as sc
    raw = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "investor_trend_sl_20261215.json.gz"), "rt", encoding="utf-8"))
    rows = sc.parse_flow_rows(raw if isinstance(raw, list) else raw.get("rows") or raw.get("raw"))
    f, o = fsg.streak(rows, "foreign"), fsg.streak(rows, "organ")
    last = rows[-1]
    assert f["n"] != 0 and (f["n"] > 0) == (last["foreign"] > 0) and o["n"] != 0 and (o["n"] > 0) == (last["organ"] > 0)
    k = abs(o["n"])
    assert all((r["organ"] > 0) == (o["n"] > 0) for r in rows[-k:]) and (k == len(rows) or (rows[-k - 1]["organ"] > 0) != (o["n"] > 0) or rows[-k - 1]["organ"] == 0)
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count('"streak": {"foreign": fsg.streak(rows, "foreign"), "organ": fsg.streak(rows, "organ")}') == 1
    assert src.count("steady, steady_cnt = fsg.steady(parsed, names, day)") == 1 and src.count('"steady": steady, "steady_meta"') == 1
    import sector_flow as sf
    assert sf.SNAP_V == 5 and app.VERSION >= "v5.459"
