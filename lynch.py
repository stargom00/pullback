"""피터린치 종목(v5.476) — 기사 → 큰 흐름 → 섹터 → 세부 → 종목 깔때기 연습과 그 뒤 주가 추적. 순수 함수.

사용자 2026-12-21: 플스포 37강 「관점 투자법」(기사로 트렌드 → 섹터 이해 → 섹터 전 종목 → 기업 분석 → 탑픽)을 보내며
"네가 어떤 기사를 본 뒤 그걸 종목이랑 연결시키는걸 훈련해봐. 그리고 그 다음날 주가가 어떻게 바뀌는지 추적관찰해서 데이터를 쌓으면 좋겠어 …
깔대기처럼 큰 덩어리에서 작은 덩어리, 즉 결국 종목으로 … 우리가 그동안 만든 섹터별 종목을 활용 … 1차상승(초반) 중반, 후반 등 우리가
지금까지 만든 시스템이랑 연결지어서 종목이 현재 어느 위치에 있는지도 보여줘."

깔때기 기록은 레포 파일 lynch_picks.json(커밋 시각 = 기록 시각의 증거). 서버는 읽고 추적만 한다.
기준가 규칙(실행 전 고정 — docs/lynch_funnel.md): 기록 시각에 이미 본 가격 움직임이 채점에 섞이지 않게
  · KR 거래일 09:00 전에 기록 → 기준 = 전 거래일 종가
  · 그 밖(장중·장 마감 뒤·휴장일) → 기준 = 기록일 이하 마지막 거래일 종가(장중 기록이면 그날 종가 — 이미 본 장중 흐름은 D1에 안 들어간다)
  D1·D5·D20 = 기준일 다음 1·5·20번째 거래일 종가. 초과 = 종목 − 코스닥(같은 날들).
위치(초반·중반·후반)는 눌림 추적(fib_pullback, 측정 스크립트 2026-12-16의 events 그대로)의 상승 파동 번호를 쓴다 — 표시 전용 · 측정 전.
"""
from __future__ import annotations

HORIZONS = (1, 5, 20)
PRE_OPEN_HM = 9 * 60            # 09:00 KST
PHASE = {1: "초반 · 1차 상승", 2: "중반 · 2차 상승"}
PHASE_LATE = "후반 · 3차 이상"
ROLES = ("직접", "부품·소재", "장비", "인프라", "2차 수혜", "피해")   # 깔때기 끝 종목이 기사와 어떤 줄로 이어지나


THINK_MAX = {"one": 60, "why": 170, "next": 170, "counter": 170, "watch": 90}      # 글자 수 상한 — 길면 안 읽힌다(사용자 선호 "한눈에", 숫자는 AI 어림값)


def think_invalid(t) -> "str | None":
    """v5.499 기사 연결 생각(책 238~239쪽의 질문: 왜 · 앞으로 · 어디로 번지나 · 다르게 읽으면) 검사."""
    if not isinstance(t, dict):
        return "think는 dict"
    for k, n in THINK_MAX.items():
        v = t.get(k)
        if not isinstance(v, str) or not v.strip():
            return f"think.{k} 없음"
        if len(v) > n:
            return f"think.{k}가 {n}자를 넘음({len(v)})"
    sp = t.get("spread")
    if not isinstance(sp, list) or not 1 <= len(sp) <= 4 or any(not isinstance(x, dict) or not x.get("path") or not x.get("names") for x in sp):
        return "think.spread는 {path, names} 1~4개"
    w = t.get("word")
    if w is not None and (not isinstance(w, dict) or not w.get("t") or not w.get("m")):
        return "think.word는 {t, m}"
    return None


def invalid(rec: dict) -> "str | None":
    """lynch_picks.json 한 건 검사 — 문제 있으면 사유."""
    for k in ("id", "made_at", "article", "funnel", "picks"):
        if not rec.get(k):
            return f"{k} 없음"
    if not rec["article"].get("title"):
        return "기사 제목 없음"
    if len(rec["funnel"]) < 3:
        return "깔때기 3단계 미만(큰 흐름 → 섹터 → 세부)"
    if len(str(rec["made_at"])) < 16 or "+09:00" not in str(rec["made_at"]):
        return "made_at은 KST(+09:00) ISO 시각"
    for p in rec["picks"]:
        if not p.get("code") or not p.get("name") or not p.get("why"):
            return "종목엔 code·name·why"
        if p.get("role") not in ROLES:
            return f"role은 {ROLES} 중 하나"
        if p.get("dir", "up") not in ("up", "down"):
            return "dir은 up/down"
    return think_invalid(rec["think"]) if "think" in rec else None


def main_day(bars: list, made_at: str) -> "dict | None":
    """주인공(기사에 이름이 나온 종목)의 기사 날 반응 — v5.500, 표시 전용(채점과 무관).
    bars = [(YYYY-MM-DD, 종가, 거래량)] 오름차순. 기사 날 = 기록한 날 이후(그날 포함) 첫 봉. 거래대금 = 종가×거래량(근사), 평소 = 앞 20봉 평균.
    반환 {day, close, chg_pct, value_eok, value_x, last_day, since_pct}. 기사 날 봉이 아직 없거나 앞 봉이 없으면 None."""
    i = next((k for k, b in enumerate(bars) if b[0] >= made_at[:10]), None)
    if not i or not bars[i - 1][1]:
        return None
    d, c, v = bars[i]
    prev = [b[1] * b[2] for b in bars[max(0, i - 20):i]]
    avg = sum(prev) / len(prev) if len(prev) == 20 else 0
    return {"day": d, "close": c, "chg_pct": round((c / bars[i - 1][1] - 1) * 100, 1), "value_eok": round(c * v / 1e8, 1),
            "value_x": round(c * v / avg, 1) if avg else None, "last_day": bars[-1][0], "since_pct": round((bars[-1][1] / c - 1) * 100, 1)}


