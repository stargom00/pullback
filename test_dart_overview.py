"""v5.444 회사 소개(dart_overview.py) — 실문서 픽스처(test_fixtures/dart/, 2026-12-15 OpenDART에서 받음).

overview_sections.json.gz = 10종목 실제 분기보고서 본문 XML 중 'II. 사업의 내용' 제목 ~ 사업의 개요 다음 제목까지 원문 그대로.
(일반 L1 · 금융지주 L2(KB금융) · 지주 · 스팩 · 리츠(업계 현황이 먼저) · 상장 1년 미만 · 소형주 포함)
"""
import gzip
import io
import json
import os
import re
import subprocess
import zipfile

import pytest

import dart_overview as d

FX = os.path.join(os.path.dirname(__file__), "test_fixtures", "dart")
SECTIONS = json.loads(gzip.open(os.path.join(FX, "overview_sections.json.gz")).read())

# 사람이 원문을 읽고 확정한 기대값(2026-12-15).
EXPECT = {
    "125210": "당사는 첨단소재와 기능성 부품 및 환경/에너지 시스템 등의 사업영역을 가진 소재부품 기업으로 2004년 1월에 설립되었습니다.",
    "105560": "당사는 금융업을 영위하는 회사 등에 대한 지배ㆍ경영관리, 종속회사에 대한 자금지원 등을 주요 사업목적으로 하는 순수 지주회사로서, 금융의 새로운 패러다임을 제시하고 시장을 선도하는 리딩금융그룹이 되기 위해 집중하고 있습니다.",
    "101140": "당사는 키오스크 유통과 F&B사업을 영위하고 있습니다. 무인 결제 기능등을 담은 키오스크 산업은 고물가, 최저임금 인상으로 인한 인건비 절감, 업무효율성 향상, 비대면 서비스의 확대 등으로 설치 및 활용처가 점점 확대되어 가고 있습니다.",
    "0013V0": "당사는 ‘수산단백질 기반의 식문화 창출’의 비전을 가진 식품 기업입니다.",
    # 리츠: '가. 업계의 현황' · '- 자료 출처' 각주 · '나. 시장점유율'을 건너뛴 회사 단락
    "0030R0": "당사는「부동산투자회사법」에 따라 설립된 회사로서 투자자들로부터 자금을 확보하여 대신 기초부동산 관련 증권을 취득하고, 선진적인 자산관리시스템을 도입하여 자산의 부가가치를 제고하며, 이에 따라 투자자들에게 안정적인 수준의 배당을 실시하여 부동산 간접투자 제도의 정착 및 활성화에 이바지함을 목적으로 하고 있습니다.",
}


