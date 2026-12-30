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
    assert "12배" in a and "시작값 지킴, 거래 마름" in a and "바닥 근처" in a and "큰 거래 없음" in b and s1 == ["2", "1"] and s2 == ["1", "2"] and "&lt;x&gt;" in c


def test_year_and_krx_notes():
    d = _df(_base() + [[100, 116, 100, 114, 12000]] + _base(90))
    assert not fp.look(d)["marks"] and len(fp.look(d, fp.YEAR)["marks"]) == 1
    rows = [{"datetime": "2026-09-14T06:00:00", "title": "주식회사 코셈 [투자주의]소수계좌 거래집중 종목"}] * 2 + [
        {"datetime": "2026-12-15T16:14:20", "title": "주식회사 코셈 주주명부폐쇄기간 또는 기준일 설정"}, {"datetime": "2026-10-06T06:53:47", "title": "주식회사 코셈 투자경고종목지정"},
        {"datetime": "2024-03-25T06:00:00", "title": "[투자주의]단일계좌 거래량 상위종목"}, {"datetime": "2026-11-01T06:00:00", "title": "전환사채권발행결정"}]
    n = fp.notes(rows, "2025-12-30")
    assert [(x["date"], x["kind"]) for x in n] == [("2026-11-01", "주식 수"), ("2026-10-06", "거래소"), ("2026-09-14", "거래소")]


def test_krx_notes_api(monkeypatch):
    class R:
        def __init__(self, js): self.js = js
        def raise_for_status(self): pass
        def json(self): return self.js
    monkeypatch.setattr(app, "_KRX_NOTES_CACHE", {})
    row = {"datetime": "2099-01-01T06:00:00", "title": "투자경고종목지정"}
    monkeypatch.setattr("requests.get", lambda u, params=None, **k: R([row] * (20 if params["page"] == 1 else 3)))
    v = app._krx_notes_blocking("360350")
    assert v["ok"] and v["full"] and v["read"] == 23 and len(v["items"]) == 1
    app._KRX_NOTES_CACHE.clear()
    monkeypatch.setattr("requests.get", lambda *a, **k: R({"바뀜": 1}))
    assert not app._krx_notes_blocking("360350")["ok"] and not app._KRX_NOTES_CACHE      # 실패를 "공시 없음"으로 보이지 않는다


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_chart_tab_text():
    src = open(os.path.join(ROOT, "static", "chart.html"), encoding="utf-8").read()
    js = src[src.index("// ── 순수 함수("):src.index("// ── 순수 함수 끝")]
    f = fp.look(_df(_base() + [[100, 116, 100, 114, 12000]] + [[112, 114, 110, 112, 900]] * 8), fp.YEAR)
    N = {"full": True, "items": [{"date": "2026-10-06", "title": "<b>투자경고", "kind": "거래소"}]}
    r = subprocess.run(["node", "-"], input=js + f"const F={json.dumps(f)};console.log(JSON.stringify([footShort(F),footHtml(F,'KR',{json.dumps(N)}),footHtml(F,'KR',null),footHtml({{...F,marks:[]}},'US'),footHtml(F,'KR',{{error:'못 받음'}})]))",
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    a, b, c, d, e = json.loads(r.stdout)
    assert "큰 거래 1번, 마지막" in a and "12배" in a and "바닥 근처" in a
    assert "지킴" in b and "&lt;b&gt;투자경고" in b and "5분의 1" in b and "읽는 중" in c and "거래소 기록" not in d and "없어요" in d and "못 받음" in e
