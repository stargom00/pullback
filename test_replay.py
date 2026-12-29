"""v5.417 1분봉 매매 훈련 — minute_bank(순수) · /replay JS 순수 함수(node 실행) · 서버 수집·목록·기록 경로.

실데이터 = test_fixtures/kumbi_20261006_minutes.json.gz(naver 분봉 원형 그대로, 꿈비 2026-10-06 — 체결 없는 분이 빠진 실제 모양)."""
import gzip
import json
import os
import re
import shutil
import subprocess

import pytest

import minute_bank as mb

HERE = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "kumbi_20261006_minutes.json.gz"), "rt"))
RAW = FX["minutes"]["2026-10-06"]
DAY = "2026-10-06"


# ── minute_bank ─────────────────────────────────────────────
def test_compact_real_bars():
    b = mb.compact(RAW, DAY)
    assert len(b) == len(RAW) == 203
    assert b[0] == ["0900", 1970.0, 1970.0, 1970.0, 1970.0, 2]
    assert [x[0] for x in b] == sorted(x[0] for x in b)
    assert all(x[3] <= min(x[1], x[4]) and x[2] >= max(x[1], x[4]) for x in b)
    assert sum(x[5] for x in b) == 33606                 # 분봉 거래량은 1분치(누적 아님) — 합이 그날 거래량
    assert mb.compact(RAW, "2026-10-07") == []           # 다른 날짜 봉은 버린다


def test_session_split():
    b = mb.compact(RAW, DAY)
    reg, allb = mb.session(b), mb.session(b, after=True)
    assert reg[-1][0] == "1530" and allb[-1][0] == "1929" and len(allb) > len(reg)
    assert "1520" not in [x[0] for x in reg]             # 단일가 구간(15:20~15:30)은 봉이 없다 — 실제 모양


def test_pick_top_then_limit_up():
    top = [{"rank": 1, "code": "A1", "ticker": "A1.KQ", "name": "가", "chg_pct": 30.0, "value_mil": 9},
           {"rank": 2, "code": "B2", "ticker": "B2.KS", "name": "나", "chg_pct": 3.0, "value_mil": 8}]
    rows = [{"code": "C3", "ticker": "C3.KQ", "name": "다", "chg_pct": 29.9, "value_mil": 1, "is_stock": True, "date": DAY},
            {"code": "A1", "ticker": "A1.KQ", "name": "가", "chg_pct": 30.0, "value_mil": 9, "is_stock": True, "date": DAY},
            {"code": "E5", "ticker": "E5.KQ", "name": "ETF", "chg_pct": 30.0, "value_mil": 5, "is_stock": False, "date": DAY},
            {"code": "D4", "ticker": "D4.KQ", "name": "라", "chg_pct": 12.0, "value_mil": 3, "is_stock": True, "date": DAY}]
    p = mb.pick(top, rows, DAY)
    assert [x["code"] for x in p] == ["A1", "B2", "C3"]
    assert p[0]["why"] == "거래대금 1위 · 상한가" and p[2]["why"] == "상한가"


def test_tags_on_real_and_synthetic():
    b = mb.compact(RAW, DAY)
    assert mb.tags(b, 1969.0) == []                      # 꿈비 10-06: +0.x% 시작 · 큰 변동 없음
    up = [["0900", 1050, 1300, 1040, 1290, 1], ["1530", 1290, 1300, 1200, 1300, 1]]
    assert mb.tags(up, 1000) == ["갭상승", "상한가 마감"]
    fade = [["0900", 1000, 1300, 990, 1100, 1], ["1530", 1100, 1110, 1080, 1100, 1]]
    assert mb.tags(fade, 1000) == ["상한가 터치 후 이탈", "고점 대비 −10% 밀림"]
    assert mb.tags([], 1000) == [] and mb.tags(up, None) == []


def test_summary_has_no_answer_fields():
    s = mb.summary(DAY, {"code": "407400", "name": "꿈비", "why": "x"}, mb.compact(RAW, DAY), [["2026-10-02", 1, 1, 1, 1969.0, 1]])
    assert s["prev_close"] == 1969.0 and s["n_regular"] > 0
    assert not ({"close", "high", "low", "chg_pct"} & set(s))     # 블라인드 — 목록엔 결과 값이 없다


# ── JS 순수 함수(node) ───────────────────────────────────────
def _js_block():
    src = open(os.path.join(HERE, "static", "replay.html"), encoding="utf-8").read()
    a = src.index("// ── 순수 함수(")
    b = src.index("// ── 순수 함수 끝")
    return src[a:b]


