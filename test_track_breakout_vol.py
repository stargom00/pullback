"""v5.408 돌파 거래량 점검 — track_lines.breakout_volume + GET /api/track-lines/breakout-vol + 화면 volText.

실데이터 픽스처: test_fixtures/track_doosan_034020_20261202.json.gz(naver 통합 일봉 → app._downcast, 2021-04-07~2026-12-02).
사보타주 확인(2026-12-03, PYTHONDONTWRITEBYTECODE=1, FAIL 확인 후 원복) — 아래 SABOTAGE.
"""
from __future__ import annotations

import asyncio
import gzip
import json
import os
import shutil
import subprocess

import pandas as pd
import pytest

import app
import track_lines as tl

ROOT = os.path.dirname(os.path.abspath(__file__))
FLAT = {"id": "f", "ticker": "TEST", "p1": ["2026-01-05", 100.0], "p2": ["2026-02-05", 100.0], "scale": "log"}


def _df(rows):
    """rows = [(날짜, 고, 저, 종, 거래량)]."""
    return pd.DataFrame([r[1:] for r in rows], columns=["High", "Low", "Close", "Volume"],
                        index=pd.DatetimeIndex([r[0] for r in rows]))


BASE = [
    ("2026-01-02", 102, 98, 100, 5000),     # 선의 첫 점보다 앞 — 거래량이 커도 제외
    ("2026-01-05", 101, 97, 99, 300),
    ("2026-01-06", 160, 140, 150, 9000),    # 선(100)을 안 지나감 — 제외
    ("2026-01-07", 103, 99, 101, 1000),     # 기준봉(선을 지나간 봉 중 최대)
    ("2026-01-08", 102.9, 96, 98, 200),     # 고가 102.9 ≥ 97 · 저가 96 ≤ 103 → 지나감, 작음
]


def test_ref_is_max_volume_touching_bar_after_first_point():
    r = tl.breakout_volume(FLAT, _df(BASE + [("2026-01-09", 108, 101, 107, 600)]))
    assert r["reason"] is None and r["ref_date"] == "2026-01-07" and r["ref_vol"] == 1000
    assert r["bar_date"] == "2026-01-09" and abs(r["ratio"] - 0.6) < 1e-12 and r["ok"] is True
    assert abs(r["close_vs_line_pct"] - 7.0) < 1e-9


def test_half_boundary_and_below():
    assert tl.breakout_volume(FLAT, _df(BASE + [("2026-01-09", 108, 101, 107, 500)]))["ok"] is True     # 정확히 절반 = 통과
    r = tl.breakout_volume(FLAT, _df(BASE + [("2026-01-09", 108, 101, 107, 499)]))
    assert r["ok"] is False and r["ratio"] < 0.5


def test_judged_bar_is_not_its_own_ref():
    """판정 봉이 선을 지나가며 기준봉보다 크면 비율은 1보다 커야 한다(자기 자신을 기준봉으로 삼으면 1.0)."""
    r = tl.breakout_volume(FLAT, _df(BASE + [("2026-01-09", 108, 101, 107, 1500)]))
    assert r["ref_date"] == "2026-01-07" and abs(r["ratio"] - 1.5) < 1e-12


def test_touch_band_edges():
    """선 ±3% 경계: 저가 103(=100×1.03)은 지나감, 103.01은 안 지나감."""
    edge = [("2026-01-05", 110, 103.0, 105, 800), ("2026-01-06", 110, 103.01, 105, 5000), ("2026-01-07", 110, 104, 108, 400)]
    r = tl.breakout_volume(FLAT, _df(edge))
    assert r["ref_date"] == "2026-01-05" and r["ref_vol"] == 800


def test_no_ref_and_empty_are_reasons_not_numbers():
    r = tl.breakout_volume(FLAT, _df([("2026-01-05", 160, 140, 150, 100), ("2026-01-06", 160, 140, 150, 100)]))
    assert r["ok"] is None and r["ratio"] is None and "기준봉 없음" in r["reason"]
    assert tl.breakout_volume(FLAT, None)["reason"] == "일봉 없음"
    assert tl.breakout_volume(FLAT, _df([]))["reason"] == "일봉 없음"


def test_lookback_cap():
    """REF_LOOKBACK봉보다 앞의 봉은 기준봉 후보가 아니다."""
    days = pd.bdate_range("2026-01-05", periods=tl.REF_LOOKBACK + 3)
    rows = [(str(d.date()), 102, 98, 100, 100) for d in days]
    rows[0] = (rows[0][0], 102, 98, 100, 99999)      # 범위 밖(판정 봉에서 REF_LOOKBACK+2봉 전)
    rows[-1] = (rows[-1][0], 110, 104, 108, 60)
    r = tl.breakout_volume(FLAT, _df(rows))
    assert r["ref_vol"] == 100 and abs(r["ratio"] - 0.6) < 1e-12


