"""알림 종목판(v5.422) — 순수 함수. 네트워크·파일 없음.

사용자 2026-12-13 "알림봇에서 오는 모든 종목을 트레이딩뷰에서 모아서 보고싶어. 관심종목으로 자동으로 담기게하거나 쉬운 방법개발해 …
그게 차트랑연결되어야돼" → 기획 확인: 봇 알림 종목 전부 + 보유 + 관찰 + 직접 추가, 알림은 5거래일 남김, 트레이딩뷰는 내 레이아웃으로,
txt는 섹션별로("txt로 저장할때 각 섹터별로 나눌수있어? 내관찰종목이나 보유종목 등").

트레이딩뷰 관심목록에는 외부에서 쓰는 공개 API가 없다 → 공식 "Import list"(.txt, 거래소 접두어, 쉼표 구분)용 파일을 만든다.
섹션 줄은 "###이름"(트레이딩뷰 관심목록 섹션 구분 규칙). 한 종목은 한 섹션에만(우선순위: 보유 > 관찰 > 직접 추가 > 알림 최신).
"""
from __future__ import annotations

import re

KEEP_DAYS = 5                 # 알림 종목을 남기는 거래일 수(사용자 선택 "5거래일")
LOG_DAYS = 30                 # 알림 기록 보관(달력일)
_KR = re.compile(r"^[0-9][0-9A-Z]{5}$")
# nasdaq otherlisted Exchange 코드 → 트레이딩뷰 거래소 접두어
US_EXCH = {"NASDAQ": "NASDAQ", "N": "NYSE", "A": "AMEX", "P": "AMEX", "Z": "CBOE", "V": "NYSE"}


def norm_sym(s) -> str | None:
    """'030530.KS'·'KRX:030530'·'030530' → '030530', 'NASDAQ:AAPL'·'aapl' → 'AAPL'. 이상하면 None."""
    t = str(s or "").strip().upper()
    if ":" in t:
        t = t.split(":", 1)[1]
    if re.fullmatch(r"[0-9][0-9A-Z]{5}\.K[SQ]", t):
        t = t[:6]
    if _KR.match(t) or re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", t):
        return t
    return None


def is_kr(sym: str) -> bool:
    return bool(_KR.match(sym or ""))


def tv_symbol(sym: str, us_exch: dict | None = None) -> str:
    """트레이딩뷰 심볼. KR = KRX:코드, US = 거래소를 알면 접두어, 모르면 심볼만(그 종목은 import에서 빠질 수 있다)."""
    if is_kr(sym):
        return f"KRX:{sym}"
    ex = US_EXCH.get((us_exch or {}).get(sym, ""))
    return f"{ex}:{sym.replace('.', '')}" if ex else sym.replace(".", "")


def label_of(text: str) -> str:
    """메시지 첫 줄 → 알림 이름(태그·이모지 앞 기호 제거, 30자)."""
    first = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    first = re.sub(r"<[^>]+>", "", first)
    first = re.sub(r"^[^\w가-힣]+", "", first).strip()
    return first[:30] or "알림"


def add_alerts(log: list, items: list, label: str, at: str) -> int:
    """같은 날·같은 알림·같은 종목은 한 번만. 반환 = 새로 더한 수. at = KST ISO 시각."""
    day = at[:10]
    have = {(x["day"], x["label"], x["sym"]) for x in log}
    n = 0
    for it in items:
        s = norm_sym(it.get("sym"))
        if not s or (day, label, s) in have:
            continue
        log.append({"sym": s, "name": (it.get("name") or "")[:40], "label": label, "at": at, "day": day})
        have.add((day, label, s))
        n += 1
    return n


def trim_log(log: list, today: str, days: int = LOG_DAYS) -> list:
    from datetime import date, timedelta
    cut = str(date.fromisoformat(today) - timedelta(days=days))
    return [x for x in log if x["day"] >= cut]


def sections(log: list, manual: list, watch: list, holdings: list, keep_days: list) -> list:
    """[{title, kind, items:[{sym, name, labels, day?}]}] — keep_days = 남길 알림 날짜(최근 거래일 KEEP_DAYS개, 최신 먼저).
    한 종목은 한 섹션에만: 보유 > 관찰 > 직접 추가 > 알림(가장 최근 날)."""
    seen, out = set(), []

    def take(title, kind, rows):
        items = []
        for r in rows:
            s = norm_sym(r.get("sym"))
            if not s or s in seen:
                continue
            seen.add(s)
            items.append({"sym": s, "name": r.get("name") or s, **{k: r[k] for k in ("labels", "day", "memo") if k in r}})
        if items:
            out.append({"title": title, "kind": kind, "items": items})

    take("보유", "hold", holdings)
    take("관찰", "watch", watch)
    take("직접 추가", "manual", manual)
    for d in keep_days:
        rows, idx = [], {}
        for x in sorted((x for x in log if x["day"] == d), key=lambda x: x["at"]):
            if x["sym"] in idx:
                if x["label"] not in idx[x["sym"]]["labels"]:
                    idx[x["sym"]]["labels"].append(x["label"])
                continue
            idx[x["sym"]] = {"sym": x["sym"], "name": x["name"], "labels": [x["label"]], "day": d}
            rows.append(idx[x["sym"]])
        take(f"{d[5:]} 알림", "alert", rows)
    return out


def tv_txt(secs: list, us_exch: dict | None = None) -> str:
    """트레이딩뷰 Import list용 한 줄 — '###보유,KRX:000660,###관찰,…'."""
    parts = []
    for s in secs:
        parts.append("###" + s["title"].replace(",", " "))
        parts += [tv_symbol(i["sym"], us_exch) for i in s["items"]]
    return ",".join(parts)
