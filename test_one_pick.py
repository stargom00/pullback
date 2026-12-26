"""v5.490 오늘의 원픽 — 고를 수 있는 시각 · 정규장 기준 결과 · 저장/잠금 · 화면 함수."""
import asyncio
import gzip
import json
import os
import shutil
import subprocess
from datetime import datetime

import pytest

import app
import one_pick as op

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "static", "pick.html"), encoding="utf-8").read()
TR = app._kr_trading


def at(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=app.KST)


def test_window():
    w = lambda s: (op.pick_window(at(s), TR) or {}).get("day")          # noqa: E731
    assert w("2026-12-22 15:29") is None and w("2026-12-22 15:30") == "2026-12-22" and w("2026-12-23 07:59") == "2026-12-22"
    assert w("2026-12-23 08:00") is None and w("2026-12-24 23:00") == "2026-12-24"
    assert op.pick_window(at("2026-12-25 12:00"), TR) == {"day": "2026-12-24", "until": "2026-12-28 08:00"}      # 성탄절 + 주말
    assert w("2026-12-27 12:00") == "2026-12-24"


def test_todo_view_stats():
    r = {"day": "2026-12-21", "base": None, "days": []}
    assert op.todo_days(r, at("2026-12-21 15:39"), TR) == []
    assert op.todo_days(r, at("2026-12-23 12:00"), TR) == ["2026-12-21", "2026-12-22"]
    r.update(base=100.0, wrong_px=95.0, reasons=["정배열"], days=[{"d": "2026-12-22", "o": 101.0, "h": 110.0, "l": 96.0, "c": 105.0}, {"d": "2026-12-23", "o": 100.0, "h": 101.0, "l": 95.0, "c": 96.0}])
    assert op.todo_days(r, at("2027-01-15 20:00"), TR)[0] == "2026-12-24" and len(op.todo_days(r, at("2027-01-15 20:00"), TR)) == 3
    v = op.view(r)
    assert v["days"][0] == {"d": "2026-12-22", "halt": False, "o": 1.0, "h": 10.0, "l": -4.0, "c": 5.0} and v["wrong_hit"] is None and v["wrong_touch"] == 2 and v["wrong_pct"] == -5.0
    s = op.stats([r, {"day": "x", "base": 1.0, "days": [{"d": "y", "c": None}]}, {"day": "z", "base": 1.0, "days": []}])
    assert (s["n"], s["up"], s["avg"], s["ready"]) == (1, 1, 5.0, False) and s["by_reason"] == [{"reason": "정배열", "n": 1, "up": 1, "avg": 5.0, "avg_high": 10.0}]


def test_clean():
    assert op.clean({"reasons": ["없는것"], "why": "  "})[1] and op.clean({"why": "a", "wrong_px": "abc"})[1] and op.clean({"why": "a", "wrong_px": "nan"})[1]
    assert op.clean({"reasons": ["정배열", "섹터가 강함"], "wrong_px": "12,500"}) == ({"reasons": ["섹터가 강함", "정배열"], "why": "", "wrong_px": 12500.0}, None)


class Req:
    def __init__(self, b):
        self.b = b

    async def json(self):
        return self.b


def _call(c):
    r = asyncio.run(c)
    return r.status_code, json.loads(r.body)


