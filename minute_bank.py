"""1분봉 매매 훈련 자료 모음(v5.417) — 순수 함수. 네트워크·파일 없음.

사용자 2026-12-09: 책 "매물대 지지와 상향"(Figure 75) 사진에 손글씨로 "거래대금 몰리는 차트 열고(상한가 종목) 흐름 보면서 대응하기 →
훈련 연습문제 만들게(실제 매매기능 가능하게)" + "이거 매매훈련할수잇게 만들어봐. 1분봉으로 흐름을 여러가지로 나눠서 내가 매매할수잇게.
진짜처럼. 시간도 똑같고 봉움직임도 실제 흐름처럼 구현해서. 자료는 기존 데이터로 하면될거같고 실시간에서 대응하는 연습을 하고싶어."

자료: naver 1분봉(api.stock.naver.com, 그날 08:00~20:00 통합). **naver는 최근 6거래일만 남긴다** — 그래서 서버가 거래일마다
KR 종가 확정(20:10 KST) 뒤 그날 거래대금 상위 20 + 상한가 종목의 분봉을 받아 쌓는다(minute_bank/ 폴더). 지나간 날은 되살릴 수 없다.
분봉의 accumulatedTradingVolume은 그 1분 거래량이다(꿈비 10-06 실측: 누적이 아니라 분마다 따로). 체결이 없는 분은 봉이 없다.

흐름 분류(tags) 숫자는 AI(Claude) 어림값 — 문제를 고르는 필터일 뿐, 어떤 판정에도 쓰지 않는다.
"""
from __future__ import annotations

PICK_TOP = 20          # 하루에 받는 거래대금 상위(turnover_rank.KEEP_TOP과 같은 수)
LIMIT_PCT = 29.5       # 이 이상 오른 종목 = 상한가(가격제한 30%, 호가 반올림 여유)
REGULAR = ("0900", "1530")
AFTER = ("1530", "2000")


def pick(top: list, rows: list | None = None, day: str | None = None) -> list:
    """받을 종목 [{code, ticker, name, chg_pct, value_mil, why}] — 거래대금 상위(top 순서) + 상한가(rows에서, 상위에 없으면 뒤에)."""
    out, seen = [], set()
    for r in (top or [])[:PICK_TOP]:
        out.append({**{k: r.get(k) for k in ("code", "ticker", "name", "chg_pct", "value_mil")}, "why": f"거래대금 {r.get('rank')}위"})
        seen.add(r.get("code"))
    lim = [r for r in (rows or []) if r.get("is_stock") and (day is None or r.get("date") == day)
           and (r.get("chg_pct") or 0) >= LIMIT_PCT and r.get("code") not in seen]
    for r in sorted(lim, key=lambda r: -(r.get("value_mil") or 0)):
        out.append({**{k: r.get(k) for k in ("code", "ticker", "name", "chg_pct", "value_mil")}, "why": "상한가"})
    for x in out:
        if (x.get("chg_pct") or 0) >= LIMIT_PCT and "상한가" not in x["why"]:
            x["why"] += " · 상한가"
    return out


def compact(bars: list | None, day: str) -> list:
    """naver 분봉 → [[hhmm, o, h, l, c, v], …] 시간순. 그 날짜가 아닌 봉·값이 빠진 봉은 버린다."""
    d = day.replace("-", "")
    out = []
    for b in bars or []:
        t = str(b.get("localDateTime", ""))
        vals = [b.get(k) for k in ("openPrice", "highPrice", "lowPrice", "currentPrice")]
        if t[:8] != d or any(v is None for v in vals):
            continue
        o, h, l, c = (float(v) for v in vals)
        out.append([t[8:12], o, max(h, o, c), min(l, o, c), c, int(b.get("accumulatedTradingVolume") or 0)])
    out.sort(key=lambda x: x[0])
    return out


def session(bars: list, after: bool = False) -> list:
    """정규장(09:00~15:30) 봉, after=True면 애프터마켓(15:30 초과~20:00)까지."""
    lo, hi = REGULAR[0], (AFTER[1] if after else REGULAR[1])
    return [b for b in bars if lo <= b[0] <= hi]


def tags(bars: list, prev_close: float | None) -> list:
    """정규장 흐름 분류(필터용). 숫자는 어림값."""
    reg = session(bars)
    if not reg or not prev_close:
        return []
    o, c = reg[0][1], reg[-1][4]
    hi = max(b[2] for b in reg)
    lo = min(b[3] for b in reg)
    pct = lambda x: (x / prev_close - 1) * 100
    t = []
    if pct(o) >= 5:
        t.append("갭상승")
    elif pct(o) <= -3:
        t.append("갭하락")
    if pct(hi) >= LIMIT_PCT:
        t.append("상한가 마감" if pct(c) >= LIMIT_PCT else "상한가 터치 후 이탈")
    elif pct(hi) >= 15:
        t.append("장중 +15% 이상")
    if hi > 0 and (c / hi - 1) * 100 <= -10:
        t.append("고점 대비 −10% 밀림")
    if pct(c) <= -5:
        t.append("하락 마감")
    elif abs(pct(c)) < 2 and (hi - lo) / prev_close * 100 >= 10:
        t.append("큰 변동 후 제자리")
    return t


