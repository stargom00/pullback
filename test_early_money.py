"""v5.458 초반(평소 7배 · 80억) + 예열 테마 + 테마 신호의 들어온 돈.
실데이터: test_fixtures/early_money_20261130.json.gz — 한국정보인증·아톤·드림시큐리티·케이씨에스·한컴위드·안랩의 naver 통합 일봉(2026-12-04까지 45봉)
+ 한국정보인증이 든 네이버 테마 7개(2026-12-16 목록)."""
import asyncio
import gzip
import json
import os

import pandas as pd

import quiet_burst as qb
import theme_money as tm

HERE = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "early_money_20261130.json.gz"), "rt", encoding="utf-8"))
KICA, AHN, HANCOM, KCS, ATON, DREAM = "053300.KQ", "053800.KQ", "054920.KQ", "115500.KQ", "158430.KQ", "203650.KQ"
NAMES = {KICA: "한국정보인증", AHN: "안랩", HANCOM: "한컴위드", KCS: "케이씨에스", ATON: "아톤", DREAM: "드림시큐리티"}


def df_of(t, upto="2026-12-04"):
    x = pd.DataFrame(FX["bars"][t], columns=["d", "Close", "Volume"])
    x.index = pd.to_datetime(x.pop("d"))
    return x[x.index <= pd.Timestamp(upto)]


def row(t, day):
    """그날 일봉으로 만든 시세 줄(거래대금 = 종가×거래량 — 운영은 naver 누적 거래대금)."""
    d = df_of(t)
    i = d.index.get_loc(pd.Timestamp(day))
    return {"code": t[:6], "ticker": t, "name": NAMES[t], "value_mil": d.Close.iloc[i] * d.Volume.iloc[i] / 1e6, "close": d.Close.iloc[i],
            "chg_pct": (d.Close.iloc[i] / d.Close.iloc[i - 1] - 1) * 100, "is_stock": True, "date": day}


def info(t, day):
    a, _ = qb.avg_turnover_eok(df_of(t), day)
    return {"avg": a, "hits": qb.prior_hits(df_of(t), day)}


def run(day):
    rows = [row(t, day) for t in NAMES]
    c = qb.early_candidates(rows, day)
    return qb.early(c, {r["code"]: info(r["ticker"], day) for r in c})


def test_prior_hits_real():
    assert qb.prior_hits(df_of(KICA), "2026-11-30") == []
    assert qb.prior_hits(df_of(KICA), "2026-12-04") == ["2026-11-30", "2026-12-01"]      # 12-03은 5.0배라 기준(7배) 밖
    assert qb.prior_hits(df_of(ATON), "2026-12-01") == ["2026-11-27", "2026-11-30"]
    assert qb.prior_hits(df_of(AHN), "2026-12-04") == []                                 # 평소 1,000억대 — 조용하던 종목이 아니다
    d = df_of(KICA, "2026-12-01")                                                          # 걸린 날 뒤로 조용한 봉을 붙여 창(10거래일)을 넘긴다
    flat = pd.DataFrame({"Close": [6290.0] * 10, "Volume": [1000.0] * 10}, index=pd.bdate_range("2026-12-02", periods=10))
    far = pd.concat([d, flat])
    assert qb.prior_hits(far.iloc[:-1], "2027-01-01") == ["2026-12-01"] and qb.prior_hits(far, "2027-01-01") == []
    assert qb.prior_hits(None, "2026-12-04") == [] and qb.prior_hits(df_of(KICA).iloc[:0], "2026-12-04") == []


def test_early_real_1130_to_1203():
    e = {x["name"]: x for x in run("2026-11-30")}
    assert set(e) == {"한국정보인증", "아톤", "드림시큐리티", "케이씨에스"}                      # 안랩(평소 973억)·한컴위드(그날 조용) 제외
    assert (e["한국정보인증"]["value_eok"], e["한국정보인증"]["ratio"], e["한국정보인증"]["nth"]) == (80, 7.4, 1)
    assert e["아톤"]["nth"] == 2 and e["아톤"]["prior"] == ["2026-11-27"]
    e = {x["name"]: x for x in run("2026-12-01")}
    assert e["한국정보인증"]["nth"] == 2 and e["한국정보인증"]["ratio"] == 9.2 and "한컴위드" in e
    assert "한국정보인증" not in {x["name"] for x in run("2026-12-03")}                      # 108억이지만 평소가 22억으로 올라 5.0배
    assert "한국정보인증" not in {x["name"] for x in run("2026-12-04")}                      # 1,031억 = 폭발 쪽(early는 1000억 미만)
    c = qb.candidates([row(KICA, "2026-12-04")], "2026-12-04")
    assert [x["name"] for x in qb.bursts(c, {"053300": info(KICA, "2026-12-04")["avg"]})] == ["한국정보인증"]


