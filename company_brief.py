"""v5.445 종목 페이지 회사 소개 AI 3줄 정리 — DART '사업의 개요' 원문 → Claude가 3줄 + 사업 부문으로 정리.
사용자 2026-12-15 "이거 글을 정리해서 보여줄수없어? 그냥 불러오기만되나" → 선택지 중 "AI 3줄 정리" · 섹터는 "둘 다"(사업 부문 + 업종 이름).

출력(JSON, 한국어): what(뭐 하는 회사) · where(어디에 쓰여) · point(원문에 신규·성장 사업이 적혀 있을 때만, 없으면 빈칸) · segments(사업 부문 1~6개).
규칙: 원문에 없는 내용·전망·투자 의견 금지. 원문이 항상 화면에 같이 남는다(접힌 "원문 보기").

유료 API 가드(CLAUDE.md "유료 API 가드는 함수 레벨·영속") — `get_brief()`가 직접:
  ① 같은 보고서(rcept_no)면 파일 캐시 — 보고서가 바뀔 때(분기마다)만 다시 부른다
  ② 실패 쿨다운 6시간(종목별 마지막 실패 시각, 파일 영속 — AI 어림값)
  ③ 종목별 진행 중 잠금(프로세스 안)
  ④ `api_call_guard.check_and_count("company_brief")` — 별도 버킷 COMPANY_BRIEF_DAILY_LIMIT(기본 30, AI 어림값)
ANTHROPIC_API_KEY는 환경변수로만 읽는다(로그·캐시·응답에 키 없음).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

import api_call_guard

CALLER = "company_brief"
DEFAULT_MODEL = "claude-haiku-4-5-20251001"   # news_summary.py와 같은 기본값. 환경변수 CLAUDE_MODEL_BRIEF로 바꿀 수 있음
MAX_TOKENS = 400                              # AI 어림값
SOURCE_MAX_CHARS = 6000                       # 입력 상한(AI 어림값 — 사업의 개요 앞부분이면 충분)
FAIL_COOLDOWN_SEC = 6 * 3600                  # AI 어림값
FIELD_MAX = 160                               # 한 줄 최대 글자 — 고장난 응답만 거르는 상한(AI 어림값).
# v5.446: 80이었는데 첫 실제 응답(아모그린텍 what 87자)이 걸렸다 — 프롬프트의 "40자 안팎"을 Haiku가 넘기는 건 정상 범위라 상한을 넉넉히.
SEG_MAX_LEN, SEG_MAX_N = 30, 8                # 사업 부문 이름 길이·개수 상한(같은 이유로 넉넉히, AI 어림값)
BRIEF_V = 2                                   # 검사 규칙 버전 — 올리면 옛 규칙의 실패 대기(cooldown)를 무시하고 바로 다시 시도

SYSTEM_PROMPT = """너는 상장사 정기보고서의 '사업의 개요' 원문을 짧게 정리하는 비서다.
규칙:
- 원문에 적힌 내용만 쓴다. 원문에 없는 지식·추측·전망·투자 의견(매수·매도·좋다·나쁘다)을 쓰지 마라.
- 숫자를 바꾸거나 새로 만들지 마라.
- 쉬운 한국어, 명사형으로 짧게(각 40자 안팎).
- 아래 JSON 하나만 출력한다. 다른 말·코드블록 표시는 쓰지 마라.
{"what": "뭐 하는 회사인지 (주력 제품·서비스)",
 "where": "그 제품이 어디에 쓰이는지 / 누가 사는지",
 "point": "원문에 신규 사업·성장 사업이 명시돼 있으면 그것, 없으면 빈 문자열",
 "segments": ["원문에 나온 사업 부문 이름 1~6개, 짧게"]}"""

_LOCKS: dict = {}
_LOCKS_GUARD = threading.Lock()
_FILE_LOCK = threading.Lock()


def _call_model(system: str, user: str, model: str, api_key: str):
    """Anthropic 호출 — (text, model, input_tokens, output_tokens). 테스트는 이 함수를 바꿔 끼운다."""
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(model=model, max_tokens=MAX_TOKENS, system=system,
                                  messages=[{"role": "user", "content": user}])
    text = "".join(getattr(b, "text", "") for b in resp.content)
    return text, resp.model, int(resp.usage.input_tokens), int(resp.usage.output_tokens)


def build_user_prompt(name: str, source: str) -> str:
    return f"회사: {name}\n\n[사업의 개요 원문]\n{source[:SOURCE_MAX_CHARS]}"


def parse(text: str) -> dict:
    """응답 → {what, where, point, segments}. 형식이 아니면 ValueError(화면에 실패 이유로 보인다)."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        js = json.loads(t)
    except json.JSONDecodeError as e:
        raise ValueError(f"JSON 아님: {e.msg}")
    if not isinstance(js, dict):
        raise ValueError("JSON 객체 아님")
    out = {}
    for k in ("what", "where", "point"):
        v = js.get(k, "")
        if not isinstance(v, str):
            raise ValueError(f"{k} 문자열 아님")
        v = v.strip()
        if len(v) > FIELD_MAX:
            raise ValueError(f"{k} {len(v)}자 — {FIELD_MAX}자 초과")
        out[k] = v
    if not out["what"] or not out["where"]:
        raise ValueError("what/where 비어 있음")
    seg = js.get("segments", [])
    if not isinstance(seg, list) or not all(isinstance(s, str) for s in seg):
        raise ValueError("segments 목록 아님")
    seg = [s.strip() for s in seg if s.strip()]
    if len(seg) > SEG_MAX_N or any(len(s) > SEG_MAX_LEN for s in seg):
        raise ValueError("segments 개수·길이 초과")
    out["segments"] = seg
    return out


