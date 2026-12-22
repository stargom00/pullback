"""v5.254 섹터/테마 페이지 — 라우트 2개 검증.

핵심 제약 3가지를 테스트가 강제한다:
  1. **캐시만 읽는다** — 두 라우트 어느 쪽도 _fetch_market_data()를 부르면 안 된다
     (콜드 스타트면 수 분 블록 → "첫 로드가 느려지면 안 된다"는 제약 위반).
  2. **콜드 캐시는 명시** — 빈 화면이 아니라 cache_state="cold" + 안내 문구.
  3. **themes_kr.json fail-open이되 조용하지 않게** — 파일 없음/깨짐이면 ok=False와
     사유를 싣고, 업종 층은 영향 없음.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import app  # noqa: E402


def _series(vals):
    idx = pd.date_range("2024-01-01", periods=len(vals), freq="B")
    return pd.DataFrame({"Close": vals, "High": vals, "Low": vals,
                         "Open": vals, "Volume": [1000] * len(vals)}, index=idx)


def _fake_bundle():
    """210봉짜리 최소 bundle — 실제 스캔 없이 조립 로직만 본다."""
    up = list(range(100, 310))          # 우상향
    flat = [200.0] * 210
    return {
        "universe": {"005930.KS": "삼성전자", "000660.KS": "SK하이닉스"},
        "data": {"005930.KS": _series(up), "000660.KS": _series(flat)},
        "rs_ranks": {"005930.KS": 95, "000660.KS": 40},
        "sector_info": {
            "by_ticker": {
                "005930.KS": {"sector": "반도체", "market": "KR", "rank": 1, "total": 2,
                              "sector_rs_pct": 90},
                "000660.KS": {"sector": "반도체", "market": "KR", "rank": 2, "total": 2,
                              "sector_rs_pct": 90},
            },
            "by_sector": {
                "반도체|KR": {"sector": "반도체", "market": "KR", "n": 2, "ret20": 5.5,
                              "ret60": 12.0, "sector_rs_pct": 90, "rs20_pct": 88,
                              "new_high_52w": True, "pct_above_ma50": 100.0,
                              "pct_20d_high": 50.0,
                              "leaders": [{"ticker": "005930.KS", "qualifies": True},
                                          {"ticker": "000660.KS", "qualifies": None}]},
                "반도체|US": {"sector": "반도체", "market": "US", "n": 3, "ret20": 1.0,
                              "ret60": 2.0, "leaders": []},
            },
        },
        "ts": 1757700000, "daykey": "2026-09-11",
    }


@pytest.fixture
def warm_cache(monkeypatch):
    monkeypatch.setitem(app._data_cache, "data:kr", _fake_bundle())
    yield


@pytest.fixture
def no_fetch(monkeypatch):
    """_fetch_market_data를 부르면 즉시 실패시킨다 — 제약 1의 강제 장치."""
    async def boom(*a, **k):
        raise AssertionError("라우트가 _fetch_market_data()를 호출했다 — 캐시만 읽어야 한다")
    monkeypatch.setattr(app, "_fetch_market_data", boom)
    yield


# ── 제약 1: 캐시만 읽는다 ──────────────────────────────────────────────
def test_routes_never_trigger_a_fetch(no_fetch, monkeypatch):
    monkeypatch.setattr(app, "_data_cache", {})
    monkeypatch.setattr(app, "_load_disk_cache", lambda *a, **k: None)
    asyncio.run(app.api_sector_members("kr"))
    asyncio.run(app.api_themes())   # 예외 없이 끝나면 통과


# ── 제약 2: 콜드 캐시 명시 ────────────────────────────────────────────
def test_sector_members_cold_cache_is_explicit(no_fetch, monkeypatch):
    monkeypatch.setattr(app, "_data_cache", {})
    monkeypatch.setattr(app, "_load_disk_cache", lambda *a, **k: None)
    r = asyncio.run(app.api_sector_members("kr"))
    assert r["ok"] is True
    assert r["cache_state"] == "cold"
    assert r["sectors"] == []
    assert r.get("message"), "콜드인데 안내 문구가 없다 — 조용한 빈 화면 금지"


def test_themes_cold_cache_still_lists_names(no_fetch, monkeypatch):
    """캐시가 없어도 테마·종목 목록 자체는 나와야 한다(가격만 None)."""
    monkeypatch.setattr(app, "_data_cache", {})
    monkeypatch.setattr(app, "_load_disk_cache", lambda *a, **k: None)
    r = asyncio.run(app.api_themes())
    assert r["ok"] is True and r["cache_state"] == "cold"
    assert len(r["themes"]) > 0
    row = r["themes"][0]["tickers"][0]
    assert row["name"] and row["price"] is None


# ── 제약 3: themes_kr.json fail-open, 단 시끄럽게 ──────────────────────
def test_themes_missing_file(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(app, "_THEMES_FILE", str(tmp_path / "nope.json"))
    r = asyncio.run(app.api_themes())
    assert r["ok"] is False and r["themes"] == []
    assert "없" in r["error"]
    assert "themes" in capsys.readouterr().out.lower(), "실패를 로그로 안 남겼다"


def test_themes_broken_json(monkeypatch, tmp_path, capsys):
    p = tmp_path / "themes_kr.json"
    p.write_text('{"themes": {"조선": {"tickers": [', encoding="utf-8")
    monkeypatch.setattr(app, "_THEMES_FILE", str(p))
    r = asyncio.run(app.api_themes())
    assert r["ok"] is False and r["themes"] == []
    assert "실패" in r["error"]
    assert "themes" in capsys.readouterr().out.lower()


def test_sector_layer_unaffected_by_broken_themes(warm_cache, no_fetch, monkeypatch, tmp_path):
    """테마 파일이 깨져도 업종 층은 정상 — 두 층이 독립인지."""
    monkeypatch.setattr(app, "_THEMES_FILE", str(tmp_path / "gone.json"))
    assert asyncio.run(app.api_themes())["ok"] is False
    s = asyncio.run(app.api_sector_members("kr"))
    assert s["ok"] is True and s["cache_state"] == "warm" and len(s["sectors"]) == 1


# ── 조립 로직 ─────────────────────────────────────────────────────────
def test_sector_members_shape_and_market_split(warm_cache, no_fetch):
    r = asyncio.run(app.api_sector_members("kr"))
    assert r["cache_state"] == "warm"
    assert len(r["sectors"]) == 1, "US 섹터가 KR 요청에 섞였다"
    sec = r["sectors"][0]
    assert sec["sector"] == "반도체" and sec["n"] == 2
    assert [m["ticker"] for m in sec["members"]] == ["005930.KS", "000660.KS"], "20일 수익률 내림차순"
    assert sec["leaders"][0]["qualifies"] is True
    assert sec["leaders"][1]["qualifies"] is None, "3상태(null)가 뭉개졌다"
    m = sec["members"][0]
    assert m["name"] == "삼성전자" and m["rs"] == 95 and m["above_ma200"] is True
    assert m["sector_rank"] == 1 and m["sector_total"] == 2


def test_sector_layer_never_marks_members_out_of_universe(warm_cache, no_fetch):
    """v5.255 회귀 방지: 업종 층 종목은 정의상 전부 유니버스 안이다.

    v5.254 버그 — 이 필드가 아예 없어서 프론트가 전 종목을 "유니버스 밖"으로
    회색 처리하고 차트 링크까지 지웠다.
    """
    r = asyncio.run(app.api_sector_members("kr"))
    members = [m for s in r["sectors"] for m in s["members"]]
    assert members, "표본이 없으면 이 테스트는 의미가 없다"
    assert all(m["in_universe"] is True for m in members), \
        [m["ticker"] for m in members if m["in_universe"] is not True]


def test_theme_layer_out_of_universe_only_for_missing_bars(warm_cache, no_fetch,
                                                           monkeypatch, tmp_path):
    """테마 층에서도 같은 기준(_has_bars) — 일봉이 있으면 '안', 없으면 '밖'."""
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"themes": {"X": {"tickers": [
        {"t": "005930.KS", "n": "삼성전자"},
        {"t": "999999.KQ", "n": "없는종목"},
    ]}}}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(app, "_THEMES_FILE", str(p))
    rows = asyncio.run(app.api_themes())["themes"][0]["tickers"]
    got = {r["ticker"]: r["in_universe"] for r in rows}
    assert got == {"005930.KS": True, "999999.KQ": False}


def test_has_bars_is_none_when_cache_cold():
    """콜드면 단정 불가 → None. False로 내려보내면 멀쩡한 종목에 배지가 붙는다."""
    assert app._has_bars(None, "005930.KS") is None
    assert app._has_bars(_fake_bundle(), "005930.KS") is True
    assert app._has_bars(_fake_bundle(), "999999.KQ") is False


def test_cold_cache_does_not_label_anything_out_of_universe(no_fetch, monkeypatch):
    monkeypatch.setattr(app, "_data_cache", {})
    monkeypatch.setattr(app, "_load_disk_cache", lambda *a, **k: None)
    rows = [r for t in asyncio.run(app.api_themes())["themes"] for r in t["tickers"]]
    assert rows and all(r["in_universe"] is None for r in rows)


def test_real_file_out_of_universe_count(warm_cache, no_fetch):
    """실제 themes_kr.json + 실제 유니버스에서 '밖'이 몇 건인지 — 1단계 검증에서
    확인한 14건. 캐시가 합성이라 여기서는 개수 대신 '판정이 종목마다 갈리는가'만
    본다(합성 bundle엔 2종목뿐이라 대부분 밖으로 나오는 게 정상)."""
    if not os.path.exists(app._THEMES_FILE):
        pytest.skip("themes_kr.json 없음")
    rows = [r for t in asyncio.run(app.api_themes())["themes"] for r in t["tickers"]]
    vals = {r["in_universe"] for r in rows}
    assert vals <= {True, False} and True in vals, "합성 캐시 종목조차 '밖'으로 나온다"


def test_ticker_stats_math():
    b = _fake_bundle()
    st = app._ticker_stats_from_bundle(b, "005930.KS")
    c = b["data"]["005930.KS"]["Close"]
    assert st["price"] == round(float(c.iloc[-1]), 2)
    assert st["ret20"] == round((float(c.iloc[-1]) / float(c.iloc[-21]) - 1) * 100, 2)
    assert st["ret60"] == round((float(c.iloc[-1]) / float(c.iloc[-61]) - 1) * 100, 2)
    # 200일선 위/아래: 우상향은 위, 평탄은 경계라 위가 아님
    assert app._ticker_stats_from_bundle(b, "000660.KS")["above_ma200"] is False


def test_short_history_returns_none_not_crash():
    b = _fake_bundle()
    b["data"]["SHORT.KS"] = _series([10.0] * 5)
    b["universe"]["SHORT.KS"] = "짧은종목"
    st = app._ticker_stats_from_bundle(b, "SHORT.KS")
    assert st["ret20"] is None and st["ret60"] is None and st["above_ma200"] is None
    assert st["price"] == 10.0


def test_theme_summary_and_leader(warm_cache, no_fetch, monkeypatch, tmp_path):
    p = tmp_path / "themes_kr.json"
    p.write_text(json.dumps({"themes": {"반도체": {"tickers": [
        {"t": "005930.KS", "n": "삼성전자"},
        {"t": "000660.KS", "n": "SK하이닉스"},
        {"t": "999999.KQ", "n": "유니버스밖종목"},
    ]}}}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(app, "_THEMES_FILE", str(p))
    r = asyncio.run(app.api_themes())
    th = r["themes"][0]
    assert th["n"] == 3 and th["n_priced"] == 2, "유니버스 밖은 가격 집계에서 빠져야 한다"
    # 👑 = RS 1위(삼성전자 95 > SK하이닉스 40)
    crown = [x["ticker"] for x in th["tickers"] if x["theme_leader"]]
    assert crown == ["005930.KS"], crown
    out = [x for x in th["tickers"] if not x["in_universe"]][0]
    assert out["price"] is None and out["name"] == "유니버스밖종목"
    # 200일선 위 비율: 삼성전자만 위 → 50%
    assert th["pct_above_ma200"] == 50.0


def test_theme_median_even_count(warm_cache, no_fetch, monkeypatch, tmp_path):
    """짝수 표본 중앙값이 두 값의 평균인지(홀수 경로만 맞고 짝수가 틀린 버그 방지)."""
    p = tmp_path / "t.json"
    p.write_text(json.dumps({"themes": {"X": {"tickers": [
        {"t": "005930.KS", "n": "a"}, {"t": "000660.KS", "n": "b"}]}}}), encoding="utf-8")
    monkeypatch.setattr(app, "_THEMES_FILE", str(p))
    th = asyncio.run(app.api_themes())["themes"][0]
    rets = sorted(x["ret20"] for x in th["tickers"] if x["ret20"] is not None)
    assert th["median_ret20"] == round((rets[0] + rets[1]) / 2, 2)


def test_real_themes_file_parses():
    """레포에 실제로 들어 있는 themes_kr.json이 라우트를 통과하는가."""
    if not os.path.exists(app._THEMES_FILE):
        pytest.skip("themes_kr.json 없음")
    r = asyncio.run(app.api_themes())
    assert r["ok"] is True, r.get("error")
    assert len(r["themes"]) >= 20
    assert sum(t["n"] for t in r["themes"]) >= 300


def test_hyundai_mobis_are_robot_v5485():
    """사용자 2026-12-22 "현대차 현대모비스 … 로봇주로 요즘 많이봐. 자동차대표주 아님" — 두 분류표가 같이 바뀌어 있어야 한다."""
    import json as _j
    import app as _a
    th = _j.load(open(os.path.join(os.path.dirname(os.path.abspath(_a.__file__)), "themes_kr.json"), encoding="utf-8"))["themes"]
    robot, auto = ({x.get("t") for x in th[k]["tickers"]} for k in ("AI/로봇", "자동차"))
    for t in ("005380.KS", "012330.KS"):
        assert _a._sector_of(t) == "AI/로봇" and t in robot and t not in auto
    assert _a._sector_of("000270.KS") != "AI/로봇" and "000270.KS" in auto


# ── v5.489 쉬는 종목 탭 · 종목 찾기 ──
def _js(names, tail):
    import re
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(os.path.dirname(os.path.abspath(app.__file__)), "static", "index.html"), encoding="utf-8").read()
    out = [re.search(r"const REST_RULE = \{[^}]*\};", src).group(0)]
    for n in names:
        i = src.index("function " + n + "(")
        j, d = src.index("{", src.index(")", i)), 0
        for k in range(j, len(src)):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                out.append(src[i:k + 1])
                break
    r = subprocess.run(["node", "-e", "\n".join(out) + "\n" + tail], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_rest_rule_edges_and_unknowns():
    """화면에서 본 실제 값 — 케이아이엔엑스·가비아·DB는 걸리고, 이미 많이 간 것·하락 중·잠자는 것은 빠진다. 경계는 포함."""
    rows = [[1.68, 32.55, 92, True, 1], [-0.31, 19.95, 91, True, 1], [-4.09, 31.04, 87, True, 1],
            [-5, 15, 80, True, 1], [10, 15, 80, True, 1], [-5.01, 15, 80, True, 0], [10.01, 15, 80, True, 0], [0, 14.99, 80, True, 0],
            [0, 15, 79, True, 0], [0, 15, 80, False, 0], [0, 15, 80, None, 0], [None, 30, 90, True, 0], [0, None, 90, True, 0], [0, 30, None, True, 0],
            [115.84, 175.09, 98, True, 0], [1.23, -31.13, 75, False, 0], [4.47, 1.45, 47, False, 0]]
    got = _js(["restMatch"], f"const x={json.dumps(rows)};console.log(JSON.stringify(x.map(([ret20,ret60,rs,above_ma200])=>restMatch({{ret20,ret60,rs,above_ma200}})?1:0)))")
    assert got == [r[4] for r in rows]


def test_pool_merges_once_and_search_finds_all():
    sec = {"sectors": [{"sector": "IT서비스", "members": [{"ticker": "093320.KS", "name": "케이아이엔엑스"}]}, {"sector": "게임", "members": [{"ticker": "111111.KQ", "name": "KG 이니시스"}]}]}
    th = {"themes": [{"theme": "데이터센터", "tickers": [{"ticker": "093320.KS", "name": "케이아이엔엑스"}, {"ticker": "222222.KQ", "name": "밖종목"}]},
                     {"theme": "게임", "tickers": [{"ticker": "111111.KQ", "name": "KG 이니시스"}]}]}
    out = _js(["themePool", "themeSearchMatch"], f"""const p=themePool({json.dumps(sec)},{json.dumps(th)});
