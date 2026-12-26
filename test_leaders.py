"""v5.406 주도 섹터 판. 실데이터: test_fixtures/leaders_20261127.json.gz(2026-11-27 확정 기준 실제 판 — 이 컨테이너에서 만들어
거래대금 순위·RS가 없는 실제 형태: top20=None, rs=None). 사보타주 확인(2026-11-30, 전부 FAIL 확인 후 원복): 아래 SABOTAGE 목록."""
from __future__ import annotations

import asyncio
import gzip
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import app
import leaders as ld

ROOT = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "leaders_20261127.json.gz"), "rt", encoding="utf-8"))


def _df(closes, start="2026-01-01"):
    idx = pd.bdate_range(start, periods=len(closes))
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"Close": c, "High": c * 1.01, "Volume": 1000.0}, index=idx)


def test_member_stats():
    assert ld.member_stats(_df([100.0] * 60)) is None                        # 60봉 → 61 미만
    s = ld.member_stats(_df([100.0 + i for i in range(61)]))                   # 날마다 1씩 — 봉 하나 어긋나면 값이 다르다
    assert s["ret5"] == round(160 / 155 - 1, 4) and s["ret20"] == round(160 / 140 - 1, 4) and s["ret60"] == round(160 / 100 - 1, 4)
    assert s["above50"] and s["above20"] and s["off_high"] == round(160 / (160 * 1.01) - 1, 4)
    s = ld.member_stats(_df([200.0] * 30 + [100.0] * 31))
    assert not s["above50"] and s["off_high"] == round(100 / 202 - 1, 4)


def _tday(codes):
    return [{"rank": i + 1, "code": c, "ticker": c + ".KS", "name": "N" + c, "value_mil": 1000 - i} for i, c in enumerate(codes)]


def test_top20_streaks():
    days = {"2026-11-24": _tday(["000001", "000002"]), "2026-11-25": _tday(["000002"]),
            "2026-11-26": _tday(["000001", "000002"]), "2026-11-27": _tday(["000003", "000001", "000002"])}
    t = ld.top20_streaks(days, "2026-11-27")
    assert t == {"000003": (1, 1), "000001": (2, 2), "000002": (3, 4)}      # 000001은 11-25에 끊김
    assert ld.top20_streaks(days, "2026-11-28") == {}                          # 그날 기록 없음


def _b(i, n=5):
    return {"id": f"b{i}", "name": f"섹터{i}", "members": [{"ticker": f"{i:02d}{k:04d}.KS", "name": f"S{i}{k}"} for k in range(n)]}


def test_rank_and_top20_unknown():
    stats, rs = {}, {}
    for i in range(3):
        for k in range(5):
            stats[f"{i:02d}{k:04d}.KS"] = {"date": "d", "ret5": 0.01 * i, "ret20": 0.02 * i, "ret60": 0, "above20": True, "above50": i > 0, "off_high": -0.1}
            rs[f"{i:02d}{k:04d}.KS"] = 10 * k
    top20 = {"010000": (1, 3), "020001": (5, 1), "020002": (9, 1)}
    bs = ld.rank_baskets([ld.basket_stats(_b(i), stats, rs, top20) for i in range(3)] + [ld.basket_stats(_b(9, 2), stats, rs, top20)])
    assert [b["id"] for b in bs] == ["b2", "b1", "b0", "b9"] and bs[-1]["score"] is None and bs[-1]["rank"] is None
    assert bs[0]["score"] == 93.8 and bs[2]["score"] == 0.0   # 50일선 위 비율은 b1·b2 동점(백분위 0.75)
    assert bs[0]["top20"] == 2 and bs[0]["top20_names"] == ["S21", "S22"]
    assert [l["name"] for l in bs[0]["leaders"]] == ["S24", "S23", "S22"]       # RS 높은 순
    unk = ld.rank_baskets([ld.basket_stats(_b(i), stats, rs, {}) for i in range(3)])
    assert all(b["top20"] is None and b["parts"]["top20"] is None for b in unk)
    assert unk[1]["score"] == 58.3        # (0.5+0.5+0.75)/3 — 모르는 top20을 섞으면 56.2가 된다


