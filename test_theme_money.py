"""v5.450 테마 돈 흐름 — theme_money.py + /api/theme-money + money.html 순수 함수(node).
실데이터: test_fixtures/theme_money_bars_20261215.json.gz(지역화폐·결제 15 · 소프트웨어 10 · 보안 8종목의 naver 일봉 60개, 2026-12-15 장중에 받음)."""
import gzip
import json
import os
import shutil
import statistics
import subprocess

import pandas as pd
import pytest

import theme_money as tm

HERE = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "theme_money_bars_20261215.json.gz"), "rt", encoding="utf-8"))
BASKETS = sorted(FX["baskets"], key=lambda b: b["id"] != "tb2_localpay")      # 지역화폐·결제를 맨 앞에
DFS = {t: pd.DataFrame([r[1:] for r in rows], columns=["Close", "Volume"], index=pd.to_datetime([r[0] for r in rows])) for t, rows in FX["bars"].items()}
DAY, PREV = "2026-12-15", "2026-12-14"


def test_board_matches_direct_computation_real():
    b = tm.board(BASKETS, DFS, DAY)
    assert len(b) == tm.BACK and max(b) == DAY
    row = next(r for r in b[DAY] if r["id"] == "tb2_localpay")
    mem = [m["ticker"] for m in BASKETS[0]["members"]]
    days = sorted({str(i)[:10] for df in DFS.values() for i in df.index})
    k = days.index(DAY)
    val = lambda t, d: (float(DFS[t].loc[d, "Close"]) * float(DFS[t].loc[d, "Volume"])) if d in DFS[t].index.strftime("%Y-%m-%d") else 0.0
    today = sum(val(t, DAY) for t in mem)
    base = sum(sum(val(t, d) for t in mem) for d in days[k - 20:k]) / 20
    assert row["value_eok"] == round(today / 1e8, 1) and row["avg_eok"] == round(base / 1e8, 1) and row["mult"] == round(today / base, 2)
    assert row["rank"] == 1 and row["mult"] > 5 and row["n"] == 15                       # 그날 지역화폐·결제에 평소의 5배 넘게 몰렸다
    chg = [(float(DFS[t]["Close"].iloc[-1]) / float(DFS[t]["Close"].iloc[-2]) - 1) * 100 for t in mem]
    assert row["chg_med"] == round(statistics.median(chg), 2) and row["n_limit"] == sum(c >= 29 for c in chg) >= 2 and row["n_up10"] == sum(c >= 10 for c in chg)
    assert [t["name"] for t in row["top"]] == [m["name"] for m in sorted(BASKETS[0]["members"], key=lambda m: -val(m["ticker"], DAY))[:3]]
    assert [r["rank"] for r in b[DAY]] == [1, 2, 3] and b[DAY][0]["mult"] >= b[DAY][1]["mult"] >= b[DAY][2]["mult"]
    # 미래 봉을 보지 않는다: 하루 전까지만 자른 자료로 만든 전날 줄 = 전체 자료로 만든 전날 줄
    cut = {t: df[df.index <= PREV] for t, df in DFS.items()}
    assert tm.board(BASKETS, cut, PREV)[PREV] == b[PREV] and DAY not in tm.board(BASKETS, DFS, PREV)


def test_baseline_needs_full_window_and_missing_members():
    short = {t: df.tail(15) for t, df in DFS.items()}
    b = tm.board(BASKETS, short, DAY)
    assert all(r["mult"] is None and r["rank"] is None and r["avg_eok"] is None for r in b[DAY])   # 앞선 20일이 없으면 배수 없음
    one = [{"id": "x", "name": "하나", "members": [{"ticker": "294570.KQ", "name": "쿠콘"}, {"ticker": "없는.KQ", "name": "없음"}]}]
    r = tm.board(one, DFS, DAY)[DAY][0]
    assert r["n"] == 1 and r["top"][0]["name"] == "쿠콘" and r["top"][0]["chg"] > 25
    assert tm.board([{"id": "y", "name": "빈", "members": [{"ticker": "없는.KQ"}]}], DFS, DAY) == {}


def test_merge_keeps_past_rows_and_adds_new_basket():
    full = tm.board(BASKETS, DFS, DAY)
    old = tm.board(BASKETS[1:], DFS, PREV)                                    # 지역화폐 바구니가 없던 때의 기록(전날까지)
    old[PREV][0]["mult"] = 99.0                                               # 지난날 기존 줄은 손대지 않는지 보려고 표시
    m = tm.merge(old, full, DAY)
    assert set(r["id"] for r in m[PREV]) == {"tb2_localpay", "tb2_software", "tb2_security"}
    assert max(r["mult"] for r in m[PREV]) == 99.0 and [r["rank"] for r in m[PREV]] == [1, 2, 3] and m[PREV][0]["mult"] == 99.0
    assert m[DAY] == full[DAY] and len(m) == tm.BACK + 1
    again = tm.merge(m, {DAY: [dict(full[DAY][0], mult=1.0)]}, DAY)           # 만든 날은 새 값으로 바뀐다
    assert again[DAY][0]["mult"] == 1.0 and again[PREV] == m[PREV]
    many = {f"2025-{mo:02d}-{d:02d}": [] for mo in range(1, 13) for d in range(1, 29)}
    assert len(tm.merge(many, {}, DAY)) == tm.KEEP_DAYS


