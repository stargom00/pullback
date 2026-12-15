"""v5.448 장 마감 동시호가 — 평소보다 터진 종목 (순수 함수).

사용자 2026-12-15 (책 4.5 동시호가 추종 사진 뒤) "상위20종목 말고 평소보다 3시 31분에 거래량이 평소보다 터진 종목들을 걸러낼 수 잇어?"

방법: 전 종목 시세 목록(naver marketValue — 누적 거래량·거래대금·마지막 체결 시각)을 동시호가 접수 중(15:20~15:30)에 한 번,
체결 직후(15:30~15:40)에 한 번 찍어 **차이**를 동시호가 체결로 본다. 1분봉을 종목마다 받지 않는다(전 종목 2,500개 × 매일은 무겁다).
- 동시호가 거래량·거래대금 = 뒤 − 앞. 방향 = 뒤 가격 ÷ 앞 가격(정규장 마지막 체결가) − 1.
- 평소 = 그 종목의 앞선 기록일(최대 BASE_DAYS일) 동시호가 거래대금 중앙값. 기록일이 MIN_BASE_DAYS일 미만이면 배수는 없다(None).
- 숫자(BURST_X·MIN_VALUE_MIL 등)는 AI 어림값 — 측정 없음. 표시 전용.

한계: 15:20~15:30에 정규 체결이 이어지는 날(수능일처럼 장 시간이 바뀐 날)은 앞 스냅샷끼리 거래량이 계속 달라져 stable이 거르고 그날은 건너뛴다.
"""
import statistics

PRE_FROM, PRE_TO = "15:20:30", "15:29:45"     # 앞 스냅샷을 찍는 시각(접수 중 — 체결 없음)
POST_FROM, POST_TO = "15:31:00", "15:39:30"   # 뒤 스냅샷(체결 반영 뒤 ~ 시간외 종가 매매 15:40 전)
STABLE_MAX = 0.01                             # 연이은 두 스냅샷에서 누적 거래량이 바뀐 종목 비율이 이 이하면 "멈춰 있음"
READY_MIN = 0.5                               # 앞에서 거래가 있던 종목 중 뒤에서 거래량이 늘어난 비율이 이 이상이면 체결 반영됨
BASE_DAYS, MIN_BASE_DAYS = 20, 3
BURST_X = 3.0                                 # 평소의 이 배수 이상이면 "터짐"
MIN_VALUE_MIL = 1000                          # 목록에 올리는 최소 동시호가 거래대금(백만 원 = 10억)
KEEP_DAYS = BASE_DAYS + 1

# 2026-12-15 실측(이 파일을 만든 날 15:24~15:39에 직접 찍음 — test_fixtures/close_auction_snaps_20261215.json.gz):
# - 접수 중(15:24·15:27) 두 스냅샷: 누적 거래량·가격이 바뀐 종목 0 / 2,770. 체결 직후(15:31:26·15:31:47): 바뀐 종목 0.
# - 앞에서 거래가 있던 2,652종목 중 97%가 동시호가에서 체결(거래량 증가).
# - **`localTradedAt`은 마지막 체결 시각이 아니다** — 대부분 조회 시각 근처 값이 온다(15:24에 찍으면 전 종목 15:24).
#   v5.448은 이 값으로 "접수 중"·"체결됨"을 가렸다가 첫날 전부 걸러 기록을 못 했다 → 시각 대신 **거래량이 멈췄나·늘었나**로 가린다(v5.449).


def changed_frac(a: dict, b: dict):
    """a에서 거래가 있던 종목(둘 다에 있는 것) 중 b에서 누적 거래량이 달라진 비율. (비율, 종목 수)"""
    codes = [c for c, r in a.items() if r.get("vol") and c in b]
    if not codes:
        return 1.0, 0
    return sum(int(b[c].get("vol") or 0) != int(a[c]["vol"]) for c in codes) / len(codes), len(codes)


def stable(a: dict, b: dict):
    """연이은 두 스냅샷 사이에 거래가 멈춰 있었나(동시호가 접수 중이거나, 체결 반영이 끝났거나). (ok, 바뀐 비율, 종목 수)"""
    frac, n = changed_frac(a, b)
    return n >= 100 and frac <= STABLE_MAX, round(frac, 4), n


def post_ready(pre: dict, post: dict):
    """뒤 스냅샷에 동시호가 체결이 반영됐나 — 앞에서 거래가 있던 종목 중 거래량이 늘어난 비율. (ok, 비율)"""
    codes = [c for c, r in pre.items() if r.get("vol") and c in post]
    if len(codes) < 100:
        return False, 0.0
    frac = sum(int(post[c].get("vol") or 0) > int(pre[c]["vol"]) for c in codes) / len(codes)
    return frac >= READY_MIN, round(frac, 3)


def auction(pre: dict, post: dict) -> dict:
    """종목별 동시호가 체결 — {code: [거래대금(백만), 거래량, 앞 가격, 뒤 가격, 그날 누적 거래대금(백만)]}. 거래량·거래대금이 늘어난 종목만."""
    out = {}
    for c, b in post.items():
        a = pre.get(c)
        if not a:
            continue
        vol = int(b.get("vol") or 0) - int(a.get("vol") or 0)
        val = (b.get("value") or 0) - (a.get("value") or 0)
        if vol <= 0 or val <= 0 or not a.get("px") or not b.get("px"):
            continue
        out[c] = [round(val / 1e6, 1), vol, a["px"], b["px"], round((b.get("value") or 0) / 1e6, 1)]
    return out


def baseline(days: dict, day: str, code: str):
    """앞선 기록일(최대 BASE_DAYS)의 동시호가 거래대금 중앙값(백만). 기록 없는 날은 0으로 센다. 기록일이 모자라면 None."""
    prev = sorted(d for d in days if d < day)[-BASE_DAYS:]
    if len(prev) < MIN_BASE_DAYS:
        return None
    return statistics.median((days[d].get(code) or [0])[0] for d in prev)


def board(days: dict, names: dict, day: str = None, min_value_mil: float = MIN_VALUE_MIL) -> dict:
    """그날 목록 — 동시호가 거래대금 min_value_mil 이상. mult = 평소 대비 배수(없으면 None), share = 그날 거래대금 중 동시호가 비중(%),
    dir_pct = 정규장 마지막 가격 대비 동시호가 가격(%). 정렬 = 배수 큰 순(배수 없으면 비중 큰 순)."""
    if not days:
        return {"day": None, "rows": [], "base_days": 0}
    day = day if day in days else max(days)
    n_prev = len([d for d in days if d < day][-BASE_DAYS:])
    rows = []
    for code, (val, vol, pre_px, px, day_val) in days[day].items():
        if val < min_value_mil:
            continue
        base = baseline(days, day, code)
        mult = round(val / base, 1) if base else None
        rows.append({"code": code, "name": (names.get(code) or {}).get("name") or code, "market": (names.get(code) or {}).get("market"),
                     "value_mil": val, "vol": vol, "pre_px": pre_px, "px": px, "dir_pct": round((px / pre_px - 1) * 100, 2),
                     "share_pct": round(val / day_val * 100, 1) if day_val else None, "base_mil": None if base is None else round(base, 1),
                     "mult": mult, "burst": bool(mult is not None and mult >= BURST_X)})
    rows.sort(key=lambda r: (r["mult"] is None, -(r["mult"] or 0), -(r["share_pct"] or 0)))
    return {"day": day, "rows": rows, "base_days": n_prev, "n_all": len(days[day])}


def trim(days: dict) -> dict:
    return {d: days[d] for d in sorted(days)[-KEEP_DAYS:]}