def _node(expr: str):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    code = _js_block() + "\nconsole.log(JSON.stringify(" + expr + "));"
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_tick_size_and_limits():
    assert _node("[1999,2000,4999,5000,19990,20000,49950,50000,199900,200000,500000].map(tickSize)") == \
        [1, 5, 5, 10, 10, 50, 50, 100, 100, 500, 1000]
    assert _node("[limitUp(10000), limitUp(1969), limitDn(1969), limitUp(13280)]") == [13000, 2555, 1379, 17260]


def test_tick_path_hits_ohlc_on_real_bars():
    bars = [x for x in mb.compact(RAW, DAY) if x[2] > x[3]][:40]
    res = _node(f"""(()=>{{const bars={json.dumps(bars)};const out=[];
      for(const n of [4,5,12,60]) for(const b of bars){{const p=tickPath(b[1],b[2],b[3],b[4],n,seedOf(b[0]));
        out.push([p.length===n,p[0]===b[1],p[p.length-1]===b[4],Math.max(...p)===b[2],Math.min(...p)===b[3],p.every(v=>v>=b[3]&&v<=b[2]&&v%tickSize(v)===0)])}}
      return out}})()""")
    assert len(res) == 160 and all(all(r) for r in res)
    flat = _node("tickPath(1000,1000,1000,1000,7,1)")
    assert flat == [1000] * 7


def test_timeline_keeps_empty_minutes():
    b = mb.compact(RAW, DAY)
    tl = _node(f"timeline({json.dumps(b)}, false).map(x=>[x.t, !!x.bar])")
    assert tl[0] == ["0900", True] and tl[-1] == ["1530", True] and len(tl) == 391
    assert ["0901", False] in tl                          # 체결 없는 분도 시계는 흐른다
    assert sum(1 for t in tl if t[1]) == len(mb.session(b))
    tla = _node(f"timeline({json.dumps(b)}, true).map(x=>x.t)")
    assert tla[-1] == "1929"


def test_account_buy_sell_rules():
    r = _node("""(()=>{const a=newAcct(1000000);const lim={up:13000,dn:7000};
      const b1=buy(a,10000,0.5,lim,'09:01:00');
      const blk=buy(a,13000,1,lim,'09:02:00');
      const s1=sell(a,11000,0.5,lim,'09:03:00');
      const s2=sell(a,11000,1,lim,'09:04:00');
      const s3=sell(a,11000,1,lim,'09:05:00');
      return {b1:b1.tr,blk,s1:s1.tr,s2:s2.tr,s3,cash:a.cash,qty:a.qty,realized:a.realized,hold:holdPct(a,12000)}})()""")
    assert r["b1"]["px"] == 10010 and r["b1"]["qty"] == 49        # +1호가 · 현금 50% 안에서 수수료 포함
    assert r["blk"] == {"ok": False, "why": "상한가 — 매수 체결 안 됨"}
    assert r["s1"]["px"] == 10990 and r["s1"]["qty"] == 24 and r["s2"]["qty"] == 25 and r["qty"] == 0
    assert r["s3"]["ok"] is False
    assert r["cash"] > 1000000 and abs(r["realized"] - (r["s1"]["pnl"] + r["s2"]["pnl"])) <= 1
    assert round(r["hold"], 2) == round(((12000 - 10) * (1 - 0.00195) / (10010 * 1.00015) - 1) * 100, 2)


# ── 서버 수집·목록·기록 ──────────────────────────────────────
@pytest.fixture
def srv(monkeypatch, tmp_path):
    import pandas as pd
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "MINUTE_BANK_DIR", str(tmp_path / "mb"))
    monkeypatch.setattr(app, "MINUTE_BANK_INDEX", str(tmp_path / "mb" / "index.json"))
    monkeypatch.setattr(app, "REPLAY_LOG_PATH", str(tmp_path / "replay_log.json"))
    monkeypatch.setattr(app.time, "sleep", lambda s: None)
    lw = app._lp_watch_mod()
    calls = {"n": 0}

    def fake_min(code, day):
        calls["n"] += 1
        if code == "PFAIL1" and str(day) != DAY:              # 그날은 받히는데 전날 분봉 받기가 실패
            return None
        if code in ("407400", "PFAIL1"):                      # 어느 날이든 꿈비 10-06 분봉 모양을 그 날짜로(실데이터 형태 그대로)
            d = str(day).replace("-", "")
            return [{**b, "localDateTime": d + b["localDateTime"][8:]} for b in RAW]
        return {"FAIL01": None}.get(code, [])
    monkeypatch.setattr(lw, "fetch_minutes", fake_min)
    idx = pd.to_datetime(["2026-09-30", "2026-10-01", "2026-10-02", "2026-10-06"])
    df = pd.DataFrame({"Open": [1, 2, 3, 4], "High": [1, 2, 3, 4], "Low": [1, 2, 3, 4], "Close": [1950.0, 1960.0, 1969.0, 2000.0],
                       "Volume": [10, 10, 10, 10]}, index=idx)
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df)
    return app, calls


