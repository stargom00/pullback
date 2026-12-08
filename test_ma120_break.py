"""120일선 돌파 장대양봉 판정(ma120_break.check) — 실데이터 픽스처(naver 통합 일봉, 2026-12-08 19:26 KST 조회).

솔트룩스 = 돌파(전일 13,280 ≤ 120선 13,569 → 16,840 > 13,572, +26.8%, 양봉)
STX그린로지스 = +29.8%지만 120선 아래 / 이글루 = 전일 이미 120선 위 / 코난테크놀로지 = 시가 = 종가(점상한가, 양봉 아님).
"""
import gzip
import json
import os

import pandas as pd

import ma120_break as mb

FX = os.path.join(os.path.dirname(__file__), "test_fixtures", "ma120_break_20261208.json.gz")
DAY = "2026-12-08"


def _df(t):
    d = json.load(gzip.open(FX, "rt"))[t]
    return pd.DataFrame({c: d[c] for c in ["Open", "High", "Low", "Close", "Volume"]},
                        index=pd.to_datetime(d["index"]))


def test_hit_saltlux():
    h = mb.check(_df("304100.KQ"), DAY)
    assert h is not None
    assert h["chg_pct"] == 26.81 and h["close"] == 16840.0
    assert h["prev_close"] <= 13569.2 and h["above_ma_pct"] > 0


def test_below_ma_not_hit():
    assert mb.check(_df("465770.KQ"), DAY) is None


def test_prev_already_above_not_hit():
    assert mb.check(_df("067920.KQ"), DAY) is None


def test_open_equals_close_not_hit():
    df = _df("402030.KQ")
    assert df["Open"].iloc[-1] == df["Close"].iloc[-1]
    assert mb.check(df, DAY) is None


def test_last_bar_must_be_day():
    df = _df("304100.KQ")
    assert mb.check(df.iloc[:-1], DAY) is None          # 오늘 봉 없음 → 판정 안 함(어제 값으로 오늘을 말하지 않는다)
    assert mb.check(df.iloc[-120:], DAY) is None        # 121봉 미만


def test_jump_threshold():
    df = _df("304100.KQ").copy()
    pc = df["Close"].iloc[-2]
    df.iloc[-1, df.columns.get_loc("Close")] = pc * 1.199
    df.iloc[-1, df.columns.get_loc("Open")] = pc
    assert mb.check(df, DAY) is None
    df.iloc[-1, df.columns.get_loc("Close")] = pc * 1.2001
    assert mb.check(df, DAY) is not None