const f=q=>p.filter(r=>themeSearchMatch(r,q)).map(r=>r.ticker);
console.log(JSON.stringify([p.map(r=>[r.ticker,r.sub]),f('kg이니'),f('0933'),f('밖'),f('없음'),themePool(null,null)]))""")
    assert out[0] == [["093320.KS", "데이터센터 (IT서비스)"], ["111111.KQ", "게임"], ["222222.KQ", "데이터센터"]]
    assert out[1:] == [["111111.KQ"], ["093320.KS"], ["222222.KQ"], [], []]


def test_restart_before_close_uses_last_confirmed_day(monkeypatch):
    """v5.490 2026-12-22: 15:52 배포 직후 메모리가 비고 오늘 종가 확정 전이라 화면이 통째로 비었다 → 마지막 확정일 저장본 + 날짜 표시."""
    asked = []
    monkeypatch.setattr(app, "_data_cache", {})
    monkeypatch.setattr(app, "_confirmed_daykey", lambda m: None)
    b = _fake_bundle()
    b["data"]["111111.KQ"] = _series([100.0] * 210)          # 업종 묶음에 없는 종목
    b["universe"]["111111.KQ"] = "혼자업종"
    monkeypatch.setattr(app, "_load_disk_cache", lambda m, d: asked.append(d) or b)
    r = asyncio.run(app.api_sector_members("kr"))
    assert r["cache_state"] == "warm" and r["stale_day"] == asked[0] and len(asked) == 1 and app.is_trading_day("kr", asked[0])
    assert [x["name"] for x in r["others"]] == ["혼자업종"] and r["others"][0]["price"] == 100.0
    assert app._peek_market_bundle("kr") is None              # 다른 화면(ABC 등)은 예전 그대로 — 옛 판을 조용히 쓰지 않는다


def test_search_says_why_not_resting_and_others_join_pool():
    out = _js(["restMatch", "restWhy", "themePool"], """const a={ret20:1.9,ret60:32.9,rs:91,above_ma200:true},b={ret20:17.9,ret60:2.4,rs:72,above_ma200:false},c={ret20:null,ret60:null,rs:null,above_ma200:null};
console.log(JSON.stringify([[a,b,c].map(restWhy),[a,b,c].map(r=>restMatch(r)===(restWhy(r).length===0)),
 themePool({sectors:[],others:[{ticker:'1',name:'가',industry:'기타'},{ticker:'2',name:'나',industry:'항공사'}]},{themes:[{theme:'항공',tickers:[{ticker:'2',name:'나'}]}]}).map(r=>[r.ticker,r.sub]).sort()]))""")
    assert out == [[[], ["20일 +17.9%", "60일 +2.4%", "RS 72", "200일선 아래"], ["20일 값 없음", "60일 값 없음", "RS 없음", "200일선 값 없음"]], [True] * 3,
                   [["1", ""], ["2", "항공 (항공사)"]]]