def _zip(files: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, t in files.items():
            z.writestr(n, t)
    return b.getvalue()


def test_fixture_covers_ten_real_docs():
    assert len(SECTIONS) == 10
    assert sum('AASSOCNOTE="L-0-2-1-L2"' in v["xml"] for v in SECTIONS.values()) == 1   # 금융지주 형식이 실제로 들어 있다


@pytest.mark.parametrize("code", sorted(SECTIONS))
def test_every_real_doc_extracts(code):
    ex = d.extract(SECTIONS[code]["xml"])
    assert ex["status"] == "ok"
    assert ex["summary"].startswith("당사는")
    assert len(ex["summary"]) <= d.SUMMARY_MAX_CHARS + 1
    assert "아래" not in ex["summary"] and not re.match(r"^[가-하]\.", ex["summary"])
    assert 1 <= len(ex["more"]) <= d.MORE_MAX_PARAS
    assert sum(len(p) for p in ex["more"]) <= d.MORE_MAX_CHARS + len(ex["more"])


@pytest.mark.parametrize("code", sorted(EXPECT))
def test_summary_exact(code):
    assert d.extract(SECTIONS[code]["xml"])["summary"] == EXPECT[code]


@pytest.mark.parametrize("p,head", [
    ("가. 사업의 내용(요약) 당사는 금융업을", "가. 사업의 내용(요약)"),
    ("가. 업계의 현황 부동산투자회사법에 따라", "가. 업계의 현황"),
    ("나. 시장점유율 전체 유효시장규모를", "나. 시장점유율"),
    ("당사는 첨단소재와 기능성 부품", None),
])
def test_split_heading_real_strings(p, head):
    assert d.split_heading(p)[0] == head


def test_reit_more_starts_at_company_paragraph():
    assert d.extract(SECTIONS["0030R0"]["xml"])["more"][0].startswith("당사는")


def test_table_caption_and_table_text_excluded():
    ps = d.paragraphs(d.overview_section(SECTIONS["125210"]["xml"]))
    assert "[아모그린텍 사업영역]" not in ps
    assert not any("Powder Core" in p for p in ps)   # 표 안 글자


def test_missing_anchor_is_no_section_not_empty_text():
    xml = SECTIONS["125210"]["xml"].replace('AASSOCNOTE="L-0-2-1-L1"', 'AASSOCNOTE="L-0-2-9-L1"')
    assert d.extract(xml)["status"] == "no_section"


def test_parse_corp_codes_real_excerpt():
    xml = open(os.path.join(FX, "corpcode_excerpt.xml"), encoding="utf-8").read()
    mp = d.parse_corp_codes(_zip({"CORPCODE.xml": xml}))
    assert mp == {"125210": "00611912", "005930": "00126380", "0013V0": "01370322"}   # 비상장(stock_code 공백) 3건은 빠짐


def test_pick_reports_real_list_and_attachment_only_correction():
    js = json.load(open(os.path.join(FX, "list_125210.json"), encoding="utf-8"))
    reps = d.pick_reports(js)
    assert reps[0]["rcept_no"] == "20261116001357" and reps[0]["report_nm"] == "분기보고서 (2026.09)"
    js2 = {"list": [{"rcept_no": "1", "report_nm": "[첨부정정]분기보고서 (2026.09)", "rcept_dt": "x"}] + js["list"]}
    assert d.pick_reports(js2)[0]["rcept_no"] == "20261116001357"
    assert d.pick_reports(json.load(open(os.path.join(FX, "list_013.json"), encoding="utf-8"))) == []


def test_main_xml_skips_audit_attachments():
    z = _zip({"20260318001646_00760.xml": "audit", "20260318001646.xml": "main", "20260318001646_00761.xml": "audit"})
    assert d.main_xml(z) == "main"


# ── Store: 실제 응답 형태로 만든 가짜 네트워크 ─────────────────────────────

class Net:
    def __init__(self):
        self.calls = []
        self.fail = False
        self.badkey = False
        xml = open(os.path.join(FX, "corpcode_excerpt.xml"), encoding="utf-8").read()
        self.corp = _zip({"CORPCODE.xml": xml})
        self.list = open(os.path.join(FX, "list_125210.json"), "rb").read()
        self.doc = _zip({"20261116001357.xml": "<DOCUMENT>" + SECTIONS["125210"]["xml"] + "</DOCUMENT>"})

    def __call__(self, url, params, timeout=0):
        self.calls.append(url.rsplit("/", 1)[1])
        if self.fail:
            raise ConnectionError("down")
        if self.badkey:
            return open(os.path.join(FX, "error_badkey.xml"), "rb").read()
        if url.endswith("corpCode.xml"):
            return self.corp
        if url.endswith("list.json"):
            if params["corp_code"] == "01370322":
                return open(os.path.join(FX, "list_013.json"), "rb").read()
            return self.list
        return self.doc


def _store(tmp_path, net, key="k"):
    return d.Store(str(tmp_path / "cm.json"), str(tmp_path / "ov.json"), key, get_bytes=net, log=lambda *_: None)


def test_store_no_key():
    assert d.Store("/nonexistent/a", "/nonexistent/b", None).get("125210")["status"] == "no_key"


def test_store_fetch_cache_and_recheck(tmp_path):
    net = Net()
    st = _store(tmp_path, net)
    t0 = 1_800_000_000
    o = st.get("125210", t0)
    assert o["status"] == "ok" and o["summary"] == EXPECT["125210"] and o["rcept_no"] == "20261116001357"
    assert net.calls == ["corpCode.xml", "list.json", "document.xml"]
    st.get("125210", t0 + 86400)                       # 7일 안 — 네트워크 0
    assert len(net.calls) == 3
    o2 = st.get("125210", t0 + d.LIST_RECHECK_SEC + 1)  # 7일 뒤 — 목록만 다시, 같은 보고서라 본문 안 받음
    assert net.calls[3:] == ["list.json"] and o2["summary"] == o["summary"]
    assert json.load(open(tmp_path / "ov.json"))["125210"]["checked_at"] == t0 + d.LIST_RECHECK_SEC + 1


def test_src_includes_business_area_table_rows():
    src = d.extract(SECTIONS["125210"]["xml"])["src"]
    assert "첨단소재 | 고효율 자성소재 | Powder Core, CMC, CT, 전류센서 등" in src and len(src) <= d.SRC_MAX_CHARS


def test_old_entry_without_src_is_refetched(tmp_path):
    net = Net()
    st = _store(tmp_path, net)
    t0 = 1_800_000_000
    st.get("125210", t0)
    cache = json.load(open(tmp_path / "ov.json"))
    del cache["125210"]["src"]                       # v5.444에 저장된 모양
    json.dump(cache, open(tmp_path / "ov.json", "w"))
    o = st.get("125210", t0 + 60)                    # 7일 안이어도 다시 받는다
    assert o["src"] and net.calls[3:] == ["list.json", "document.xml"]


def test_store_no_report_and_not_in_dart(tmp_path):
    st = _store(tmp_path, Net())
    assert st.get("0013V0", 1_800_000_000)["status"] == "no_report"
    nd = st.get("999999", 1_800_000_000)
    assert nd["status"] == "not_in_dart" and nd["reason"] == d.REASONS["not_in_dart"]


def test_store_failure_falls_back_to_saved_copy_and_says_so(tmp_path):
    net = Net()
    st = _store(tmp_path, net)
    st.get("125210", 1_800_000_000)
    net.fail = True
    o = st.get("125210", 1_800_000_000 + d.LIST_RECHECK_SEC + 1)
    assert o["status"] == "ok" and o["stale"] is True and "저장본" in o["reason"]
    assert st.get("005930", 1_800_000_000 + d.LIST_RECHECK_SEC + 1)["status"] == "error"   # 저장본 없으면 오류(빈칸 아님)


def test_store_bad_key_is_error_and_not_cached(tmp_path):
    net = Net()
    net.badkey = True
    st = _store(tmp_path, net)
    o = st.get("125210", 1_800_000_000)
    assert o["status"] == "error"
    assert not os.path.exists(tmp_path / "ov.json")


# ── 프론트 순수 함수(bizHTML) — static/company.html에서 그대로 꺼내 node로 실행 ────────────

def _extract_js(src: str, name: str) -> str:
    i = src.index(f"function {name}(")
    j = src.index("{", i)
    depth = 0
    for k in range(j, len(src)):
        depth += {"{": 1, "}": -1}.get(src[k], 0)
        if depth == 0:
            return src[i:k + 1]
    raise AssertionError("unbalanced")


def _biz(o, b=None, ind=None):
    src = open(os.path.join(os.path.dirname(__file__), "static", "company.html"), encoding="utf-8").read()
    args = ",".join(json.dumps(x, ensure_ascii=False) for x in (o, b, ind))
    code = _extract_js(src, "bizHTML") + f"\nconsole.log(JSON.stringify(bizHTML({args})))"
    try:
        r = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=20)
    except FileNotFoundError:
        pytest.skip("node 없음")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


