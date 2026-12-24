"""v5.460 눌림 추적 — 측정(docs/theme_fib_pullback.md)의 함수를 그대로 쓰는지, 마지막 봉에서 일어난 일을 그날에만 알리는지.
실데이터: test_fixtures/fib_pullback_20261215.json.gz (naver 통합 일봉 88봉, 5종목)."""
import asyncio
import gzip
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts", "screens"))
import fib_pullback as fp  # noqa: E402

FX = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "fib_pullback_20261215.json.gz"), "rt", encoding="utf-8"))["bars"]


def df_of(t, n=None):
    x = pd.DataFrame(FX[t], columns=["d", "Close", "Volume"])
    x.index = pd.to_datetime(x.pop("d"))
    return x if n is None else x.iloc[:n]


def test_uses_measurement_functions():
    assert fp.M.__file__.endswith(os.path.join("scripts", "measurements", "2026-12-16_theme_fib_pullback.py"))
    assert (fp.M.LOOK, fp.M.GAIN, fp.M.RET, fp.M.BASE, fp.M.VAL_X) == (20, 1.5, 0.25, 60, 3.0) and fp.LEVELS == (0.382, 0.5, 0.618)
    assert fp.AGAIN == {0.382: 51.6, 0.5: 41.3, 0.618: 31.2}
    res = json.load(open(os.path.join(HERE, "scripts", "measurements", "2026-12-25_touch_all_listed.json"), encoding="utf-8"))
    assert {float(k): v["again_pct"] for k, v in res["cap_then_1000"]["touch"].items() if float(k) in fp.AGAIN} == fp.AGAIN      # 화면·알림에 붙는 비율 = 측정 결과 파일


def test_real_states_1215():
    s = fp.state(df_of("443670.KQ"))
    assert (s["stage"], s["leg"], s["today"], s["start_date"], s["peak_date"], s["gain_pct"]) == ("눌림", 1, [0.382], "2026-11-23", "2026-12-08", 137.1)
    span = s["peak"] - s["start"]
    assert s["levels"] == {str(L): round(s["peak"] - L * span) for L in fp.LEVELS} and abs(s["depth"] - (s["peak"] - s["close"]) / span) < 1e-3
    assert s["close"] <= s["levels"]["0.382"] and s["touched"] == [0.382] and s["days"] == 5 and s["vol_keep_pct"] == 85
    s = fp.state(df_of("060720.KQ"))
    assert (s["leg"], s["today"]) == (2, ["start", 0.382])                              # 두 번째 눌림이 오늘 확정되면서 0.382도 같이 지남
    s = fp.state(df_of("481070.KQ"))
    assert (s["stage"], s["today"]) == ("다시 감", ["again"]) and s["depth"] < 0
    assert fp.state(df_of("005930.KS")) is None and fp.state(df_of("443670.KQ", 60)) is None and fp.state(None) is None


def test_each_event_reported_once_on_its_day():
    """하루씩 늘려 가며 보면 눌림 시작·각 깊이·결말이 한 번씩, 순서대로 나온다(매일 반복해서 알리지 않는다)."""
    for t in ("443670.KQ", "060720.KQ", "047560.KQ", "481070.KQ"):
        seen = []
        for n in range(fp.NEED_BARS, len(FX[t]) + 1):
            s = fp.state(df_of(t, n))
            if s:
                seen += [(s["leg"], e) for e in s["today"]]
        assert len(seen) == len(set(seen)) and seen, (t, seen)
        for leg in {l for l, _ in seen}:
            evs = [e for l, e in seen if l == leg]
            assert evs[0] == "start", (t, evs)                                          # 그 눌림의 첫 소식은 언제나 '눌림 시작'
            lv = [e for e in evs if isinstance(e, float)]
            assert lv == sorted(lv), (t, evs)                                           # 얕은 깊이부터
    d = df_of("443670.KQ")                                                              # 닿은 다음 날 같은 값이면 다시 알리지 않는다(닿았다는 기록은 남는다)
    nxt = fp.state(pd.concat([d, pd.DataFrame({"Close": [float(d.Close.iloc[-1])], "Volume": [1000.0]}, index=[pd.Timestamp("2026-12-16")])]))
    assert nxt["today"] == [] and nxt["touched"] == [0.382] and nxt["stage"] == "눌림" and nxt["days"] == 6
    d2 = df_of("047560.KQ")                                                             # 눌림이 확정된 다음 날도 '눌림 시작'을 또 알리지 않는다
    assert fp.state(pd.concat([d2, pd.DataFrame({"Close": [float(d2.Close.iloc[-1])], "Volume": [1000.0]}, index=[pd.Timestamp("2026-12-16")])]))["today"] == []
    seen = [e for n in range(fp.NEED_BARS, len(FX["481070.KQ"]) + 1) for s in [fp.state(df_of("481070.KQ", n))] if s for e in s["today"]]
    assert seen[-1] == "again"
    assert fp.state(pd.concat([df_of("481070.KQ"), pd.DataFrame({"Close": [1e9], "Volume": [1.0]}, index=[pd.Timestamp("2026-12-16")])])) is None   # 다시 간 다음 날부터는 조용


