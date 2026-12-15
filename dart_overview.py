"""v5.444 종목 페이지 "뭐 하는 회사" — OpenDART 정기보고서 'II. 사업의 내용 > 1. 사업의 개요' 첫 문장들.
사용자 2026-12-15 "홈에 종목검색하면 나오는거에 회사소개를 간단하게해줘. 뭐하는 회사인지 모르겠어." → 소스 3안 중 ① OpenDART 선택("응 좋아").

데이터 한계(처음에 선언):
- **KR 상장사만.** 미국 종목은 범위 밖.
- 정기보고서(사업·반기·분기보고서)가 아직 없는 종목(상장 직후)은 "정기보고서 없음"으로 보인다 — 증권신고서는 안 본다.
- 문장은 회사가 쓴 원문 그대로다(요약·번역 없음). "요약"은 첫 단락의 첫 1~2문장을 자르는 것뿐이다.
- API 키 = 환경변수 `DART_API_KEY`(Railway). 코드·레포에 키를 넣지 말 것.

DART 형식(2026-12-15 실문서 9건으로 확인 — test_fixtures/dart/):
- corpCode.xml(zip, 약 3.6MB) — stock_code → corp_code. 상장사 4,028개, 알파벳 혼용 코드(0013V0 등) 포함, 중복 없음.
- list.json(pblntf_ty=A) — 최신순. document.xml(zip) — 본문 XML은 이름이 가장 짧은 파일(나머지 _00760 등은 감사보고서 첨부).
- 사업의 개요 제목 = `<TITLE ... AASSOCNOTE="L-0-2-1-L1">`(일반) / `L-0-2-1-L2`(금융지주, KB금융 실측). 끝 = 다음 `ATOC="Y"` 제목.

숫자는 전부 AI 어림값(측정 없음, 표시 전용): 목록 재확인 7일 · 회사 코드 목록 30일 · 요약 2문장/300자 · 더 읽기 4단락/1500자.
"""
from __future__ import annotations

import html
import io
import json
import os
import re
import threading
import time
import zipfile
import xml.etree.ElementTree as ET

API = "https://opendart.fss.or.kr/api"
LIST_RECHECK_SEC = 7 * 86400      # AI 어림값
CORP_MAP_MAX_AGE = 30 * 86400     # AI 어림값
SUMMARY_MAX_SENT = 2              # AI 어림값
SUMMARY_MIN_CHARS = 80            # AI 어림값 — 첫 문장이 이보다 짧으면 둘째 문장까지
SUMMARY_MAX_CHARS = 300           # AI 어림값
MORE_MAX_PARAS = 4                # AI 어림값
MORE_MAX_CHARS = 1500             # AI 어림값
PERIODIC = ("사업보고서", "반기보고서", "분기보고서")

_ANCHOR = re.compile(r'<TITLE[^>]*AASSOCNOTE="L-0-2-1-L\d+"[^>]*>.*?</TITLE>', re.S)
_NEXT_TITLE = re.compile(r'<TITLE[^>]*ATOC="Y"')


# ── 순수 함수 ─────────────────────────────────────────────────────────────

def parse_corp_codes(zip_bytes: bytes) -> dict:
    """corpCode.xml zip → {stock_code: corp_code}. 비상장(stock_code 공백)은 뺀다."""
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    out = {}
    with zf.open(zf.namelist()[0]) as f:
        for _, el in ET.iterparse(f):
            if el.tag == "list":
                sc = (el.findtext("stock_code") or "").strip()
                cc = (el.findtext("corp_code") or "").strip()
                if sc and cc:
                    out[sc] = cc
                el.clear()
    return out


def pick_reports(list_js: dict, n: int = 3) -> list:
    """list.json → 최신 정기보고서 최대 n개 [{rcept_no, report_nm, rcept_dt}]. 첨부만 고친 정정([첨부정정] 등)은 뺀다."""
    out = []
    for x in (list_js or {}).get("list") or []:
        nm = x.get("report_nm") or ""
        if nm.startswith("[첨부") or not any(k in nm for k in PERIODIC):
            continue
        out.append({"rcept_no": x["rcept_no"], "report_nm": re.sub(r"\s+", " ", nm).strip(), "rcept_dt": x.get("rcept_dt")})
        if len(out) >= n:
            break
    return out


