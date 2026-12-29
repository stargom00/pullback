"""겹치는 종목의 본업 섹터 — 수급을 한 번만 세기 (v5.545).

사용자 2026-12-30 아침 섹터 수급 알림을 보내며 "돈들어온게 겹친다. 현대모시브 lig디펜스.. 로봇이랑 방산 / 더 비중이 큰쪽으로.
상위 거래대금이 겹치면 다음 종목이름을 보여줄까?". 한 종목이 바구니 여러 개에 있어(691종목 중 150) 같은 돈을 두세 번 셌다.

MAIN = 회사 매출에서 비중이 더 큰 쪽(Claude 판단 — 공시 매출 비중을 종목마다 대조한 것이 아니다. 사용자가 고치라고 하면 여기만 고친다).
둘 다 본업이 아닌 종목(기아 = 자동차 등)은 그나마 가까운 쪽. MAIN에 없는 새 종목은 종목 수가 적은(더 좁은) 바구니로 가고 로그에 이름이 남는다.
바구니 구성 자체는 안 바꾼다 — 테마 돈·달력·흐름 점수는 그대로 여러 섹터에 낀다. 수급 합계와 대표 종목만 본업으로 센다.
"""
from __future__ import annotations

_BY_BASKET = {
    "tb2_enter": "035900 173940 048550",
    "tb2_content": "035760 253450 403850 950190 047820 012170 054780 046390 160550 068050 200350 036420",
    "tb2_software": "035720 035420 030520 047560",
    "tb2_localpay": "064260 025770",
    "tb2_cosmetic": "051900 214420 214370",
    "tb2_travel": "023530 003490",
    "tb2_dementia": "007390 087010 456160 389470 047920 067080 175250",
    "tb2_bio_obesity": "000100 069620 185750 170900 195940",
    "tb2_robot": "108490 022100 437730 000270 056080",
    "tb2_autodrive": "464080 307950 204320 054920",
    "tb2_semi": "000150 079370 064290 011070 007810 007660 077360",
    "tb2_semi_equip": "030530 232140 042700 058470 095340 089030 036930 240810 403870 039030 031980 489790 281820 098460 420770 003160 "
                      "178320 357780 014680 093370",
    "tb2_battery": "065350 056190 373220 006400 005490 096770 051910 078600 121600 004490 137400 222080",
    "tb2_defense": "079550 011210 218410 368770 012450 047810 272210 064350 000880 010820 214430 077970",
    "tb2_space": "099320 274090 474170 0015G0 266690",
    "tb2_optic": "010170 327260 217590",
    "tb2_power": "015860 006260 042370 010120 298040 015760 267260 001440 229640 082920 001820 006910 388050 125210",
    "tb2_nuclear": "034020 051600 130660 036190 032820 126720 095190 045100",
    "tb2_ship": "044490 023160 014620 013030 086670 012210 054540 096350 009540 042660 097230 108380",
    "tb2_rareearth": "010130",
    "tb2_solar": "282720 322000 011930",
    "tb2_ess": "475150 290550 089980 010580 140670 453450",
}
MAIN = {code: b for b, codes in _BY_BASKET.items() for code in codes.split()}


def assign(baskets: list) -> tuple[dict, list]:
    """({ticker: basket id}, 본업이 안 적힌 겹친 종목 이름들). 본업 바구니에 그 종목이 없으면(사용자가 뺌) 남은 곳 중에서 고른다."""
    where, names = {}, {}
    for b in baskets:
        for m in b.get("members") or []:
            where.setdefault(m["ticker"], []).append(b)
            names[m["ticker"]] = m.get("name") or m["ticker"]
    out, unknown = {}, []
    for t, bs in where.items():
        ids = [b["id"] for b in bs]
        want = MAIN.get(t.split(".")[0])
        if len(ids) == 1:
            out[t] = ids[0]
        elif want in ids:
            out[t] = want
        else:
            out[t] = min(bs, key=lambda b: (len(b["members"]), b["id"]))["id"]
            unknown.append(names[t])
    return out, unknown


def once(baskets: list) -> tuple[list, list]:
    """종목이 본업 바구니 한 곳에만 있는 바구니 사본과, 본업이 안 적힌 겹친 종목 이름들."""
    a, unknown = assign(baskets)
    return [{**b, "members": [m for m in b.get("members") or [] if a[m["ticker"]] == b["id"]]} for b in baskets], unknown