def test_collect_list_data_and_retry(srv):
    from fastapi.testclient import TestClient
    app, calls = srv
    picks = [{"code": "407400", "ticker": "407400.KQ", "name": "꿈비", "why": "거래대금 1위"},
             {"code": "GONE01", "ticker": "GONE01.KQ", "name": "옛날", "why": "x"},
             {"code": "FAIL01", "ticker": "FAIL01.KQ", "name": "실패", "why": "x"}]
    msg = app._minute_bank_collect_blocking(DAY, picks)
    assert "새로 1" in msg and "보존 밖 1" in msg and "실패 1" in msg
    c = TestClient(app.app)
    lst = c.get("/api/replay/list").json()
    assert lst["ok"] and lst["n"] == 1 and lst["days"][0]["done"] is False and lst["days"][0]["fail"] == 1
    it = lst["days"][0]["items"][0]
    assert it["prev_close"] == 1969.0                       # 그날(10-06) 일봉은 빼고 전날까지 — 미래 값 없음
    d = c.get(f"/api/replay/data/{DAY}/407400").json()
    assert d["ok"] and len(d["bars"]) == 203 and d["daily"][-1][0] == "2026-10-02"
    assert c.get("/api/replay/data/2026-10-06/../x").status_code in (400, 404)
    assert c.get("/api/replay/data/2026-10-06/999999").status_code == 404
    assert [p["day"] for p in d["prev"]] == ["2026-10-01", "2026-10-02"]      # 10-03·04 주말, 10-05 휴장(개천절 대체) 건너뜀
    assert all(p["bars"][0][0] == "0900" and p["bars"][-1][0] == "1530" for p in d["prev"])   # 정규장만
    n0 = calls["n"]
    app._minute_bank_collect_blocking(DAY, picks)            # 다시 돌면 실패한 것만 다시 받는다
    assert calls["n"] - n0 == 1


def test_log_post_append_only(srv):
    from fastapi.testclient import TestClient
    app, _ = srv
    c = TestClient(app.app)
    assert c.post("/api/replay/log", json={"day": DAY}).status_code == 400
    body = {"day": DAY, "code": "407400", "name": "꿈비", "trades": [{"side": "B"}], "pnl_pct": 1.2, "evil": "x"}
    assert c.post("/api/replay/log", json=body).json()["count"] == 1
    assert c.post("/api/replay/log", json=body).json()["count"] == 2
    items = c.get("/api/replay/log").json()["items"]
    assert len(items) == 2 and "evil" not in items[0] and items[0]["id"] != items[1]["id"]


def test_backfill_days_and_wiring():
    import app
    days = app._mb_backfill_days("2026-12-09", False)
    assert days == ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"]
    assert app._mb_backfill_days("2026-12-09", True)[-1] == "2026-12-09"
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_collect_minute_bank()") == 1
    hub = open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()
    assert '/drill /replay"' in hub
    assert re.search(r'<script src="/static/ui\.js\?v=[\d.]+" defer></script>', open(os.path.join(HERE, "static", "replay.html"), encoding="utf-8").read())


def test_no_direct_json_on_fetch():
    src = open(os.path.join(HERE, "static", "replay.html"), encoding="utf-8").read()
    assert src.count("(await fetch(") == 0 and src.count("getJ(") >= 5


# ── v5.418 규칙 훈련 ─────────────────────────────────────────
def _calm(n=40, p=1000.0):
    """잔잔한 앞부분(거래량 100) — 실데이터처럼 봉마다 다른 시각."""
    return [[f"{9 + (i // 60):02d}{i % 60:02d}", p, p + 2, p - 2, p + (1 if i % 2 else -1), 100] for i in range(n)]


