"""v5.407 회사 정보. 실데이터: test_fixtures/company_raw_20261202.json.gz(naver 원본 — 태경산업 015890·흥아해운 003280·업종 322),
company_015890_20261202.json.gz(/api/company 실제 응답). 사보타주 확인(2026-12-02, 전부 FAIL 확인 후 원복): 전년 같은 분기 키 어긋남 /
TTM 3분기만 더함 / 적자 판정 뒤집기 / 부채비율 급증 무시 / 컨센서스 분기를 확정으로 씀 / 화면 위험 표시 뒤집기 / 라우트 제거."""
import asyncio
import copy
import gzip
import json
import os
import shutil
import subprocess

import pytest

import app
import company_info as ci

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "company_raw_20261202.json.gz"), "rt", encoding="utf-8"))
RESP = json.load(gzip.open(os.path.join(ROOT, "test_fixtures", "company_015890_20261202.json.gz"), "rt", encoding="utf-8"))


def _earn(c, raw=RAW):
    return ci.earnings_block(ci.parse_finance(raw[f"{c}/finance/annual"]), ci.parse_finance(raw[f"{c}/finance/quarter"]))


def test_num():
    assert ci.num("1,311억") == 1311 and ci.num("5.11배") == 5.11 and ci.num("-") is None and ci.num("N/A") is None
    assert ci.num("-1,790") == -1790 and ci.num(None) is None


def test_taegyeong_real():
    e = _earn("015890")
    q = e["quarter"]
    assert q["key"] == "202609" and q["yoy_key"] == "202509"                          # 202612는 컨센서스라 확정 분기가 아니다
    op = q["items"]["영업이익"]
    assert op["value"] == 151 and op["yago"] == 167 and round(op["yoy"], 4) == round(151 / 167 - 1, 4)
    assert round(q["items"]["매출액"]["qoq"], 4) == round(2344 / 2407 - 1, 4)
    t = e["ttm"]
    assert t["keys"] == ["202512", "202603", "202606", "202609"] and t["vs_annual"] == "202512"
    assert t["items"]["매출액"]["value"] == 1997 + 2062 + 2407 + 2344 and t["items"]["영업이익"]["annual"] == 554
    assert [r["key"] for r in e["annual"]] == ["202312", "202412", "202512", "202612"] and e["annual"][-1]["est"]
    flags = ci.risk_flags(e, ci.total_infos(RAW["015890/integration"]))
    assert flags[0] == {"ok": False, "text": "최근 분기 영업이익 전년 같은 분기 대비 -9.6%"}
    assert flags[1]["ok"] is True and flags[1]["text"].startswith("부채비율 67%")


def test_deficit_and_debt_jump():
    raw = copy.deepcopy(RAW)
    rows = {r["title"]: r for r in raw["003280/finance/quarter"]["financeInfo"]["rowList"]}
    rows["영업이익"]["columns"]["202609"]["value"] = "-12"
    rows["부채비율"]["columns"]["202509"]["value"] = "30.00"                          # 30 → 68: +38%p
    f = ci.risk_flags(_earn("003280", raw), ci.total_infos(raw["003280/integration"]))
    assert f[0] == {"ok": False, "text": "최근 분기(2026.09) 영업적자 -12억"}
    assert f[1]["ok"] is False and "(1년 전 30%)" in f[1]["text"]
    rows["부채비율"]["columns"]["202609"]["value"] = "250"
    rows["부채비율"]["columns"]["202509"]["value"] = "240"
    assert ci.risk_flags(_earn("003280", raw), {})[1]["ok"] is False               # 200% 초과
    assert ci.risk_flags(_earn("003280"), {})[-1]["text"].startswith("PER 없음")


def test_lists_and_industry():
    n = ci.news_rows(RAW["015890/news"])
    assert len(n) == 6 and n == sorted(n, key=lambda r: r["datetime"], reverse=True) and all("<" not in r["title"] for r in n)
    ind = ci.industry_block(RAW["ind322"], "015890")
    assert ind["name"] == "비철금속" and len(ind["top"]) == 6
    assert [r["chg"] for r in ind["top"]] == sorted([r["chg"] for r in ind["top"]], reverse=True)


def test_api_and_routes(monkeypatch):
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": "015890.KS", "name": "태경산업"})
    monkeypatch.setattr(app, "_company_blocking", lambda t, n, th: {k: v for k, v in RESP.items() if k not in ("ok", "candidates")})
    r = json.loads(asyncio.run(app.company_api("태경산업")).body)
    assert r["ok"] and r["earnings"]["quarter"]["key"] == "202609"
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"error": "없음"})
    assert json.loads(asyncio.run(app.company_api("x")).body) == {"ok": False, "error": "없음"}
    paths = {getattr(r, "path", None) for r in app.app.routes}
    assert {"/api/company", "/company"} <= paths


def _fn(src, name):
    i = src.index(f"function {name}(")
    j = src.index("{", src.index(")", i))
    d = 0
    for k in range(j, len(src)):
        d += {"{": 1, "}": -1}.get(src[k], 0)
        if d == 0:
            return src[i:k + 1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node 없음")
def test_page_render_real():
    src = open(os.path.join(ROOT, "static", "company.html"), encoding="utf-8").read()
    names = ("tvName", "fmtPct", "fmtNum", "fmtEok", "per", "infoVal", "heroHTML", "earnHTML", "valueHTML", "riskHTML", "sectorHTML",
             "chartHTML", "srRow", "srText", "srHTML", "flowHTML", "listHTML",
             "srShort", "statusOf", "zoneShort", "earnShort", "summaryHTML", "pageHTML")
    js = ("const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'})[c]);"
          + "".join(_fn(src, n) for n in names) + f"const j={json.dumps(RESP, ensure_ascii=False)};console.log(JSON.stringify(pageHTML(j)))")
    h = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, check=True).stdout)
    assert h.count('class="flag bad"') == 1 and h.count('class="flag ok"') == 2
    assert "최근 분기 26.09" in h and "전년 같은 분기 (25.09)" in h and "비철금속" in h and "KRX:015890" in h
    assert h.index("📊 실적") < h.index("💰 밸류") < h.index("⚠ 위험 체크") < h.index("📰 뉴스")
