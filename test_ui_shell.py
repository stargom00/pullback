"""v5.410 화면 정리 — 관찰 종목 한 목록(/api/watch-list) · 공통 아래 탭(ui.js) · 종목 페이지 한눈 요약.

사용자 2026-12-03 "간결하고 한눈에 보기쉽게 … 아이폰 화면처럼 … 서로 연결" → 설계 확인 "좋아 해봐. 한꺼번에 다 바꿔."
사보타주(PYTHONDONTWRITEBYTECODE=1, FAIL 확인 후 원복) — SABOTAGE.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess

import pytest

import app

ROOT = os.path.dirname(os.path.abspath(__file__))


class _Req:
    def __init__(self, body):
        self._b = body

    async def json(self):
        return self._b


def _call(fn, body=None):
    r = asyncio.run(fn(_Req(body)) if body is not None else fn())
    return r.status_code, json.loads(r.body)


@pytest.fixture
def wl(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "WATCH_LIST_PATH", str(tmp_path / "watch_list.json"))
    return tmp_path


def test_watch_list_upsert_memo_remove(wl):
    assert _call(app.watch_list_get) == (200, {"ok": True, "items": []})
    c, j = _call(app.watch_list_upsert, {"ticker": "195990.KQ", "name": "에이비프로바이오", "memo": "20일선", "price_at_add": "1234"})
    assert c == 200 and j["created"] and j["item"]["ticker"] == "195990" and j["item"]["price_at_add"] == 1234.0
    c, j = _call(app.watch_list_upsert, {"ticker": "195990", "memo": "  60일선 눌림 "})
    assert not j["created"] and j["item"]["memo"] == "60일선 눌림" and j["item"]["name"] == "에이비프로바이오" and j["count"] == 1
    c, j = _call(app.watch_list_upsert, {"ticker": "195990", "name": "에이비"})     # memo 키 없으면 메모 그대로
    assert j["item"]["memo"] == "60일선 눌림"
    _call(app.watch_list_upsert, {"ticker": "nvda", "name": "엔비디아"})
    assert [x["ticker"] for x in _call(app.watch_list_get)[1]["items"]] == ["195990", "NVDA"]
    assert _call(app.watch_list_remove, {"ticker": "195990.KQ"})[1]["count"] == 1
    assert _call(app.watch_list_remove, {"ticker": "195990"})[0] == 404


def test_watch_list_rejects_bad_ticker(wl):
    for bad in ("", "삼성전자", "12345", "../x"):
        assert _call(app.watch_list_upsert, {"ticker": bad})[0] == 400, bad


def test_watch_list_auth_paths():
    assert "/api/watch-list" in app._BOT_READ_EXACT_PATHS
    assert app._is_bot_read_path("GET", "/api/watch-list")
    for p in ("/api/watch-list/upsert", "/api/watch-list/remove"):
        assert app._is_token_writable_path("POST", p)
        assert not app._is_token_writable_path("GET", p)
    assert not app._is_token_writable_path("POST", "/api/watch-list")      # 배열 전체 저장 경로 없음
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/api/watch-list", "/api/watch-list/upsert", "/api/watch-list/remove", "/hub"} <= paths


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_ui_krcode():
    src = open(os.path.join(ROOT, "static", "ui.js"), encoding="utf-8").read()
    js = _fn(src, "krCode") + "console.log(JSON.stringify(" + json.dumps([
        "https://www.tradingview.com/chart/?symbol=KRX:277810", "https://www.tradingview.com/chart/?symbol=KRX%3A0013v0",
        "https://www.tradingview.com/chart/?symbol=NVDA", "/company?q=277810"]) + ".map(krCode)))"
    out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert out == ["277810", "0013V0", None, None]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_company_summary_status_and_actions():
    src = open(os.path.join(ROOT, "static", "company.html"), encoding="utf-8").read()
    pre = ("const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'})[c]);"
           + "".join(_fn(src, n) for n in ("fmtPct", "fmtNum", "per", "srShort", "statusOf", "zoneShort", "earnShort", "leadRank", "summaryHTML")))
    ev = lambda **k: {"date": "2026-12-01", "kind": "돌파", "lo": 1, "hi": 2, "ref_date": "2026-11-01", "ratio": 0.3, "vol_ok": False,
                      "days_ago": 2, "holding": True, **k}
    sr = {"events": [ev()], "inside": [], "resistance": [{"lo": 631000, "hi": 638000, "dist_pct": 13.1}],
          "support": [{"lo": 473000, "hi": 549000, "dist_pct": -1.6}]}
    j = {"name": "레인보우로보틱스", "code": "277810", "ticker": "277810.KQ", "price": {"close": 558000, "sr": sr},
         "risks": [{"ok": False}, {"ok": True}], "industry": {"name": "기계", "chg": 1.2}, "earnings": {}}
    snap = {"baskets": [{"name": "로봇", "rank": 1, "rows": [{"ticker": "277810.KQ"}]}, {"name": "x", "rank": 2, "rows": []}]}
    cases = [j, {**j, "price": {**j["price"], "sr": {**sr, "events": [ev(vol_ok=True)]}}},
             {**j, "price": {**j["price"], "sr": {**sr, "events": [ev(kind="이탈", days_ago=0)]}}},
             {**j, "price": {**j["price"], "sr": {**sr, "events": []}}}]
    js = pre + f"const S={json.dumps(snap)};console.log(JSON.stringify({json.dumps(cases)}.map(x=>[statusOf(x),summaryHTML(x,leadRank(S,x.code))])))"
    out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert out[0][0] == {"cls": "warn", "text": "돌파 2일 전 · 거래량 약함 · 유지 중"}
    assert out[1][0] == {"cls": "up", "text": "돌파 2일 전 · 거래량 충분 · 유지 중"}
    assert out[2][0] == {"cls": "dn", "text": "이탈 오늘 · 거래량 약함 · 며칠 더 봐야 함"}
    assert out[3][0]["text"] == "최근 5일 돌파·이탈 없음"
    h = out[0][1]
    assert "631,000~638,000" in h and "(+13%)" in h and "473,000~549,000" in h and "(-2%)" in h
    assert "로봇 · 주도 1위/2" in h and '<span class="dn">1개</span>' in h
    assert "/track?add=277810&name=" in h and "&add=277810.KQ" in h and 'id="wbtn"' in h


SABOTAGE = """
1. upsert에서 .KS/.KQ 접미사 정규화 제거         → test_watch_list_upsert_memo_remove FAIL
2. memo 키 없어도 메모를 비움                     → test_watch_list_upsert_memo_remove FAIL
3. remove/upsert를 토큰 쓰기 집합에서 뺌          → test_watch_list_auth_paths FAIL
4. krCode 정규식에서 %3A 제거                     → test_ui_krcode FAIL
5. statusOf 돌파 up 조건에서 vol_ok 빼기          → test_company_summary_status_and_actions FAIL
"""
