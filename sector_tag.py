"""v5.487 종목 이름표(섹터) — 조건검색 화면·스캘핑 알림에 "무슨 종목인지"를 붙인다(순수 함수, 네트워크·파일 없음).
사용자 2026-12-22 "조건검색에 검색되는 종목 섹터도 보여줘. 아직 종목이 어느섹터인지 잘 몰라. 그리고 스캘핑 종목 보내주는것도 섹터보여줄수있어?"

themes = 내 테마 바구니 이름(최대 3). 바구니에 없으면 네이버 테마 중 종목 수가 적은(= 더 구체적인) 순 2개. industry = 업종(스캐너 섹터).
순서·개수는 AI 판단. 표시 전용."""
from __future__ import annotations

MAX_BASKET = 3
MAX_NAVER = 2
_SKIP = ("신규상장", "지수", "시총", "배당")      # 무슨 회사인지 말해 주지 않는 네이버 테마


def index(baskets: list, naver: list) -> dict:
    """{코드(6자리): {"basket": [이름…], "naver": [(종목 수, 이름)…]}}"""
    out: dict = {}

    def slot(t):
        return out.setdefault(str(t).split(".")[0], {"basket": [], "naver": []})
    for b in baskets or []:
        if b.get("status") == "종료":
            continue
        for m in b.get("members") or []:
            slot(m["ticker"])["basket"].append(b["name"])
    for t in naver or []:
        if any(w in t["name"] for w in _SKIP):
            continue
        for m in t.get("members") or []:
            slot(m["ticker"])["naver"].append((len(t["members"]), t["name"]))
    return out


def tag(code: str, idx: dict, industry: "str | None") -> dict:
    """{"themes": […], "industry": 업종 | None}. 업종이 "기타"거나 테마 이름과 같은 말이면 None."""
    s = idx.get(str(code).split(".")[0]) or {"basket": [], "naver": []}
    themes = s["basket"][:MAX_BASKET] or [n for _, n in sorted(s["naver"])[:MAX_NAVER]]
    ind = None if not industry or industry == "기타" else industry
    if ind and any(ind in t or t in ind for t in themes):
        ind = None
    return {"themes": themes, "industry": ind}