def main_xml(zip_bytes: bytes) -> str:
    """document.xml zip → 본문 XML 텍스트(이름이 가장 짧은 파일)."""
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    name = sorted(zf.namelist(), key=len)[0]
    return zf.read(name).decode("utf-8", "replace")


def overview_section(xml: str):
    """사업의 개요 구간 원문(제목 뒤 ~ 다음 목차 제목 앞). 없으면 None."""
    m = _ANCHOR.search(xml)
    if not m:
        return None
    rest = xml[m.end():]
    n = _NEXT_TITLE.search(rest)
    return rest[: n.start() if n else len(rest)]


def _clean(t: str) -> str:
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    return re.sub(r"\s+", " ", t).strip()


def paragraphs(section: str) -> list:
    """표 밖의 <P> 단락만. 표 캡션([…] 한 줄)·짧은 소제목(15자 미만이고 '다.'로 안 끝남)·출처 각주는 뺀다."""
    body = re.sub(r"<TABLE.*?</TABLE>", "", section or "", flags=re.S)
    out = []
    for p in re.findall(r"<P[^>]*>(.*?)</P>", body, re.S):
        t = _clean(p)
        if not t or re.fullmatch(r"\[[^\]]*\]", t):
            continue
        if len(t) < 15 and not t.endswith("다."):
            continue
        if "출처" in t[:15] or re.match(r"^[-※*]\s*(자료|주\s*\d|주\))", t):   # 표·통계 출처 각주(리츠 실측 '- 자료 출처 : …')
            continue
        out.append(t)
    return out


def sentences(text: str) -> list:
    """'다.' 끝 기준으로 문장 나누기. 문장 맨 앞의 [라벨]은 뺀다(예: '[키오스크] 무인 결제…')."""
    parts = re.split(r"(?<=다\.)\s*", text)
    return [re.sub(r"^\[[^\]]{1,20}\]\s*", "", s).strip() for s in parts if s.strip()]


_HEADING = re.compile(r"^([가-하]\.\s*(?:\S+\s){0,2}?\S*(?:현황|개요|내용|요약\)|요약|특성|점유율))\s+(.+)$", re.S)
_INDUSTRY_HEAD = re.compile(r"업계|산업|시장")


def split_heading(p: str):
    """단락 앞에 붙은 소제목 → (소제목|None, 본문). 실측: '가. 사업의 내용(요약) 당사는 …'(KB금융) · '가. 업계의 현황 부동산…'(리츠)."""
    m = _HEADING.match(p)
    return (m.group(1), m.group(2)) if m else (None, p)


def lead_index(paras: list) -> int:
    """회사 소개 단락 = 앞 6단락 중 업계·산업·시장 소제목이 아닌 첫 단락. 리츠는 '업계의 현황'이 먼저 온다(대신밸류리츠 실측). 없으면 0."""
    for i, p in enumerate(paras[:6]):
        head, _ = split_heading(p)
        if not (head and _INDUSTRY_HEAD.search(head)):
            return i
    return 0


def lead_paragraph(paras: list) -> str:
    return split_heading(paras[lead_index(paras)])[1] if paras else ""


def summarize(paras: list) -> str:
    """회사 소개 단락의 첫 문장(짧으면 둘째까지). 표를 가리키는 문장('아래'·'다음과 같')은 뺀다."""
    first = lead_paragraph(paras)
    if not first:
        return ""
    sents = [s for s in sentences(first) if "아래" not in s and "다음과 같" not in s]
    out = []
    for s in sents:
        out.append(s)
        if len(out) >= SUMMARY_MAX_SENT or len(" ".join(out)) >= SUMMARY_MIN_CHARS:
            break
    text = " ".join(out)
    if len(text) > SUMMARY_MAX_CHARS:
        text = text[:SUMMARY_MAX_CHARS].rstrip() + "…"
    return text


