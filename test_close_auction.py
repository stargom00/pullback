"""v5.448 장 마감 동시호가 — close_auction.py + naver_kr.fetch_market_snapshot + 서버 루프 한 번 + auction.html 순수 함수(node).
실데이터 형태: test_fixtures/naver_marketvalue_rows_20261215.json.gz(naver marketValue 원본 줄 — 2026-12-15 장중에 받음)."""
import gzip
import json
import os
import shutil
import subprocess
from datetime import datetime

import pytest

import close_auction as ca

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "naver_marketvalue_rows_20261215.json.gz"), "rt", encoding="utf-8"))
DAY = "2026-12-15"


def _snap(monkeypatch, rows=None):
    import naver_kr
    monkeypatch.setattr(naver_kr, "fetch_market_pages", lambda *a, **k: ([tuple(x) for x in (rows or RAW)], {"total": len(rows or RAW), "failed_pages": 0}))
    return naver_kr.fetch_market_snapshot()


def test_snapshot_parses_real_rows(monkeypatch):
    snap, st = _snap(monkeypatch)
    raw = {s["itemCode"]: (m, s) for m, s in RAW}
    assert "005930" in snap and st["rows"] == len(snap) >= 5
    m, s = raw["005930"]
    assert snap["005930"] == {"name": "삼성전자", "market": "KS", "px": float(s["closePriceRaw"]), "vol": int(s["accumulatedTradingVolumeRaw"]),
                              "value": int(s["accumulatedTradingValueRaw"]), "at": s["localTradedAt"]}
    assert ca.hms(snap["005930"]["at"]) == s["localTradedAt"][11:19] and len(ca.hms(snap["005930"]["at"])) == 8
    etf = [s["itemCode"] for _m, s in RAW if s.get("stockEndType") != "stock"]
    assert etf and not set(etf) & set(snap)                                   # ETF·ETN은 뺀다(픽스처에 실제로 들어 있다)
    assert snap["0091L0"]["market"] == "KQ"                                     # 알파벳이 섞인 코드도 그대로


def _world(n=300):
    """앞(15:25, 마지막 체결 15:19)·뒤(15:31) 스냅샷. 종목 i의 동시호가 = 거래량 100*(i+1), 가격은 짝수 종목 +1%·홀수 −1%."""
    pre, post = {}, {}
    for i in range(n):
        c = f"{i:06d}"
        px = 10000.0
        pre[c] = {"name": f"종목{i}", "market": "KS", "px": px, "vol": 100000, "value": int(100000 * px), "at": f"{DAY}T15:19:{i % 60:02d}+09:00"}
        px2 = px * (1.01 if i % 2 == 0 else 0.99)
        v = 100 * (i + 1)
        post[c] = {**pre[c], "px": px2, "vol": 100000 + v, "value": int(100000 * px + v * px2), "at": f"{DAY}T15:30:0{i % 10}+09:00"}
    return pre, post


def test_auction_diff_and_gates():
    pre, post = _world()
    assert ca.pre_ok(pre, DAY) == (True, 1.0, 300) and ca.post_ready(pre, post, DAY) == (True, 1.0)
    a = ca.auction(pre, post, DAY)
    assert len(a) == 300 and a["000009"] == [round(1000 * 9900 / 1e6, 1), 1000, 10000.0, 9900.0, round((100000 * 10000 + 1000 * 9900) / 1e6, 1)]
    # 체결이 없던 종목(뒤 스냅샷 마지막 체결이 15:30 전) · 거래량이 안 늘어난 종목 · 앞에 없던 종목은 뺀다
    post["000001"]["at"] = f"{DAY}T15:19:30+09:00"
    post["000002"]["vol"] = pre["000002"]["vol"]
    post["999999"] = dict(post["000003"])
    post["000004"]["at"] = "2026-12-14T15:30:01+09:00"                           # 어제 체결
    a = ca.auction(pre, post, DAY)
    assert not {"000001", "000002", "999999", "000004"} & set(a) and len(a) == 297
    # 접수 중이 아닌 날(15:20 뒤에도 정규 체결) — 앞 스냅샷 거름
    late = {c: {**r, "at": f"{DAY}T15:25:10+09:00"} for c, r in pre.items()}
    assert ca.pre_ok(late, DAY)[0] is False
    assert ca.pre_ok({c: r for c, r in list(pre.items())[:50]}, DAY)[0] is False     # 종목이 너무 적으면 판단 안 함
    # 뒤 스냅샷이 아직 체결 전(전부 15:19) → 준비 안 됨
    assert ca.post_ready(pre, pre, DAY) == (False, 0.0)
    assert ca.PRE_FROM < ca.PRE_TO < ca.AUCTION_FROM < ca.POST_FROM < ca.POST_TO < "15:40:00"


