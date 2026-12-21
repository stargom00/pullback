"""v5.475 책 기법 모의투자(book_mock.py) — 규칙을 합성 봉으로 하나씩, 그리고 두산 실데이터 전 구간으로 회계가 맞는지."""
import gzip
import json
import os
import shutil
import subprocess

import pytest

import book_mock as bm
import swing_screen as sw
import long_screen as lg

HERE = os.path.dirname(os.path.abspath(__file__))
DOOSAN = [tuple(x) for x in json.load(gzip.open(os.path.join(HERE, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt"))]


def _days(n):
    from datetime import date, timedelta
    d, out = date(2026, 1, 5), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


@pytest.fixture
def foot_mode(monkeypatch):
    """v5.475~478 S1 손절 = 발바닥 — 그 시절 규칙 테스트(v5.479부터 기본은 몸통 절반)."""
    monkeypatch.setattr(bm, "S1_STOP", "foot")


def _hit(code, base):
    return {"code": code, "name": code, "base": base}


def test_values_and_book_numbers():
    assert (bm.MAX_POS, bm.STOCK_FRAC, bm.MA_EXIT, bm.LT_TAKE, bm.SC_STOP) == (3, 0.20, 5, (0.5, 1.0), 0.02)
    assert set(bm.ACCOUNTS) == {"S1", "S2", "LT", "SC"}


def test_s1_buy_half_exit(foot_mode):
    D = _days(14)
    # 기준봉(D5) 시가 100 · 고가 130 · 종가 120 → 다음 날들 눌림
    o = [100] * 5 + [100, 118, 112, 108, 109, 125, 131, 126, 110]
    c = [100] * 5 + [120, 113, 109, 108, 112, 128, 129, 120, 104]
    rows = [(D[i], o[i], max(o[i], c[i]) + (10 if i in (5, 11) else 1), min(o[i], c[i]) - 1, c[i]) for i in range(14)]
    bars = {"A": bm.make_bars(rows)}
    st = bm.new_state(D[0], "t")
    base = {"date": D[5], "open": 100.0, "high": rows[5][2], "close": 120.0, "vol": 1e6, "bull": True}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, bars, {"swing": [_hit("A", base)] if i == 6 else []})
    a = st["accounts"]["S1"]
    ev = [e["t"] for c in a["closed"] for e in c["events"]] + [e["t"] for p in a["pos"].values() for e in p["events"]]
    assert ev[0] == "buy" and "half" in ev, ev
    buy = next(e for c in a["closed"] + list(a["pos"].values()) for e in c["events"] if e["t"] == "buy")
    # D6 종가 113 > MA5(=(100*3+120+113)/5=106.6)? 아니면 D7 종가 109 < MA5 → D8 시가 매수
    assert buy["day"] == D[9]          # D8 종가 108 < 5일선 110 → D9 시가(D6·D7은 아직 5일선 위)
    cash_ok = a["cash"] + sum(p["shares"] * p["last"] for p in a["pos"].values())
    assert abs(cash_ok - a["last_eq"]) <= 3


def test_s2_limit_and_broke():
    D = _days(8)
    rows = [(D[0], 100, 101, 99, 100), (D[1], 100, 131, 99, 125), (D[2], 124, 126, 110, 112), (D[3], 111, 112, 99, 103),
            (D[4], 103, 108, 102, 107), (D[5], 107, 132, 106, 131), (D[6], 130, 131, 120, 121), (D[7], 120, 121, 95, 96)]
    bars = {"A": bm.make_bars(rows)}
    st = bm.new_state(D[0], "t")
    base = {"date": D[1], "open": 100.0, "high": 131.0, "close": 125.0, "vol": 1e6, "bull": True}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, bars, {"swing": [_hit("A", base)] if i == 2 else []})
    a = st["accounts"]["S2"]
    allp = a["closed"] + list(a["pos"].values())
    buy = allp[0]["events"][0]
    assert buy["day"] == D[3] and buy["px"] == round(100 * 1.002, 2)            # 저가 99가 발바닥 100에 닿은 날, 발바닥 가격
    half = [e for e in allp[0]["events"] if e["t"] == "half"]
    assert half and half[0]["day"] == D[5] and half[0]["px"] == 131.0          # 머리 131에 닿음
    # 갭 하락으로 시가가 발바닥 아래면 안 산다
    st2 = bm.new_state(D[0], "t")
    rows2 = rows[:3] + [(D[3], 95, 98, 94, 97)] + rows[4:]
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st2, d, {"A": bm.make_bars(rows2)}, {"swing": [_hit("A", base)] if i == 2 else []})
    assert not st2["accounts"]["S2"]["pos"] and not st2["accounts"]["S2"]["closed"]
    assert list(st2["accounts"]["S2"]["missed"].values())[0]["why"] == "broke"


def test_stop_on_close_below_foot(foot_mode):
    D = _days(12)
    rows = [(D[i], 100, 101, 99, 100) for i in range(4)] + [
        (D[4], 100, 131, 99, 125), (D[5], 124, 126, 101, 103), (D[6], 103, 104, 101, 102),
        (D[7], 102, 103, 95, 96), (D[8], 94, 95, 90, 91), (D[9], 91, 92, 90, 91), (D[10], 91, 92, 90, 91), (D[11], 91, 92, 90, 91)]
    st = bm.new_state(D[0], "t")
    base = {"date": D[4], "open": 100.0, "high": 131.0, "close": 125.0, "vol": 1e6, "bull": True}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, {"A": bm.make_bars(rows)}, {"swing": [_hit("A", base)] if i == 4 else []})
    a = st["accounts"]["S1"]
    # D5 종가 103 < 5일선 105.6 → D6 시가 103 매수 · D7 종가 96 < 발바닥 100 → D8 시가 94 손절
    assert len(a["closed"]) == 1 and a["closed"][0]["how"] == "stop" and a["closed"][0]["entry_day"] == D[6]
    assert a["closed"][0]["exit_day"] == D[8] and a["closed"][0]["events"][-1]["px"] == 94.0