def base_day(made_at: str, trading_days: list, made_is_trading: bool) -> "str | None":
    """기준일 — 위 규칙. 달력(made_is_trading = 기록한 날이 KR 거래일인가)으로 정한다 — 그날 봉이 아직 자료에 없어도 기준일은 그날이다
    (자료에 있는 날만 보고 고르면 장중 기록의 기준이 전날로 밀려, 이미 본 장중 흐름이 D1에 섞인다 — 2026-12-21 첫 실행에서 발견).
    trading_days = 자료에 있는 거래일(오름차순)."""
    d, hm = made_at[:10], int(made_at[11:13]) * 60 + int(made_at[14:16])
    if made_is_trading and hm >= PRE_OPEN_HM:
        return d
    cand = [x for x in trading_days if x < d]
    return cand[-1] if cand else None


def outcome(made_at: str, closes: dict, bench: dict, made_is_trading: bool) -> dict:
    """closes·bench = {날짜: 종가}(확정 봉만). → {base, base_px, d1: {ret, ex, day}, d5, d20} — 아직 안 온 칸은 None.
    기준일 종가가 아직 확정 전이면 base_px None(전부 대기)."""
    days = sorted(d for d in bench if d in closes)
    b = base_day(made_at, days, made_is_trading)
    out = {"base": b, "base_px": closes.get(b) if b else None}
    for h in HORIZONS:
        out[f"d{h}"] = None
    if not b or b not in days:
        return out
    k = days.index(b)
    for h in HORIZONS:
        if k + h < len(days):
            d = days[k + h]
            r = closes[d] / closes[b] - 1
            rb = bench[d] / bench[b] - 1
            out[f"d{h}"] = {"day": d, "ret": round(r * 100, 2), "ex": round((r - rb) * 100, 2)}
    return out


def phase(st: "dict | None", close: float, ma20: "float | None", ma60: "float | None") -> dict:
    """fib_pullback 상승 파동 정보 → 지금 위치 한 줄. st = fib_pullback.state 결과에 leg_now(살아 있는 상승의 파동 번호)를 더한 것, 또는 None.
    살아 있는 급등 사건이 없으면 이평으로 '상승 전 · 바닥/횡보' / '추세 위' / '하락'."""
    if st and st.get("leg_now"):
        n = st["leg_now"]
        word = PHASE.get(n, PHASE_LATE)
        return {"phase": word, "wave": n, "sub": st.get("stage"), "depth": st.get("depth")}
    if ma20 and ma60 and close > ma20 > ma60:
        return {"phase": "추세 위 · 급등 전", "wave": 0, "sub": None, "depth": None}
    if ma20 and ma60 and close < ma60 and ma20 < ma60:
        return {"phase": "하락", "wave": 0, "sub": None, "depth": None}
    return {"phase": "상승 전 · 바닥/횡보", "wave": 0, "sub": None, "depth": None}


def leg_now(evs: list, n: int) -> "dict | None":
    """fib 측정 events(한 종목) → 마지막 사건이 마지막 봉까지 살아 있으면 {leg_now, stage}. 상승 중(꼭지 미확정)이면 stage '상승'."""
    if not evs or evs[-1]["end"] != n - 1:
        return None
    legs = evs[-1]["legs"]
    cur = legs[-1]
    if cur.get("out") == "broke":
        return None
    stage = {"peak_open": "상승", "open": "눌림", "again": "다시 감"}.get(cur.get("out"), cur.get("out"))
    if cur.get("conf") is None:
        stage = "상승"
    return {"leg_now": len(legs), "stage": stage}


def summary(rows: list) -> dict:
    """rows = 종목 줄들({outcome, role, sector}) → 지평별 n·평균 초과·이긴 비율 + 역할별·섹터별 D5."""
    def agg(xs, h):
        # 내림(dir down)으로 본 종목은 부호를 뒤집어 "맞혔나"로 센다
        v = [(-1 if x.get("dir") == "down" else 1) * x["outcome"][f"d{h}"]["ex"]
             for x in xs if x.get("outcome") and x["outcome"].get(f"d{h}")]
        return {"n": len(v), "ex": round(sum(v) / len(v), 2) if v else None, "win_pct": round(100 * sum(e > 0 for e in v) / len(v)) if v else None}
    out = {f"d{h}": agg(rows, h) for h in HORIZONS}
    for key in ("role", "sector"):
        g = {}
        for r in rows:
            g.setdefault(r.get(key) or "—", []).append(r)
        out[f"by_{key}"] = sorted(({"k": k, **{f"d{h}": agg(v, h) for h in HORIZONS}} for k, v in g.items()),
                                  key=lambda x: -(x["d1"]["n"]))
    return out
