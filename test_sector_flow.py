"""v5.413 섹터 수급 — 실데이터(naver trend 2026-12-04, 삼성전자·한화에어로스페이스 20일) + 경계."""
import asyncio
import gzip
import json
import os
import shutil
import subprocess

import pytest

import sector_flow as sf

ROOT = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "investor_trend_20261204.json.gz"), "rt"))
SS = FX["005930.KS"]


def _amt(rows, key):
    return sum(float(r[key].replace(",", "").replace("+", "")) * float(r["closePrice"].replace(",", "")) for r in rows)


def test_member_flow_real_amounts():
    m = sf.member_flow(SS, "2026-12-04")
    assert m["n5"] == 5 and m["n20"] == 20
    assert m["f5"] == pytest.approx(_amt(SS[:5], "foreignerPureBuyQuant"))
    assert m["o20"] == pytest.approx(_amt(SS, "organPureBuyQuant"))
    # 12-04 외국인 −1,445,033주 × 190,900원 — 첫 행이 실제로 들어갔는지(창 시작이 하루 밀리면 깨진다)
    one = sf.member_flow(SS[:1], "2026-12-04")
    assert one["f5"] == pytest.approx(-1445033 * 190900)


def test_member_flow_date_guard():
    assert sf.member_flow(SS, "2026-12-07") is None          # 그날 행이 아직 없음(장 마감 직후) → 전날 값을 오늘로 쓰지 않는다
    m = sf.member_flow(SS, "2026-12-03")                      # 과거 날짜면 그날부터 센다
    assert m["f5"] == pytest.approx(_amt(SS[1:6], "foreignerPureBuyQuant"))
    assert sf.member_flow([], "2026-12-04") is None and sf.member_flow(None, "2026-12-04") is None


def test_basket_flow_and_rank():
    flows = {t: sf.member_flow(r, "2026-12-04") for t, r in FX.items()}
    flows["000000.KS"] = None
    b = sf.basket_flow({"id": "x", "name": "테스트", "members": [{"ticker": t} for t in flows]}, flows)
    assert b["n"] == 3 and b["n_ok"] == 2
    tot5 = sum(flows[t]["f5"] + flows[t]["o5"] for t in FX)
    assert b["fo5"] == round(tot5 / 1e8, 1)
    assert b["good"] == (b["fo5"] > 0 and b["fo20"] > 0)
    empty = sf.basket_flow({"id": "e", "name": "빈", "members": [{"ticker": "000000.KS"}]}, flows)
    assert empty["n_ok"] == 0 and empty["good"] is False
    neg, pos = dict(b, id="n", fo5=-5.0), dict(b, id="p", fo5=10.0)
    assert [x["id"] for x in sf.rank([empty, neg, pos])] == ["p", "n", "e"]   # 못 받은 섹터는 맨 뒤


def test_good_needs_both_windows():
    def fake(f5, f20):
        return {"date": "d", "f5": f5, "o5": 0, "n5": 5, "f20": f20, "o20": 0, "n20": 20}
    bk = {"id": "a", "name": "a", "members": [{"ticker": "a"}]}
    assert sf.basket_flow(bk, {"a": fake(1e8, 1e8)})["good"] is True
    assert sf.basket_flow(bk, {"a": fake(1e8, -1e8)})["good"] is False
    assert sf.basket_flow(bk, {"a": fake(-1e8, 1e8)})["good"] is False


def test_ready_threshold():
    assert sf.ready({"a": {"x": 1}, "b": None}) is True        # 절반
    assert sf.ready({"a": {"x": 1}, "b": None, "c": None}) is False
    assert sf.ready({}) is False


def test_buy_sell_stocks():
    """v5.453 대표 종목 — 실데이터 두 종목 + 손으로 만든 줄로 순서·부호·both를 고정."""
    flows = {t: sf.member_flow(r, "2026-12-04") for t, r in FX.items()}
    b = sf.basket_flow({"id": "x", "name": "테스트", "members": [{"ticker": t, "name": "이름" + t[:3]} for t in flows]}, flows)
    allm = b["buy"] + b["sell"]
    assert {m["ticker"] for m in allm} <= set(FX) and all(m["name"].startswith("이름") for m in allm)
    assert round(sum(m["fo5"] for m in allm), 0) == round(b["fo5"], 0) or len(allm) < len(FX)      # 0인 종목만 빠진다
    for m in allm:
        g = flows[m["ticker"]]
        assert m["fo5"] == round((g["f5"] + g["o5"]) / 1e8, 1) and m["both"] == (g["f5"] > 0 and g["o5"] > 0)
    mk = lambda f, o: {"date": "d", "f5": f * 1e8, "o5": o * 1e8, "n5": 5, "f20": 0.0, "o20": 0.0, "n20": 20}
    fl = {"a": mk(100, 50), "b": mk(300, -20), "c": mk(-10, 40), "d": mk(5, 5), "e": mk(-200, -100), "f": mk(-50, 20), "g": mk(0, 0), "h": None}
    b = sf.basket_flow({"id": "y", "name": "y", "members": [{"ticker": t} for t in fl]}, fl)
    assert [(m["ticker"], m["fo5"], m["both"]) for m in b["buy"]] == [("b", 280.0, False), ("a", 150.0, True), ("c", 30.0, False)]
    assert [(m["ticker"], m["fo5"]) for m in b["sell"]] == [("e", -300.0), ("f", -30.0)]                # 마이너스만, 큰 순 — 0과 못 받은 종목은 어디에도 없다
    assert b["buy"][0]["name"] == "b"                                                                    # 이름이 없으면 티커
    assert sf.basket_flow({"id": "e", "name": "빈", "members": [{"ticker": "h"}]}, fl)["buy"] == []


