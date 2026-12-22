"""v5.487 종목 이름표 — 바구니 우선·네이버 테마 보충·업종 중복 제거 + API·화면 연결."""
import json
import os
import shutil
import subprocess

import pytest

import app
import sector_tag as st

HERE = os.path.dirname(os.path.abspath(__file__))
B = [{"name": "로봇", "members": [{"ticker": "005380.KS"}, {"ticker": "000270.KS"}]}, {"name": "방산", "members": [{"ticker": "000270.KS"}]},
     {"name": "끝난것", "status": "종료", "members": [{"ticker": "111111.KQ"}]}]
N = [{"name": "넓은테마", "members": [{"ticker": "111111.KQ"}] + [{"ticker": f"{i:06d}.KQ"} for i in range(9)]},
     {"name": "좁은테마", "members": [{"ticker": "111111.KQ"}, {"ticker": "000270.KS"}]},
     {"name": "2026 신규상장", "members": [{"ticker": "111111.KQ"}]}]


def test_tag_rules():
    ix = st.index(B, N)
    assert st.tag("000270.KS", ix, "자동차") == {"themes": ["로봇", "방산"], "industry": "자동차"}     # 바구니가 있으면 네이버는 안 섞는다
    assert st.tag("005380", ix, "AI/로봇") == {"themes": ["로봇"], "industry": None}                  # 같은 말 두 번 금지
    assert st.tag("111111", ix, "기타") == {"themes": ["좁은테마", "넓은테마"], "industry": None}      # 끝난 바구니 무시 · 좁은 테마 먼저
    assert st.tag("999999", ix, "화장품") == {"themes": [], "industry": "화장품"}


def test_api_adds_tag_to_every_tab(monkeypatch, tmp_path):
    row = {"code": "000270", "ticker": "000270.KS", "name": "기아", "first_at": "0905"}
    p1, p2 = tmp_path / "h.json", tmp_path / "d.json"
    p1.write_text(json.dumps({"days": {"2026-12-22": {"hits": {"000270": row}}}}))
    p2.write_text(json.dumps({"days": {"2026-12-22": {k: [{"code": "000270", "ticker": "000270.KS"}] for k in ("swing", "long", "tomorrow")}}}))
    monkeypatch.setattr(app, "SCALP_PATH", str(p1))
    monkeypatch.setattr(app, "SCREEN_DAILY_PATH", str(p2))
    monkeypatch.setattr(app, "_sector_tag_cache", {"at": 0.0, "idx": None})
    monkeypatch.setattr(app, "_theme_baskets_load", lambda: B)
    monkeypatch.setattr(app, "_naver_themes_load", lambda: {"themes": N})
    import asyncio
    a = json.loads(asyncio.run(app.scalp_api()).body)
    d = json.loads(asyncio.run(app.screen_daily_api()).body)
    want = ["로봇", "방산"]
    assert a["hits"][0]["tag"]["themes"] == want and a["hits"][0]["tag"]["industry"] == "자동차"
    assert all(d[k][0]["tag"]["themes"] == want for k in ("swing", "long", "tomorrow"))


def test_broken_theme_file_still_answers(monkeypatch):
    def boom():
        raise ValueError("깨짐")
    monkeypatch.setattr(app, "_sector_tag_cache", {"at": 0.0, "idx": None})
    monkeypatch.setattr(app, "_theme_baskets_load", boom)
    r = app._with_tags([{"code": "000270", "ticker": "000270.KS"}])
    assert r[0]["tag"] == {"themes": [], "industry": "자동차"}


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_screen_shows_tag_on_all_four_lists():
    src = open(os.path.join(HERE, "static", "screen.html"), encoding="utf-8").read()

    def fn(name):
        i = src.index("function " + name + "(")
        j = src.index("{", src.index(")", i))
        d = 0
        for k in range(j, len(src)):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                return src[i:k + 1]
    names = ("esc", "hm", "isEarly", "sgn", "won", "md", "tagHtml", "hitHtml", "swingHtml", "longHtml", "tmrHtml")
    js = "".join(fn(n) for n in names) + """const h={code:'1',name:'가',tag:{themes:['로봇','방<산'],industry:'자동차'}};
console.log(JSON.stringify([hitHtml(h),swingHtml(h),longHtml(h),tmrHtml(h),tagHtml({}),tagHtml({tag:{themes:[],industry:null}})]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert all("로봇 · 방&lt;산" in x and "자동차" in x for x in out[:4]) and out[4] == "" and "분류 없음" in out[5]