def test_live_and_history():
    b = tm.board(BASKETS, DFS, DAY)
    quotes = {m["ticker"]: {"value_mil": 1000.0 * (i + 1), "chg_pct": 30.0 if i == 0 else 1.0} for i, m in enumerate(BASKETS[0]["members"])}
    rows = tm.live(BASKETS, b[PREV], quotes)
    assert len(rows) == 1 and rows[0]["id"] == "tb2_localpay"                 # 시세가 있는 바구니만
    avg = next(r for r in b[PREV] if r["id"] == "tb2_localpay")["avg_eok"]
    assert rows[0]["value_eok"] == sum(10.0 * (i + 1) for i in range(15)) and rows[0]["mult"] == round(rows[0]["value_eok"] / avg, 2)
    assert rows[0]["n_limit"] == 1 and rows[0]["top"][0]["name"] == BASKETS[0]["members"][-1]["name"]
    assert tm.live(BASKETS, [], quotes)[0]["mult"] is None
    h = tm.history(b, 5)
    assert len(h["days"]) == 5 and h["days"][-1] == DAY and h["rows"][0]["id"] == "tb2_localpay" and h["rows"][0]["ranks"][-1] == 1
    assert all(len(r["ranks"]) == 5 == len(r["mults"]) for r in h["rows"]) and tm.history({}) == {"days": [], "rows": []}


def test_seed_basket_and_api(monkeypatch, tmp_path):
    import app
    import naver_kr
    seed = json.load(open(os.path.join(HERE, "theme_baskets_seed.json"), encoding="utf-8"))
    lp = next(x for x in seed if x["id"] == "tb2_localpay")
    assert lp["name"] == "지역화폐·결제" and len(lp["members"]) == 15 == len({m["ticker"] for m in lp["members"]})
    assert {"052400.KQ", "294570.KQ", "053580.KQ"} <= {m["ticker"] for m in lp["members"]}
    assert [m for m in lp["members"]] == BASKETS[0]["members"]                # 픽스처(실제 일봉을 받은 목록)와 같은 종목
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "THEME_MONEY_PATH", str(tmp_path / "tm.json"))
    monkeypatch.setattr(app, "_theme_money_live", {"at": 0.0, "rows": None, "date": None, "error": None})
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: BASKETS)
    calls = []
    def rows():
        calls.append(1)
        return [{"ticker": m["ticker"], "name": m["name"], "value_mil": 500.0, "chg_pct": 2.0, "date": "2026-12-16"} for b in BASKETS for m in b["members"]] + \
               [{"ticker": f"{i:06d}.KS", "name": "x", "value_mil": 1.0, "chg_pct": 0.0, "date": "2026-12-16"} for i in range(1200)], {"failed_pages": 0}
    monkeypatch.setattr(naver_kr, "fetch_market_rows", rows)
    from fastapi.testclient import TestClient
    c = TestClient(app.app)
    j = c.get("/api/theme-money").json()
    assert j["ok"] and j["day"] is None and j["rows"] == [] and j["now"]["rows"] and j["now"]["rows"][0]["mult"] is None
    app._theme_money_write(tm.board(BASKETS, DFS, DAY))
    j = c.get("/api/theme-money").json()
    assert j["day"] == DAY and j["rows"][0]["name"] == "지역화폐·결제" and len(j["days"]) == tm.BACK and j["history"]["days"][-1] == DAY
    assert j["now"]["date"] == "2026-12-16" and j["now"]["base_day"] == DAY and len(calls) == 1          # 3분 캐시 — 다시 안 받는다
    assert c.get(f"/api/theme-money?day={PREV}&live=0").json()["day"] == PREV
    assert "/api/theme-money" in app._BOT_READ_EXACT_PATHS and "/money" in {getattr(r, "path", None) for r in app.app.routes} and app.LEADERS_SNAP_V == 5
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("_theme_money_write(tm.merge(_theme_money_load(), fresh, day))") == 1
    assert 'href="/market#money"' in open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()   # v5.460 시장 한 화면의 탭으로
    assert 'data-src="/money?embed=1"' in open(os.path.join(HERE, "static", "market.html"), encoding="utf-8").read()
    assert open(os.path.join(HERE, "static", "money.html"), encoding="utf-8").read().count('<script src="/static/ui.js?v=') == 1


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "money.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", "const esc=s=>String(s==null?'':s);\n" + blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js():
    assert _node("[eok(5544.4), eok(50882), eok(null), pct(8.56), pct(-1.2), pct(null), multText(8.34), multText(null)]") == ["5,544억", "5.1조", "-", "+8.6%", "-1.2%", "-", "8.3배", "-"]
    assert _node("[moversText({n_limit:3,n_up10:7}), moversText({n_limit:0,n_up10:2}), moversText({n_limit:0,n_up10:0})]") == ["상한가 3 · +10%↑ 4", "+10%↑ 2", "-"]
    assert _node("[heat(8)!=='', heat(2.5)!=='', heat(1.6)!=='', heat(1.2), heat(null)]") == [True, True, True, "", ""]
    b = tm.board(BASKETS, DFS, DAY)
    html = _node(f"rowHtml({json.dumps(b[DAY][0], ensure_ascii=False)})")
    assert "지역화폐·결제" in html and "/company?q=052400" in html and "상한가" in html
    h = _node(f"histHtml({json.dumps(tm.history(b, 5), ensure_ascii=False)})")
    assert h.count("<tr>") == 4 and "12-15" in h
