"""v5.481 내일 후보(tomorrow_screen.py) — 실데이터 4종목(사용자 2026-12-22 책 저자 단타 재료, 12-21 종가) + 경계 + 화면 함수(node)."""
import gzip
import json
import os
import shutil
import subprocess

import pytest

import tomorrow_screen as tm

HERE = os.path.dirname(os.path.abspath(__file__))
FOUR = {k: [tuple(x) for x in v] for k, v in json.load(gzip.open(os.path.join(HERE, "test_fixtures", "tomorrow_4_20261221.json.gz"), "rt")).items()}


def test_values():
    assert (tm.RES_LOOKBACK, tm.NEAR_PCT, tm.VOL_LOOKBACK, tm.VOL_X, tm.MA_LONG, tm.MIN_BARS) == (20, 5.0, 50, 1.0, 230, 230)


def test_real_four_stocks():
    r = {k: tm.check(v) for k, v in FOUR.items()}
    # 케이엔알시스템: 띠 21,450~22,150 밑 −4.9%, 정배열·230선 위, 거래량 4.8배
    k = r["199430"]
    assert k["ok"] and k["vol_ok"] and (k["res_c"], k["res"]) == (21450.0, 22150.0) and k["gap_pct"] == 4.89 and k["vol_x"] == 4.77
    # TLB: 종가가 띠 안(종가 최고 46,850 위, 고가 최고 49,400 밑) — ①② 통과, 거래량은 평균 밑
    t = r["356860"]
    assert t["ok"] and not t["vol_ok"] and t["near"] and t["close"] > t["res_c"] and t["close"] < t["res"]
    # 비나텍: 기울어진 추세선 — 가로 띠로는 −12.9%라 못 잡는다(한계)
    assert not r["126340"]["near"] and r["126340"]["aligned"]
    # 에스에프에이반도체: 띠 근접은 맞지만 20일선 < 60일선
    s = r["036540"]
    assert s["near"] and not s["aligned"] and not s["ok"]


def _bars(closes, vol_last=100.0):
    out = []
    for i, c in enumerate(closes):
        out.append((f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", c, c * 1.01, c * 0.99, c, vol_last if i == len(closes) - 1 else 100.0))
    return out


def test_short_history_is_none():
    assert tm.check(_bars([100.0] * 229)) is None
    assert tm.check(_bars([100.0] * 230)) is not None


def test_near_band_edges():
    base = [100.0 + i * 0.2 for i in range(260)]          # 꾸준히 오르는 정배열
    top_c = max(base[-21:-1])
    top_h = max(c * 1.01 for c in base[-21:-1])
    # 띠 위로 나가면(종가 ≥ 고가 최고) 근접 아님 — 이미 뚫은 날
    assert not tm.check(_bars(base[:-1] + [top_h + 0.5]))["near"]
    # 종가 최고의 −5% 바로 위는 근접, 바로 밑은 아님
    assert tm.check(_bars(base[:-1] + [top_c * 0.951]))["near"]
    assert not tm.check(_bars(base[:-1] + [top_c * 0.949]))["near"]


def test_volume_star_and_sort_key():
    base = [100.0 + i * 0.2 for i in range(260)]
    c = base[-2]
    assert tm.check(_bars(base[:-1] + [c], vol_last=150.0))["vol_x"] == 1.5
    assert tm.check(_bars(base[:-1] + [c], vol_last=150.0))["vol_ok"]
    assert not tm.check(_bars(base[:-1] + [c], vol_last=99.0))["vol_ok"]


def test_page_functions():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    src = open(os.path.join(HERE, "static", "screen.html"), encoding="utf-8").read()

    def fn(name):
        i = src.index("function " + name + "("); j = src.index("{", i); d = 0
        for k in range(j, len(src)):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                return src[i:k + 1]
    js = "".join(fn(n) for n in ("esc", "tagHtml", "sgn", "won", "tmrKeep", "tmrHtml", "tmrStat")) + """
const h={code:'199430',name:'케이엔알시스템',close:20450,chg_pct:13.11,res_c:21450,res:22150,gap_pct:4.89,vol_x:4.77,vol_ok:true,supply_pct:23.2,year_high:45300,ma:{'230':19803}};
const j={day:'2026-12-21',stat:{stocks:2546,tomorrow:{near:300,aligned:900,ok:120,ok_vol:40}},tomorrow:[h]};
console.log(JSON.stringify([tmrHtml(h),tmrKeep(h,{vol:true}),tmrKeep({vol_ok:false},{vol:true}),tmrKeep({vol_ok:false},{vol:false}),tmrStat(j),tmrStat({day:'2026-12-18',stat:{stocks:1}})]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert "★" in out[0] and "21,450~22,150" in out[0] and "4.77배" in out[0] and "위 매물 23.2%" in out[0] and "warn" in out[0]
    assert out[1:4] == [True, False, True]
    assert "둘 다 120" in out[4] and "v5.481 전" in out[5]
    assert src.count("tm.map(tmrHtml)") == 1 and src.count("['scalp','swing','long','tmr']") == 1