def test_early_edges():
    r = {"code": "x", "ticker": "x.KQ", "name": "x", "value_mil": 8000, "close": 1, "chg_pct": 0.1, "is_stock": True, "date": "d"}
    ok = lambda r, a: len(qb.early(qb.early_candidates([r], "d"), {"x": {"avg": a, "hits": []}}))
    assert ok(r, 80 / 7) == 1 and ok(r, 80 / 7 + 0.01) == 0                              # 정확히 7배 = 포함
    assert ok({**r, "value_mil": 7999}, 5) == 0 and ok({**r, "chg_pct": 0}, 5) == 0 and ok({**r, "is_stock": False}, 5) == 0
    assert ok({**r, "value_mil": 99999}, 100) == 1 and ok({**r, "value_mil": 99999}, 100.01) == 0 and ok({**r, "value_mil": 100000}, 100) == 0
    assert ok(r, None) == 0 and qb.early(qb.early_candidates([r], "d"), {}) == []


def test_warm_real_themes():
    today = [{"ticker": t, "name": NAMES[t]} for t in (KICA, ATON, DREAM, KCS)]
    w, tags = qb.warm(today, [], FX["themes"])
    assert (w[0]["name"], w[0]["n"]) == ("양자암호/양자컴퓨팅", 4) and {x["name"]: x["n"] for x in w}["보안주(정보)"] == 3
    assert tags[KICA] == ["양자암호/양자컴퓨팅", "보안주(정보)"] and len(tags[KICA]) == qb.WARM_SHOW
    w1, t1 = qb.warm(today[:1], [], FX["themes"])
    assert w1 == [] and t1 == {}                                                         # 혼자 움직이면 예열이 아니다
    w2, t2 = qb.warm(today[:1], [ATON], FX["themes"])                                    # 앞 거래일에 걸린 종목과 묶인다
    assert w2 and all(x["members"][0] == "한국정보인증" for x in w2) and KICA in t2 and ATON not in t2
    assert qb.warm([], [KICA, ATON], FX["themes"]) == ([], {})                           # 오늘 걸린 종목이 없으면 없음
    assert qb.warm(today, [], []) == ([], {})


def test_app_route_early(monkeypatch, tmp_path, capsys):
    import app
    day = "2026-11-30"
    for k, f in (("QUIET_BURST_PATH", "qb.json"), ("EARLY_MONEY_PATH", "em.json"), ("NAVER_THEMES_PATH", "nt.json"),
                 ("THEME_BASKETS_PATH", "tb.json"), ("THEME_BASKETS_SEEDED_PATH", "seeded.json"), ("WATCH_LIST_PATH", "wl.json")):
        monkeypatch.setattr(app, k, str(tmp_path / f))
    json.dump({"fetched_at": "2026-12-16T20:15:00+09:00", "themes": FX["themes"]}, open(tmp_path / "nt.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump([{"id": "w1", "ticker": "115500", "name": "케이씨에스"}], open(tmp_path / "wl.json", "w", encoding="utf-8"), ensure_ascii=False)
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: ([row(t, day) for t in NAMES], {"total": 6, "failed_pages": 0}))
    calls = []
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=60: calls.append(t) or df_of(t, day))
    monkeypatch.setattr(app, "_downcast", lambda df: df)
    monkeypatch.setattr(app, "QB_EARLY_BUDGET", 3)
    app._qb_rows_cache.update(at=0, rows=None)
    app._qb_avg_cache.clear()
    j = json.loads(asyncio.run(app.quiet_burst_api()).body)
    assert j["ok"] and j["early_pending"] == 1 and len(calls) == 4                       # 안랩(1000억↑ 후보) 1 + 초반 후보 3개까지
    j = json.loads(asyncio.run(app.quiet_burst_api()).body)                              # 다음 호출에서 나머지
    assert j["early_pending"] == 0 and len(calls) == 5
    e = {x["name"]: x for x in j["early"]}
    assert set(e) == {"한국정보인증", "아톤", "드림시큐리티", "케이씨에스"} and j["rows"] == []
    assert e["한국정보인증"]["themes"] == ["양자암호/양자컴퓨팅", "보안주(정보)"] and e["한국정보인증"]["nth"] == 1
    seed = {m["ticker"] for b in json.load(open(os.path.join(HERE, "theme_baskets_seed.json"), encoding="utf-8")) for m in b["members"]}
    assert e["케이씨에스"]["mine"] is True and all(x["mine"] == (x["ticker"] in seed or x["name"] == "케이씨에스") for x in e.values())   # 관찰 목록 · 내 바구니
    assert j["warm"][0]["name"] == "양자암호/양자컴퓨팅" and j["themes_known"] and j["rule"]["early_mult"] == 7.0
    first = next(x for x in j["early_today"] if x["name"] == "한국정보인증")["first_seen"]
    monkeypatch.setattr(app.naver_kr, "fetch_market_rows", lambda: ([{**row(KICA, day), "value_mil": 5000.0}], {"total": 1, "failed_pages": 0}))
    app._qb_rows_cache.update(at=0, rows=None)
    j = json.loads(asyncio.run(app.quiet_burst_api()).body)                              # 장중에 밀려도 그날 기록엔 남는다
    assert j["early"] == [] and {x["name"] for x in j["early_today"]} == set(e)
    assert next(x for x in j["early_today"] if x["name"] == "한국정보인증")["first_seen"] == first
    assert "초반 후보" in capsys.readouterr().out and app.VERSION >= "v5.458"