def test_lead_streaks_and_verdict():
    h = {"2026-11-25": {"lead_ids": ["a"]}, "2026-11-26": {"lead_ids": ["a", "b"]}}
    assert ld.lead_streaks(h, "2026-11-27", ["a", "b", "c"]) == {"a": 3, "b": 2, "c": 1}
    up, dn = {"above50": True}, {"above50": False}
    assert ld.market_verdict([up, up]).startswith("공격") and ld.market_verdict([up, dn]).startswith("조심")
    assert ld.market_verdict([dn, dn]).startswith("쉬기") and ld.market_verdict([None, None]).startswith("지수")


def test_fixture_real():
    s = FX
    assert s["day"] == "2026-11-27" and len(s["baskets"]) == 18 and s["n_ok"] == 558 and s["n_tickers"] == 567
    assert [b["name"] for b in s["baskets"][:3]] == ["로봇", "화장품", "보안"] and s["verdict"].startswith("쉬기")
    for b in s["baskets"]:
        ps = [v for v in b["parts"].values() if v is not None]
        assert abs(b["score"] - sum(ps) / len(ps)) < 0.6 and b["top20"] is None
    assert s["lead_ids"] == [b["id"] for b in s["baskets"][:5]]


def test_scheduler_gate(monkeypatch, tmp_path):
    built = []
    monkeypatch.setattr(app, "_leaders_load", lambda: {})
    monkeypatch.setattr(app, "_leaders_build_blocking", lambda d: built.append(d) or "ok")
    w = app._lp_watch_mod()
    monkeypatch.setattr(w, "confirmed_through", lambda m, iso: "2026-11-30")
    monkeypatch.setattr(app, "is_trading_day", lambda m, d: True)
    today = app.datetime.now(app.KST).strftime("%Y-%m-%d")
    monkeypatch.setattr(w, "confirmed_through", lambda m, iso: today)
    monkeypatch.setattr(app, "_turnover_rank_load", lambda: {})
    asyncio.run(app._maybe_build_leaders())
    assert built == []                                                          # 오늘 판은 거래대금 순위 기록 뒤
    monkeypatch.setattr(app, "_turnover_rank_load", lambda: {today: []})
    asyncio.run(app._maybe_build_leaders())
    assert built == [today]
    monkeypatch.setattr(w, "confirmed_through", lambda m, iso: "2026-11-29")      # 일요일 → 직전 거래일
    monkeypatch.setattr(app, "is_trading_day", lambda m, d: d == "2026-11-27")
    asyncio.run(app._maybe_build_leaders())
    assert built[-1] == "2026-11-27"


def test_routes_links_and_scheduler_call():
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_build_leaders()") == 1 and '"/api/leaders",' in src
    assert "/api/leaders" in app._BOT_READ_EXACT_PATHS
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/api/leaders", "/leaders"} <= paths
    idx = open(os.path.join(ROOT, "static", "index.html"), encoding="utf-8").read()
    assert "tabs + menuLink" in idx and open(os.path.join(ROOT, "static", "hub.html"), encoding="utf-8").read().count('href="/market#leaders"') >= 1   # v5.407 · v5.460 시장 한 화면의 탭으로
    # v5.410: 페이지마다 따로 달던 링크 줄 → 공통 아래 탭(ui.js) + 홈 아이콘. 주도 섹터는 홈 아이콘에서 연다.


