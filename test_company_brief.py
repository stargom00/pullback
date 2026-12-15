"""v5.445 회사 소개 AI 3줄 정리(company_brief.py) — 가짜 모델로 가드·캐시·형식 검사를 고정.
입력 원문은 실문서 픽스처(test_fixtures/dart/)에서 뽑은 그대로."""
import gzip
import json
import os

import pytest

import api_call_guard
import company_brief as cb
import dart_overview as d

FX = os.path.join(os.path.dirname(__file__), "test_fixtures", "dart")
SECTIONS = json.loads(gzip.open(os.path.join(FX, "overview_sections.json.gz")).read())
OV = {**d.extract(SECTIONS["125210"]["xml"]), "rcept_no": "20261116001357", "report_nm": "분기보고서 (2026.09)"}
GOOD = json.dumps({"what": "자성소재·방열·ESS 소재부품", "where": "전기차·ESS·스마트미터", "point": "SiC 파워반도체용 AMB 모듈",
                   "segments": ["첨단소재", "기능성 부품", "에너지·환경 시스템"]}, ensure_ascii=False)


REPLY = {"v": GOOD}


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(api_call_guard, "STATE_PATH", str(tmp_path / "guard.json"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.delenv("COMPANY_BRIEF_DAILY_LIMIT", raising=False)
    calls = []
    REPLY["v"] = GOOD

    def call(system, user, model, key):
        calls.append(user)
        return REPLY["v"], "claude-haiku-test", 1200, 90
    st = cb.BriefStore(str(tmp_path / "brief.json"), call=call, log=lambda *_: None)
    return st, calls, tmp_path


def test_prompt_carries_real_source_with_table(env):
    st, calls, _ = env
    o = st.get_brief("125210", "아모그린텍", OV, 1_800_000_000)
    assert o["status"] == "ok" and o["brief"]["segments"] == ["첨단소재", "기능성 부품", "에너지·환경 시스템"]
    assert "회사: 아모그린텍" in calls[0] and "첨단소재 | 고효율 자성소재" in calls[0]


def test_same_report_cached_new_report_recalls(env):
    st, calls, _ = env
    st.get_brief("125210", "x", OV, 1_800_000_000)
    assert st.get_brief("125210", "x", OV, 1_800_100_000)["status"] == "cached" and len(calls) == 1
    st.get_brief("125210", "x", {**OV, "rcept_no": "20270315000001"}, 1_800_200_000)
    assert len(calls) == 2


def test_bad_format_is_error_saved_and_cooled_down(env):
    st, calls, tmp = env
    REPLY["v"] = "뭐 하는 회사냐면요…"
    o = st.get_brief("125210", "x", OV, 1_800_000_000)
    assert o["status"] == "error" and "JSON 아님" in o["reason"]
    assert st.get_brief("125210", "x", OV, 1_800_000_000 + 60)["status"] == "cooldown" and len(calls) == 1
    REPLY["v"] = GOOD
    assert st.get_brief("125210", "x", OV, 1_800_000_000 + cb.FAIL_COOLDOWN_SEC + 1)["status"] == "ok"   # 대기 뒤 재시도
    assert "sk-test" not in open(tmp / "brief.json").read()


def test_daily_limit_blocks_before_call(env, monkeypatch):
    st, calls, _ = env
    monkeypatch.setenv("COMPANY_BRIEF_DAILY_LIMIT", "1")
    st.get_brief("A00001", "x", OV, 1_800_000_000)
    o = st.get_brief("A00002", "x", OV, 1_800_000_000)
    assert o["status"] == "limit" and "1회" in o["reason"] and len(calls) == 1


def test_no_key_and_no_source_never_call(env, monkeypatch):
    st, calls, _ = env
    assert st.get_brief("125210", "x", {"status": "no_report"})["status"] == "no_source"
    assert st.get_brief("125210", "x", {**OV, "src": ""})["status"] == "no_source"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert st.get_brief("125210", "x", OV)["status"] == "no_key" and calls == []


def test_separate_bucket_registered():
    assert api_call_guard.SEPARATE_BUCKETS["company_brief"] == ("COMPANY_BRIEF_DAILY_LIMIT", 30)
    assert api_call_guard.SEPARATE_BUCKETS["news_summary"] == ("NEWS_SUMMARY_DAILY_LIMIT", 50)


@pytest.mark.parametrize("bad,why", [
    ('{"what": "", "where": "b", "point": "", "segments": []}', "비어"),
    ('{"what": "a", "where": "b", "point": 3, "segments": []}', "문자열"),
    ('{"what": "' + "가" * 161 + '", "where": "b", "point": "", "segments": []}', "초과"),
    ('{"what": "a", "where": "b", "point": "", "segments": ["' + "가" * 31 + '"]}', "segments"),
    ('[1,2]', "객체"),
])
def test_parse_rejects(bad, why):
    with pytest.raises(ValueError, match=why):
        cb.parse(bad)


def test_parse_accepts_87_char_what():
    # 첫 실제 응답(아모그린텍, 2026-12-15)이 what 87자로 80자 상한에 걸렸다 — 그 길이는 통과해야 한다.
    js = json.loads(GOOD)
    js["what"] = "가" * 87
    assert cb.parse(json.dumps(js, ensure_ascii=False))["what"] == "가" * 87


def test_old_rule_failure_does_not_block_retry(env):
    st, calls, tmp = env
    # v5.445 규칙(fail_v 없음)으로 실패한 저장본 — 새 규칙 배포 뒤엔 6시간 기다리지 않고 바로 다시 시도한다
    json.dump({"125210": {"fail_rcept_no": OV["rcept_no"], "fail_ts": 1_800_000_000, "fail_reason": "ValueError: what 87자 — 80자 초과"}},
              open(tmp / "brief.json", "w"), ensure_ascii=False)
    assert st.get_brief("125210", "x", OV, 1_800_000_060)["status"] == "ok" and len(calls) == 1


def test_failure_keeps_raw_reply_for_diagnosis(env):
    st, calls, tmp = env
    REPLY["v"] = "뭐 하는 회사냐면요…"
    st.get_brief("125210", "x", OV, 1_800_000_000)
    assert json.load(open(tmp / "brief.json"))["125210"]["fail_raw"] == "뭐 하는 회사냐면요…"


def test_parse_accepts_code_fence():
    assert cb.parse("```json\n" + GOOD + "\n```")["what"] == "자성소재·방열·ESS 소재부품"