def _t(i):
    return f"{9 + (i // 60):02d}{i % 60:02d}"


def test_detect_base_floor():
    b = _calm()
    b.append([_t(40), 1000, 1032, 999, 1030, 900])            # 기준봉: +3% 양봉 · 거래량 9배
    b += [[_t(41 + k), 1030 + k, 1045 + k, 1028 + k, 1040 + k, 200] for k in range(5)]   # 위로 감
    b += [[_t(46 + k), 1040 - 6 * k, 1041 - 6 * k, 1030 - 6 * k, 1034 - 6 * k, 150] for k in range(6)]  # 흘러내림
    assert mb.base_bars(b) == [40]
    hit = mb.find_base_floor(b)
    j = next(k for k in range(41, len(b)) if b[k][3] <= 1000 * 1.005)
    assert hit == [b[j][0]]
    # 위로 가지 않고 바로 발바닥이면 자리 아님(쫓아 내려가는 게 아니라 '갔다가 오는' 자리)
    b2 = _calm() + [[_t(40), 1000, 1032, 999, 1030, 900], [_t(41), 1029, 1029, 999, 1001, 200]]
    assert mb.find_base_floor(b2) == []


def test_detect_wick_exit():
    b = _calm()
    b.append([_t(40), 1000, 1040, 999, 1005, 800])            # 신고가 · 윗꼬리 35/41 · 거래량 8배
    assert mb.find_wick_exit(b) == [_t(40)]
    b[-1] = [_t(40), 1000, 1040, 999, 1035, 800]               # 꼬리 짧으면 아님
    assert mb.find_wick_exit(b) == []
    b[-1] = [_t(40), 1000, 1040, 999, 1005, 200]               # 거래량 2배면 아님
    assert mb.find_wick_exit(b) == []


def test_setups_real_flat_day_empty_and_in_summary():
    b = mb.compact(RAW, DAY)
    assert mb.setups(b) == {}                                    # 꿈비 10-06: 잔잔한 날 — 자리 없음
    s = mb.summary(DAY, {"code": "407400"}, b, [])
    assert s["setups"] == {} and s["detect_v"] == mb.DETECT_V


def test_rules_file_consistent():
    r = json.load(open(os.path.join(HERE, "static", "replay_rules.json"), encoding="utf-8"))["rules"]
    ids = [x["id"] for x in r]
    assert len(ids) == len(set(ids)) >= 5
    for x in r:
        assert x["detector"] is None or x["detector"] in mb.DETECTORS, x["id"]
        assert x["task"] and x["checks"] and x["points"] and x["source"]


def test_js_start_at_and_rule_rows():
    tl = [{"t": t} for t in ["0900", "0901", "0902", "0930", "0931"]]
    assert _node(f"[startAt({json.dumps(tl)}, '0931', 20), startAt({json.dumps(tl)}, '0905', 20), startAt({json.dumps(tl)}, null, 20)]") == [3, 0, 0]
    lst = [{"code": "A", "setups": {"base_floor": ["0931", "1010"]}}, {"code": "B", "setups": {}}, {"code": "C"}]
    r = _node(f"[ruleRows({{detector:'base_floor'}}, {json.dumps(lst)}).map(x=>[x.it.code,x.at]), ruleRows({{detector:null}}, {json.dumps(lst)}).length]")
    assert r == [[["A", "0931"], ["A", "1010"]], 3]


def test_list_refreshes_setups_and_log_keeps_rule(srv):
    from fastapi.testclient import TestClient
    app, _ = srv
    app._minute_bank_collect_blocking(DAY, [{"code": "407400", "ticker": "407400.KQ", "name": "꿈비", "why": "x"}])
    idx = app._mb_index_load()
    idx[DAY]["items"][0].pop("setups")
    idx[DAY]["items"][0]["detect_v"] = 0                         # 옛 정의로 저장된 항목
    app._mb_index_write(idx)
    c = TestClient(app.app)
    j = c.get("/api/replay/list").json()
    assert j["days"][0]["items"][0]["detect_v"] == mb.DETECT_V and j["lead"] == mb.LEAD
    assert app._mb_index_load()[DAY]["items"][0]["setups"] == {}  # 다시 찾아 저장됨
    body = {"day": DAY, "code": "407400", "trades": [], "rule": "base_floor", "setup_at": "0931", "checks": {"q": True}}
    c.post("/api/replay/log", json=body)
    it = c.get("/api/replay/log").json()["items"][-1]
    assert it["rule"] == "base_floor" and it["setup_at"] == "0931" and it["checks"] == {"q": True}


