"""v5.451 새로 뜬 테마 — theme_money.ignite + naver_kr.fetch_themes 파서 + 네이버 테마 기록 만들기 + /api/theme-money + money.html(node).
실데이터: test_fixtures/theme_wide_20261215.json.gz(네이버 테마 지역화폐·전자결제·스테이블코인·전선·육계와 구성 50종목의 naver 일봉 88개)."""
import gzip
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import theme_money as tm

HERE = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "theme_wide_20261215.json.gz"), "rt", encoding="utf-8"))
THEMES = FX["themes"]
DFS = {t: pd.DataFrame([r[1:] for r in rows], columns=["Close", "Volume"], index=pd.to_datetime([r[0] for r in rows])) for t, rows in FX["bars"].items()}
BOARD = tm.board(tm.wide_baskets(THEMES), DFS, "2026-12-14", 60)


def _row(day, name):
    return next(r for r in BOARD[day] if r["name"] == name)


def test_ignite_real_days():
    hist = {h["day"]: [i["name"] for i in h["items"]] for h in tm.ignite_history(BOARD, 60)}
    assert hist == {"2026-11-10": ["전자결제(전자화폐)"], "2026-12-02": ["전선"], "2026-12-03": ["지역화폐", "스테이블코인"], "2026-12-10": ["전자결제(전자화폐)"]}
    # 12-03 지역화폐: 전날(12-02)은 코나아이 혼자 튀어 4.8배였지만 가운데 0% → 강한 날이 아니라서 12-03을 가리지 않는다
    assert _row("2026-12-02", "지역화폐")["mult"] == 4.83 and not tm.strong(_row("2026-12-02", "지역화폐"))
    r = _row("2026-12-03", "지역화폐")
    assert (r["mult"], r["chg_med"], r["value_eok"]) == (10.42, 12.03, 316.5) and tm.strong(r)
    # 한 종목만 튄 날(육계 10-21: 46배 · 가운데 +0.9%)은 강한 날이 아니다
    assert _row("2026-10-21", "육계")["mult"] == 46.0 and not tm.strong(_row("2026-10-21", "육계"))
    # 뜬 뒤 계속 강해도(12-07 지역화폐 8.2배 · +5.6%) 다시 울리지 않는다 — 10거래일 안에 강한 날이 있었다
    assert tm.strong(_row("2026-12-07", "지역화폐")) and "2026-12-07" not in hist


def test_ignite_rules_each_gate():
    ds = sorted(BOARD)
    k = ds.index("2026-12-03")
    prev = [BOARD[d] for d in ds[:k]]
    base = _row("2026-12-03", "지역화폐")
    assert [i["name"] for i in tm.ignite([base], prev)] == ["지역화폐"]
    for patch in ({"mult": 2.99}, {"chg_med": 2.99}, {"value_eok": 299.9}, {"n": 2}, {"mult": None}, {"chg_med": None}):
        assert tm.ignite([{**base, **patch}], prev) == [], patch
    assert tm.ignite([base], prev[-(tm.IGN_MIN_PREV - 1):]) == []                      # 앞 기록이 5일 미만 — 판단 안 함
    assert tm.ignite([base], prev + [[{**base, "mult": 3.0}]]) == []                   # 바로 전날이 강한 날이었다
    old = [[{**base}]] + prev[-tm.IGN_QUIET:]                                          # 강한 날이 11거래일 전 — 다시 새로 뜸
    assert len(tm.ignite([base], old)) == 1


