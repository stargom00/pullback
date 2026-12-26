"""v5.519 1월 추적 — january.py 순수 함수 · 서버 한 번 · january.html 순수 함수(node). 정의 docs/january_track.md."""
import asyncio
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import january as jn

ROOT = os.path.dirname(os.path.abspath(__file__))


def _c(**ends):
    """달 끝 종가만 적는다: _c(d12=100, d01=110) — 달 중간 봉도 하나 넣어 '마지막'을 고르는지 본다."""
    out = {}
    for k, v in ends.items():
        ym = ("2026-" if k == "d11" or k == "d12" else "2027-") + k[1:]
        out[f"{ym}-05"], out[f"{ym}-28"] = 1.0, float(v)
    return out


def _world(**kw):
    """섹터 4개(종목 3개씩). a가 1월 1등, d가 꼴찌."""
    jan = {"a": 1.3, "b": 1.2, "c": 1.0, "d": .9}
    fm = {"a": .95, "b": .97, "c": 1.0, "d": 1.05}
    aj = {"a": 1.4, "b": 1.2, "c": 1.0, "d": 1.02}
    cs, bs = {}, []
    for k in jan:
        ts = [f"{k}{i}" for i in range(3)]
        for t in ts:
            p = 100 * jan[k]
            e = {"d11": 100, "d12": 100, "d01": p}
            if kw.get("mar"):
                e.update(d02=p, d03=p * fm[k])
            if kw.get("jul"):
                e.update(d06=p * fm[k] * aj[k], d07=1)
            if kw.get("feb"):
                e.update(d02=p * .9)
            cs[t] = _c(**e)
        bs.append({"id": k, "name": k.upper(), "tickers": ts})
    e = {"d11": 100, "d12": 100, "d01": 110}
    if kw.get("mar") or kw.get("feb"):
        e.update(d02=110)
    if kw.get("mar"):
        e.update(d03=110)
    if kw.get("jul"):
        e.update(d06=121, d07=121)
    return bs, cs, _c(**e)


def test_month_rank_and_freeze():
    bs, cs, k = _world()
    m = jn.update_months({}, bs, cs, k)
    assert list(m) == ["2026-12", "2027-01"] and m["2026-12"]["final"] and not m["2027-01"]["final"]
    assert [r["id"] for r in m["2027-01"]["rows"]] == ["a", "b", "c", "d"] and m["2027-01"]["rows"][0]["ret"] == pytest.approx(.3)
    assert m["2027-01"]["kospi"] == pytest.approx(.1) and jn.follow(m["2027-01"], cs, k) is None
    # 2월 봉이 생기면 확정 — 그 뒤 바구니가 바뀌어도 1월 순위·종목은 그대로
    bs, cs, k = _world(feb=True)
    m = jn.update_months(m, bs, cs, k)
    assert m["2027-01"]["final"]
    old = json.loads(json.dumps(m["2027-01"]))
    m2 = jn.update_months(m, [{**b, "tickers": ["zz"]} for b in bs], cs, k)
    assert m2["2027-01"] == old and m2["2027-02"]["rows"] == []


def test_missing_member_is_not_filled_with_old_price():
    bs, cs, k = _world()
    cs["a0"] = {d: v for d, v in cs["a0"].items() if d < "2027-01"}                     # 1월에 거래정지
    r = jn.month_board(bs, cs, k, "2027-01")
    assert "a" not in [x["id"] for x in r["rows"]] and r["n_skip"] == 1                 # 2종목 < 3 → 순위에서 빠진다


def test_follow_and_predictions():
    bs, cs, k = _world(mar=True, jul=True)
    m = jn.update_months({}, bs, cs, k)
    f = jn.follow(m["2027-01"], cs, k)
    assert [(r["side"], r["id"]) for r in f["rows"]] == [("top", "a"), ("top", "b"), ("bottom", "c"), ("bottom", "d")]
    a = f["rows"][0]["phases"]
    assert a["feb_mar"]["ret"] == pytest.approx(-.05) and a["apr_jun"]["x"] == pytest.approx(.4 - .1)
    assert [q["ok"] for q in f["judge"]] == [True, True, True] and f["judge"][0]["v"] == pytest.approx(.2)
    # 구간이 안 끝났으면 답하지 않는다
    bs, cs, k = _world(feb=True)
    f = jn.follow(jn.update_months({}, bs, cs, k)["2027-01"], cs, k)
    p = f["rows"][0]["phases"]
    assert list(p) == ["feb_mar"] and not p["feb_mar"]["final"] and [q["ok"] for q in f["judge"]] == [None] * 3


def test_picks_base():
    c = {f"2026-{m:02d}-{d:02d}": 100.0 for m in range(3, 12) for d in range(1, 29)}
    c.update({"2026-12-24": 100.0, "2026-12-28": 110.0})
    p = jn.picks({"005930.KS": c, "000660.KS": {"2026-12-28": 5.0}}, {"2026-12-24": 100, "2026-12-28": 105}, "2026-12-28")
    s, h = p["rows"][0], p["rows"][1]
    assert s["ret"] == pytest.approx(.1) and s["x"] == pytest.approx(.05) and s["ma200"] > 0 and h["ret"] is None and p["n"] == 1 and len(p["rows"]) == 10


