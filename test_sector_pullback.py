"""v5.507 시작된 섹터의 눌림 추적 — 규칙, 룩어헤드 없음, 장중 = 종가 계산과 같음, 화면 함수(node)."""
import json
import os
import shutil
import subprocess

import pytest

import sector_pullback as sp

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "static", "calendar.html"), encoding="utf-8").read()
D = [f"d{i:03d}" for i in range(90)]


def bar(closes, start=0, eok=100):
    out, p = {}, None
    for i, c in enumerate(closes):
        out[D[start + i]] = (float(c), eok, None if p is None else (c / p - 1) * 100)
        p = c
    return out


BASE = [120] * 10 + [100] + [104] * 9            # 20봉, 최저 종가 100(d010)


def test_walk_levels_reset_and_break():
    b = bar(BASE + [115, 200, 170, 161.8, 155, 149, 138, 210, 160, 150, 99])
    w = sp.walk(b, D[:31], 20)
    assert w["base"] == 100 and w["base_day"] == "d010" and w["state"] == "broke"
    assert [(e["d"], e["ev"]) for e in w["events"]] == [("d023", 0.382), ("d025", 0.5), ("d026", 0.618), ("d027", "again"), ("d028", 0.382), ("d029", 0.5), ("d030", "broke")]
    small = sp.walk(bar(BASE + [112, 118, 105, 101]), D[:24], 20)                       # +18%만 오른 종목은 선을 안 센다
    assert small["events"] == [] and small["depth"] > 0.9
    assert sp.walk({d: b[d] for d in D[14:31]}, D[:31], 20) is None                     # 앞 봉이 10개가 안 되면 판단 안 함
    assert sp.walk(bar(BASE + [115] + [200] * 60), D[:81], 20)["state"] == "done"


def test_run_no_lookahead_and_one_sector_per_stock():
    bars = {"A": bar(BASE + [115, 200, 160, 158, 157]), "B": bar(BASE + [104, 104, 104, 130, 131]), "C": bar(BASE + [104, 116, 170, 171, 140]), "E": bar(BASE + [130] * 5, eok=49)}
    rec = {"d020": {"sectors": [{"id": "s1", "name": "가", "flow": {"since": "d020", "n": 1}}], "starts": []},
           "d021": {"sectors": [{"id": "s1", "name": "가", "flow": {"since": "d020", "n": 2}}], "starts": [{"id": "s2", "name": "나"}]}}
    ev, now = sp.run(rec, {"s1": list("ABCE"), "s2": ["A", "B"]}, bars, {"A": "에이"}, 10, 50)
    got = {(r["t"], r["sector"]) for r in now}
    assert got == {("A", "가"), ("C", "가"), ("B", "나")}                                # A는 먼저 시작한 '가'에만, 거래대금 49억 E 없음, B는 d023이라 '나'(3거래일 안)
    assert [(e["n"], e["ev"], e["sector"]) for e in ev["d022"]] == [("에이", 0.382, "가")] and [e["t"] for e in ev["d024"]] == ["C"]
    # 앞 자료만 있어도 그날까지의 일은 같다(룩어헤드 없음)
    cut = {t: {d: v for d, v in b.items() if d <= "d022"} for t, b in bars.items()}
    ev2, _ = sp.run(rec, {"s1": list("ABCE"), "s2": ["A", "B"]}, cut, {"A": "에이"}, 10, 50)
    assert ev2["d022"] == ev["d022"]
    # 장중 계산 = 다음 날 종가로 확정했을 때와 같은 일
    _, n1 = sp.run(rec, {"s1": list("ABCE")}, {t: {d: v for d, v in b.items() if d <= "d023"} for t, b in bars.items()}, {}, 10, 50)
    lev, lnow = sp.live(n1, {t: b["d024"][0] for t, b in bars.items()})
    full, fnow = sp.run(rec, {"s1": list("ABCE")}, bars, {}, 10, 50)
    assert lev == full["d024"] and {(r["t"], r["depth"], r["hit"]) for r in lnow} == {(r["t"], r["depth"], r["hit"]) for r in fnow}


def test_live_again_and_broke():
    r = {"t": "A", "n": "a", "sector": "가", "start": "d", "base": 100, "peak": 200, "hit": 0.5, "close": 150, "depth": 0.5, "rise": 100, "levels": [1, 2, 3]}
    ev, out = sp.live([r], {"A": 210})
    assert ev[0]["ev"] == "again" and out[0]["peak"] == 210 and out[0]["hit"] is None and out[0]["levels"][1] == 155
    ev, out = sp.live([r], {"A": 99})
    assert ev[0]["ev"] == "broke" and out == []
    assert sp.live([r], {}) == ([], [r]) and sp.live([{**r, "hit": None}], {"A": 99}) == ([], [])


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_js():
    blk = SRC[SRC.index("const esc="):SRC.index("// ── 순수 함수(")] + SRC[SRC.index("// ── 순수 함수("):SRC.index("// ── 순수 함수 끝")]
    js = blk + """
const e=(n,ev)=>({t:'000001.KQ',n,sector:'희토류',start:'2026-12-23',ev}),r=(n,depth,start,zone)=>({t:'000001.KQ',n,sector:'희토류',start,zone:zone||null,depth,peak:200,base:100,close:150,levels:[162,150,138]});
console.log(JSON.stringify([pullLine([e('<a>',0.5),e('b',0.382),e('c','again')]),pullLine([e('c','broke')]),pullLine(undefined),pullRow(e('가',0.618)),pullRow(e('가','broke')),
 trackHtml({day:'2026-12-24',live:false,rows:[r('옛것',0.7,'2026-12-01',0.618),r('새것',0.51,'2026-12-23',0.5),r('얕음',0.2,'2026-12-23'),r('작게오름',0.9,'2026-12-23')]})]))"""
    o = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert "눌림 2종목" in o[0] and "눌림 &lt;a&gt; 0.5 외 1" in o[0] and o[1] == "" and o[2] == ""
    assert "0.618 도착" in o[3] and "바닥 깨짐" in o[4]
    t = o[5]
    assert "지금 눌림 구간 2종목" in t and t.index("새것") < t.index("옛것") < t.index("얕음") and "덜 눌린 종목 2개" in t and "12월 24일 종가" in t and "0.5 구간" in t and "0.618 아래" in t
