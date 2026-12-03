"""v5.409 지지·저항 지금(sr_now) — 순수 함수 + 회사 정보 페이지 글(node).

실데이터: test_fixtures/track_doosan_034020_20261202.json.gz(naver 통합 일봉 → app._downcast).
사보타주(2026-12-03, PYTHONDONTWRITEBYTECODE=1, FAIL 확인 후 원복) — SABOTAGE.
"""
from __future__ import annotations

import gzip
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import sr_now as sr

ROOT = os.path.dirname(os.path.abspath(__file__))


def _df(rows):
    """rows = [(시, 고, 저, 종, 거래량)] — 날짜는 영업일로."""
    idx = pd.bdate_range("2026-01-05", periods=len(rows))
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=idx)


def _base(n=25, px=100.0, vol=100):
    return [(px, px * 1.01, px * 0.99, px, vol) for _ in range(n)]


def test_ref_needs_double_avg_volume():
    rows = _base()
    rows[22] = (100, 110, 99, 102, 199)        # 1.99배 — 기준봉 아님
    assert sr.ref_bars(sr._bars(_df(rows)), 25) == []
    rows[22] = (100, 110, 99, 102, 200)        # 정확히 2배 — 기준봉
    assert [k for k, _ in sr.ref_bars(sr._bars(_df(rows)), 25)] == [22]


def test_zones_wicks_and_sides():
    rows = _base(30)
    rows[22] = (100, 112, 95, 104, 500)        # 윗꼬리 104~112, 아랫꼬리 95~100
    r = sr.analyze(_df(rows))
    assert [(z["lo"], z["hi"], z["kind"]) for z in r["resistance"]] == [(104, 112, "윗꼬리")]
    assert [(z["lo"], z["hi"], z["kind"]) for z in r["support"]] == [(95, 100, "아랫꼬리")] or r["inside"]
    z = r["resistance"][0]
    assert abs(z["dist_pct"] - 4.0) < 1e-9 and abs(z["width_pct"] - (112 / 104 - 1) * 100) < 1e-9 and z["ref_mult"] == 5.0


def test_wide_flag_over_10pct():
    rows = _base(30)
    rows[22] = (100, 112.5, 99, 101, 500)      # 윗꼬리 101~112.5 = 11.4% → 넓음
    rows[-1] = (95, 96, 94, 95, 100)
    up = lambda: [z for z in sr.analyze(_df(rows))["resistance"] if z["kind"] == "윗꼬리"][0]
    assert up()["wide"] is True
    rows[22] = (100, 111.0, 99, 101, 500)      # 101~111 = 9.9% — 10% 아래 경계
    assert up()["wide"] is False


def test_breakout_event_volume_half():
    rows = _base(30)
    rows[22] = (100, 105, 99, 101, 1000)       # 윗꼬리 101~105, 거래량 1000
    rows[-1] = (104, 108, 103, 107, 500)       # 마지막 봉 종가 107 > 105, 거래량 0.5배
    ev = [e for e in sr.analyze(_df(rows))["events"] if e["kind"] == "돌파"]
    # 아랫꼬리 99~100도 같이 넘지만 한 봉 한 방향 하나(더 먼 105 구간)
    assert len(ev) == 1 and ev[0]["days_ago"] == 0 and ev[0]["hi"] == 105 and abs(ev[0]["ratio"] - 0.5) < 1e-12 and ev[0]["vol_ok"]
    rows[-1] = (104, 108, 103, 107, 499)
    assert not [e for e in sr.analyze(_df(rows))["events"] if e["kind"] == "돌파"][0]["vol_ok"]


def test_event_holding_and_failed():
    rows = _base(30)
    rows[22] = (100, 105, 99, 101, 1000)
    rows[-3] = (104, 108, 103, 107, 600)       # 돌파
    rows[-2] = (107, 108, 105, 106, 100)
    rows[-1] = (106, 107, 101, 101.5, 100)     # 101.5 < 105×0.97=101.85 → 되밀림
    e = [e for e in sr.analyze(_df(rows))["events"] if e["kind"] == "돌파"][0]
    assert e["days_ago"] == 2 and e["holding"] is False
    rows[-1] = (106, 107, 101, 102, 100)       # 102 ≥ 101.85 → 유지
    assert [e for e in sr.analyze(_df(rows))["events"] if e["kind"] == "돌파"][0]["holding"] is True


def test_breakdown_event():
    rows = _base(30)
    rows[22] = (100, 101, 94, 99, 1000)        # 아랫꼬리 94~99
    rows[-1] = (95, 96, 90, 92, 800)           # 종가 92 < 94
    ev = sr.analyze(_df(rows))["events"]
    assert [e["kind"] for e in ev] == ["이탈"] and ev[0]["lo"] == 94