def test_us_and_conditions():
    t = jn.parse_treasury('Date,"1 Mo","2 Yr","10 Yr"\n12/24/2026,4.4,4.86,5.05\n12/23/2026,4.4,4.84,5.01\n')
    assert t["T10Y2Y"] == {"2026-12-24": .19, "2026-12-23": .17} and t["DGS2"]["2026-12-24"] == 4.86
    for bad in ("<html>", "", 'Date,"2 Yr","10 Yr"\n12/25/2026,,\n'):
        with pytest.raises(ValueError):
            jn.parse_treasury(bad)
    assert jn.credit_ratio({"a": 110, "b": 1}, {"a": 100}) == {"a": 1.1}
    def st(sp, y2, cr):
        us = {"T10Y2Y": {"2026-12-24": .19, "2027-01-10": sp}, "DGS2": {"2026-12-24": 4.86, "2027-01-10": y2}, "LQDIEF": {"2026-12-23": 1.15, "2027-01-08": 1.15 * cr}}
        return [c["state"] for c in jn.conditions(us)]
    assert st(.30, 4.70, 1.01) == ["good", "good"] and st(.30, 4.95, 1.002) == ["flat", "mixed"] and st(.10, 4.9, .99) == ["bad", "bad"]
    assert [c["state"] for c in jn.conditions({})] == [None, None]
    c = jn.conditions({"T10Y2Y": {"2026-12-24": .19, "2027-01-10": .12}, "DGS2": {"2026-12-24": 4.86}})[1]
    assert c["now"] == "0.12%p" and c["delta"] == "12-24보다 -7bp" and c["extra"].startswith("2년물 4.86%")


def test_server_build(monkeypatch, tmp_path):
    import app
    monkeypatch.setattr(app, "JANUARY_PATH", str(tmp_path / "j.json"))
    bs, cs, k = _world()
    day = max(k)
    cs = {**cs, **{t: {"2026-12-24": 100.0, **_c(d01=105)} for t, _ in jn.PICKS}}
    df = lambda c: pd.DataFrame({"Close": [c[d] for d in sorted(c)]}, index=pd.to_datetime(sorted(c)))
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: [{"id": b["id"], "name": b["name"], "members": [{"ticker": t} for t in b["tickers"]]} for b in bs])
    monkeypatch.setattr(app.naver_kr, "is_kr", lambda t: True)
    monkeypatch.setattr(app, "_leaders_member_df", lambda t, b, d: df(cs[t]))
    monkeypatch.setattr(app.naver_kr, "fetch_index_history", lambda c, days=0: df(k))
    import requests
    class R:
        def __init__(self, u): self.text = 'Date,"2 Yr","10 Yr"\n12/24/2026,4.86,5.05\n'
        def raise_for_status(self): pass
        def json(self): return {"consensusInfo": {"priceTargetMean": "2,920,952"}}
    monkeypatch.setattr(requests, "get", lambda u, **kw: R(u))
    import yfinance
    class T:
        def __init__(self, t): self.t = t
        def history(self, **kw): return df({"2026-12-24": 110.0 if self.t == "LQD" else 95.0})
    monkeypatch.setattr(yfinance, "Ticker", T)
    assert "1위 A" in app._january_build_blocking(day) and app._january_us_blocking() == "미국 자료 금리 1일 · 회사채 1일"
    j = json.loads(asyncio.run(app.january_api()).body)
    assert j["day"] == day and j["months"]["2027-01"]["rows"][0]["name"] == "A" and "tickers" not in j["months"]["2027-01"]["rows"][0]
    assert j["targets"]["000660"][day] == 2920952 and j["picks"]["n"] == 10 and j["conditions"][1]["state"] == "flat"
    # 종목 대부분을 못 받으면 저장하지 않는다
    monkeypatch.setattr(app, "_leaders_member_df", lambda t, b, d: None)
    before = open(tmp_path / "j.json", encoding="utf-8").read()
    with pytest.raises(RuntimeError):
        app._january_build_blocking(day)
    assert open(tmp_path / "j.json", encoding="utf-8").read() == before
    src = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_january()") == 1


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_page_functions():
    src = open(os.path.join(ROOT, "static", "january.html"), encoding="utf-8").read()
    js = src.split("test_january.py가 node로 실행) ──", 1)[1].split("// ── 순수 함수 끝 ──", 1)[0]
    bs, cs, k = _world(mar=True, jul=True)
    m = jn.update_months({}, bs, cs, k)
    arg = json.dumps({"m": m, "f": jn.follow(m["2027-01"], cs, k), "c": jn.conditions({"T10Y2Y": {"2026-12-24": .19}})})
    js += f"const A={arg};console.log(JSON.stringify([monthRows(A.m['2027-01'],2),followHTML(A.f,A.m,2027),followHTML(null,{{}},2027),A.c.map(condHTML).join('|'),monthSub(A.m['2026-12'],2027)]))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o[0].count('class="hi"') == 2 and "1등" in o[0] and "+20.0%p" in o[0] and o[1].count("✅") == 3
    assert "첫 거래일부터" in o[2] and "못 받았어" in o[3] and "그대로" in o[3] and "연습" in o[4]