def test_app_wiring(monkeypatch, tmp_path):
    import app
    assert "/api/sector-flow" in app._BOT_READ_EXACT_PATHS
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_build_sector_flow()") == 1
    # 그날 행이 없으면 저장하지 않는다
    monkeypatch.setattr(app, "SECTOR_FLOW_PATH", str(tmp_path / "sf.json"))
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [{"id": "x", "name": "x", "status": "추적",
                                                              "members": [{"ticker": t} for t in FX]}])
    monkeypatch.setattr(app.naver_kr, "fetch_investor_trend", lambda t, days=20: FX[t])
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set())                 # v5.455 넓은 범위는 test_flow_surge가 본다 — 여기선 네트워크를 안 탄다
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: ([], {}))
    msg = app._sector_flow_build_blocking("2026-12-07")
    assert "아직" in msg and not os.path.exists(tmp_path / "sf.json")
    msg = app._sector_flow_build_blocking("2026-12-04")
    assert "기록" in msg and "2026-12-04" in app._sector_flow_load()
    j = json.loads(asyncio.run(app.sector_flow_api()).body)
    assert j["snapshot"]["day"] == "2026-12-04" and j["snapshot"]["baskets"][0]["n_ok"] == 2
    b0 = j["snapshot"]["baskets"][0]
    assert j["snapshot"]["v"] == sf.SNAP_V == 5 and "buy" in b0 and "sell" in b0 and len(b0["buy"]) + len(b0["sell"]) >= 1
    # 옛 모양(v 없음) 판은 다시 만든다 — 스케줄러 가드가 v를 본다
    assert src.count('.get("v") == _sf.SNAP_V') == 1


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_flow_cell_render():
    src = open(os.path.join(ROOT, "static", "leaders.html"), encoding="utf-8").read()
    js = ("const esc=s=>String(s);" + _fn(src, "eok") + _fn(src, "flowStocks") + _fn(src, "flowCell")
          + "console.log(JSON.stringify([flowCell({n_ok:3,fo5:28806,f5:38436.6,o5:-9630.6,fo20:-11613.8,good:false}),"
            "flowCell({n_ok:2,fo5:120,f5:100,o5:20,fo20:300,good:true}),flowCell({n_ok:0}),flowCell(null)]))")
    a, b, c, d = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert "+2.9조" in a and "양호" not in a and "외 <span class=\"up\">+3.8조" in a and "-9,631억" in a
    assert "+120억" in b and "양호" in b
    assert "못 받음" in c and "—" in d and "▲" not in a and "▼" not in a                              # 옛 판(대표 종목 없음)도 그린다
    js2 = ("const esc=s=>String(s);" + _fn(src, "eok") + _fn(src, "flowStocks")
           + "console.log(JSON.stringify(flowStocks({buy:[{name:'가',fo5:280,both:false},{name:'나',fo5:150,both:true}],sell:[{name:'다',fo5:-300,both:false}]})))")
    h = json.loads(subprocess.run(["node", "-"], input=js2, capture_output=True, text=True, check=True).stdout)
    assert "▲ 가 " in h and "나 " in h and h.count("🤝") == 1 and "▼ 다 " in h and "-300억" in h


SABOTAGE = """
1. member_flow 날짜 가드 제거(첫 행 날짜 확인 빼기) → test_member_flow_date_guard FAIL
2. good을 5일만으로 → test_good_needs_both_windows FAIL
3. 금액에서 종가 곱 빼기(수량만) → test_member_flow_real_amounts FAIL
4. ready 조건 제거(항상 True) → test_app_wiring FAIL
5. 스케줄러 호출 제거 → test_app_wiring FAIL
"""
