"""v5.407 회사 정보 페이지 — 종목 하나를 넣으면 실적·밸류·재무 위험·업종·뉴스·공시를 한 장에(순수 함수 + naver 모바일 JSON 조회).
사용자 2026-12-02 "종목 넣으면 그 회사에 대한 정보를 볼수있는 페이지 만들어서 붙여줘. 이런 내용으로." — 시그널PARK 채널 글 3개(태경산업·흥아해운·
영우디에스피) 캡처: 종목 선정 이유(사업) · 누적 실적과 증감률 · PBR · 투자 관점(수급·테마) · 리스크 요인(분기 영업이익 감소·부채비율) · 체크포인트.

데이터 한계(처음에 선언):
- **사업 설명 문장은 없다.** naver integration의 description이 비어 있고(삼성전자 포함 확인, 2026-12-02), wisereport는 이 서버에서 막힌다.
  → v5.444에서 OpenDART 사업의 개요로 따로 붙였다(dart_overview.py, /api/company/overview).
  대신 업종(naver 업종 이름) · 내 테마 바구니 소속 · 최근 공시 제목 · 뉴스 제목을 보여 준다.
- **올해 누적(1~3분기) 전년 비교는 못 한다.** naver 분기 표는 최근 5분기(+컨센서스 1)뿐이라 작년 1·2분기가 없다.
  대신 최근 분기 단독 전년 같은 분기 대비 · 직전 분기 대비 · 최근 4분기 합(TTM) vs 직전 연간을 보여 준다.
- 단위: naver 재무 표는 억 원(매출·이익), % (비율), 원(EPS·BPS).

위험 체크 문턱 — 전부 AI 어림값(측정·검색 없음, 표시 전용, 판정·점수에 쓰지 말 것):
- 최근 분기 영업이익이 전년 같은 분기보다 줄면 ⚠ · 영업적자 ⚠ · 부채비율 200% 초과 또는 1년 새 +30%p 이상 ⚠ · 당좌비율 100% 미만 ⚠.
"""
from __future__ import annotations

import re

NAVER = "https://m.stock.naver.com"
DEBT_HIGH = 200.0      # AI 어림값
DEBT_JUMP = 30.0       # AI 어림값(%p)
QUICK_LOW = 100.0      # AI 어림값


def num(s):
    """naver 표 값 문자열 → float. '-'·'N/A'·빈칸은 None."""
    if s is None:
        return None
    t = str(s).replace(",", "").replace("배", "").replace("원", "").replace("%", "").replace("억", "").strip()
    if t in ("", "-", "N/A", "n/a"):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def parse_finance(js) -> dict:
    """naver finance/{annual,quarter} JSON → {"periods": [{key,title,est}], "rows": {제목: {key: float|None}}}."""
    fi = (js or {}).get("financeInfo") or {}
    periods = [{"key": p["key"], "title": p["title"], "est": p.get("isConsensus") == "Y"} for p in fi.get("trTitleList") or []]
    rows = {}
    for r in fi.get("rowList") or []:
        rows[r["title"]] = {k: num((v or {}).get("value")) for k, v in (r.get("columns") or {}).items()}
    return {"periods": periods, "rows": rows}


def _chg(a, b):
    """a(이번) vs b(비교) 증감률 — b가 0 이하이면(적자 기준) 비율 대신 None."""
    if a is None or b is None or b <= 0:
        return None
    return a / b - 1


def _key_minus_year(k: str) -> str:
    return f"{int(k[:4]) - 1}{k[4:]}"


def earnings_block(annual: dict, quarter: dict) -> dict:
    """최근 확정 분기 단독(전년 같은 분기·직전 분기 대비) · 최근 4분기 합(TTM) vs 직전 연간 · 연간 3년."""
    items = ("매출액", "영업이익", "당기순이익")
    qs = [p["key"] for p in quarter["periods"] if not p["est"]]
    qr = quarter["rows"]
    out = {"quarter": None, "ttm": None, "annual": [], "notes": []}
    if qs:
        last = qs[-1]
        prev = qs[-2] if len(qs) >= 2 else None
        yago = _key_minus_year(last)
        q = {"key": last, "yoy_key": yago if yago in qs else None, "items": {}}
        for it in items:
            v = qr.get(it, {}).get(last)
            q["items"][it] = {"value": v, "yoy": _chg(v, qr.get(it, {}).get(yago)) if yago in qs else None,
                              "qoq": _chg(v, qr.get(it, {}).get(prev)) if prev else None,
                              "yago": qr.get(it, {}).get(yago) if yago in qs else None}
        for it in ("영업이익률", "부채비율", "당좌비율", "ROE"):
            q["items"][it] = {"value": qr.get(it, {}).get(last), "yago": qr.get(it, {}).get(yago) if yago in qs else None}
        out["quarter"] = q
        if len(qs) >= 4:
            last4 = qs[-4:]
            ann = [p["key"] for p in annual["periods"] if not p["est"]]
            ttm = {"keys": last4, "vs_annual": ann[-1] if ann else None, "items": {}}
            for it in items:
                vals = [qr.get(it, {}).get(k) for k in last4]
                s = sum(vals) if all(v is not None for v in vals) else None
                base = annual["rows"].get(it, {}).get(ann[-1]) if ann else None
                ttm["items"][it] = {"value": s, "chg": _chg(s, base), "annual": base}
            out["ttm"] = ttm
        else:
            out["notes"].append(f"확정 분기가 {len(qs)}개뿐이라 최근 4분기 합을 못 냈어")
    else:
        out["notes"].append("분기 실적이 없어")
    ann = [p["key"] for p in annual["periods"]]
    for i, k in enumerate(ann):
        est = next(p["est"] for p in annual["periods"] if p["key"] == k)
        row = {"key": k, "est": est}
        for it in items:
            v = annual["rows"].get(it, {}).get(k)
            pv = annual["rows"].get(it, {}).get(ann[i - 1]) if i else None
            row[it] = {"value": v, "yoy": _chg(v, pv)}
        out["annual"].append(row)
    return out