OV = {"status": "ok", "summary": "당사는 <소재> 기업입니다.", "more": ["당사는 <소재> 기업입니다. 더.", "둘째."], "report_nm": "분기보고서 (2026.09)"}
BR = {"status": "cached", "brief": {"what": "소재부품 <자성>", "where": "전기차·ESS", "point": "", "segments": ["첨단소재", "기능성 부품"]}}


def test_biz_brief_lines_segments_industry_and_raw_kept():
    h = _biz(OV, BR, "전기장비")
    assert "업종</span> 전기장비" in h and "사업 부문</span> 첨단소재 / 기능성 부품" in h
    assert h.count("<li>") == 2 and "소재부품 &lt;자성&gt;" in h and "요즘 포인트" not in h   # 빈 point는 줄 자체를 안 그림
    assert "원문 보기" in h and h.count("<p>") == 2 and "DART 분기보고서 (2026.09)" in h and "틀릴 수 있음" in h


def test_biz_brief_failure_falls_back_to_first_sentence_with_reason():
    h = _biz(OV, {"status": "limit", "reason": "오늘 AI 정리 한도(30회) 다 씀"}, "전기장비")
    assert "<li>" not in h and "당사는 &lt;소재&gt; 기업입니다." in h
    assert "AI 정리 안 됨: 오늘 AI 정리 한도(30회) 다 씀" in h and "업종</span> 전기장비" in h and "사업 부문" not in h


