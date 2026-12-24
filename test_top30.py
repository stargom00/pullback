"""v5.501 오늘 몰린 곳 — top30.py 순수 함수 + 서버 판 한 번 + top30.html 순수 함수(node)."""
import asyncio
import json
import os
import shutil
import subprocess
from datetime import datetime

import pandas as pd
import pytest

import app
import top30 as t3

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "static", "top30.html"), encoding="utf-8").read()
DAY = "2026-12-24"


def R(code, chg, value, usual, themes):
    return {"rank": 1, "code": code, "ticker": code + ".KS", "name": "n" + code, "chg": chg, "close": 100, "value": value, "usual": usual, "themes": themes}


def test_pick_and_usual():
    rows = [{"code": "005930", "ticker": "005930.KS", "name": "a", "value_mil": 500, "close": 1, "chg_pct": 1.0, "date": DAY, "is_stock": True},
            {"code": "005935", "ticker": "005935.KS", "name": "우", "value_mil": 900, "close": 1, "chg_pct": 1.0, "date": DAY, "is_stock": True},
            {"code": "069500", "ticker": "069500.KS", "name": "etf", "value_mil": 999, "close": 1, "chg_pct": 1.0, "date": DAY, "is_stock": False},
            {"code": "000660", "ticker": "000660.KS", "name": "old", "value_mil": 999, "close": 1, "chg_pct": 1.0, "date": "2026-12-23", "is_stock": True}]
    p = t3.pick(rows, DAY)
    assert [x["code"] for x in p] == ["005930"] and p[0]["value"] == 5
    s = [(f"2026-12-{d:02d}", 10, 100) for d in range(1, 6)]
    assert t3.usual(s + [(DAY, 10, 9999)], DAY) == 100 and t3.usual(s[:4], DAY) is None


def test_sectors_order_differs():
    rows = [R("1", 2, 21000, 32000, ["반도체", "로봇"]), R("2", 1, 2000, 7000, ["반도체"]), R("3", 1, 900, 1900, ["반도체"]),
            R("4", 26, 3300, 300, ["우주"]), R("5", 11, 1900, 700, ["우주"]), R("6", 20, 1200, 40, []), R("7", 190, 15000, None, []), R("8", -5, 9000, 10, ["우주"])]
    s = t3.sectors(rows)
    assert s["by_size"][0]["name"] == "반도체" and [x["name"] for x in s["by_extra"]] == ["우주"]
    assert s["by_extra"][0]["extra"] == 4200 and s["by_extra"][0]["top"] == ["4", "5"] and s["solo"] == ["6"] and s["fresh"] == ["7"]


def B(*pts):
    return [[t, p, p, p, p, 1] for t, p in pts]


def test_sync_first_lag_fade():
    a = B(("0900", 100), ("0910", 106), ("1000", 110), ("1030", 104), ("1530", 105))
    b = B(("0900", 100), ("0930", 104), ("1000", 107), ("1030", 103), ("1530", 108))
    c = B(("0900", 100), ("1530", 101))
    s = t3.sync(["1", "2", "3"], {"1": a, "2": b, "3": c}, {"1": 100, "2": 100, "3": 100})
    o = {x["code"]: x for x in s["order"]}
    assert s["first"] == "1" and s["peak"] == "1000" and o["1"]["half"] == "0910" and o["2"]["half"] == "0930" and o["2"]["lag"] == 20
    assert o["1"]["after"] < 0 and o["2"]["after"] < 0 and o["3"]["half"] is None and s["order"][-1]["code"] == "3"
    assert t3.sync(["1", "2"], {"1": a, "2": a}, {"1": 100, "2": 100})["first"] is None          # 같은 분 = 못 가림
    assert t3.sync(["1"], {"1": []}, {"1": 100})["order"][0]["miss"] is True and t3.move(B(("0900", 109), ("1530", 110)), 100)["gap"] is True