def test_long_takes_thirds():
    D = _days(8)
    rows = [(D[0], 1000, 1010, 990, 1000), (D[1], 1000, 1010, 990, 1005), (D[2], 1005, 1010, 995, 1000),
            (D[3], 1000, 1600, 1000, 1550), (D[4], 1550, 2100, 1500, 2050), (D[5], 2050, 2060, 1990, 2000),
            (D[6], 2000, 2010, 990, 995), (D[7], 990, 995, 980, 985)]
    st = bm.new_state(D[0], "t")
    base = {"date": "2025-06-01", "open": 1000.0, "high": 1200.0, "close": 1150.0, "vol": 1e6, "bull": True, "body_gt_wick": True}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, {"A": bm.make_bars(rows)}, {"long": [_hit("A", base)] if i == 1 else []})
    a = st["accounts"]["LT"]
    evs = [e for c in a["closed"] for e in c["events"]]
    assert [e["t"] for e in evs] == ["buy", "take", "take", "stop"], evs
    assert evs[0]["day"] == D[2] and evs[1]["day"] == D[3] and evs[2]["day"] == D[4]


def test_scalp_day():
    st = bm.new_state("2026-12-18", "t")
    m = {"A": [["0905", 100, 101, 99, 100, 10], ["0906", 101, 102, 100, 101, 10], ["0907", 101, 101, 98, 98.5, 10], ["1519", 99, 99, 98, 98.6, 5]],
         "B": [["0910", 50, 51, 49, 50, 10], ["0911", 50, 52, 50, 51.5, 10], ["1519", 53, 54, 52, 53, 5], ["1530", 60, 60, 60, 60, 5]]}
    hits = [{"code": "A", "name": "A", "first_at": "0905"}, {"code": "B", "name": "B", "first_at": "0910"},
            {"code": "C", "name": "C", "first_at": "0920"}]
    bm.scalp_day(st, "2026-12-21", hits, m)
    a = st["accounts"]["SC"]
    by = {c["code"]: c for c in a["closed"]}
    assert by["A"]["how"] == "stop" and by["A"]["events"][-1]["px"] == round(101 * 1.002 * 0.98, 2) and by["A"]["entry_at"] == "0906"
    assert by["B"]["how"] == "close" and by["B"]["exit_at"] == "1519" and by["B"]["events"][-1]["px"] == 53.0   # 15:30 봉은 안 씀
    assert a["missed"]["C|2026-12-21"]["why"] == "no_minutes"
    assert a["last_eq"] == a["cash"] == bm.SEED_KRW + sum(c["pnl"] for c in a["closed"])