def test_save_lock_fill_and_live(monkeypatch, tmp_path):
    raw = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "kumbi_20261006_minutes.json.gz"), "rt"))["minutes"]["2026-10-06"]
    clock = {"t": at("2026-10-02 16:00")}

    class DT(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["t"]
    monkeypatch.setattr(app, "datetime", DT)
    monkeypatch.setattr(app, "ONE_PICK_PATH", str(tmp_path / "p.json"))
    monkeypatch.setattr(app, "_one_pick_live_cache", {"key": None, "at": 0.0, "bar": None})
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": f"{q}.KQ", "name": q} if q else {"error": "종목명이나 코드"})
    monkeypatch.setattr(app, "_with_tags", lambda rows: rows)
    base_raw = [{"localDateTime": "20261002152900", "openPrice": 2000, "highPrice": 2000, "lowPrice": 2000, "currentPrice": 2000, "accumulatedTradingVolume": 1},
                {"localDateTime": "20261002160400", "openPrice": 9999, "highPrice": 9999, "lowPrice": 9999, "currentPrice": 9999, "accumulatedTradingVolume": 1}]
    fail = {"on": True}

    class W:
        @staticmethod
        def fetch_minutes(code, d):
            if fail["on"]:
                return None
            return {"2026-10-02": base_raw, "2026-10-06": raw}.get(str(d), [])
    monkeypatch.setattr(app, "_lp_watch_mod", lambda: W)
    assert _call(app.one_pick_put(Req({"q": "", "why": "x"})))[0] == 400
    assert _call(app.one_pick_put(Req({"q": "111111", "reasons": ["정배열"]})))[0] == 200
    assert _call(app.one_pick_put(Req({"q": "407400", "why": "바닥", "wrong_px": "1900"})))[1]["record"]["day"] == "2026-10-02"      # 창 안에선 바꿀 수 있다
    assert list(app._one_pick_load()["records"]) == ["2026-10-02"]
    assert "못 받음 1" in app._one_pick_fill_blocking(clock["t"]) and app._one_pick_load()["records"]["2026-10-02"]["base"] is None
    fail["on"] = False
    app._one_pick_fill_blocking(clock["t"])
    assert app._one_pick_load()["records"]["2026-10-02"]["base"] == 2000                     # 16:04 장외 9,999는 안 쓴다
    clock["t"] = at("2026-10-06 12:00")
    assert _call(app.one_pick_put(Req({"q": "222222", "why": "늦은 변경"})))[0] == 409
    g = _call(app.one_pick_get())[1]
    assert g["window"] is None and g["live"]["name"] == "407400" and g["live"]["ok"] and g["live"]["h"] == 0.5 and g["live"]["closed"] is False    # 정규장 고가 2,010
    clock["t"] = at("2026-10-06 15:40")
    app._one_pick_fill_blocking(clock["t"])
    g = _call(app.one_pick_get())[1]
    assert g["records"][0]["days"][0]["h"] == 0.5 and g["stats"]["n"] == 1 and g["window"]["day"] == "2026-10-06" and g["current"] is None
    assert _call(app.one_pick_review(Req({"day": "2026-10-02", "review": "근거 약함"})))[0] == 200
    assert app._one_pick_load()["records"]["2026-10-02"]["name"] == "407400" and app._one_pick_load()["records"]["2026-10-02"]["review"] == "근거 약함"
    (tmp_path / "p.json").write_text("{깨짐")
    assert _call(app.one_pick_put(Req({"q": "407400", "why": "x"})))[0] == 500 and (tmp_path / "p.json").read_text() == "{깨짐"      # 깨진 파일을 새 파일로 덮지 않는다


def test_writes_need_login():
    assert app._is_bot_read_path("GET", "/api/one-pick") and not app._is_bot_read_path("PUT", "/api/one-pick")
    assert not any("one-pick" in p for p in list(app._TOKEN_WRITABLE_EXACT_PATHS) + list(app._SYNC_TOKEN_GATED_PATHS))


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_page_functions():
    blk = SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    v = op.view({"day": "2026-12-21", "code": "1", "name": "가<b>", "reasons": ["정배열"], "why": "x", "base": 100.0, "wrong_px": 95.0, "review": "", "days": [
        {"d": "2026-12-22", "o": 101.0, "h": 110.0, "l": 94.0, "c": 105.0}, {"d": "2026-12-23", "c": None}, {"d": "2026-12-24", "o": 96.0, "h": 97.0, "l": 93.0, "c": 94.9}]})
    live = {"day": "2026-12-21", "code": "1", "name": "가", "ok": True, "halt": False, "o": 1, "h": 2, "l": -3, "c": -1, "why": "", "reasons": ["정배열"]}
    js = blk + f"""console.log(JSON.stringify([recHtml({json.dumps(v)}),nowHtml({json.dumps(live)}),nowHtml({{...{json.dumps(live)},ok:false}}),
winText({{window:null}}),winText({{window:{{day:'2026-12-24',until:'2026-12-28 08:00'}}}}),statHtml({json.dumps(op.stats([]))}),nowHtml(null)]))"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert "가&lt;b&gt;" in o[0] and "+5.0%" in o[0] and v["wrong_hit"] == 3 and v["wrong_touch"] == 1 and "3일째 종가로 깨짐" in o[0] and "2일째" in o[0] and "거래 없음" in o[0] and "undefined" not in "".join(o)
    assert "-1.0%" in o[1] and "못 받았어요" in o[2] and "잠겨" in o[3] and "12월 28일 아침 8시" in o[4] and o[5] == "" and o[6] == ""
