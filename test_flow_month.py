"""v5.547 한 달 수급(flow_surge.month · /api/flow-month · static/flow.html)."""
import json
import os
import shutil
import subprocess

import pytest

import app
import flow_surge as fsg

ROOT = os.path.dirname(os.path.abspath(__file__))


def _rows(f, o, close=10000, n=20, vol=1_000_000):
    return [{"date": f"2026-12-{i + 1:02d}", "foreign": f(i), "organ": o(i), "individual": 0, "close": close + i * 10, "volume": vol} for i in range(n)]


FLOWS = {"111111.KQ": _rows(lambda i: 20000, lambda i: 10000),                              # 둘 다 매일
         "222222.KQ": _rows(lambda i: 900000 if i == 5 else 0, lambda i: 0),                # 하루에 몰림
         "333333.KQ": _rows(lambda i: -10000, lambda i: 60000),                             # 외국인은 판다
         "444444.KQ": _rows(lambda i: -10000, lambda i: 0),                                 # 합이 마이너스
         "555555.KQ": _rows(lambda i: 100000, lambda i: 0, n=19),                           # 20일이 안 됨
         "666666.KQ": _rows(lambda i: 1000, lambda i: 0)}                                   # 30억 미만


def test_month_rules():
    m = fsg.month(FLOWS, {"111111.KQ": "가"}, "2026-12-20")
    r = {x["ticker"][:6]: x for x in m}
    assert set(r) == {"111111", "222222", "333333"} and [x["eok"] for x in m] == sorted((x["eok"] for x in m), reverse=True)
    a = r["111111"]
    assert a["name"] == "가" and a["both"] and a["even"] and a["days"] == 20 and a["vol_pct"] == 3.0 and a["one_day_pct"] == 5 and a["ret_pct"] == 1.9
    assert abs(a["eok"] - sum(30000 * (10000 + i * 10) for i in range(20)) / 1e8) < 0.06 and abs(a["foreign"] + a["organ"] - a["eok"]) < 0.11
    assert not r["222222"]["even"] and r["222222"]["one_day_pct"] == 100 and r["222222"]["days"] == 1
    assert not r["333333"]["both"] and r["333333"]["even"]
    assert fsg.month(FLOWS, {}, "2026-12-21") == []                                          # 그날 줄이 없으면 전날 값을 쓰지 않는다


def test_api(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    p = tmp_path / "fm.json"
    monkeypatch.setattr(app, "FLOW_MONTH_PATH", str(p))
    c = TestClient(app.app)
    assert c.get("/api/flow-month").json() == {"ok": True, "day": None, "rows": []}
    p.write_text(json.dumps({"day": "2026-12-20", "universe": "mcap1000", "rows": fsg.month(FLOWS, {}, "2026-12-20")}))
    j = c.get("/api/flow-month").json()
    assert j["day"] == "2026-12-20" and len(j["rows"]) == 3 and "tag" in j["rows"][0]
    p.write_text("{")
    assert c.get("/api/flow-month").status_code == 500


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_page():
    src = open(os.path.join(ROOT, "static", "flow.html"), encoding="utf-8").read()
    js = src[src.index("// ── 순수 함수(test_flow_month"):src.index("// ── 순수 함수 끝")]
    m = json.dumps(fsg.month(FLOWS, {"111111.KQ": "<b>"}, "2026-12-20"))
    r = subprocess.run(["node", "-"], input=js + f"const m={m};console.log(JSON.stringify([pick(m,{{both:true,even:true}},'eok').length,pick(m,{{both:false,even:true}},'eok').length,pick(m,{{}},'vol_pct').map(x=>x.vol_pct),tableHtml(m),tableHtml([])]))",
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    a, b, v, h, e = json.loads(r.stdout)
    assert (a, b) == (1, 2) and v == sorted(v, reverse=True) and h.count("하루에 몰림") == 1 and "&lt;b&gt;" in h and "없어요" in e
