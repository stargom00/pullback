"""v5.438 오늘의 돌파 후보(/near) + 연습의 못 넘는 문제 — breakout_drill.near_now·near_board·find_fails + 서버 섞기 + near.html 순수 함수(node).
실데이터: test_fixtures/track_doosan_034020_20261202.json.gz(두산에너빌리티 일봉)."""
import gzip
import json
import os
import random
import shutil
import subprocess

import pandas as pd
import pytest

import breakout_drill as bd

HERE = os.path.dirname(os.path.abspath(__file__))
BARS = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt", encoding="utf-8"))
RANGE = range(bd.MIN_HISTORY + bd.LEAD[1], len(BARS) - bd.AFTER)


def test_near_now_matches_drill_definition_real():
    """과거 어느 날을 '오늘'로 잘라도: broke ⇔ 그날이 find_breaks의 돌파일 · near ⇔ 내일 기준 저항 밑 5% 안에서 아직 안 넘음."""
    br = set(bd.find_breaks(BARS))
    seen = {"broke": 0, "near": 0}
    for t in RANGE:
        k = bd.near_now(BARS[:t + 1])
        assert (k is not None and k["status"] == "broke") == (t in br), t
        if k is None:
            continue
        seen[k["status"]] += 1
        assert k["close"] == BARS[t][4] and k["date"] == BARS[t][0]
        if k["status"] == "near":
            r, lo = bd.resistance(BARS, t + 1)                      # 내일이 돌파일이라면의 저항
            assert k["resistance"] == r and r * (1 - bd.NEAR) <= BARS[t][4] <= r and lo <= r * (1 - bd.MIN_DEPTH)
            assert all(b[4] <= r for b in BARS[t + 1 - bd.GAP:t + 1]) and 0 <= k["gap_pct"] <= bd.NEAR / (1 - bd.NEAR) * 100 + 0.1
        else:
            assert k["gap_pct"] < 0
    assert seen["broke"] == len(br) >= 5 and seen["near"] >= 20      # 실데이터에서 두 상태가 실제로 나온다(0건이면 실패)


def test_every_break_was_near_or_jumped():
    """돌파일 전날은 near이거나(저항 밑 5% 안), 5% 넘게 아래에서 한 번에 뛴 날이다 — 목록이 돌파 직전 상태를 실제로 잡는지."""
    br = bd.find_breaks(BARS)
    near_before = sum(1 for t in br if (bd.near_now(BARS[:t]) or {}).get("status") == "near")
    assert near_before >= len(br) * 0.5, (near_before, len(br))


def test_find_fails_real():
    fails = bd.find_fails(BARS)
    assert len(fails) >= 3
    for t in fails:
        r, lo = bd.resistance(BARS, t)
        assert r * (1 - bd.NEAR) <= BARS[t][4] <= r and BARS[t - 1][4] < r * (1 - bd.NEAR)
        assert all(b[4] <= r for b in BARS[t + 1:t + 1 + bd.FAIL_AHEAD])          # 15봉 동안 종가로 못 넘음
        assert lo <= r * (1 - bd.MIN_DEPTH)
    assert not set(fails) & set(bd.find_breaks(BARS))
    p = bd.make_problem(BARS, fails[0], random.Random(1))
    assert all(b[3] <= p["resistance"] for b in p["bars"][p["break_at"]:p["break_at"] + bd.FAIL_AHEAD + 1])


def test_near_board_one_sector_per_ticker():
    t = next(t for t in RANGE if (bd.near_now(BARS[:t + 1]) or {}).get("status") == "near")
    seg = BARS[:t + 1]
    df = pd.DataFrame([b[1:] for b in seg], columns=["Open", "High", "Low", "Close", "Volume"], index=pd.to_datetime([b[0] for b in seg]))
    ranked = [{"rank": 2, "name": "나", "rows": [{"ticker": "034020.KS", "name": "두산에너빌리티"}]},
              {"rank": 1, "name": "가", "rows": [{"ticker": "034020.KS", "name": "두산에너빌리티"}, {"ticker": "000000.KS", "name": "없음"}]},
              {"rank": None, "name": "순위 없음", "rows": [{"ticker": "034020.KS"}]}]
    out = bd.near_board(ranked, {"034020.KS": df})
    assert len(out) == 1 and out[0]["sector"] == "가" and out[0]["sector_rank"] == 1 and out[0]["status"] == "near"
    assert out[0] | {} == {**bd.near_now(seg), "ticker": "034020.KS", "name": "두산에너빌리티", "sector": "가", "sector_rank": 1}
    assert bd.near_board(ranked, {"034020.KS": df.tail(40)}) == []                  # 봉이 모자라면 판단 안 함


def test_server_mixes_fail_problems(monkeypatch, tmp_path):
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "DRILL_LOG_PATH", str(tmp_path / "drill_log.json"))
    monkeypatch.setattr(app, "_drill_pool", lambda: [{"ticker": "034020.KS", "name": "두산에너빌리티"}])
    monkeypatch.setattr(app, "_drill_bars", lambda t: BARS)
    kinds = [app._DRILL_SECRETS[app._drill_new_blocking(seed=s)["id"]]["kind"] for s in range(60)]
    assert 8 <= kinds.count("fail") <= 35 and kinds.count("break") >= 20 and set(kinds) == {"fail", "break"}
    assert app._DRILL_SECRETS[app._drill_new_blocking(seed=1, mode="b")["id"]]["kind"] == "dip"
    from fastapi.testclient import TestClient
    c = TestClient(app.app)
    j = c.get("/api/drill/new").json()
    assert set(j) == {"ok", "id", "bars", "start", "mode"}                          # 넘는 문제인지 못 넘는 문제인지는 안 준다
    assert c.get(f"/api/drill/reveal/{j['id']}").json()["kind"] in ("fail", "break")
    assert c.post("/api/drill/log", json={"id": j["id"], "kind": "가짜"}).json()["ok"]
    assert c.get("/api/drill/log").json()["items"][-1]["kind"] in ("fail", "break")  # 화면 값이 아니라 서버 답