def summary(day: str, pick_row: dict, bars: list, daily: list) -> dict:
    """목록에 보일 한 줄 — 정답(종가·고가)은 넣지 않는다(블라인드 훈련). daily = [[date, o, h, l, c, v], …] 그날 전까지."""
    prev_close = daily[-1][4] if daily else None
    return {"day": day, "code": pick_row["code"], "name": pick_row.get("name"), "why": pick_row.get("why"),
            "n_regular": len(session(bars)), "n_after": len(session(bars, True)) - len(session(bars)),
            "tags": tags(bars, prev_close), "prev_close": prev_close, "setups": setups(bars), "detect_v": DETECT_V}


# ── 규칙 훈련용 자리 찾기(v5.418) ─────────────────────────────────────────
# 사용자 2026-12-09 "사례를 계속 보낼테니까 규칙으로 모아두고 똑같은 훈련매매를 만들수잇어?" — 책 사진(Figure 75·80)의 규칙을
# static/replay_rules.json에 모으고, 쌓인 1분봉에서 같은 모양이 나온 분(hhmm)을 찾아 그 직전부터 훈련한다.
# 모양 정의의 숫자(거래량 3배·몸통 1.5%·윗꼬리 50% 등)는 전부 AI(Claude) 어림값 — 책은 숫자를 주지 않는다. 판정·측정에 쓰지 않는다.
DETECT_V = 1
VOL_LOOK = 30          # 거래량 기준 = 앞 30봉 중앙값
VOL_X = 3.0            # 기준봉·윗꼬리 봉 거래량 배수
BODY_PCT = 1.5         # 기준봉 몸통(시가 대비 %)
FLOOR_TOL = 0.5        # 발바닥(기준봉 시가) 위 허용 %
MAX_PER = 3            # 한 문제에서 규칙마다 최대 자리 수
LEAD = 20              # 자리 몇 분 전부터 시작


def _vol_base(bars: list, i: int):
    prev = sorted(b[5] for b in bars[max(0, i - VOL_LOOK):i])
    return prev[len(prev) // 2] if len(prev) >= 10 else None


def base_bars(bars: list) -> list:
    """기준봉 = 양봉 · 몸통 ≥ BODY_PCT% · 거래량 ≥ 앞 30봉 중앙값 × VOL_X. 15분 안에 겹치면 첫 봉만. 인덱스 목록."""
    out = []
    for i, b in enumerate(bars):
        m = _vol_base(bars, i)
        if m and b[4] > b[1] and (b[4] / b[1] - 1) * 100 >= BODY_PCT and b[5] >= max(1, m) * VOL_X:
            if not out or i - out[-1] > 15:
                out.append(i)
    return out


def find_base_floor(bars: list) -> list:
    """기준봉 뒤 위로 갔다가(기준봉 종가 위 고가) 90분 안에 발바닥(기준봉 시가 +FLOOR_TOL%)까지 처음 내려온 분."""
    out = []
    for i in base_bars(bars):
        o, c = bars[i][1], bars[i][4]
        ran = False
        for j in range(i + 1, min(len(bars), i + 91)):
            if ran and bars[j][3] <= o * (1 + FLOOR_TOL / 100):
                out.append(bars[j][0])
                break
            ran = ran or bars[j][2] > c
    return out[:MAX_PER]


def find_wick_exit(bars: list) -> list:
    """윗꼬리+거래량 — 앞 30봉 최고가를 넘긴 봉 · 윗꼬리 ≥ 봉 길이 50% · 봉 길이 ≥ 1% · 거래량 ≥ 중앙값 × VOL_X."""
    out = []
    for i, b in enumerate(bars):
        m = _vol_base(bars, i)
        rng = b[2] - b[3]
        if not m or rng <= 0 or rng / b[3] * 100 < 1 or b[5] < max(1, m) * VOL_X:
            continue
        if b[2] - max(b[1], b[4]) < 0.5 * rng or b[2] <= max(x[2] for x in bars[max(0, i - VOL_LOOK):i]):
            continue
        out.append(b[0])
    return out[:MAX_PER]


DETECTORS = {"base_floor": find_base_floor, "wick_exit": find_wick_exit}


def setups(bars: list) -> dict:
    """정규장 봉에서 규칙별 자리 {detector: [hhmm, …]} — 빈 규칙은 뺀다."""
    reg = session(bars)
    out = {k: f(reg) for k, f in DETECTORS.items()}
    return {k: v for k, v in out.items() if v}