def test_real_doosan_accounting():
    """두산 전 구간을 하루씩 — 스윙·장투 검색 결과를 그날 후보로. 현금이 음수가 되거나 평가액이 어긋나면 안 된다."""
    bars = {"034020": bm.make_bars([r[:5] for r in DOOSAN])}
    st = bm.new_state(DOOSAN[100][0], "t")
    n_sw = 0
    for k in range(101, len(DOOSAN)):
        d = DOOSAN[k][0]
        s = sw.check(DOOSAN[:k + 1])
        l = lg.check(DOOSAN[:k + 1]) if k + 1 >= lg.MIN_BARS else None
        cands = {"swing": [{"code": "034020", "name": "두산", **s}] if s and s["ok"] else [],
                 "long": [{"code": "034020", "name": "두산", **l}] if l and l["ok"] else []}
        n_sw += bool(cands["swing"])
        bm.advance_day(st, d, bars, cands)
        for key in ("S1", "S2", "LT"):
            a = st["accounts"][key]
            assert a["cash"] >= 0
            eq = a["cash"] + sum(int(round(p["shares"] * p["last"])) for p in a["pos"].values())
            assert eq == a["last_eq"]
    trades = st["accounts"]["S1"]["closed"] + st["accounts"]["S2"]["closed"]
    assert n_sw >= 10 and len(trades) >= 5, (n_sw, len(trades))
    for c in trades:
        bought = sum(e["sh"] for e in c["events"] if e["t"] == "buy")
        sold = sum(e["sh"] for e in c["events"] if e["t"] != "buy")
        assert bought == sold and c["pnl"] == c["got"] - c["paid"]
    v = bm.view(st)
    assert set(v["accounts"]) == set(bm.ACCOUNTS)