def test_page_and_links():
    import app
    assert "/near" in {getattr(r, "path", None) for r in app.app.routes} and app.LEADERS_SNAP_V == 4
    src = open(os.path.join(HERE, "static", "near.html"), encoding="utf-8").read()
    assert src.count('<script src="/static/ui.js?v=') == 1 and "SNAP.near" in src
    for f in ("hub", "plan"):
        assert 'href="/near"' in open(os.path.join(HERE, "static", f + ".html"), encoding="utf-8").read(), f
    a = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert a.count('"near": __import__("breakout_drill").near_board(') == 1


def _node(expr):
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "near.html"), encoding="utf-8").read()
    blk = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    r = subprocess.run(["node", "-e", blk + "\nconsole.log(JSON.stringify(" + expr + "));"], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_js_pick_and_text():
    rows = "[{n:1,sector_rank:2,status:'near',gap_pct:1},{n:2,sector_rank:1,status:'near',gap_pct:4},{n:3,sector_rank:1,status:'near',gap_pct:0.5},{n:4,sector_rank:1,status:'broke',gap_pct:-2},{n:5,sector_rank:7,status:'broke',gap_pct:-1}]"
    assert [r["n"] for r in _node(f"pick({rows}, true)")] == [4, 3, 2, 1]
    assert [r["n"] for r in _node(f"pick({rows}, false)")] == [4, 3, 2, 1, 5]
    assert _node("[gapText({status:'near',gap_pct:3.2}), gapText({status:'broke',gap_pct:-1.9})]") == ["저항까지 +3.2%", "저항 위 1.9%"]


def test_mixed_mode_hides_kind(monkeypatch, tmp_path):
    """v5.439 섞어서(x): 화면엔 mode x만, 진짜 모드·종류는 끝날 때 공개. 세 종류가 다 나온다."""
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "DRILL_LOG_PATH", str(tmp_path / "drill_log.json"))
    monkeypatch.setattr(app, "_drill_pool", lambda: [{"ticker": "034020.KS", "name": "두산에너빌리티"}])
    monkeypatch.setattr(app, "_drill_bars", lambda t: BARS)
    kinds = []
    for s in range(90):
        j = app._drill_new_blocking(seed=s, mode="x")
        assert j["mode"] == "x" and set(j) == {"ok", "id", "bars", "start", "mode"}
        sec = app._DRILL_SECRETS[j["id"]]
        assert (sec["mode"], sec["kind"]) in {("a", "break"), ("a", "fail"), ("b", "dip")}
        kinds.append(sec["kind"])
    assert 15 <= kinds.count("dip") <= 45 and kinds.count("break") >= 20 and kinds.count("fail") >= 8
    from fastapi.testclient import TestClient
    c = TestClient(app.app)
    j = c.get("/api/drill/new?mode=x").json()
    assert j["mode"] == "x" and c.get(f"/api/drill/reveal/{j['id']}").json()["mode"] in ("a", "b")
    assert c.get("/api/drill/new?mode=zzz").json()["mode"] == "a"
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert src.index('<option value="x">') < src.index('<option value="a">')            # 기본 = 섞어서
    assert src.count("if (S.reveal && S.reveal.mode) S.mode = S.reveal.mode;") == 1


def test_more_after_only_on_reveal(monkeypatch, tmp_path):
    """v5.443 그 뒤 흐름: 문제 응답엔 없고 답 공개에만. 문제 마지막 봉 바로 다음부터 이어진다."""
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    monkeypatch.setattr(app, "DRILL_LOG_PATH", str(tmp_path / "drill_log.json"))
    monkeypatch.setattr(app, "_drill_pool", lambda: [{"ticker": "034020.KS", "name": "두산에너빌리티"}])
    monkeypatch.setattr(app, "_drill_bars", lambda t: BARS)
    seen = 0
    for s in range(12):
        j = app._drill_new_blocking(seed=s, mode="x")
        assert "more" not in j
        sec = app._DRILL_SECRETS[j["id"]]
        i = [b[0] for b in BARS].index(sec["last_date"])
        want = [[round(b[1], 2), round(b[2], 2), round(b[3], 2), round(b[4], 2), int(b[5])] for b in BARS[i + 1:i + 1 + bd.MORE_AFTER]]
        assert sec["more"] == want and len(sec["more"]) <= bd.MORE_AFTER and j["bars"][-1] == [round(v, 2) for v in BARS[i][1:5]] + [int(BARS[i][5])]
        seen += bool(sec["more"])
    assert seen >= 6                                                      # 실데이터에서 실제로 뒤 봉이 붙는다
    src = open(os.path.join(HERE, "static", "drill.html"), encoding="utf-8").read()
    assert "S.bars = S.bars.concat(S.reveal.more)" in src and "연습 끝 · 그 뒤 흐름" in src
    assert src.index("if (S.pos) sellAt(S.pos.left, last()[3], '끝내기 정리');") < src.index("S.bars = S.bars.concat(S.reveal.more)")   # 정리 매도가 먼저