def test_unfilled_gap():
    rows = _base(30)
    rows[24] = (105, 106, 104, 105, 100)       # 23 고가 101 → 24 저가 104 : 위로 갭
    for k in range(25, 30):
        rows[k] = (106, 107, 103, 106, 100)    # 저가 103 > 101 → 안 메워짐, 갭 101~103
    r = sr.analyze(_df(rows))
    assert [(g["lo"], g["hi"]) for g in r["gaps_below"]] == [(101.0, 103)]
    rows[27] = (106, 107, 100.5, 106, 100)     # 메워짐
    assert sr.analyze(_df(rows))["gaps_below"] == []


def test_short_history():
    assert "미만" in sr.analyze(_df(_base(21)))["error"]


def _real():
    rows = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt"))
    return pd.DataFrame([r[1:] for r in rows], columns=["Open", "High", "Low", "Close", "Volume"], index=pd.DatetimeIndex([r[0] for r in rows]))


def test_real_doosan_20261202():
    r = sr.analyze(_real())
    assert r["date"] == "2026-12-02" and r["close"] == 47950
    assert [(z["lo"], z["hi"], z["ref_date"]) for z in r["resistance"][:2]] == [(53400, 56700, "2026-10-29"), (60600, 60800, "2026-10-29")]
    assert [(g["lo"], g["hi"]) for g in r["gaps_below"]] == [(47400, 47500), (44100, 45100)]
    assert all(z["hi"] < 47950 for z in r["support"]) and all(z["lo"] > 47950 for z in r["resistance"])


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_page_text():
    src = open(os.path.join(ROOT, "static", "company.html"), encoding="utf-8").read()
    pre = "function fmtNum(x){if(x==null||!isFinite(x))return '—';return Math.abs(x)>=100?Math.round(x).toLocaleString('en-US'):(+x).toLocaleString('en-US',{maximumFractionDigits:2})}"
    ev = [{"date": "2026-11-30", "kind": "돌파", "lo": 473000, "hi": 549000, "ref_date": "2026-01-26", "ratio": 0.2, "vol_ok": False, "days_ago": 2, "holding": True},
          {"date": "2026-12-02", "kind": "돌파", "lo": 1, "hi": 2, "ref_date": "2026-11-02", "ratio": 0.62, "vol_ok": True, "days_ago": 0, "holding": True},
          {"date": "2026-11-27", "kind": "돌파", "lo": 1, "hi": 2, "ref_date": "2026-11-02", "ratio": 0.7, "vol_ok": True, "days_ago": 3, "holding": False}]
    js = pre + _fn(src, "srText") + f"console.log(JSON.stringify({json.dumps(ev)}.map(srText)))"
    out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert out[0] == "11-30 2거래일 전 종가 돌파 — 473,000~549,000 (기준봉 26-01-26) · 거래량 0.20배 ✗ 절반 미만 · 그 뒤 구간 위 유지 중"
    assert "오늘(마지막 봉)" in out[1] and "✓ 절반 이상" in out[1] and "다음 며칠 종가·거래량으로 확인" in out[1]
    assert "되밀림" in out[2]
    assert src.count("+srHTML(j)+") == 1 and 'id="sr"' in src


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_company_card_real_doosan():
    """회사 정보 페이지 카드 — 실데이터 결과(두산 12-02)를 그대로 넣어 그린다."""
    src = open(os.path.join(ROOT, "static", "company.html"), encoding="utf-8").read()
    pre = ("const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'})[c]);"
           + "".join(_fn(src, n) for n in ("fmtPct", "fmtNum", "srRow", "srText", "srHTML")))
    j = {"price": {"sr": sr.analyze(_real())}}
    h = json.loads(subprocess.run(["node", "-"], input=pre + f"console.log(JSON.stringify(srHTML({json.dumps(j)})))",
                                  capture_output=True, text=True, check=True).stdout)
    assert 'id="sr"' in h and "2026-12-02 종가 47,950" in h and "53,400~56,700" in h and "+11.4%" in h
    assert "47,400~47,500" in h and h.count("<tr><td class=\"mono\">") == 3


SABOTAGE = """
1. REF_MULT 비교 >= → >                                  → test_ref_needs_double_avg_volume FAIL
2. WIDE 문턱 10 → 9                                       → test_wide_flag_over_10pct FAIL(처음 통과 — 8.9% 픽스처라 못 잡음 → 9.9%로)
3. VOL_HALF 비교 >= → >                                    → test_breakout_event_volume_half FAIL(처음 통과 — 주석이 assert 뒷부분을 지움 → 고침)
7. 한 봉 여러 구간 → 하나만 고르기 제거                     → test_breakout_event_volume_half·test_breakdown_event FAIL
4. 돌파 뒤 유지 판정에서 HOLD_PCT 무시                      → test_event_holding_and_failed FAIL
5. 갭 '안 메워짐' 조건 제거                                 → test_unfilled_gap FAIL
6. 화면 srText ✓/✗ 뒤집기                                   → test_page_text FAIL
"""