# ── v5.419 전날 1분봉 이어 붙이기 ─────────────────────────────
def test_fill_prev_for_old_files(srv):
    import gzip as _gz
    app, _ = srv
    app._minute_bank_collect_blocking(DAY, [{"code": "407400", "ticker": "407400.KQ", "name": "꿈비", "why": "x"}])
    path = app._mb_file(DAY, "407400")
    data = json.load(_gz.open(path, "rt"))
    data.pop("prev")                                          # v5.418까지 저장된 모양
    with _gz.open(path, "wt") as f:
        json.dump(data, f)
    app._mb_prev_checked["at"] = 0
    assert app._mb_prev_pending() is True
    assert app._mb_fill_prev_blocking() == "전날 분봉 채우기: 대상 1 · 채움 1 · 다음에 다시 0"
    assert len(json.load(_gz.open(path, "rt"))["prev"]) == 2
    app._mb_prev_checked["at"] = 0
    assert app._mb_prev_pending() is False


def test_js_pre_bars_and_prev_high_low():
    prev = [{"day": "2026-10-01", "bars": [["0900", 10, 12, 9, 11, 5]]}, {"day": "2026-10-02", "bars": [["0900", 20, 25, 18, 22, 1], ["1530", 22, 23, 17, 21, 2]]}]
    r = _node(f"[preBars({json.dumps(prev)}).map(b=>[b.d,b.t,b.c]), prevHighLow({json.dumps(prev)}, []), prevHighLow([{{day:'x',bars:[]}}], [['d',1,50,40,45,1]]), prevHighLow(null, [])]")
    assert r[0] == [["2026-10-01", "0900", 11], ["2026-10-02", "0900", 22], ["2026-10-02", "1530", 21]]
    assert r[1] == {"hi": 25, "lo": 17, "src": "1분봉"} and r[2] == {"hi": 50, "lo": 40, "src": "일봉"} and r[3] is None


def test_prev_fetch_failure_is_retry_not_saved(srv):
    app, _ = srv
    msg = app._minute_bank_collect_blocking(DAY, [{"code": "PFAIL1", "ticker": "PFAIL1.KQ", "name": "전날실패", "why": "x"}])
    assert "새로 0" in msg and "실패 1" in msg
    assert not os.path.exists(app._mb_file(DAY, "PFAIL1"))


# ── v5.420 선 그리기 ─────────────────────────────────────────
def test_js_line_math():
    r = _node("""(()=>{const L={k:'t',i1:10,p1:1000,i2:20,p2:1100};const P=parallelThrough(L,15,1200);
      return [lineAt(L,10),lineAt(L,25),lineAt({k:'h',p:777},99),lineAt(P,15),lineAt(P,25)-lineAt(P,15),lineAt(L,25)-lineAt(L,15)]})()""")
    assert r[0] == 1000 and r[1] == 1150 and r[2] == 777 and r[3] == 1200 and r[4] == r[5] == 100


def test_log_keeps_lines_and_caps(srv):
    from fastapi.testclient import TestClient
    app, _ = srv
    c = TestClient(app.app)
    ln = [{"k": "h", "p": 1000}, {"k": "t", "i1": 1, "p1": 2, "i2": 3, "p2": 4}]
    c.post("/api/replay/log", json={"day": DAY, "code": "407400", "trades": [], "lines": ln})
    assert c.get("/api/replay/log").json()["items"][-1]["lines"] == ln
    assert c.post("/api/replay/log", json={"day": DAY, "code": "407400", "trades": [], "lines": [{}] * 201}).status_code == 400
    assert c.post("/api/replay/log", json={"day": DAY, "code": "407400", "trades": [], "lines": "x"}).status_code == 400


def test_js_trade_marker_index():
    bars = [{"t": "1500"}, {"t": "1530"}, {"t": "0900"}, {"t": "0904"}, {"t": "0910"}]   # 앞 2개는 전날
    r = _node(f"(()=>{{const b={json.dumps(bars)};return [tradeBarIndex(b,2,'0902'),tradeBarIndex(b,2,'0904'),tradeBarIndex(b,2,'1200'),tradeBarIndex(b,2,'장마'),tradeBarIndex(b,2,'0859')]}})()")
    assert r == [2, 3, 4, 4, 2]
