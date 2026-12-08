"""미국 내부자 장내 매수(SEC Form 4) — 참고 표시 (v5.414).

사용자 2026-12-08 "참고용으로 붙여줘. 확률은 높으니까" — 측정(docs/us_insider_buy_bottom.md)은 **기각**이었다:
바닥 종목 + 내부자 매수 30일 $10만↑ → 120봉 수익 차 평균 +5.8%p · 중앙값 −0.9%p · z 2.23(문턱 2.24). 그래서 표시 전용 ·
판정·순위에 넣지 말 것. 정의는 측정과 같다: Form 4(정정 4/A 제외) · 거래 코드 P · 취득(A) · 임원/이사/10% 대주주 · 공시일 기준 30일 합.

네트워크 없음 — 호출부가 `get(url) -> (status, text)`를 넘긴다. SEC는 User-Agent에 연락처가 있어야 받는다(호출부의 SEC_USER_AGENT 환경변수).
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import date, timedelta

WIN_DAYS = 30
MIN_VALUE = 100_000          # 측정과 같은 문턱(AI 어림값) — 칩은 이 이상일 때만 "매수"로 표시
ROLE_TAGS = ("isDirector", "isOfficer", "isTenPercentOwner")
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"


def subm_url(cik: int) -> str:
    return f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json"


def doc_url(cik: int, accession: str, primary: str) -> str:
    """submissions의 primaryDocument는 'xslF345X06/rdgdoc.xml'(사람이 보는 변환본) — 원본 XML은 앞 폴더를 뺀 이름이다."""
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{primary.split('/')[-1]}"


def cik_map(tickers_json: str) -> dict:
    d = json.loads(tickers_json)
    rows = d.values() if isinstance(d, dict) else d
    return {str(r["ticker"]).upper(): int(r["cik_str"]) for r in rows if r.get("ticker")}


def recent_form4(subm_json: str, today: date, days: int = WIN_DAYS) -> list:
    """최근 days일 안 Form 4 공시 [(공시일, 접수번호, primaryDocument)] — 4/A는 뺀다(측정과 같다)."""
    r = json.loads(subm_json)["filings"]["recent"]
    since = (today - timedelta(days=days)).isoformat()
    out = []
    for f, d, a, p in zip(r["form"], r["filingDate"], r["accessionNumber"], r["primaryDocument"]):
        if f == "4" and since < d <= today.isoformat():
            out.append((d, a, p))
    return out


def extract_xml(text: str) -> str:
    """전체 제출본(.txt)이면 <XML>…</XML>만, 원본 XML이면 그대로."""
    m = re.search(r"<XML>\s*(.*?)\s*</XML>", text, re.S)
    return m.group(1) if m else text


def _truthy(x) -> bool:
    return (x or "").strip().lower() in ("1", "true")


def _val(node, path):
    v = node.find(path)
    return v.text.strip() if v is not None and v.text else None


def parse_form4(xml_text: str) -> dict:
    """→ {doc_type, symbol, insider(임원·이사·10% 중 하나), titles, buys:[(거래일, 주수, 단가)], value}."""
    root = ET.fromstring(extract_xml(xml_text).encode())
    insider, titles = False, []
    for ro in root.findall("reportingOwner"):
        rel = ro.find("reportingOwnerRelationship")
        if rel is None:
            continue
        if any(_truthy(_val(rel, t)) for t in ROLE_TAGS):
            insider = True
        t = _val(rel, "officerTitle")
        if t:
            titles.append(t)
        elif _truthy(_val(rel, "isDirector")):
            titles.append("Director")
        elif _truthy(_val(rel, "isTenPercentOwner")):
            titles.append("10% Owner")
    buys = []
    for tr in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        if _val(tr, "transactionCoding/transactionCode") != "P":
            continue
        if _val(tr, "transactionAmounts/transactionAcquiredDisposedCode/value") != "A":
            continue
        try:
            sh = float(_val(tr, "transactionAmounts/transactionShares/value"))
            px = float(_val(tr, "transactionAmounts/transactionPricePerShare/value"))
        except (TypeError, ValueError):
            continue
        if sh > 0 and px > 0:
            buys.append((_val(tr, "transactionDate/value"), sh, px))
    return {"doc_type": _val(root, "documentType"), "symbol": _val(root, "issuer/issuerTradingSymbol"),
            "insider": insider, "titles": titles, "buys": buys,
            "value": sum(s * p for _, s, p in buys) if insider else 0.0}


def summarize(filings: list) -> dict:
    """filings: [(공시일, parse_form4 결과)] → 칩에 쓸 요약."""
    got = [(d, f) for d, f in filings if f["value"] > 0]
    total = sum(f["value"] for _, f in got)
    titles = []
    for _, f in got:
        for t in f["titles"]:
            if t not in titles:
                titles.append(t)
    return {"value": round(total), "n": len(got), "last": max((d for d, _ in got), default=None),
            "titles": titles[:3], "hit": total >= MIN_VALUE}


def lookup(ticker: str, get, ciks: dict, today: date) -> dict:
    """한 종목. get(url) -> (status, text). 반환 {status: ok|no_cik|http_xxx|error, ...summarize}."""
    cik = ciks.get(ticker.upper().replace(".", "-")) or ciks.get(ticker.upper())
    if not cik:
        return {"status": "no_cik"}
    st, body = get(subm_url(cik))
    if st != 200:
        return {"status": f"http_{st}"}
    rows = []
    for d, acc, prim in recent_form4(body, today):
        st2, x = get(doc_url(cik, acc, prim))
        if st2 != 200:
            return {"status": f"http_{st2}"}
        rows.append((d, parse_form4(x)))
    return {"status": "ok", **summarize(rows)}
