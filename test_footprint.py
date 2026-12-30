"""v5.548 흔적(footprint.py)과 원픽 차트 모음."""
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import app
import footprint as fp

ROOT = os.path.dirname(os.path.abspath(__file__))


def _df(rows):
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.bdate_range("2026-08-03", periods=len(rows)))


def _base(n=40):
    return [[100, 102, 98, 100, 1000 + i % 3] for i in range(n)]


def test_held_and_dry():
    r = fp.look(_df(_base() + [[100, 116, 100, 114, 12000]] + [[112, 114, 110, 112, 900]] * 8))
    m = r["main"]
    assert m["mult"] == 12.0 and m["chg"] == 14.0 and m["up"] and not m["wick"] and m["held"] and m["dry"] and m["back"] == 8 and m["start"] == 100
    assert r["from_low"] == 14 and len(r["marks"]) == 1


def test_broken_and_wick_and_none():
    b = fp.look(_df(_base() + [[100, 130, 100, 104, 9000]] + [[100, 101, 95, 96, 900]] * 3))["main"]
    assert b["wick"] and not b["held"] and not b["above"] and not b["dry"]                                   # 3일로는 마름을 말하지 않는다
    assert fp.look(_df(_base() + [[100, 101, 99, 100, 4000]]))["main"] is None             # 4배는 흔적이 아니다
    assert fp.look(_df([[100, 101, 99, 100, 0]] * 30 + [[100, 101, 99, 100, 5000]]))["main"] is None      # 평소 거래가 0이면 배수를 못 낸다
    assert fp.look(_df(_base(80)[:1] + [[100, 120, 100, 119, 99999]] + _base(70)))["main"] is None         # 60봉보다 오래된 날은 안 본다


def test_api(monkeypatch, tmp_path):
    from datetime import datetime
    from fastapi.testclient import TestClient
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    day = "2026-12-30"
    al = [("111111", "가", "급등"), ("222222", "나", "급등"), ("222222", "나", "초반"), ("AAPL", "애플", "급등"), ("333333", "다", "급등")]
    monkeypatch.setattr(app, "_ab_load", lambda: {"alerts": [{"sym": s, "name": n, "label": l, "at": f"{day}T10:0{i}:00", "day": day} for i, (s, n, l) in enumerate(al)]})
    monkeypatch.setattr("one_pick.pick_window", lambda now, t: {"day": day, "until": "x"})
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda s, days=400: None if s == "333333" else _df(_base(150)))
    monkeypatch.setattr(app, "_PICK_CHART_CACHE", {})
    j = TestClient(app.app).get("/api/pick-charts").json()
    assert j["ok"] and j["day"] == day and j["total"] == 3 and j["failed"] == 1 and [r["code"] for r in j["rows"]] == ["222222", "111111"]
    assert j["rows"][0]["labels"] == ["급등", "초반"] and len(j["rows"][0]["bars"]) == app.PICK_CHART_BARS and "tag" in j["rows"][0]
    assert isinstance(datetime.fromisoformat(j["rows"][0]["last"]), datetime)


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_page_text():
    src = open(os.path.join(ROOT, "static", "pick.html"), encoding="utf-8").read()
    js = src[src.index("// ── 순수 함수(test_one_pick"):src.index("// ── 순수 함수 끝")]
    held = fp.look(_df(_base() + [[100, 116, 100, 114, 12000]] + [[112, 114, 110, 112, 900]] * 8))
    none = fp.look(_df(_base(80)))
    rows = [{"code": "1", "name": "<x>", "chg": 1, "labels": ["a"], "tag": None, "foot": none}, {"code": "2", "name": "b", "chg": -1, "labels": [], "tag": None, "foot": held}]
    r = subprocess.run(["node", "-"], input=js + f"const R={json.dumps(rows)};console.log(JSON.stringify([footHtml(R[1].foot),footHtml(R[0].foot),sortRows(R,'foot').map(x=>x.code),sortRows(R,'low').map(x=>x.code),cardHtml(R[0],false)]))",
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    a, b, s1, s2, c = json.loads(r.stdout)
    assert "12배" in a and "시작값 지킴</b>, 거래 마름" in a and "바닥 근처" in a and "큰 거래 없음" in b and s1 == ["2", "1"] and s2 == ["1", "2"] and "&lt;x&gt;" in c