class BriefStore:
    def __init__(self, path: str, call=None, log=print):
        self.path, self.call, self.log = path, call or _call_model, log

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def _put(self, code: str, ent: dict):
        with _FILE_LOCK:
            d = self._load()
            d[code] = ent
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(tmp, self.path)

    def get_brief(self, code: str, name: str, ov: dict, now: float | None = None) -> dict:
        """ov = dart_overview.Store.get() 결과. status: ok·cached·no_source·no_key·limit·in_progress·cooldown·error."""
        now = now or time.time()
        if not ov or ov.get("status") != "ok" or not ov.get("src"):
            return {"status": "no_source", "reason": "DART 원문이 없어 정리 안 함"}
        rc = ov.get("rcept_no")
        with _FILE_LOCK:
            ent = self._load().get(code) or {}
        if ent.get("rcept_no") == rc and ent.get("brief"):
            return {"status": "cached", **ent}
        if ent.get("fail_rcept_no") == rc and ent.get("fail_v") == BRIEF_V and now - ent.get("fail_ts", 0) < FAIL_COOLDOWN_SEC:
            return {"status": "cooldown", "reason": f"정리 실패 후 대기 중 — {ent.get('fail_reason')}"}
        with _LOCKS_GUARD:
            lk = _LOCKS.setdefault(code, threading.Lock())
        if not lk.acquire(blocking=False):
            return {"status": "in_progress", "reason": "정리 중 — 잠시 뒤 새로고침"}
        try:
            key = os.environ.get("ANTHROPIC_API_KEY") or ""
            if not key:
                return {"status": "no_key", "reason": "ANTHROPIC_API_KEY 없음"}
            allowed, alert = api_call_guard.check_and_count(CALLER)
            if alert:
                self.log(f"[company_brief] {alert}")
            if not allowed:
                return {"status": "limit", "reason": f"오늘 AI 정리 한도({api_call_guard.bucket_limit(CALLER)}회) 다 씀"}
            model = os.environ.get("CLAUDE_MODEL_BRIEF") or DEFAULT_MODEL
            text = None
            try:
                text, used, tin, tout = self.call(SYSTEM_PROMPT, build_user_prompt(name, ov["src"]), model, key)
                brief = parse(text)
            except Exception as e:   # 삼키지 않는다 — 이유를 저장·로그·화면에 보인다. 응답 원문도 남겨 원인을 볼 수 있게
                reason = f"{type(e).__name__}: {e}"[:200]
                self.log(f"[company_brief] {code} 정리 실패: {reason} | 응답: {(text or '')[:300]!r}")
                self._put(code, {**ent, "fail_rcept_no": rc, "fail_ts": now, "fail_v": BRIEF_V, "fail_reason": reason,
                                 "fail_raw": (text or "")[:1000]})
                return {"status": "error", "reason": f"AI 정리 실패: {reason}"}
            new = {"rcept_no": rc, "brief": brief, "model": used, "tokens_in": tin, "tokens_out": tout, "at": now}
            self._put(code, new)
            self.log(f"[company_brief] {code} 정리 완료 model={used} in={tin} out={tout}")
            return {"status": "ok", **new}
        finally:
            lk.release()
