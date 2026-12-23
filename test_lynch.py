"""v5.476 피터린치 종목 — 기준일 규칙·D1/D5/D20·위치·화면 순수 함수·기록 파일 형식."""
import json
import os
import shutil
import subprocess

import pytest

import lynch as ly

HERE = os.path.dirname(os.path.abspath(__file__))
DAYS = ["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-28", "2026-12-29"]


def test_base_day_rule():
    # 장중 기록 → 그날(자료에 아직 없어도 — 2026-12-21 첫 실행에서 전날로 밀리던 결함)
    assert ly.base_day("2026-12-21T11:05:00+09:00", DAYS[:2], True) == "2026-12-21"
    # 장 시작 전 기록 → 전 거래일
    assert ly.base_day("2026-12-21T08:59:00+09:00", DAYS, True) == "2026-12-18"
    # 장 마감 뒤 → 그날
    assert ly.base_day("2026-12-21T21:00:00+09:00", DAYS, True) == "2026-12-21"
    # 휴장일(토요일) → 그 전 마지막 거래일
    assert ly.base_day("2026-12-19T15:00:00+09:00", DAYS, False) == "2026-12-18"


def _closes(vals):
    return dict(zip(DAYS, vals))


def test_outcome_pending_then_filled():
    bench = _closes([100] * 8)
    # 기준일 종가가 아직 없으면 전부 대기
    o = ly.outcome("2026-12-21T11:05:00+09:00", {"2026-12-17": 10, "2026-12-18": 10}, {"2026-12-17": 100, "2026-12-18": 100}, True)
    assert o["base"] == "2026-12-21" and o["base_px"] is None and o["d1"] is None
    o = ly.outcome("2026-12-21T11:05:00+09:00", _closes([9, 9, 10, 11, 10, 10, 12, 12]), bench, True)
    assert o["base_px"] == 10
    assert o["d1"] == {"day": "2026-12-22", "ret": 10.0, "ex": 10.0}
    assert o["d5"] == {"day": "2026-12-29", "ret": 20.0, "ex": 20.0}
    assert o["d20"] is None


def test_outcome_excess_vs_bench():
    o = ly.outcome("2026-12-18T21:00:00+09:00", _closes([10, 10, 11, 11, 11, 11, 11, 11]), _closes([100, 100, 105, 105, 105, 105, 105, 105]), True)
    assert o["base"] == "2026-12-18" and o["d1"]["ret"] == 10.0 and o["d1"]["ex"] == 5.0


def test_summary_flips_down_calls():
    rows = [{"dir": "up", "role": "장비", "sector": "A", "outcome": {"d1": {"ex": 2.0}, "d5": None, "d20": None}},
            {"dir": "down", "role": "피해", "sector": "A", "outcome": {"d1": {"ex": -3.0}, "d5": None, "d20": None}}]
    s = ly.summary(rows)
    assert s["d1"] == {"n": 2, "ex": 2.5, "win_pct": 100}
    assert s["d5"]["n"] == 0


def test_phase_words():
    assert ly.phase({"leg_now": 1, "stage": "눌림", "depth": 0.4}, 10, 9, 8)["phase"].startswith("초반")
    assert ly.phase({"leg_now": 2, "stage": "상승"}, 10, 9, 8)["phase"].startswith("중반")
    assert ly.phase({"leg_now": 4, "stage": "상승"}, 10, 9, 8)["phase"].startswith("후반")
    assert ly.phase(None, 10, 9, 8)["phase"] == "추세 위 · 급등 전"
    assert ly.phase(None, 7, 8, 9)["phase"] == "하락"
    assert ly.phase(None, 8.5, 9, 8)["phase"].startswith("상승 전")


def test_leg_now_from_events():
    alive = [{"end": 99, "legs": [{"out": "again", "conf": 50}, {"out": "open", "conf": 90}]}]
    assert ly.leg_now(alive, 100) == {"leg_now": 2, "stage": "눌림"}
    rising = [{"end": 99, "legs": [{"out": "again", "conf": 50}, {"out": "peak_open", "conf": None}]}]
    assert ly.leg_now(rising, 100)["stage"] == "상승"
    assert ly.leg_now([{"end": 80, "legs": [{"out": "open", "conf": 70}]}], 100) is None      # 지난 사건
    assert ly.leg_now([{"end": 99, "legs": [{"out": "broke", "conf": 70}]}], 100) is None     # 깨진 사건


def test_picks_file_valid_and_unique():
    with open(os.path.join(HERE, "lynch_picks.json"), encoding="utf-8") as f:
        recs = json.load(f)["records"]
    assert recs
    assert all(ly.invalid(r) is None for r in recs), [(r["id"], ly.invalid(r)) for r in recs if ly.invalid(r)]
    assert len({r["id"] for r in recs}) == len(recs)
    for r in recs:      # 기사에 이미 나온 이름은 채점 종목에 넣지 않는다
        assert not ({p["name"] for p in r["picks"]} & set(r.get("named") or []))