def test_nth_counts_run_real_and_rules():
    ds = sorted(BOARD)
    sig = {h["day"]: [(i["name"], i["nth"], i["since"]) for i in h["items"]] for h in tm.signal_history(BOARD, 60)}
    assert sig["2026-12-03"] == [("지역화폐", 1, None), ("스테이블코인", 1, None), ("전선", 2, "2026-12-02")]      # 첫 신호가 앞, 이어지는 신호가 뒤
    assert sig["2026-12-07"] == [("지역화폐", 2, "2026-12-03")]
    assert [x for x in sig["2026-12-14"] if x[0] == "지역화폐"] == [("지역화폐", 3, "2026-12-03")]
    assert sig["2026-11-10"] == [("전자결제(전자화폐)", 1, None)] and sig["2026-12-10"] == [("전자결제(전자화폐)", 1, None)]   # 22거래일 뒤 — 새 흐름의 첫 신호
    assert {h["day"]: [i["name"] for i in h["items"]] for h in tm.ignite_history(BOARD, 60)} == {d: [n for n, k, _s in v if k == 1] for d, v in sig.items() if any(k == 1 for _n, k, _s in v)}
    base = _row("2026-12-03", "지역화폐")
    q = [[{**base, "mult": 1.0}]]
    st = [[{**base}]]
    assert [(i["nth"], i["nth_open"]) for i in tm.signals([base], q * 10 + st + q * 9)] == [(2, False)]             # 9일 쉬고 다시 — 같은 흐름
    assert [(i["nth"], i["nth_open"]) for i in tm.signals([base], q * 10 + st + q * 10)] == [(1, False)]            # 10일 쉬면 다시 첫 신호
    assert [(i["nth"], i["nth_open"]) for i in tm.signals([base], q * 10 + st + q * 3 + st + q * 9)] == [(3, False)]
    assert [(i["nth"], i["nth_open"]) for i in tm.signals([base], st + q * 3)] == [(2, True)]                        # 기록이 모자라 흐름의 시작을 모른다 — 2번째 이상
    assert tm.signals([base], q * 3) == []                                                                         # 첫 신호인지 모른다(기록 5일 미만)


def test_overlap_grouped_and_sorted():
    a = {"id": "a", "name": "A", "mult": 5.0, "chg_med": 4.0, "value_eok": 500, "n": 5, "top": [{"ticker": "1"}, {"ticker": "2"}, {"ticker": "3"}]}
    b = {**a, "id": "b", "name": "B", "mult": 7.0, "top": [{"ticker": "2"}, {"ticker": "3"}, {"ticker": "9"}]}
    c = {**a, "id": "c", "name": "C", "mult": 4.0, "top": [{"ticker": "3"}, {"ticker": "7"}, {"ticker": "8"}]}
    quiet = [[{**x, "mult": 1.0} for x in (a, b, c)]] * tm.IGN_MIN_PREV
    out = tm.ignite([a, b, c], quiet)
    assert [(o["name"], o["also"]) for o in out] == [("B", ["A"]), ("C", [])]


def test_slim_join_wide_baskets():
    rows = BOARD["2026-12-03"]
    s = tm.slim(rows)
    assert all(("top" in r) == ((r["mult"] or 0) >= 1.5) for r in s) and any("top" not in r for r in s)
    assert tm.ignite(s, [tm.slim(BOARD[d]) for d in sorted(BOARD) if d < "2026-12-03"]) == tm.ignite(rows, [BOARD[d] for d in sorted(BOARD) if d < "2026-12-03"])
    j = tm.join_days({"d1": [1], "d2": [2]}, {"d2": [3], "d3": [4]})
    assert j == {"d1": [1], "d2": [2, 3], "d3": [4]}
    assert [b["id"] for b in tm.wide_baskets(THEMES + [{"no": 1, "name": "작은", "members": [{"ticker": "x"}] * 2}])] == [f"nv_{t['no']}" for t in THEMES]
    m = tm.merge({f"d{i:02d}": [] for i in range(70)}, {}, "x", keep=tm.WIDE_KEEP)
    assert len(m) == 60 and min(m) == "d10"


