"""v5.474 조건검색 스윙(책 Figure 104) · 장투(Figure 108). 실데이터 = 두산에너빌리티 일봉 1,386봉(track 픽스처)을 하루씩 잘라 판정."""
import gzip
import json
import os
import shutil
import subprocess

import pytest

import app
import long_screen as lg
import swing_screen as sw

HERE = os.path.dirname(os.path.abspath(__file__))
B = [tuple(x) for x in json.load(gzip.open(os.path.join(HERE, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt"))]
SRC = open(os.path.join(HERE, "static", "screen.html"), encoding="utf-8").read()


def _sma(xs, n, end):
    return sum(xs[end - n + 1:end + 1]) / n


def test_book_values():
    assert (sw.VMA, sw.NEW_HIGH_VOL_N, sw.WITHIN, sw.G_LOOKBACK, sw.G_MIN_PCT, sw.MA_NEAR, sw.NEAR_PCT) == ((5, 20, 60), 20, 5, 20, 5.0, 5, 2.0)
    assert (lg.A_MA, lg.A_AGO, lg.C_MA, lg.C_AGO, lg.E_PCT, lg.F_PCT, lg.L_WINDOW, lg.L_X, lg.L_TIMES, lg.G_MIN_CLOSE) == \
        ((240, 120, 60), 5, (120, 240, 500), 99, 5.0, 10.0, 299, 5.0, 5, 1500)
    assert lg.MIN_BARS == 599 and sw.MIN_BARS == 60
    assert sw.check(B[:59]) is None and lg.check(B[:598]) is None


def test_swing_real_doosan_definition():
    hits = [k for k in range(60, len(B) + 1) if (r := sw.check(B[:k])) and r["ok"]]
    assert len(hits) >= 10, "두산 5년치에서 스윙 조건이 거의 안 걸리면 판정이 이상하다"
    for k in hits:                                                # 정의를 원래 숫자로 다시 확인
        c = [b[4] for b in B[:k]]
        v = [b[5] for b in B[:k]]
        last = k - 1
        assert _sma(v, 60, last) < _sma(v, 20, last) < _sma(v, 5, last)
        assert any(v[i] >= max(v[i - 19:i + 1]) for i in range(last - 4, last + 1))
        assert abs(c[last] / _sma(c, 5, last) - 1) <= 0.02 + 1e-9
    r = sw.check(B[:hits[-1]])
    b = r["base"]
    assert b["ago"] <= 4 and b["half"] == round((b["open"] + b["close"]) / 2, 2) and r["now"]["zone"]


def test_swing_base_fields_synthetic():
    bars = [(f"d{i:03d}", 100, 101, 99, 100, 1000) for i in range(60)]
    bars[57] = ("d057", 100, 120, 99, 110, 10000)                   # 기준봉: 시가 100 · 고가 120 · 종가 110
    bars[58] = ("d058", 109, 110, 105, 106, 4000)
    bars[59] = ("d059", 106, 107, 104, 105, 5000)
    r = sw.check(bars)
    b = r["base"]
    assert r["f"] and b["date"] == "d057" and b["ago"] == 2 and b["bull"] and b["half"] == 105.0
    assert b["pull_vol_x"] == 0.5 and b["pull_ok"] is True                # 눌림 최대 거래량 5,000 = ½
    assert b["upper_wick"] == round(10 / 21, 2)
    assert r["now"]["zone"] == "몸통 절반 위" and r["now"]["above_230"] is None
    bars[59] = ("d059", 106, 107, 99, 99.5, 5000)
    assert sw.check(bars)["now"]["zone"] == "발바닥 아래"


def test_long_real_doosan_conditions():
    cnt = {k: 0 for k in "aceflg"}
    for k in range(599, len(B) + 1):
        r = lg.check(B[:k])
        for x in cnt:
            cnt[x] += r[x]
        if r["a"]:
            c = [b[4] for b in B[:k]]
            e = k - 1 - 5
            assert _sma(c, 240, e) < _sma(c, 120, e) < _sma(c, 60, e)
        if r["c"]:
            c = [b[4] for b in B[:k]]
            e = k - 1 - 99
            assert _sma(c, 120, e) < _sma(c, 240, e) < _sma(c, 500, e)
    # 조건마다 참·거짓이 둘 다 나와야(한쪽으로만 쏠리면 정의가 망가진 것) — G(1,500원↑)는 두산이라 늘 참
    for x in "acefl":
        assert 0 < cnt[x] < len(B) - 598, (x, cnt)
    assert cnt["g"] == len(B) - 598


def test_long_spike_and_base_synthetic():
    bars = [(f"d{i:03d}", 2000, 2010, 1990, 2000, 1000) for i in range(600)]
    for i in (350, 400, 450, 500, 550):                                 # 299봉 창(301~599) 안
        bars[i] = (bars[i][0], 2000, 2300, 1990, 2250, 6000)          # 전봉의 6배 — 5번
    r = lg.check(bars)
    assert r["spikes"] == 5 and r["l"] and r["last_spike"] == "d550"
    assert r["base"]["date"] == "d550" and r["base"]["ago"] == 49 and r["base"]["bull"] and r["base"]["body_gt_wick"]
    bars[550] = (bars[550][0], 2000, 2300, 1990, 2250, 4999)          # 5배 미만이면 4번
    assert lg.check(bars)["spikes"] == 4 and not lg.check(bars)["l"]
    cheap = [(d, o / 2, h / 2, l / 2, c / 2, v) for d, o, h, l, c, v in bars]
    assert lg.check(cheap)["g"] is False                               # 1,000원대는 G 탈락
    bars[550] = (bars[550][0], 2000, 2300, 1990, 2250, 6000)
    bars[300] = (bars[300][0], 2000, 2300, 1990, 2250, 6000)             # 창 밖(300번째)은 안 센다
    assert lg.check(bars)["spikes"] == 5


def test_build_end_to_end(monkeypatch, tmp_path):
    """하루 한 번 만들기 — 전 종목(실데이터 줄) → 종목별 일봉(두산 실데이터) → 파일·API."""
    import pandas as pd
    from fastapi.testclient import TestClient
    pages = [tuple(x) for x in json.load(gzip.open(os.path.join(HERE, "test_fixtures", "naver_marketvalue_rows_20261215.json.gz"), "rt"))]
    monkeypatch.setattr(app.naver_kr, "fetch_market_pages", lambda *a, **k: (pages, {"total": len(pages), "failed_pages": 0}))
    hit_day = next(B[k - 1][0] for k in range(len(B), 600, -1) if sw.check(B[:k])["ok"])
    df = pd.DataFrame([b[1:] for b in B], columns=["Open", "High", "Low", "Close", "Volume"], index=pd.to_datetime([b[0] for b in B]))
    monkeypatch.setattr(app.naver_kr, "fetch_history", lambda t, days=0: df.copy())
    monkeypatch.setattr(app, "SCREEN_DAILY_PATH", str(tmp_path / "sd.json"))
    msg = app._screen_daily_build_blocking(hit_day)
    data = json.load(open(tmp_path / "sd.json", encoding="utf-8"))["days"][hit_day]
    targets = 5                                                        # 픽스처 11줄 중 ETF 6개 빠짐
    assert data["stat"]["stocks"] == targets and data["stat"]["fail"] == 0
    assert len(data["swing"]) == targets and all(h["ok"] for h in data["swing"]), msg   # 다 두산 일봉이라 다 걸린다
    # v5.481 내일 후보 — 같은 일봉으로 같이 판정(5종목 다 같은 두산이라 걸리면 5, 안 걸리면 0)
    import tomorrow_screen as tm
    t = tm.check(B[:[b[0] for b in B].index(hit_day) + 1])
    assert data["stat"]["tomorrow"]["ok"] == (targets if t["ok"] else 0) and len(data["tomorrow"]) == data["stat"]["tomorrow"]["ok"]
    assert data["stat"]["tomorrow"]["near"] == (targets if t["near"] else 0) and "내일 후보" in msg
    c = TestClient(app.app)
    monkeypatch.setattr(app, "_auth_gate", None, raising=False)
    r = c.get("/api/screen-daily", headers={"X-API-Token": os.environ.get("API_READ_TOKEN", "")})
    if r.status_code == 200:
        assert r.json()["day"] == hit_day


def test_routes_and_scheduler():
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert "/api/screen-daily" in paths
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("await _maybe_build_screen_daily()") == 1


def test_page_pure_functions():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    def fn(name):
        i = SRC.index("function " + name + "("); j = SRC.index("{", i); d = 0
        for k in range(j, len(SRC)):
            d += (SRC[k] == "{") - (SRC[k] == "}")
            if d == 0:
                return SRC[i:k + 1]
    r_sw = sw.check(B[:next(k for k in range(len(B), 600, -1) if sw.check(B[:k])["ok"])])
    r_lg = lg.check(B)
    js = "".join(fn(n) for n in ("esc", "tagHtml", "sgn", "won", "md", "swingKeep", "longKeep", "swingHtml", "longHtml", "dailyStat")) + f"""
const s={json.dumps({"code": "034020", "name": "두산<b>", **r_sw})}, l={json.dumps({"code": "034020", "name": "두산", **r_lg})};
console.log(JSON.stringify([swingHtml(s), longHtml(l), swingKeep({{ok_g:false}},{{g:true}}), swingKeep({{ok_g:true,base:{{pull_ok:false}}}},{{g:true,pull:true}}),
  longKeep({{ok_f:true,now:{{above_230:false}}}},{{f:true,above:true}}), longKeep({{ok_f:true,now:{{above_230:true}}}},{{f:true,above:true}}),
  dailyStat({{day:null}},'swing')]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert "&lt;b&gt;" in out[0] and "기준봉" in out[0] and "머리" in out[0] and "발바닥" in out[0]
    assert 'href="/company?q=034020"' in out[0] and "230선" in out[1] and "거래량 5배" in out[1]
    assert out[2:6] == [False, False, False, True] and "기록이 없어" in out[6]