def test_invalid_catches():
    good = {"id": "x", "made_at": "2026-12-21T11:05:00+09:00", "article": {"title": "t"}, "funnel": ["a", "b", "c"],
            "picks": [{"code": "000000", "name": "n", "why": "w", "role": "장비"}]}
    assert ly.invalid(good) is None
    assert ly.invalid({**good, "funnel": ["a", "b"]})
    assert ly.invalid({**good, "made_at": "2026-12-21T11:05:00Z"})
    assert ly.invalid({**good, "picks": [{**good["picks"][0], "role": "아무거나"}]})


def _pure_js():
    src = open(os.path.join(HERE, "static", "lynch.html"), encoding="utf-8").read()
    a = src.index("// ── 순수 함수")
    return src[a:src.index("// ── 화면", a)]


def test_page_pure_functions_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    js = _pure_js() + """
console.log(JSON.stringify([
 lyPosText({phase:'초반 · 1차 상승',wave:1,sub:'눌림',depth:0.42}), lyPhaseClass({wave:1}), lyPhaseClass({wave:3}), lyPhaseClass({wave:0}),
 lySigText({stage:'막 출발',signal:{nth:1,day:'2026-12-21'}}), lySigText({stage:null,signal:{nth:3,day:'2026-12-18'}}),
 lyRet({ret:5,ex:-1},'up'), lyRet({ret:-5,ex:-2},'down'), lyRet(null,'up'), lyAgg({n:3,ex:1.234,win_pct:67}), lyAgg({n:0})
]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out[0] == "초반 · 1차 상승 · 눌림 42%"
    assert out[1:4] == ["ph1", "ph3", ""]
    assert out[4] == "막 출발 · 첫 신호 12-21" and out[5] == "3번째 신호 12-18"
    assert out[6] == {"t": "+5.0% (-1.0)", "c": "dn"}
    assert out[7] == {"t": "-5.0% (-2.0)", "c": "up"}          # 내림으로 본 종목이 시장보다 덜 올랐으면 맞힘
    assert out[8]["t"] == "—" and out[9] == "+1.23%p · 맞힘 67% · 3건" and out[10] == "—"


def test_wired():
    import app
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/lynch", "/api/lynch", "/api/lynch/news"} <= paths
    assert "/api/lynch" in app._BOT_READ_EXACT_PATHS
    hub = open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()
    assert hub.count('href="/lynch"') == 1
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_collect_lynch_news()") == 1


THINK = {"one": "한 줄", "why": "왜", "next": "앞", "counter": "반대", "watch": "확인", "spread": [{"path": "a", "names": "b"}]}


def test_think_rules():
    assert ly.think_invalid(THINK) is None and ly.think_invalid({**THINK, "word": {"t": "PNG", "m": "배관 가스"}}) is None
    for bad in ({"one": ""}, {"why": "가" * 171}, {"spread": []}, {"spread": [{"path": "a"}]}, {"counter": None}, {"word": {"t": "x"}}):
        assert ly.think_invalid({**THINK, **bad}), bad
    good = {"id": "x", "made_at": "2026-12-21T11:05:00+09:00", "article": {"title": "t"}, "funnel": ["a", "b", "c"],
            "picks": [{"code": "000000", "name": "n", "why": "w", "role": "장비"}]}
    assert ly.invalid({**good, "think": THINK}) is None and ly.invalid({**good, "think": {}}) and ly.invalid({**good, "think": None})


def test_check_store(tmp_path, monkeypatch):
    import asyncio
    import app
    rec = {"id": "2026-12-23-06", "made_at": "2026-12-23T12:40:00+09:00", "article": {"title": "t"}, "funnel": ["a", "b", "c"],
           "picks": [{"code": "000000", "name": "n", "why": "w", "role": "장비"}], "think": THINK}
    p = tmp_path / "picks.json"
    p.write_text(json.dumps({"records": [rec, {**rec, "id": "2026-12-23-01", "think": {}}, {k: v for k, v in rec.items() if k != "think"} | {"id": "2026-12-23-02"}]}), encoding="utf-8")
    monkeypatch.setattr(app, "LYNCH_PICKS_PATH", str(p))
    monkeypatch.setattr(app, "LYNCH_CHECKS_PATH", str(tmp_path / "c.json"))

    class Rq:
        def __init__(self, b):
            self.b = b

        async def json(self):
            return self.b

    def put(rid, b):
        r = asyncio.run(app.lynch_check_put(rid, Rq(b)))
        return r.status_code, json.loads(r.body)
    g = lambda: json.loads(asyncio.run(app.lynch_think_api()).body)          # noqa: E731
    assert [r["id"] for r in g()["records"]] == ["2026-12-23-06"] and g()["bad"] == ["2026-12-23-01"]
    st, j = put("2026-12-23-06", {"note": " 재사용이면 덜 만들지 않나 "})
    assert st == 200 and j["record"]["note"] == "재사용이면 덜 만들지 않나" and j["record"]["rev"] == 1
    first = j["record"]["read_at"]
    assert put("2026-12-23-06", {"note": "x", "base_rev": None})[0] == 409                  # 낡은 화면이 덮지 않는다
    assert put("2026-12-23-06", {"note": "y", "base_rev": 1})[1]["record"]["read_at"] == first
    assert put("2026-12-23-02", {"note": ""})[0] == 404 and put("2026-12-23-06", {"note": "가" * 501, "base_rev": 2})[0] == 400
    assert g()["checks"][0]["note"] == "y"
    assert not any("lynch/check" in x or "lynch/think" in x for x in app._BOT_READ_EXACT_PATHS)


def test_days_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    js = _pure_js() + "console.log(JSON.stringify([lyDays([{id:'2026-12-22-01'},{id:'2026-12-23-02'},{id:'2026-12-23-01'}],[{id:'2026-12-23-02'}]),lyDay('2026-12-23')]))"
    d, w = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert [(x["d"], [i["id"][-2:] for i in x["items"]], x["read"]) for x in d] == [("2026-12-23", ["01", "02"], 1), ("2026-12-22", ["01"], 0)]
    assert w == "12월 23일 수요일"


def test_main_day():
    b = [(f"2026-11-{i:02d}", 100.0, 1e6) for i in range(1, 22)] + [("2026-12-23", 110.0, 2e6), ("2026-12-24", 121.0, 1e6)]
    m = ly.main_day(b, "2026-12-23T07:50:00+09:00")
    assert m == {"day": "2026-12-23", "close": 110.0, "chg_pct": 10.0, "value_eok": 2.2, "value_x": 2.2, "last_day": "2026-12-24", "since_pct": 10.0}
    assert ly.main_day(b, "2026-12-22T09:00:00+09:00")["day"] == "2026-12-23"          # 쉬는 날 기록 → 다음 봉
    assert ly.main_day(b, "2026-12-25T09:00:00+09:00") is None and ly.main_day([], "2026-12-23T09:00:00+09:00") is None
    assert ly.main_day(b[-2:], "2026-12-24T09:00:00+09:00")["value_x"] is None            # 앞 20봉이 없으면 배수는 비운다


def test_main_api_exact_name(tmp_path, monkeypatch):
    import app
    import pandas as pd
    rec = {"id": "2026-12-23-01", "made_at": "2026-12-23T07:50:00+09:00", "article": {"title": "t"}, "funnel": ["a", "b", "c"],
           "picks": [{"code": "000000", "name": "n", "why": "w", "role": "장비"}], "think": THINK}
    p = tmp_path / "picks.json"
    p.write_text(json.dumps({"records": [{**rec, "named": ["엔비디아", "포스코 인터내셔널"]}, {**rec, "id": "2026-12-23-02", "named": ["포스코"]}]}), encoding="utf-8")
    monkeypatch.setattr(app, "LYNCH_PICKS_PATH", str(p))
    monkeypatch.setattr(app, "_LYNCH_MAIN_CACHE", {"key": None, "at": 0.0, "res": None})
    monkeypatch.setattr(app, "_kr_name_rows", lambda: [{"name": "포스코인터내셔널", "ticker": "047050.KS", "value": 1}])
    idx = pd.bdate_range(end="2026-12-23", periods=30)
    c = [100.0] * 29 + [110.0]
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: pd.DataFrame({"Open": c, "High": c, "Low": c, "Close": c, "Volume": [1e6] * 30}, index=idx))
    monkeypatch.setattr(app, "confirmed_through_kr", lambda *a: "2026-12-22")
    r = app._lynch_main_blocking()["main"]
    assert list(r) == ["2026-12-23-01"] and r["2026-12-23-01"]["code"] == "047050"             # "포스코"만으로는 다른 회사일 수 있어 비운다
    assert r["2026-12-23-01"]["react"]["chg_pct"] == 10.0 and r["2026-12-23-01"]["react"]["live"] is True


def test_main_line_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    m = {"name": "a", "code": "1", "react": {"day": "2026-12-23", "chg_pct": 10.7, "value_eok": 1582.4, "value_x": 2.0, "last_day": "2026-12-24", "since_pct": -1.2, "live": False}}
    js = _pure_js() + f"console.log(JSON.stringify([lyMain({json.dumps(m)}),lyMain({{react:null}})]))"
    a, b = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert a == "12월 23일 +10.7%, 거래대금 1,582억 (평소의 2.0배), 그 뒤 -1.2%" and b == "아직 그날 가격이 없어요"
