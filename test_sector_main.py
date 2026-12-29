"""v5.545 겹치는 종목의 본업 섹터 — 사용자 2026-12-30 "돈들어온게 겹친다 … 로봇이랑 방산"."""
import json
import os

import pytest

import sector_flow as sf
import sector_main as sm

SEED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "theme_baskets_seed.json"), encoding="utf-8"))
SEED = SEED if isinstance(SEED, list) else SEED["baskets"]
SEED = [b for b in SEED if b.get("members")]


def test_every_overlap_in_seed_has_a_main_sector():
    a, unknown = sm.assign(SEED)
    assert unknown == []
    ids = {b["id"]: {m["ticker"].split(".")[0] for m in b["members"]} for b in SEED}
    assert [c for c, i in sm.MAIN.items() if c not in ids[i]] == []       # 그 바구니에 실제로 있는 종목만
    assert sum(len(v.split()) for v in sm._BY_BASKET.values()) == len(sm.MAIN)
    assert a["079550.KS"] == "tb2_defense" and a["034020.KS"] == "tb2_nuclear"


def test_money_counted_once():
    """모든 종목에 서로 다른 금액을 넣으면, 섹터 합의 합 = 종목 합이고 대표 종목 이름이 섹터끼리 안 겹친다."""
    tks = sorted({m["ticker"] for b in SEED for m in b["members"]})
    fl = {t: {"date": "d", "f5": (i + 1) * 1e8, "o5": 1e8, "n5": 5, "f20": 1e8, "o20": 0, "n20": 20} for i, t in enumerate(tks)}
    once, _ = sm.once(SEED)
    bs = [sf.basket_flow(b, fl) for b in once]
    assert sum(b["fo5"] for b in bs) == pytest.approx(sum((f["f5"] + f["o5"]) / 1e8 for f in fl.values()))
    names = [x["ticker"] for b in bs for x in b["buy"]]
    assert len(names) == len(set(names)) and all(len(b["buy"]) == sf.TOP_N for b in bs)      # 빠진 자리는 다음 종목이 채운다
    assert sum(b["n"] for b in bs) == len(tks)
    assert len(SEED[4]["members"]) == 39      # 원래 바구니는 안 건드린다


def test_removed_or_new_stock_falls_back():
    m = lambda *t: [{"ticker": x, "name": x} for x in t]
    bs = [{"id": "tb2_robot", "members": m("079550.KS", "1.KS", "2.KS")}, {"id": "tb2_space", "members": m("079550.KS", "1.KS")}]
    a, unknown = sm.assign(bs)
    assert a == {"079550.KS": "tb2_space", "1.KS": "tb2_space", "2.KS": "tb2_robot"} and unknown == ["079550.KS", "1.KS"]


def test_board_build_uses_once():
    src = open("app.py", encoding="utf-8").read()
    f = src[src.index("def _sector_flow_build_blocking"):src.index("async def _maybe_build_sector_flow")]
    assert "sf.basket_flow(b, flows) for b in once" in f and "for b in baskets])" not in f
