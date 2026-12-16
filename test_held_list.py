"""v5.462 직접 넣는 보유 종목 — 사용자 2026-12-16 "아니 내가 보유하고잇는 종목 추가어디서해" → "응".
보유 목록 = 토스 동기화 + 저점 매매 기록 + held_manual.json. 사보타주(PYTHONDONTWRITEBYTECODE=1, FAIL 확인 후 원복)."""
import asyncio
import json

import pytest

import app


class _Req:
    def __init__(self, body):
        self._b = body

    async def json(self):
        return self._b


def _call(fn, body=None):
    r = asyncio.run(fn(_Req(body)) if body is not None else fn())
    return r.status_code, json.loads(r.body)


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "HELD_MANUAL_PATH", str(tmp_path / "held_manual.json"))
    monkeypatch.setattr(app, "LP_TRADES_PATH", str(tmp_path / "lp_trades.json"))
    monkeypatch.setattr(app, "WATCH_LIST_PATH", str(tmp_path / "watch_list.json"))
    monkeypatch.setattr(app, "_load_positions_raw", lambda: {"positions": [{"ticker": "005930", "name": "삼성전자", "market": "KR", "avg_price": 70000}]})
    monkeypatch.setattr(app, "_watch_kr_name", lambda tk: {"443670": "에스피소프트"}.get(tk))
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [])
    (tmp_path / "lp_trades.json").write_text(json.dumps([{"code": "060720.KQ", "name": "KH바텍", "buyPrice": "15000", "mkt": "KR"},
                                                         {"code": "047560.KQ", "name": "이스트소프트", "buyPrice": "9000", "sellDate": "2026-12-01"}]), encoding="utf-8")
    return tmp_path


def test_upsert_merge_remove(paths):
    st, j = _call(app.held_list_upsert, {"ticker": "443670.KQ", "avg_price": 7200})
    assert st == 200 and j["created"] and j["item"] == {"ticker": "443670", "name": "에스피소프트", "avg_price": 7200.0, "added": j["item"]["added"]}
    st, j = _call(app.held_list_upsert, {"ticker": "443670", "avg_price": "7500"})
    assert st == 200 and not j["created"] and j["item"]["avg_price"] == 7500.0 and j["count"] == 1      # 같은 종목은 한 줄 — 매수가만 바뀐다
    _call(app.held_list_upsert, {"ticker": "PLTR", "name": "팔란티어"})
    _call(app.held_list_upsert, {"ticker": "005930"})                                                    # 토스에도 있는 종목
    st, j = _call(app.held_list_get)
    by = {x["code"]: x for x in j["items"]}
    assert st == 200 and set(by) == {"005930", "060720.KQ", "443670", "PLTR"} and j["n_manual"] == 3     # 판 저점 기록(이스트소프트)은 보유가 아니다
    assert by["005930"]["sources"] == ["토스", "직접"] and by["005930"]["avg_price"] == 70000 and by["005930"]["manual"]
    assert by["060720.KQ"]["sources"] == ["저점 기록"] and not by["060720.KQ"]["manual"]
    assert by["443670"] == {"code": "443670", "name": "에스피소프트", "mkt": "KR", "avg_price": 7500.0, "sources": ["직접"], "manual": True}
    assert by["PLTR"]["mkt"] == "US" and by["PLTR"]["avg_price"] is None
    assert app._qb_mine() == {"005930", "060720", "443670", "PLTR"}                                      # ⭐ 내 종목에 보유 전체
    st, j = _call(app.held_list_remove, {"ticker": "443670"})
    assert st == 200 and j["count"] == 2
    st, j = _call(app.held_list_remove, {"ticker": "060720"})                                            # 저점 기록에서 온 종목은 여기서 못 지운다
    assert st == 404 and j["code"] == "not_found"
    assert "443670" not in app._qb_mine() and "060720" in app._qb_mine()


def test_bad_input(paths):
    for body in ({"ticker": ""}, {"ticker": "한글"}, {"ticker": "443670", "avg_price": "abc"}, {"ticker": "443670", "avg_price": 0}, {"ticker": "443670", "avg_price": -5}):
        assert _call(app.held_list_upsert, body)[0] == 400, body
    assert _call(app.held_list_get)[1]["n_manual"] == 0                                                  # 거부된 입력은 아무것도 안 남긴다


def test_held_floor_targets_include_manual(paths, monkeypatch):
    _call(app.held_list_upsert, {"ticker": "443670"})
    import naver_kr
    monkeypatch.setattr(naver_kr, "fetch_basic", lambda c: {"suffix": ".KQ", "name": "x"} if c in ("443670", "060720") else {"suffix": ".KS", "name": "x"})
    targets = {}
    app._lp_floor_add_held(targets)
    assert "443670.KQ" in targets and targets["443670.KQ"]["sources"] == ["보유"]                        # 직접 넣은 종목도 바닥선 추적 대상


def test_auth_paths():
    assert app._is_bot_read_path("GET", "/api/held-list")
    for p in ("/api/held-list/upsert", "/api/held-list/remove"):
        assert app._is_token_writable_path("POST", p) and not app._is_token_writable_path("GET", p)
    assert not app._is_token_writable_path("POST", "/api/held-list")                                     # 배열 전체 저장 경로 없음
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/api/held-list", "/api/held-list/upsert", "/api/held-list/remove"} <= paths
    assert app.VERSION >= "v5.462"