def test_page_book_functions():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "mock.html"), encoding="utf-8").read()
    def fn(name):
        i = src.index("function " + name + "("); j = src.index("{", i); d = 0
        for k in range(j, len(src)):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                return src[i:k + 1]
    pre = src[src.index("const esc="):src.index("\n", src.index("const esc="))] + "\n" + fn("won") + fn("md")
    js = pre + src[src.index("const EVB="):src.index("\n", src.index("const EVB="))] + "\n" + fn("bookTL") + fn("bookOrderText") + fn("bookWatchText") + """
console.log(JSON.stringify([bookTL({events:[{t:'buy',day:'2026-12-22',px:100,sh:3,at:'0906'},{t:'stop',day:'2026-12-22',px:98,sh:3}]}),
  bookOrderText({type:'sell',name:'두산',kind:'exit'}),bookWatchText({name:'두산',stop:12345},'S2'),bookWatchText({name:'두산',stop:1},'S1')]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out[0][0]["label"] == "매수 09:06" and out[0][1]["t"] == "add" and out[0][1]["label"] == "손절"
    assert out[1] == "두산 5일선 이탈 정리" and "12,345" in out[2] and "5일선" in out[3]
    assert src.count("onclick=\"group('B')\"") == 1 and src.count("fetch('/api/book-mock'") == 1


def test_swing_time_exit_after_20_days(foot_mode):
    D = _days(40)
    rows = [(D[i], 100, 101, 99, 100) for i in range(4)] + [(D[4], 100, 131, 99, 125), (D[5], 124, 125, 101, 103)] + \
        [(D[i], 104, 106, 103, 105) for i in range(6, 40)]
    st = bm.new_state(D[0], "t")
    base = {"date": D[4], "open": 100.0, "high": 131.0, "close": 125.0, "vol": 1e6, "bull": True}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, {"A": bm.make_bars(rows)}, {"swing": [_hit("A", base)] if i == 4 else []})
    c = st["accounts"]["S1"]["closed"]
    assert len(c) == 1 and c[0]["how"] == "time" and c[0]["entry_day"] == D[6] and c[0]["tdays"] == 20 == bm.TIME_EXIT_SWING


def test_same_code_two_bases_same_day_buys_once():
    """같은 종목의 다른 기준봉 S1 주문 둘이 같은 날 열리면 한 번만 산다 — 두 번째가 보유를 덮어쓰면 첫 매수 돈이 사라진다(2026-12-21 발견)."""
    st = bm.new_state("D0", "t")
    a = st["accounts"]["S1"]
    rows = [(f"D{i}", 100, 101, 99, 100) for i in range(8)]
    bars = {"X": bm.make_bars(rows)}
    for base in ("B1", "B2"):
        a["orders"].append({"type": "buy", "code": "X", "name": "X", "stop": 90.0, "target": 120.0, "base_date": base,
                            "from": "D5", "age": 0, "rank": 1.0, "made": "D5"})
    st["processed_through"] = "D5"
    bm.advance_day(st, "D6", bars, {})
    assert len(a["pos"]) == 1
    assert any(m["why"] == "held" for m in a["missed"].values())
    p = a["pos"]["X"]
    assert a["cash"] + p["paid"] == bm.SEED_KRW


def test_mock_chips_link_tradingview_v5478():
    """v5.478 사용자 "이거 종목 클릭하면 트뷰로 연결되게해줘" — 주문·후보·못 산 주문 칩과 보유 줄이 트레이딩뷰로."""
    import os
    import re
    import shutil
    import subprocess
    import pytest
    src = open(os.path.join(os.path.dirname(__file__), "static", "mock.html"), encoding="utf-8").read()
    assert src.count("tvChip(") == 4                     # 정의 1 + 주문·후보·못 산 주문 3
    if not shutil.which("node"):
        pytest.skip("node 없음")
    fn = re.search(r"^function tvChip\(.*$", src, re.M).group(0) + "\n" + re.search(r"^function coLink\(.*$", src, re.M).group(0)
    out = subprocess.run(["node", "-e", fn + "\nconsole.log(JSON.stringify([tvChip('005930','a','삼성 매수'),tvChip('AAPL','','애플'),coLink('0013V0')]))"],
                         capture_output=True, text=True, check=True).stdout
    a, b, c = __import__("json").loads(out)
    assert a.startswith('<a class="chip ui-nochip a" href="https://www.tradingview.com/chart/?symbol=KRX:005930"') and "삼성 매수" in a
    assert b == '<span class="chip ">애플</span>'
    assert "symbol=KRX:0013V0" in c and "/company?q=0013V0" in c


def test_ui_tv_app_mode_v5478():
    import os
    ui = open(os.path.join(os.path.dirname(__file__), "static", "ui.js"), encoding="utf-8").read()
    assert ui.count("tvAppClicks();") == 1 and "localStorage.getItem('uiTvApp') === '1'" in ui
    assert "Open link from clipboard" in ui and "ui-nochip" in ui


# ── v5.479~480 S1 손절선 = max(몸통 절반 × 0.97, 발바닥)
#    (사용자 2026-12-22 "공격형만 바꾸자. 책에서 나온대로." → "+-3%정도 여유" → "응 스윙이면 내려야지. 여유있게하자") ──
def _half_rows(D, after):
    return [(D[i], 100, 101, 99, 100) for i in range(4)] + [(D[4], 100, 131, 99, 125)] + after


BASE = {"open": 100.0, "high": 131.0, "close": 125.0, "vol": 1e6, "bull": True}
LINE = 112.5 * 0.97          # 109.125


def test_s1_stop_line_values():
    assert (bm.S1_STOP, bm.S1_BUF) == ("half3", 0.03)
    assert abs(bm._half(100, 125) - LINE) < 1e-9
    assert bm._half(100, 104) == 100.0          # 몸통이 작으면 −3%가 발바닥 아래 → 발바닥


def test_s1_half_stop_default_and_s2_keeps_foot():
    D = _days(6)
    rows = _half_rows(D, [(D[5], 124, 126, 121, 123)])
    st = bm.new_state(D[0], "t")
    base = {"date": D[4], **BASE}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, {"A": bm.make_bars(rows)}, {"swing": [_hit("A", base)] if i == 4 else []})
    w1 = list(st["accounts"]["S1"]["watch"].values())[0]
    w2 = list(st["accounts"]["S2"]["watch"].values())[0]
    assert abs(w1["stop"] - LINE) < 1e-9 and w1["stop_mode"] == "half3" and w2["stop"] == 100.0


def test_s1_stop_on_close_below_line():
    D = _days(12)
    # D8 종가 115 < 5일선 118.8 → D9 시가 115 매수 · D9 종가 110은 선(109.125) 위라 버팀 · D10 종가 108 < 선 → D11 시가 107 손절
    rows = _half_rows(D, [(D[5], 124, 126, 119, 120), (D[6], 120, 121, 117, 118), (D[7], 118, 119, 115, 116), (D[8], 116, 117, 114, 115),
                          (D[9], 115, 116, 109.5, 110), (D[10], 110, 111, 107, 108), (D[11], 107, 108, 106, 107)])
    st = bm.new_state(D[0], "t")
    base = {"date": D[4], **BASE}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, {"A": bm.make_bars(rows)}, {"swing": [_hit("A", base)] if i == 4 else []})
    c = st["accounts"]["S1"]["closed"]
    assert len(c) == 1 and c[0]["how"] == "stop" and c[0]["entry_day"] == D[9] and c[0]["exit_day"] == D[11]
    assert c[0]["events"][-1]["px"] == 107.0


def test_s1_candidate_broken_below_line_not_bought():
    D = _days(8)
    # 걸린 다음 날 종가 108 < 선 109.125 → 후보에서 지움 · 발바닥 기준이었다면 5일선 밑이라 샀을 자리
    rows = _half_rows(D, [(D[5], 124, 126, 107, 108), (D[6], 108, 109, 106, 107), (D[7], 107, 108, 106, 107)])
    st = bm.new_state(D[0], "t")
    base = {"date": D[4], **BASE}
    for i, d in enumerate(D[1:], 1):
        bm.advance_day(st, d, {"A": bm.make_bars(rows)}, {"swing": [_hit("A", base)] if i == 4 else []})
    a = st["accounts"]["S1"]
    assert not a["pos"] and not a["closed"] and list(a["missed"].values())[0]["why"] == "broke"


def test_s1_migrates_old_entries():
    D = _days(6)
    rows = _half_rows(D, [(D[5], 124, 126, 121, 123)])
    bars = {"A": bm.make_bars(rows), "B": bm.make_bars(rows[:4])}      # B는 기준봉 날 봉이 없음 → 발바닥 그대로
    st = bm.new_state(D[0], "t")
    a = st["accounts"]["S1"]
    a["watch"]["A|" + D[4]] = {"code": "A", "name": "A", "stop": 100.0, "target": 131.0, "base_date": D[4], "from": D[4], "age": 0, "rank": 1}
    a["watch"]["A|old"] = {"code": "A", "name": "A", "stop": 112.5, "stop_mode": "half", "target": 131.0, "base_date": D[4], "from": D[4], "age": 0, "rank": 1}
    a["orders"].append({"type": "buy", "code": "B", "name": "B", "stop": 100.0, "target": 131.0, "base_date": D[4], "made": D[4]})
    bm._s1_migrate(st, bars)
    for k in ("A|" + D[4], "A|old"):                                     # 옛 발바닥·v5.479 여유 없는 절반 둘 다
        assert abs(a["watch"][k]["stop"] - LINE) < 1e-9 and a["watch"][k]["stop_mode"] == "half3"
    assert (a["orders"][0]["stop"], a["orders"][0]["stop_mode"]) == (100.0, "foot")
    st2 = bm.new_state(D[0], "t")
    st2["accounts"]["S2"]["watch"]["A|x"] = {"code": "A", "stop": 100.0, "base_date": D[4]}
    bm._s1_migrate(st2, bars)
    assert "stop_mode" not in st2["accounts"]["S2"]["watch"]["A|x"]