def test_api_latest(monkeypatch):
    monkeypatch.setattr(app, "_leaders_load", lambda: {"2026-11-26": {"day": "2026-11-26"}, "2026-11-27": FX})
    r = json.loads(asyncio.run(app.leaders_api()).body)
    assert r["snapshot"]["day"] == "2026-11-27" and r["days"] == ["2026-11-26", "2026-11-27"]
    assert json.loads(asyncio.run(app.leaders_api(day="2026-11-26")).body)["snapshot"]["day"] == "2026-11-26"
    monkeypatch.setattr(app, "_leaders_load", lambda: {})
    assert json.loads(asyncio.run(app.leaders_api()).body)["snapshot"] is None


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_page_render_real():
    src = open(os.path.join(ROOT, "static", "leaders.html"), encoding="utf-8").read()
    js = ("const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'})[c]);"
          + "let FLOW={};" + "".join(_fn(src, n) for n in ("fmtPct", "eok", "flowStocks", "flowCell", "trackLine", "surgeHTML", "tv", "marketHTML", "leaderText", "basketRows", "boardHTML"))
          + f"const s={json.dumps(FX, ensure_ascii=False)};console.log(JSON.stringify(boardHTML(s)))")
    h = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert h.count("주도 1일째") == 5 and h.count('class="b lead"') == 5 and h.count('class="b"') == 13
    assert "거래대금 순위 기록이 없어서" in h and "RS가 없어" in h and 'verdict no' in h
    assert h.index("로봇") < h.index("화장품") < h.index("원전") and "50일선 아래" in h
    # v5.465 섹터마다 카드 한 장(9칸 표가 잘려서) — 섹터 18개 = 통계 줄 18 · 수급/대장 줄 36 · 펼침 표 18, 옛 9칸 표 머리는 없다
    assert h.count('<div class="st">') == 18 and h.count('<div class="rw">') == 36 and h.count('<th>종목</th>') == 18 and "② 섹터</th>" not in h
    assert h.count('<span>5일 <b>') == 18 and h.count("onclick=\"tog('m") == 18 and h.count(' scroll" hidden>') == 18


SABOTAGE = """
1. leaders.py ret20 c.iloc[-21] → c.iloc[-20]
2. top20_streaks 끊김 무시(break 제거)
3. basket_stats top20 미기록일 None → 0
4. rank_baskets 정렬 뒤집기(-score → score)
5. leaders 정렬 RS 무시
6. _maybe_build_leaders 오늘 거래대금 기록 대기 제거
7. 스케줄러 호출 제거
8. 화면 '주도 N일째' 배지 제거
"""


def test_lead_prev_real_software(monkeypatch):
    """v5.517 — 운영 기록 그대로(소프트웨어 12-11~18 주도 6일, 21~23 밖, 24 복귀) + 저장된 판은 안 바뀐다."""
    on = {"2026-12-11", "2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18", "2026-12-24"}
    h = {d: {"lead_ids": ["sec"] + (["soft"] if d in on else [])} for d in sorted(on | {"2026-12-10", "2026-12-21", "2026-12-22", "2026-12-23"})}
    assert ld.lead_prev(h, "2026-12-24", "soft") == {"days": 6, "rest": 3, "last": "2026-12-18"}
    assert ld.lead_prev({**h, "2026-12-28": {"lead_ids": ["soft"]}}, "2026-12-28", "soft") == {"days": 6, "rest": 3, "last": "2026-12-18"}   # 2일째에도 유지
    assert ld.lead_prev(h, "2026-12-24", "sec") is None and ld.lead_prev(h, "2026-12-11", "soft") is None and ld.lead_prev({}, "2026-12-11", "x") is None
    import app
    for d in h:
        h[d].update(day=d, baskets=[{"id": "soft", "rank": 1}, {"id": "sec", "rank": 2}, {"id": "etc", "rank": 9}])
    monkeypatch.setattr(app, "_leaders_load", lambda: h)
    r = json.loads(asyncio.run(app.leaders_api()).body)["snapshot"]["baskets"]
    assert [b["lead_prev"] and b["lead_prev"]["days"] for b in r] == [6, None, None] and "lead_prev" not in h["2026-12-24"]["baskets"][0]