def _real():
    rows = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "track_doosan_034020_20261202.json.gz"), "rt"))
    return pd.DataFrame([r[1:] for r in rows], columns=["Open", "High", "Low", "Close", "Volume"],
                        index=pd.DatetimeIndex([r[0] for r in rows]))


DOOSAN = {"id": "doosan-flat-25950", "ticker": "034020.KS", "p1": ["2021-06-01", 25950], "p2": ["2025-04-01", 25950], "scale": "log"}


def test_real_doosan_breakout_day():
    """두산에너빌리티 25,950 수평선 — 2025-04-24 종가 돌파(선 +3.7%). 기준봉 = 2025-02-14(5,555만 주), 0.13배 → 절반 미만."""
    df = _real()
    i = [str(x.date()) for x in df.index].index("2025-04-24")
    r = tl.breakout_volume(DOOSAN, df.iloc[:i + 1])
    assert r["ref_date"] == "2025-02-14" and int(r["ref_vol"]) == 55550816 and int(r["bar_vol"]) == 7151830
    assert r["ok"] is False and abs(r["ratio"] - 0.1287) < 1e-3
    # 오늘(2026-12-02)은 선에서 +85% — 최근 1년 안에 선을 지나간 봉이 없다
    assert "기준봉 없음" in tl.breakout_volume(DOOSAN, df)["reason"]


def test_endpoint(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "TRACK_LINES_PATH", str(tmp_path / "track_lines.json"))
    lines = [{**DOOSAN, "name": "두산에너빌리티", "label": "수평선", "kind": "flat", "status": "추적", "rev": 1},
             {**DOOSAN, "id": "gone", "name": "두산", "status": "종료", "rev": 1}]
    json.dump(lines, open(tmp_path / "track_lines.json", "w"))
    df = _real()
    cut = df.iloc[:[str(x.date()) for x in df.index].index("2025-04-24") + 1]
    calls = []
    monkeypatch.setattr(app, "_track_bars", lambda t, s: calls.append((t, str(s))) or cut)
    j = json.loads(asyncio.run(app.track_lines_breakout_vol("doosan-flat-25950,gone,nope")).body)
    assert j["ok"] and j["vol_half"] == 0.5 and set(j["lines"]) == {"doosan-flat-25950"}
    assert j["lines"]["doosan-flat-25950"]["ref_date"] == "2025-02-14" and j["unknown_ids"] == ["gone", "nope"]
    assert calls == [("034020.KS", "2021-04-17")]
    assert "/api/track-lines/breakout-vol" in app._BOT_READ_EXACT_PATHS


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_page_vol_text_real():
    src = open(os.path.join(ROOT, "static", "track.html"), encoding="utf-8").read()
    df = _real()
    i = [str(x.date()) for x in df.index].index("2025-04-24")
    cases = [tl.breakout_volume(DOOSAN, df.iloc[:i + 1]), tl.breakout_volume(DOOSAN, df),
             tl.breakout_volume(FLAT, _df(BASE + [("2026-01-09", 108, 101, 107, 600)]))]
    js = "".join(_fn(src, n) for n in ("volNum", "volText")) + f"console.log(JSON.stringify({json.dumps(cases)}.map(volText)))"
    out = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert "2025-04-24 715만 ÷ 기준봉 2025-02-14 5,555만 = 0.13배 ✗ 절반 미만" in out[0] and "선 위 3.7%" in out[0]
    assert out[1].endswith("선을 지나간 봉이 없음(기준봉 없음)")
    assert "0.60배 ✓ 절반 이상" in out[2] and "다음 며칠 거래량" in out[2]
    assert src.count("openLine(") >= 3          # 줄 클릭 · 근처 칩 · 정의


SABOTAGE = """
1. VOL_HALF 비교 >= → > (경계 포함 제거)                          → test_half_boundary_and_below FAIL
2. 첫 점 이전 봉 제외 조건 제거                                     → test_ref_is_max_volume_touching_bar_after_first_point FAIL
3. 지나감 판정 Low ≤ 선×(1+b) → Low < 선×(1+b)                    → test_touch_band_edges FAIL
4. REF_LOOKBACK 상한 제거(lo = 0)                                   → test_lookback_cap · test_real_doosan_breakout_day FAIL
5. 판정 봉(마지막 봉)을 기준봉 후보에 포함(d.iloc[lo:])             → test_judged_bar_is_not_its_own_ref FAIL
   (첫 사보타주에서 통과 — 기존 픽스처의 판정 봉 거래량이 기준봉보다 작아 안 잡혔음 → 테스트 추가)
6. 엔드포인트가 종료된 선도 계산                                    → test_endpoint FAIL
7. 화면 volText ✓/✗ 뒤집기                                          → test_page_vol_text_real FAIL
"""