def total_infos(js) -> dict:
    """integration.totalInfos → {code: {"key", "value", "num", "desc"}}."""
    out = {}
    for t in (js or {}).get("totalInfos") or []:
        out[t["code"]] = {"key": t.get("key"), "value": t.get("value"), "num": num(t.get("value")), "desc": t.get("valueDesc")}
    return out


def risk_flags(earn: dict, infos: dict) -> list:
    """표시 전용 위험 체크 — 각 항목 {"ok": bool|None, "text"}. None = 판단할 값이 없음."""
    q = (earn or {}).get("quarter") or {}
    it = q.get("items") or {}
    flags = []
    op = it.get("영업이익") or {}
    if op.get("value") is None:
        flags.append({"ok": None, "text": "최근 분기 영업이익 값 없음"})
    elif op["value"] < 0:
        flags.append({"ok": False, "text": f"최근 분기({q['key'][:4]}.{q['key'][4:]}) 영업적자 {op['value']:,.0f}억"})
    elif op.get("yoy") is not None and op["yoy"] < 0:
        flags.append({"ok": False, "text": f"최근 분기 영업이익 전년 같은 분기 대비 {op['yoy'] * 100:+.1f}%"})
    elif op.get("yoy") is not None:
        flags.append({"ok": True, "text": f"최근 분기 영업이익 전년 같은 분기 대비 {op['yoy'] * 100:+.1f}%"})
    else:
        flags.append({"ok": None, "text": "전년 같은 분기 영업이익이 없거나 적자라 증감률 없음"})
    d = it.get("부채비율") or {}
    if d.get("value") is None:
        flags.append({"ok": None, "text": "부채비율 값 없음"})
    else:
        jump = d["value"] - d["yago"] if d.get("yago") is not None else None
        bad = d["value"] > DEBT_HIGH or (jump is not None and jump >= DEBT_JUMP)
        flags.append({"ok": not bad, "text": f"부채비율 {d['value']:.0f}%" + (f" (1년 전 {d['yago']:.0f}%)" if d.get("yago") is not None else "")})
    qk = it.get("당좌비율") or {}
    if qk.get("value") is not None:
        flags.append({"ok": qk["value"] >= QUICK_LOW, "text": f"당좌비율 {qk['value']:.0f}%"})
    per = (infos.get("per") or {}).get("num")
    if per is None:
        flags.append({"ok": None, "text": "PER 없음(적자이거나 값 없음)"})
    return flags


def news_rows(js, n=6) -> list:
    """naver /api/news/stock/{code} → [{title, office, datetime, url}]. 제목의 HTML 태그는 뺀다."""
    out = []
    for grp in js or []:
        for it in grp.get("items") or []:
            title = re.sub(r"<[^>]+>", "", it.get("titleFull") or it.get("title") or "")
            url = it.get("mobileNewsUrl") or (f"https://n.news.naver.com/mnews/article/{it.get('officeId')}/{it.get('articleId')}"
                                               if it.get("officeId") and it.get("articleId") else None)
            out.append({"title": title, "office": it.get("officeName"), "datetime": it.get("datetime"), "url": url})
    out.sort(key=lambda r: r["datetime"] or "", reverse=True)
    return out[:n]


def disclosure_rows(js, code: str, n=6) -> list:
    """공시 제목·시각만 — 건별 링크는 없다(naver 모바일 공시 주소는 종목 첫 화면으로 돌려보낸다, 2026-12-02 확인). 화면에서 종목 페이지 링크 하나로 대신."""
    return [{"title": d.get("title"), "datetime": d.get("datetime")} for d in (js or [])[:n]]


def industry_block(js, code: str, n=6) -> dict:
    """naver 업종 목록 → 업종 이름·등락·종목 수·오늘 등락 상위 n(자기 자신 표시)."""
    g = (js or {}).get("groupInfo") or {}
    stocks = (js or {}).get("stocks") or []
    rows = sorted(({"code": s.get("itemCode"), "name": s.get("stockName"), "chg": num(s.get("fluctuationsRatio")),
                    "me": s.get("itemCode") == code} for s in stocks), key=lambda r: -(r["chg"] if r["chg"] is not None else -999))
    return {"name": g.get("name"), "chg": num(g.get("changeRate")), "count": g.get("totalCount"),
            "rise": g.get("riseCount"), "fall": g.get("fallCount"), "top": rows[:n]}
