"""v5.414 미국 내부자 장내 매수 참고 칩 — 실제 SEC 공시(사용자가 브라우저로 받은 2026-12-08 사본)."""
import json
import os
import shutil
import subprocess
from datetime import date

import pytest

import sec_insider as si

FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_fixtures", "sec")


def rd(n):
    return open(os.path.join(FX, n), encoding="utf-8").read()


def test_parse_real_filings():
    axp = si.parse_form4(rd("0000004962-26-000116.txt"))          # 임원 1명 · 장내 매수 7건(배당 재투자 같은 소액)
    assert axp["symbol"] == "AXP" and axp["insider"] and axp["titles"] == ["Grp. Pres., Global Comm. Serv."]
    assert len(axp["buys"]) == 7 and axp["value"] == pytest.approx(4054.07, abs=0.01)
    tpl = si.parse_form4(rd("0001437749-26-010558.txt"))          # 10% 대주주 1주 매수
    assert tpl["insider"] and tpl["titles"] == ["10% Owner"] and tpl["value"] == pytest.approx(494.25)
    satl = si.parse_form4(rd("0002060688-26-000006.txt"))         # 매도(S)만 — isDirector 0 / isOfficer 1
    assert satl["insider"] and satl["buys"] == [] and satl["value"] == 0


def test_recent_form4_and_urls():
    j = rd("CIK0001811074.json")
    assert si.recent_form4(j, date(2026, 12, 8)) == []              # 마지막 Form 4가 11-03 → 30일 밖
    got = si.recent_form4(j, date(2026, 11, 20))
    assert ("2026-11-03", "0001437749-26-034686", "xslF345X06/rdgdoc.xml") in got
    assert all(d > "2026-10-21" for d, _, _ in got)                 # 30일 창
    assert si.doc_url(1811074, "0001437749-26-034686", "xslF345X06/rdgdoc.xml") == \
        "https://www.sec.gov/Archives/edgar/data/1811074/000143774926034686/rdgdoc.xml"   # 변환본 폴더를 뺀 원본 XML
    assert si.subm_url(1811074) == "https://data.sec.gov/submissions/CIK0001811074.json"


def test_lookup_and_threshold():
    ciks = si.cik_map(rd("company_tickers_sample.json"))
    assert ciks["TPL"] == 1811074 and ciks["BRK-B"] == 1067983
    calls = []

    def get(url):
        calls.append(url)
        return (200, rd("CIK0001811074.json")) if "submissions" in url else (200, rd("0001437749-26-010558.txt"))
    r = si.lookup("TPL", get, ciks, date(2026, 11, 20))
    n = len(si.recent_form4(rd("CIK0001811074.json"), date(2026, 11, 20)))
    assert r["status"] == "ok" and r["n"] == n and r["value"] == round(494.25 * n) and r["hit"] is False   # $10만 미만이면 칩 없음
    assert si.lookup("ZZZZ", get, ciks, date(2026, 11, 20))["status"] == "no_cik"
    assert si.lookup("TPL", lambda u: (403, ""), ciks, date(2026, 11, 20))["status"] == "http_403"
    big = si.summarize([("2026-11-10", {"value": 60_000, "titles": ["CEO"]}), ("2026-11-12", {"value": 50_000, "titles": ["CEO", "Director"]})])
    assert big == {"value": 110_000, "n": 2, "last": "2026-11-12", "titles": ["CEO", "Director"], "hit": True}


def test_app_no_ua_is_visible(monkeypatch):
    import app
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    assert app._sec_insider_blocking(["TPL"]) == {"TPL": {"status": "no_ua"}}


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_chip_render():
    src = open(os.path.join(os.path.dirname(FX), "..", "static", "index.html"), encoding="utf-8").read()
    i = src.index("const LPW_INS_NOTE = ")
    js = (src[i:src.index("\n", i)] + _fn(src, "lpwInsChip")
          + "console.log(JSON.stringify([lpwInsChip({status:'ok',hit:true,value:1234567,n:2,last:'2026-11-12',titles:['CEO']}),"
            "lpwInsChip({status:'ok',hit:false,value:500}),lpwInsChip({status:'no_ua'}),lpwInsChip({status:'no_cik'}),lpwInsChip(null)]))")
    a, b, c, d, e = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert a["text"] == "내부자 매수 $1.2M · 30일" and "측정 기각" in a["title"] and "CEO" in a["title"]
    assert b is None and d is None and e is None
    assert c["text"] == "내부자 확인 불가" and "SEC_USER_AGENT" in c["title"]
    assert src.count("${lpwInsChipHtml(r)}") == 2     # 관찰 중·숨고르기 두 표


def test_zero_flags_and_amendments():
    """실데이터를 한 군데만 바꾼 변형 — 관계 플래그가 전부 "0"이면 내부자 아님, 4/A는 창에서 뺀다."""
    x = rd("0002060688-26-000006.txt").replace("<isOfficer>1</isOfficer>", "<isOfficer>0</isOfficer>").replace(
        "<transactionCode>S</transactionCode>", "<transactionCode>P</transactionCode>").replace(
        "<value>D</value>", "<value>A</value>", 1)
    f = si.parse_form4(x)
    assert f["insider"] is False and f["value"] == 0 and len(f["buys"]) >= 1
    j = json.loads(rd("CIK0001811074.json"))
    k = j["filings"]["recent"]["accessionNumber"].index("0001437749-26-034686")
    j["filings"]["recent"]["form"][k] = "4/A"
    assert "0001437749-26-034686" not in [a for _, a, _ in si.recent_form4(json.dumps(j), date(2026, 11, 20))]


SABOTAGE = """
1. _truthy를 bool(x)로("0"도 참) → test_zero_flags_and_amendments FAIL
2. recent_form4가 4/A도 포함 → test_zero_flags_and_amendments FAIL
3. doc_url에서 변환본 폴더를 남기기 → test_recent_form4_and_urls FAIL
4. summarize hit 문턱 제거 → test_lookup_and_threshold FAIL
5. no_ua 분기 제거 → test_app_no_ua_is_visible FAIL
6. 관찰 표 한 곳에서 칩 호출 빼기 → test_chip_render FAIL
"""