def _r(i, v, a, chg=5.0, top=None):
    return {"id": i, "name": i, "value_eok": v, "avg_eok": a, "mult": v / a, "chg_med": chg, "n": 5, "n_up10": 0, "n_limit": 0,
            "top": top or [{"ticker": "A", "name": "가", "value_eok": v * 0.6, "chg": 9.0}]}


def test_theme_money_fields():
    quiet = [[_r("t", 100, 100, 0.0)] for _ in range(10)]
    days = [f"d{i:02d}" for i in range(12)]
    d1, d2 = [_r("t", 1000, 100)], [_r("t", 200, 150, 0.0)]                              # 첫 신호 → 쉬는 날
    today = [_r("t", 600, 200, top=[{"ticker": "B", "name": "나", "value_eok": 300, "chg": 9.0}])]
    s = tm.signals(d1, quiet, days[:10])[0]
    assert (s["nth"], s["excess_eok"], s["top1_pct"], s["keep_pct"], s["cum_excess_eok"]) == (1, 900.0, 60, None, None)
    s = tm.signals(today, quiet + [d1, d2], days)[0]
    assert (s["nth"], s["since"], s["first_eok"], s["keep_pct"]) == (2, "d10", 1000, 60)
    assert s["cum_excess_eok"] == 900 + 50 + 400 and s["first_leader"] == "가" and s["leader_changed"] is True and s["top1_pct"] == 50
    h = tm.signal_history({**dict(zip(days, quiet + [d1, d2])), "d12": today}, 3)
    assert h[0]["items"][0]["keep_pct"] == 60 and h[-1]["items"][0]["excess_eok"] == 900.0
    assert tm.money({"id": "t", "value_eok": 10, "avg_eok": 20, "top": [], "since": "없는날"}, [], [])["excess_eok"] == 0.0


def test_leader_keep_and_fade():
    """v5.459 대장 거래대금 유지 — 오르는데 이 흐름에서 가장 컸던 날의 50% 아래면 표시."""
    quiet = [[_r("t", 100, 100, 0.0)] for _ in range(10)]
    days = [f"d{i:02d}" for i in range(11)]
    d1 = [_r("t", 1000, 100, top=[{"ticker": "A", "name": "가", "value_eok": 600, "chg": 20.0}])]
    mk = lambda v, chg, tk="A": tm.signals([_r("t", 600, 200, top=[{"ticker": tk, "name": "x", "value_eok": v, "chg": chg}])], quiet + [d1], days)[0]
    s = mk(299, 5.0)
    assert (s["leader_keep_pct"], s["leader_fade"]) == (50, False)                       # 299/600 = 49.8% → 표시값 50으로 판정(화면 숫자와 판정이 어긋나지 않게)
    assert mk(300, 5.0)["leader_fade"] is False and mk(294, 5.0)["leader_fade"] is True
    assert mk(100, -3.0)["leader_fade"] is False and mk(100, -3.0)["leader_keep_pct"] == 17   # 내리는 날은 표시 안 함
    s = mk(100, 5.0, "B")
    assert s["leader_keep_pct"] is None and s["leader_fade"] is None                      # 처음 대장이 된 종목은 견줄 값이 없다
    assert tm.signals(d1, quiet, days[:10])[0]["leader_fade"] is None                     # 첫 신호