def test_follow_compare_news():
    s = [(DAY, 100, 50), ("2026-12-28", 110, 25), ("2026-12-29", 90, 100), ("2026-12-30", 120, 50)]
    f = t3.follow(s, DAY, "2026-12-29")
    assert [(round(x["keep"]), round(x["chg"])) for x in f["days"]] == [(50, 10), (200, -10)] and t3.follow(s, "2026-12-01", DAY) is None
    fw = lambda x: {"days": [{"chg": 0}, {"chg": 0}, {"chg": x}]}
    rec = lambda a, b, fo: {"final": True, "sec": {"by_size": [{"name": a, "size_top": ["1"]}], "by_extra": [{"name": b, "top": ["2"]}]}, "follow": fo}
    D = {"2026-12-28": rec("가", "나", {"1": fw(1), "2": fw(5)}), "2026-12-29": rec("가", "가", {}), "2026-12-30": rec("가", "나", {"1": fw(1)}),
         "2026-12-24": rec("가", "나", {"1": fw(9), "2": fw(9)})}
    c = t3.compare(D, "2026-12-28")
    assert (c["n"], c["same"], c["size"], c["extra"], c["extra_better"]) == (1, 1, 1, 5, 1)
    n = [{"title": "다른 회사 급등", "datetime": "202612240800"}, {"title": "비에이치 지역 협약", "datetime": "202612240810"}, {"title": "코스닥 상승, 비에이치", "datetime": "202612240820"}, {"title": "비에이치 급등", "datetime": "202612241000"}, {"title": "비에이치 5% 강세", "datetime": "202612240900"}, {"title": "비에이치", "datetime": "202612230900"}]
    assert t3.news(n, "비에이치", DAY)["title"] == "비에이치 5% 강세" and t3.news(n, "없음", DAY) is None


def _setup(monkeypatch, tmp_path):
    codes = [f"{i:05d}0" for i in range(1, 31)]
    rows = [{"code": c, "ticker": c + ".KS", "name": "종목" + c, "value_mil": 100000 - i, "close": 110.0, "chg_pct": 10.0, "date": DAY, "is_stock": True} for i, c in enumerate(codes)]
    idx = pd.bdate_range("2026-11-02", "2026-12-24")
    df = pd.DataFrame({"Open": 100.0, "High": 111.0, "Low": 99.0, "Close": 110.0, "Volume": 1e6}, index=idx)
    monkeypatch.setattr(app, "TOP30_PATH", str(tmp_path / "t.json"))
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda *a: (rows, {"failed_pages": 0}))
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df.copy())
    monkeypatch.setattr(app, "_with_tags", lambda rs: [{**r, "tag": {"themes": ["섹터"], "industry": None}} for r in rs])
    lw = app._lp_watch_mod()
    monkeypatch.setattr(lw, "fetch_minutes", lambda c, d: [{"localDateTime": "20261224" + t + "00", "openPrice": p, "highPrice": p, "lowPrice": p, "currentPrice": p,
                                                          "accumulatedTradingVolume": 1} for t, p in (("0900", 100), ("0930", 110), ("1100", 105))])

    class J:
        def json(self):
            return []
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: J())
    return rows


def test_server_build_and_follow(monkeypatch, tmp_path):
    rows = _setup(monkeypatch, tmp_path)
    w = rows[0]["code"]
    app._save_json_atomic(app.TOP30_PATH, {"days": {"2026-12-23": {"final": True, "rows": [{"code": w, "ticker": w + ".KS", "name": "x"}], "sec": {"by_extra": [], "by_size": []}, "watch": [w], "follow": {}}}})
    msg = app._top30_build_blocking(DAY, True, DAY)
    d = app._top30_load()
    s = d[DAY]["sec"]["by_extra"][0]
    assert "확정" in msg and s["name"] == "섹터" and s["n_hot"] == 30 and s["sync"]["order"][0]["half"] == "0930" and len(d[DAY]["watch"]) == 3
    assert d["2026-12-23"]["follow"][w]["days"][0]["d"] == DAY and d[DAY]["follow"] == {}
    j = json.loads(asyncio.run(app.top30_api("")).body)
    assert j["day"] == DAY and j["rec"]["final"] and j["compare"]["n"] == 0 and len(j["past"]) == 2
    with pytest.raises(RuntimeError):
        app._top30_build_blocking("2026-12-28", False, DAY)                                  # 시세 날짜가 다르면 저장 안 함
    assert "2026-12-28" not in app._top30_load()