def test_board_order_and_broke():
    b = fp.board({t: df_of(t) for t in FX}, {"443670.KQ": "가"})
    assert [bool(x["today"]) for x in b] == sorted([bool(x["today"]) for x in b], reverse=True) and {x["ticker"] for x in b} == set(FX) - {"005930.KS"}
    assert next(x for x in b if x["ticker"] == "443670.KQ")["name"] == "가"
    d = df_of("443670.KQ")
    s0 = fp.state(d)
    broke = pd.concat([d, pd.DataFrame({"Close": [s0["start"] * 0.9], "Volume": [1000.0]}, index=[pd.Timestamp("2026-12-16")])])
    s = fp.state(broke)
    assert s["stage"] == "무효" and s["today"][-1] == "broke"
    assert fp.state(pd.concat([broke, pd.DataFrame({"Close": [s0["start"] * 0.9], "Volume": [1000.0]}, index=[pd.Timestamp("2026-12-17")])])) is None


def test_app_wiring(monkeypatch, tmp_path, capsys):
    import app
    monkeypatch.setattr(app, "FIB_PULLBACK_PATH", str(tmp_path / "fib.json"))
    for k, f in (("THEME_BASKETS_PATH", "tb.json"), ("THEME_BASKETS_SEEDED_PATH", "seeded.json"), ("WATCH_LIST_PATH", "wl.json")):
        monkeypatch.setattr(app, k, str(tmp_path / f))
    themes = [{"no": 1, "name": "테스트", "members": [{"ticker": t, "name": "이름" + t[:3]} for t in FX]}]
    dfs = {t: df_of(t) for t in FX}
    dfs["000000.KS"] = None
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set(FX) - {"047560.KQ"})
    msg = app._fib_pullback_save("2026-12-15", dfs, themes)
    assert "대상 4(mcap1000)" in msg and "살아 있는 눌림 3" in msg and "오늘 일 3" in msg
    j = json.loads(asyncio.run(app.fib_pullback_api()).body)
    assert j["ok"] and j["snapshot"]["day"] == "2026-12-15" and {r["name"] for r in j["snapshot"]["rows"]} == {"이름060", "이름443", "이름481"}
    assert j["again"] == {"0.382": 51.6, "0.5": 41.3, "0.618": 31.2} and all("mine" in r for r in j["snapshot"]["rows"]) and j["rule"]["gain"] == 1.5
    monkeypatch.setattr(app, "_get_mcap_allowed", lambda: set())                        # 허용목록을 못 받으면 전부 보고 그 사실을 남긴다
    assert "대상 5(themes_all)" in app._fib_pullback_save("2026-12-15", dfs, themes)
    assert "/api/fib-pullback" in app._BOT_READ_EXACT_PATHS and "/market" in {getattr(r, "path", None) for r in app.app.routes}
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("_fib_pullback_save(day, dfs, themes)") == 2 and src.count("_fib_pullback_only_blocking, day)") == 1
    assert src.count("fetch_history(t, days=FIB_FETCH_DAYS)") == 2 and app.FIB_FETCH_DAYS >= 400 and app.VERSION >= "v5.460"


def test_wave_money_v5461():
    """파동끼리 거래대금 — KH바텍 2번째 상승에서 가장 큰 날(12-09 1,088억) ÷ 1번째 상승의 가장 큰 날(11-30 1,484억) = 73%."""
    d = df_of("060720.KQ")
    s = fp.state(d)
    val = (d.Close * d.Volume) / 1e8
    assert (s["leg"], s["wave_top_eok"], s["wave_prev_pct"]) == (2, 1088, 73)
    assert round(val.loc["2026-12-09"]) == 1088 and round(val.loc["2026-11-30"]) == 1484 and round(1088 / 1484 * 100) == 73
    one = fp.state(df_of("443670.KQ"))
    assert one["leg"] == 1 and one["wave_prev_pct"] is None and one["wave_top_eok"] == 3743      # 첫 파동은 비교할 앞 파동이 없다
    v = (d.Close * d.Volume).to_numpy(dtype=float)
    legs = [{"start": 0, "peak": 0}, {"start": 3, "peak": 5}]
    assert fp.wave_money(v, legs, 2)["wave_prev_pct"] is None                                    # 앞 파동에 봉이 없으면 비율을 만들지 않는다