def test_board_baseline_and_burst():
    names = {"A": {"name": "가", "market": "KS"}, "B": {"name": "나", "market": "KQ"}, "C": {"name": "다", "market": "KQ"}}
    row = lambda v, pre=100.0, px=101.0, dayv=100000.0: [v, 10, pre, px, dayv]
    days = {"2026-12-10": {"A": row(1000), "B": row(2000)}, "2026-12-11": {"A": row(1200), "B": row(2000)},
            "2026-12-12": {"A": row(800)}, "2026-12-15": {"A": row(5000), "B": row(2500, 100.0, 99.0), "C": row(3000), "D": row(999)}}
    b = ca.board(days, names)
    assert b["day"] == "2026-12-15" and b["base_days"] == 3 and b["n_all"] == 4
    r = {x["code"]: x for x in b["rows"]}
    assert set(r) == {"A", "B", "C"}                                             # 10억 미만(D)은 목록에서 뺀다
    assert r["A"]["base_mil"] == 1000 and r["A"]["mult"] == 5.0 and r["A"]["burst"] is True and r["A"]["dir_pct"] == 1.0 and r["A"]["share_pct"] == 5.0
    assert r["B"]["base_mil"] == 2000 and r["B"]["mult"] == 1.2 and r["B"]["burst"] is False and r["B"]["dir_pct"] == -1.0   # 12-12엔 기록 없음 = 0 → 가운데 값 2000
    assert r["C"]["base_mil"] == 0 and r["C"]["mult"] is None and r["C"]["burst"] is False                                   # 평소가 0이면 배수 없음
    assert [x["code"] for x in b["rows"]] == ["A", "B", "C"]                      # 배수 큰 순, 배수 없는 건 뒤
    # 기록일이 모자라면 배수 없이 비중 순
    few = {k: days[k] for k in ("2026-12-12", "2026-12-15")}
    few["2026-12-15"] = {"A": row(5000, dayv=100000.0), "C": row(3000, dayv=6000.0)}
    b2 = ca.board(few, names)
    assert b2["base_days"] == 1 and all(x["mult"] is None for x in b2["rows"]) and [x["code"] for x in b2["rows"]] == ["C", "A"]
    assert ca.board({}, names) == {"day": None, "rows": [], "base_days": 0}
    assert ca.board(days, names, "2026-12-11")["day"] == "2026-12-11" and ca.board(days, names, "없는날")["day"] == "2026-12-15"
    many = {f"2026-11-{d:02d}": {} for d in range(1, 29)}
    assert len(ca.trim(many)) == ca.KEEP_DAYS and max(ca.trim(many)) == "2026-11-28"