@pytest.mark.parametrize("now,want", [((2026, 12, 24, 15, 30), None), ((2026, 12, 24, 15, 41), (DAY, False)), ((2026, 12, 24, 20, 11), (DAY, True)),
                                      ((2026, 12, 25, 11, 0), (DAY, True)), ((2026, 12, 28, 7, 0), (DAY, True)), ((2026, 12, 28, 10, 0), None)])
def test_schedule(monkeypatch, tmp_path, now, want):
    got = []

    class D(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(*now, tzinfo=tz)
    monkeypatch.setattr(app, "datetime", D)
    monkeypatch.setattr(app, "TOP30_PATH", str(tmp_path / "t.json"))
    monkeypatch.setattr(app, "_top30_state", {"error": None, "at": 0.0})
    monkeypatch.setattr(app, "_top30_build_blocking", lambda d, f, th: got.append((d, f)) or "ok")
    asyncio.run(app._maybe_build_top30())
    assert got == ([want] if want else [])


def test_page_functions():
    mk = open(os.path.join(HERE, "static", "market.html"), encoding="utf-8").read()
    assert mk.count('data-src="/top30?embed=1"') == 1 and "/api/top30" in app._BOT_READ_EXACT_PATHS
    if not shutil.which("node"):
        pytest.skip("node 없음")
    blk = SRC[SRC.index("const esc="):SRC.index("// ── 순수 함수 끝")]
    js = blk + """const by={1:{code:'1',name:'가<b>',chg:26.2,value:3280,usual:307},2:{code:'2',name:'나',chg:-1,value:12000,usual:null}};
const sy={first:'1',peak:'1000',order:[{code:'1',half:'0910',peak:'1000',fade:-2,lag:0,after:-1},{code:'2',half:'0930',peak:'1400',fade:0,lag:20,after:1}]};
console.log(JSON.stringify([eok(12000),times(by[1]),times(by[2]),whenText(sy.order[1],'1'),together(sy,c=>by[c].name),secHtml({name:'우주',n_hot:2,extra:4200,sync:sy},by,{1:{title:'t<i>',url:'javascript:x'}}),
sizeText({by_size:[{name:'로봇',n:7,value:31641}],by_extra:[{name:'우주'}]}),cmpText({n:3}),pastHtml([{day:'2026-12-24',sec:[{name:'우주',top:['1']}],names:{1:'가'},follow:{1:{days:[{chg:5,keep:80}]}}}]),whenText({miss:true},null)]))"""
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o[:3] == ["1.2조", "평소의 10.7배", "신규상장"] and o[3].startswith("09:30에 움직임 (20분 뒤)") and "일부만 밀림" in o[4]
    assert "javascript:" not in o[5] and "<b>가" not in o[5] and "&lt;i&gt;" in o[5] and o[5].count("먼저</span>") == 1
    assert "로봇" in o[6] and "우주" in o[6] and "3/20" in o[7] and "돈 80%" in o[8] and o[9] == "1분봉을 못 받음"


def test_extra_order_not_total():
    """대형 섹터(합계는 크지만 평소와 비슷)보다 평소를 크게 넘은 섹터가 앞."""
    s = t3.sectors([R("1", 1, 9000, 8900, ["큰"]), R("2", 1, 8000, 7900, ["큰"]), R("3", 5, 900, 100, ["작"]), R("4", 5, 800, 100, ["작"])])
    assert [x["name"] for x in s["by_extra"]] == ["작", "큰"] and [x["name"] for x in s["by_size"]] == ["큰", "작"]