def test_parse_theme_members():
    import naver_kr
    data = {"stocks": [
        {"itemCode": "053580", "stockName": "웹케시", "stockEndType": "stock", "stockExchangeType": {"code": "KQ"}},
        {"itemCode": "377300", "stockName": "카카오페이", "stockEndType": "stock", "stockExchangeType": {"code": "KS"}},
        {"itemCode": "069500", "stockName": "KODEX 200", "stockEndType": "etf", "stockExchangeType": {"code": "KS"}},
        {"itemCode": "111111", "stockName": "코넥스주", "stockEndType": "stock", "stockExchangeType": {"code": "KN"}},
        {"itemCode": None, "stockName": "x", "stockEndType": "stock", "stockExchangeType": {"code": "KS"}}]}
    assert naver_kr.parse_theme_members(data) == [{"ticker": "053580.KQ", "name": "웹케시"}, {"ticker": "377300.KS", "name": "카카오페이"}]
    assert naver_kr.parse_theme_members(None) == []


def test_build_and_api(monkeypatch, tmp_path):
    import app
    import naver_kr
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "THEME_MONEY_PATH", str(tmp_path / "tm.json"))
    monkeypatch.setattr(app, "THEME_WIDE_PATH", str(tmp_path / "tw.json"))
    monkeypatch.setattr(app, "FIB_PULLBACK_PATH", str(tmp_path / "fib.json"))        # v5.460 눌림 추적이 같은 일봉으로 같이 만들어진다
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set())
    monkeypatch.setattr(app, "_qb_mine", lambda: set())
    monkeypatch.setattr(app, "NAVER_THEMES_PATH", str(tmp_path / "nt.json"))
    monkeypatch.setattr(app, "_theme_money_live", {"at": 0.0, "rows": None, "wide": None, "date": None, "error": None})
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [])
    monkeypatch.setattr(app, "_downcast", lambda df: df)
    calls = {"themes": 0, "hist": []}

    def themes():
        calls["themes"] += 1
        return THEMES + [{"no": 9000 + i, "name": f"빈{i}", "members": []} for i in range(100)], {"failed": 0}

    def hist(t, days=730):
        calls["hist"].append(days)
        return DFS.get(t)

    monkeypatch.setattr(naver_kr, "fetch_themes", themes)
    monkeypatch.setattr(naver_kr, "fetch_history", hist)
    msg = app._theme_wide_build_blocking("2026-12-09")
    assert "2026-12-09 기록" in msg and "테마 5" in msg and "계산 30일" in msg and set(calls["hist"]) == {400}
    w = app._theme_wide_load()
    assert len(w) == tm.BACK and max(w) == "2026-12-09" and any("top" not in r for r in w["2026-12-09"])
    calls["hist"].clear()
    msg = app._theme_wide_build_blocking("2026-12-10")                       # 다음 날 — 5일만 다시 계산, 테마 목록은 캐시(7일)
    assert "새로 뜬 테마 1개 ['전자결제(전자화폐)']" in msg and set(calls["hist"]) == {400} and calls["themes"] == 1
    w2 = app._theme_wide_load()
    assert len(w2) == 31 and w2["2026-12-03"] == w["2026-12-03"]             # 지난날 줄은 그대로
    # 일봉을 5% 넘게 못 받으면 저장하지 않는다
    monkeypatch.setattr(naver_kr, "fetch_history", lambda t, days=730: None if t.startswith("0") else DFS.get(t))
    with pytest.raises(RuntimeError, match="일봉 실패"):
        app._theme_wide_build_blocking("2026-12-11")
    assert max(app._theme_wide_load()) == "2026-12-10"
    # 목록을 못 받으면 옛 목록을 쓴다(반쪽 목록으로 덮지 않는다)
    old = json.load(open(tmp_path / "nt.json", encoding="utf-8"))
    old["fetched_at"] = "2026-11-01T00:00:00+09:00"
    json.dump(old, open(tmp_path / "nt.json", "w", encoding="utf-8"), ensure_ascii=False)
    monkeypatch.setattr(naver_kr, "fetch_themes", lambda: (THEMES[:2], {"failed": 3}))
    assert len(app._naver_themes_blocking()) == len(old["themes"])

    live_rows = [{"ticker": m["ticker"], "name": m["name"], "value_mil": 20000.0, "chg_pct": 6.0, "date": "2026-12-11"} for t in THEMES[:1] for m in t["members"]] + \
                [{"ticker": f"{i:06d}.KS", "name": "x", "value_mil": 1.0, "chg_pct": 0.0, "date": "2026-12-11"} for i in range(1200)]
    monkeypatch.setattr(naver_kr, "fetch_market_rows", lambda: (live_rows, {"failed_pages": 0}))
    from fastapi.testclient import TestClient
    j = TestClient(app.app).get("/api/theme-money").json()
    assert j["ok"] and j["wide"]["last"] == "2026-12-10" and j["wide"]["n_days"] == 31 and j["rule"]["ign_mult"] == 3.0
    rec = {h["day"]: [(i["name"], i["nth"]) for i in h["items"]] for h in j["ignite"]["recent"]}
    assert rec == {"2026-12-10": [("전자결제(전자화폐)", 1)], "2026-12-07": [("지역화폐", 2)], "2026-12-03": [("지역화폐", 1), ("스테이블코인", 1), ("전선", 2)],
                   "2026-12-02": [("전선", 1)]}
    d3 = next(h for h in j["ignite"]["recent"] if h["day"] == "2026-12-03")["items"]
    assert d3[2]["since"] == "2026-12-02" and d3[2]["nth_open"] is False and d3[0]["since"] is None
    assert list(rec) == ["2026-12-10", "2026-12-07", "2026-12-03", "2026-12-02"]           # 최근 → 과거
    # 장중 지금: 지역화폐는 12-03(첫 신호)·12-07에 강한 날이 있었으므로 12-11에 거래대금이 몰리면 첫 신호가 아니라 3번째다. 다른 테마는 시세가 없어 줄이 없다
    now = j["now"]["ignite"]
    assert j["now"]["date"] == "2026-12-11" and [(i["name"], i["nth"], i["since"]) for i in now] == [("지역화폐", 3, "2026-12-03")]
    j = TestClient(app.app).get("/api/theme-money?day=2026-12-03&live=0").json()
    assert j["day"] is None                                                   # 내 바구니 기록이 없는 날짜는 day로 못 고른다(목록은 내 바구니 기준)
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_build_theme_wide()") == 1 and app.VERSION >= "v5.452"


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "money.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", "const esc=s=>String(s==null?'':s);\n" + blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_ignite():
    rec = tm.ignite_history(BOARD, 60)
    h = _node(f"ignHtml({json.dumps(rec, ensure_ascii=False)})")
    assert h.count("<tr>") == 1 + sum(len(d["items"]) for d in rec) and 'rowspan="2"' in h and "지역화폐" in h and "10.4배" in h and "/company?q=" in h
    assert "없음" in _node("ignHtml([])")
    item = {**rec[0]["items"][0], "also": ["가", "나", "다", "라", "마"]}
    assert "같이: 가, 나, 다 외 2" in _node(f"ignItem({json.dumps(item, ensure_ascii=False)})")
    assert _node("[ignNowHtml(null,'2026-12-14'), ignNowHtml({date:'2026-12-14',ignite:[]},'2026-12-14')]") == ["", ""]
    assert "신호 없음" in _node("ignNowHtml({date:'2026-12-15',ignite:[]},'2026-12-14')")
    assert _node("[nthText({nth:1}), nthText({}), nthText({nth:3}), nthText({nth:2,nth_open:true})]") == ["첫 신호", "첫 신호", "3번째", "2번째 이상"]
    assert "첫 12-03" in _node("nthChip({nth:3,since:'2026-12-03'})") and "첫 신호" in _node("nthChip({nth:1,since:null})")
    assert "잠정" in _node(f"ignNowHtml({{date:'2026-12-15',ignite:[{json.dumps(item, ensure_ascii=False)}]}},'2026-12-14')")
    assert "<td" in _node("rowHtml({rank:1,name:'x',mult:1.2,value_eok:10,avg_eok:9,chg_med:0.1,n_limit:0,n_up10:0})")      # 대표 종목이 떼어진 줄도 그린다