def more_text(paras: list) -> list:
    out, total = [], 0
    for p in paras[:MORE_MAX_PARAS]:
        if total + len(p) > MORE_MAX_CHARS:
            out.append(p[: max(0, MORE_MAX_CHARS - total)].rstrip() + "…")
            break
        out.append(p)
        total += len(p)
    return out


SRC_MAX_CHARS = 6000   # AI 정리 입력용 원문 상한(AI 어림값)


def source_text(section: str) -> str:
    """AI 정리 입력용 원문 — 단락은 한 줄씩, 표는 행마다 '칸 | 칸'(사업영역 표가 사업 부문의 근거라 표도 넣는다)."""
    def table(m):
        rows = []
        for tr in re.findall(r"<TR[^>]*>(.*?)</TR>", m.group(0), re.S):
            cells = [_clean(c) for c in re.findall(r"<T[DH][^>]*>(.*?)</T[DH]>", tr, re.S)]
            if any(cells):
                rows.append(" | ".join(cells))
        return "\n<P>" + "</P>\n<P>".join(rows) + "</P>\n" if rows else ""
    body = re.sub(r"<TABLE.*?</TABLE>", table, section or "", flags=re.S)
    lines = [_clean(p) for p in re.findall(r"<P[^>]*>(.*?)</P>", body, re.S)]
    return "\n".join(t for t in lines if t)[:SRC_MAX_CHARS]


def extract(xml: str) -> dict:
    """본문 XML → {"status": ok|no_section|empty, "summary", "more"}."""
    sec = overview_section(xml)
    if sec is None:
        return {"status": "no_section", "summary": "", "more": []}
    ps = paragraphs(sec)
    s = summarize(ps)
    if not s:
        return {"status": "empty", "summary": "", "more": []}
    i = lead_index(ps)
    return {"status": "ok", "summary": s, "more": more_text([split_heading(ps[i])[1]] + ps[i + 1:]), "src": source_text(sec)}


REASONS = {
    "no_key": "DART 키 없음 — Railway 변수 DART_API_KEY를 넣어 줘",
    "not_in_dart": "DART 상장사 목록에 없는 코드(ETF·리츠·스팩 일부 등)",
    "no_report": "최근 정기보고서 없음(상장 직후일 수 있음)",
    "no_section": "보고서에서 '사업의 개요'를 못 찾음",
    "empty": "'사업의 개요'에 문장이 없음",
}


# ── 조회 + 캐시(영구 볼륨 파일) ─────────────────────────────────────────────