def test_server_tick_records_once(monkeypatch, tmp_path):
    import app
    import naver_kr
    monkeypatch.setattr(app, "CLOSE_AUCTION_PATH", str(tmp_path / "ca.json"))
    monkeypatch.setattr(app, "CLOSE_AUCTION_PRE_PATH", str(tmp_path / "pre.json"))
    monkeypatch.setattr(app, "_close_auction_state", {"day": None, "pre_at": None, "status": "대기", "detail": ""})
    monkeypatch.setattr(app, "is_trading_day", lambda m, d=None: True)
    pre, post = _world(1200)
    calls = []
    cur = {"snap": pre}
    monkeypatch.setattr(naver_kr, "fetch_market_snapshot", lambda *a, **k: (calls.append(1) or cur["snap"], {"failed_pages": 0}))
    at = lambda hms: datetime.fromisoformat(f"{DAY}T{hms}+09:00")
    assert app._close_auction_tick_blocking(at("12:00:00")) == "" and app._close_auction_tick_blocking(at("15:20:10")) == "" and not calls   # 창 밖
    assert app._close_auction_tick_blocking(at("15:25:00")).startswith("앞 스냅샷 15:25:00")
    assert app._close_auction_tick_blocking(at("15:30:40")).startswith("동시호가 체결 반영 비율")                                              # 아직 체결 전 스냅샷
    cur["snap"] = post
    msg = app._close_auction_tick_blocking(at("15:31:30"))
    assert msg.startswith(f"기록 {DAY}") and "1200종목" in msg
    n = len(calls)
    assert app._close_auction_tick_blocking(at("15:32:30")) == "" and len(calls) == n                                                        # 한 번 기록하면 다시 안 받는다
    data = app._close_auction_load()
    assert len(data["days"][DAY]) == 1200 and data["names"]["000007"] == {"name": "종목7", "market": "KS"}
    assert app._close_auction_tick_blocking(at("15:45:00")) == ""
    # 앞 스냅샷이 없는 날(서버가 15:20~15:30에 꺼져 있었음) → 기록하지 않고 사유를 남긴다
    os.remove(str(tmp_path / "pre.json")); os.remove(str(tmp_path / "ca.json"))
    assert "못 찍음" in app._close_auction_tick_blocking(at("15:31:30")) and not os.path.exists(str(tmp_path / "ca.json"))
    # 페이지 실패는 기록하지 않는다
    monkeypatch.setattr(naver_kr, "fetch_market_snapshot", lambda *a, **k: (pre, {"failed_pages": 2}))
    assert "실패" in app._close_auction_tick_blocking(at("15:26:00")) and not os.path.exists(str(tmp_path / "pre.json"))
    # 휴장일
    monkeypatch.setattr(app, "is_trading_day", lambda m, d=None: False)
    assert app._close_auction_tick_blocking(at("15:26:00")) == ""


def test_api_and_page(monkeypatch, tmp_path):
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "CLOSE_AUCTION_PATH", str(tmp_path / "ca.json"))
    from fastapi.testclient import TestClient
    c = TestClient(app.app)
    j = c.get("/api/close-auction").json()
    assert j["ok"] and j["day"] is None and j["rows"] == [] and j["rule"]["burst_x"] == ca.BURST_X
    pre, post = _world(300)
    json.dump({"days": {DAY: ca.auction(pre, post, DAY)}, "names": {c_: {"name": r["name"], "market": r["market"]} for c_, r in post.items()}},
              open(str(tmp_path / "ca.json"), "w", encoding="utf-8"), ensure_ascii=False)
    j = c.get("/api/close-auction?min_mil=2").json()
    assert j["day"] == DAY and j["n_all"] == 300 and len(j["rows"]) == sum(1 for i in range(300) if round(100 * (i + 1) * (10100 if i % 2 == 0 else 9900) / 1e6, 1) >= 2)
    assert "/api/close-auction" in app._BOT_READ_EXACT_PATHS and "/auction" in {getattr(r, "path", None) for r in app.app.routes}
    src = open(os.path.join(HERE, "static", "auction.html"), encoding="utf-8").read()
    assert src.count('<script src="/static/ui.js?v=') == 1 and 'href="/auction"' in open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()
    a = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert a.count("asyncio.create_task(_close_auction_loop())") == 1


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "auction.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js():
    assert _node("[eok(1000), eok(298350), eok(55.5), eok(null)]") == ["10.0억", "2,984억", "0.6억", "-"]
    assert _node("[dirText(0.4), dirText(-0.4), dirText(0)]") == ["▲ +0.40%", "▼ -0.40%", "– 0.00%"]
    rows = "[{c:1,dir_pct:1},{c:2,dir_pct:-1},{c:3,dir_pct:0}]"
    assert [[r["c"] for r in x] for x in _node(f"[pickRows({rows},'all'), pickRows({rows},'up'), pickRows({rows},'dn')]")] == [[1, 2, 3], [1], [2]]
    rule = "{min_base_days:3}"
    assert "아직 기록이 없어" in _node(f"subText({{day:null, state:{{status:'대기', detail:''}}, rule:{rule}}})")
    assert "비중 순" in _node(f"subText({{day:'2026-12-15', n_all:2000, rows:[1,2], base_days:1, rule:{rule}}})")
    assert "앞선 5거래일" in _node(f"subText({{day:'2026-12-15', n_all:2000, rows:[1,2], base_days:5, rule:{rule}}})")
