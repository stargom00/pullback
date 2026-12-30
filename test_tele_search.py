"""v5.536 텔레그램 소식 검색 — t.me/s 미리보기 모양은 공개 설명대로 만든 합성 쪽(이 환경에서 t.me가 막혀 실제 응답은 배포 뒤 확인)."""
import os
import subprocess
from datetime import datetime

import pytest

import tele_search as ts

ROOT = os.path.dirname(os.path.abspath(__file__))
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=ts.KST)


def msg(ch, n, at, text, fwd=""):
    f = f'<div class="tgme_widget_message_forwarded_from">Forwarded from <a class="tgme_widget_message_forwarded_from_name" href="#"><span dir="auto">{fwd}</span></a></div>' if fwd else ""
    return (f'<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message js-widget_message" data-post="{ch}/{n}">{f}'
            f'<div class="tgme_widget_message_text js-message_text" dir="auto">{text}</div>'
            f'<a class="tgme_widget_message_date" href="https://t.me/{ch}/{n}"><time datetime="{at}" class="time">01:00</time></a></div></div>')


HEAD = '<div class="tgme_channel_info"></div>'


class R:
    def __init__(self, t, code=200): self.text, self.status_code = t, code


@pytest.fixture(autouse=True)
def clear():
    ts._cache.clear()


def fake(pages, calls=None):
    def get(url, params=None, **kw):
        h = url.rsplit("/", 1)[1]
        if calls is not None:
            calls.append((h, params["q"]))
        v = pages.get(h, HEAD)
        if isinstance(v, Exception):
            raise v
        return v if isinstance(v, R) else R(v)
    return get


def test_search_merges_reposts_sorts_and_reports_state():
    calls = []
    same = "노타, 삼성전자와 온디바이스 AI 공급 계약<br/>금액 &amp; 기간은 비공개"
    j = ts.search(" 노타 ", get=fake({
        "corevalue": HEAD + msg("corevalue", 5, "2026-12-28T00:10:00+00:00", same) + msg("corevalue", 6, "2026-12-01T00:00:00+00:00", "노타 3분기 매출 공시"),
        "faststocknews": HEAD + msg("faststocknews", 9, "2026-12-28T00:30:00+00:00", "🔥 " + same, fwd="다른 방"),
        "one_going": HEAD + msg("one_going", 1, "2026-12-29T01:00:00+00:00", "받) <mark>노타</mark> 인수설") + msg("one_going", 2, "2026-12-29T02:00:00+00:00", "포노타입 이야기"),
        "SmallCap": '<div class="tgme_page"></div>', "bumgore": R("", 429), "kwusa": ts.requests.Timeout()}, calls), now=NOW)
    assert j["ok"] and [x["url"] for x in j["items"]] == ["https://t.me/one_going/1", "https://t.me/corevalue/5", "https://t.me/corevalue/6"]
    a, b, _ = j["items"]
    assert a["unsure"] and a["at"] == "2026-12-29T10:00+09:00" and not b["unsure"]
    assert b["also"] == ["주식 급등일보"] and b["channel"] == "가치투자클럽" and "금액 & 기간" in b["text"] and "\n" in b["text"]
    n = len(ts.CHANNELS)
    assert (j["n_read"], j["n_failed"], j["closed"], j["n7"]) == (n - 3, 2, ["SmallCap"], 2) and len(calls) == n
    ts.search("노타", get=fake({}, calls))
    assert len(calls) == n                                                    # 10분 캐시


def test_all_failed_is_error_and_not_cached():
    bad = fake({c[0]: ts.requests.ConnectionError() for c in ts.CHANNELS})
    assert ts.search("노타", get=bad)["ok"] is False and not ts._cache
    assert ts.search("노", get=bad)["ok"] is False


def test_matcher_and_channels():
    f = lambda q, t: bool(ts.matcher(q).search(t))      # noqa: E731
    assert f("노타", "노타가 올랐다") and f("노타", "(노타)") and f("노타", "오늘 노타") and not f("노타", "노타리 클럽") and not f("노타", "포노타 입")
    assert f("IONQ", "$IONQ 급등") and f("ionq", "아이온큐(IONQ)") and not f("ION", "IONQ")
    assert f("LG씨엔에스", "LG 씨엔에스 목표가") and f("마키나락스", "마키나락스에서")
    hs = [c[0].lower() for c in ts.CHANNELS]
    assert len(set(hs)) == len(hs) and {c[2] for c in ts.CHANNELS} == set(ts.KINDS)
    long = "가" * 900 + " 노타 " + "나" * 900
    s = ts.snippet(long, ts.matcher("노타").search(long))
    assert "노타" in s and len(s) < 720 and s.startswith("…") and s.endswith("…")


def test_front_news_html():
    src = open(os.path.join(ROOT, "static/chart.html"), encoding="utf-8").read()
    body = src[src.index("// ── 순수 함수"):src.index("// ── 순수 함수 끝")]
    js = body + """
const it=(o)=>({kind:'속보',channel:'방<1>',at:'2026-12-29T10:00+09:00',text:'<b>노타</b>',url:'https://t.me/a/1',also:[],unsure:false,...o});
const j={q:'노타',n:2,n7:1,n_channels:29,n_read:27,n_failed:1,items:[it({unsure:true,also:['둘째','셋째']}),it({kind:'증권사',url:'javascript:alert(1)'})]};
const a=newsHtml(j,''),b=newsHtml(j,'증권사'),c=newsHtml({...j,items:[],n:0,n7:0},'');
if(a.includes('<b>노타</b>')||a.includes('방<1>')||a.includes('javascript:'))throw 1;
if(!a.includes('확인 안 된 말')||!a.includes('다른 2곳')||!a.includes('29곳 중 27곳'))throw 2;
if((a.match(/class="rc"/g)||[]).length!==2||(b.match(/class="rc"/g)||[]).length!==1)throw 3;
if(!c.includes('찾은 글이 없어요'))throw 4;console.log('ok')"""
    r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True)
    assert r.stdout.strip() == "ok", r.stderr[-600:]


def test_route_is_bot_readable_get():
    import app
    assert "/api/tele-search" in app._BOT_READ_EXACT_PATHS
    assert [r.methods for r in app.app.routes if getattr(r, "path", "") == "/api/tele-search"] == [{"GET"}]


def test_route_code_to_name(monkeypatch):
    import asyncio
    import json
    import app
    monkeypatch.setattr(app, "_compare_resolve", lambda q: {"ticker": "486990.KQ", "name": "노타"})
    monkeypatch.setattr(ts, "search", lambda q: {"ok": True, "q": q})
    f = lambda q: json.loads(asyncio.run(app.tele_search_api(q)).body)["q"]      # noqa: E731
    assert f("486990") == "노타" and f("IONQ") == "IONQ" and f(" 양자  보안 ") == "양자 보안"


def test_home_button_opens_news_tab():
    hub = open(os.path.join(ROOT, "static/hub.html"), encoding="utf-8").read()
    assert hub.count("goInfo('#news')") == 1 and "encodeURIComponent(q)+(h||'')" in hub
    assert "['foot','mine','news','co'].in" in open(os.path.join(ROOT, "static/chart.html"), encoding="utf-8").read()