class Store:
    """corp_map_path = {fetched_at, map}, cache_path = {stock_code: {...}}. get_json/get_bytes는 테스트에서 바꿔 끼운다."""

    def __init__(self, corp_map_path: str, cache_path: str, api_key: str | None, get_bytes=None, log=print):
        self.corp_map_path, self.cache_path, self.key = corp_map_path, cache_path, api_key
        self.get_bytes = get_bytes or self._http_get
        self.log = log
        self._lock = threading.Lock()
        self._code_locks: dict = {}

    @staticmethod
    def _http_get(url: str, params: dict, timeout: int = 120) -> bytes:
        import requests
        r = requests.get(url, params=params, timeout=timeout)
        r.raise_for_status()
        return r.content

    def _load(self, path, default):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return default

    def _save(self, path, obj):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False)
        os.replace(tmp, path)

    def _api_json(self, path: str, params: dict) -> dict:
        js = json.loads(self.get_bytes(f"{API}/{path}", {"crtfc_key": self.key, **params}))
        st = js.get("status")
        if st not in ("000", "013"):   # 013 = 조회된 데이터 없음
            raise RuntimeError(f"DART {path} status {st} {js.get('message')}")
        return js

    def corp_code(self, stock_code: str, now: float) -> str | None:
        with self._lock:
            cm = self._load(self.corp_map_path, {})
            age = now - cm.get("fetched_at", 0)
            mp = cm.get("map") or {}
            # 새 상장 종목은 목록에 늦게 들어온다 — 못 찾았고 하루 넘은 목록이면 다시 받는다.
            if not mp or age > CORP_MAP_MAX_AGE or (stock_code not in mp and age > 86400):
                z = self.get_bytes(f"{API}/corpCode.xml", {"crtfc_key": self.key}, 300)
                if z[:2] != b"PK":   # 키 오류는 zip 대신 JSON/XML 오류 본문이 온다
                    raise RuntimeError(f"DART corpCode 응답이 zip이 아님: {z[:120]!r}")
                mp = parse_corp_codes(z)
                if not mp:
                    raise RuntimeError("DART corpCode 0건")
                self._save(self.corp_map_path, {"fetched_at": now, "map": mp})
                self.log(f"[dart] corpCode 갱신 {len(mp)}건")
            return mp.get(stock_code)

    def get(self, stock_code: str, now: float | None = None) -> dict:
        """{"status", "summary", "more", "report_nm", "rcept_no", "rcept_dt", "reason"?, "stale"?}."""
        now = now or time.time()
        if not self.key:
            return {"status": "no_key", "reason": REASONS["no_key"]}
        with self._lock:
            lk = self._code_locks.setdefault(stock_code, threading.Lock())
        with lk:
            cache = self._load(self.cache_path, {})
            hit = cache.get(stock_code)
            # v5.445 전에 저장된 항목엔 AI 정리용 원문(src)이 없다 — 그런 ok 항목은 다시 받는다.
            if hit and now - hit.get("checked_at", 0) < LIST_RECHECK_SEC and not (hit.get("status") == "ok" and not hit.get("src")):
                return hit
            try:
                out = self._fetch(stock_code, now, hit)
            except Exception as e:
                self.log(f"[dart] {stock_code} 조회 실패: {type(e).__name__}: {e}")
                if hit:
                    return {**hit, "stale": True, "reason": f"DART 조회 실패 — {time.strftime('%Y-%m-%d', time.localtime(hit.get('checked_at', 0)))} 저장본"}
                return {"status": "error", "reason": f"DART 조회 실패: {type(e).__name__}"}
            out["checked_at"] = now
            with self._lock:
                cache = self._load(self.cache_path, {})
                cache[stock_code] = out
                self._save(self.cache_path, cache)
            if out["status"] != "ok":
                self.log(f"[dart] {stock_code} {out['status']} — {out.get('reason')}")
            return out

    def _fetch(self, stock_code: str, now: float, hit: dict | None) -> dict:
        cc = self.corp_code(stock_code, now)
        if not cc:
            return {"status": "not_in_dart", "reason": REASONS["not_in_dart"]}
        bgn = time.strftime("%Y%m%d", time.localtime(now - 400 * 86400))
        reps = pick_reports(self._api_json("list.json", {"corp_code": cc, "bgn_de": bgn, "pblntf_ty": "A", "page_count": 40}))
        if not reps:
            return {"status": "no_report", "reason": REASONS["no_report"]}
        # 같은 보고서면 본문을 다시 받지 않는다.
        if hit and hit.get("status") == "ok" and hit.get("src") and hit.get("rcept_no") == reps[0]["rcept_no"]:
            return {k: v for k, v in hit.items() if k not in ("stale",)}
        last = None
        for rp in reps:   # 최신 보고서에서 못 찾으면 그 전 보고서
            z = self.get_bytes(f"{API}/document.xml", {"crtfc_key": self.key, "rcept_no": rp["rcept_no"]}, 120)
            if z[:2] != b"PK":
                raise RuntimeError(f"DART document 응답이 zip이 아님: {z[:120]!r}")
            ex = extract(main_xml(z))
            last = {**ex, **rp}
            if ex["status"] == "ok":
                return last
        last["reason"] = REASONS[last["status"]]
        return last