def test_biz_reasons_visible_and_warnings_marked():
    h = _biz({"status": "no_key", "reason": "DART 키 없음"}, None, "전기장비")
    assert "⚠" in h and "DART 키 없음" in h and "전기장비" in h
    h = _biz({"status": "no_report", "reason": "최근 정기보고서 없음"})
    assert "⚠" not in h and "최근 정기보고서 없음" in h
    assert "저장본" in _biz({**OV, "stale": True, "reason": "DART 조회 실패 — 저장본"}, BR)


def test_company_page_calls_loadbiz_once_after_render():
    src = open(os.path.join(os.path.dirname(__file__), "static", "company.html"), encoding="utf-8").read()
    assert src.count("loadBiz(j.code,j.name,j.industry&&j.industry.name)") == 1 and src.count('id="biz"') == 1


# ── 라우트 — 실제 app으로(네트워크 없이 가짜 Store) ──────────────────────

@pytest.fixture
def client(monkeypatch):
    import app
    monkeypatch.setattr(app, "APP_PASSWORD", "", raising=False)
    seen = []

    class Fake:
        def get(self, code):
            seen.append(code)
            return {"status": "ok", "summary": "당사는 x.", "more": ["당사는 x."], "report_nm": "r", "src": "원문"}

    class FakeBrief:
        def get_brief(self, code, name, ov):
            seen.append((name, ov.get("src")))
            return {"status": "cached", "brief": {"what": "a", "where": "b", "point": "", "segments": []}}
    monkeypatch.setattr(app, "_DART_STORE", Fake())
    monkeypatch.setattr(app, "_BRIEF_STORE", FakeBrief())
    from fastapi.testclient import TestClient
    return TestClient(app.app), seen


def test_route_normalizes_code_and_rejects_bad(client):
    c, seen = client
    j = c.get("/api/company/overview", params={"code": "0013v0.KQ", "name": "삼진식품"}).json()
    assert j["ok"] and j["code"] == "0013V0" and j["overview"]["status"] == "ok"
    assert seen == ["0013V0", ("삼진식품", "원문")]          # AI 정리엔 원문이 넘어가고
    assert "src" not in j["overview"] and j["brief"]["status"] == "cached"   # 화면엔 원문 전체를 안 보낸다
    assert c.get("/api/company/overview", params={"code": "12"}).json()["ok"] is False
    assert len(seen) == 2
