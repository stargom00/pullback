"""v5.471 관찰종목 페이지 /watch — 사용자 2026-12-20 "클릭하면 종목 보이고 수정이나 삭제 가능하게".
순수 함수는 static/watch.html에서 그대로 꺼내 node로 실행한다(재구현 금지)."""
import json
import os
import shutil
import subprocess

import pytest

import app

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, "static", "watch.html"), encoding="utf-8").read()
HUB = open(os.path.join(HERE, "static", "hub.html"), encoding="utf-8").read()


def _fn(name):
    i = SRC.index("function " + name + "(")
    j = SRC.index("{", i)
    d = 0
    for k in range(j, len(SRC)):
        d += (SRC[k] == "{") - (SRC[k] == "}")
        if d == 0:
            return SRC[i:k + 1]


def test_route_and_home_links():
    assert "/watch" in {getattr(r, "path", None) for r in app.app.routes}
    assert HUB.count('href="/watch"') == 2                     # 타일 + 내 것 줄
    assert "toggle('watch')" not in HUB.split("<script>")[0]    # 접히는 패널로 안 간다
    # 쓰기는 기존 한 종목 단위 경로만
    assert SRC.count("'/api/watch-list/upsert'") == 2 and SRC.count("'/api/watch-list/remove'") == 1
    assert "confirm(" in _fn("del")
    assert "[hidden]{display:none!important}" in SRC            # .ed/.acts의 display:flex가 hidden을 이기면 수정 칸이 다 열린다(첫 화면 확인에서 발견)


def test_pure_functions_in_node():
    if not shutil.which("node"):
        pytest.skip("node 없음")
    js = "".join(_fn(n) for n in ("esc", "isKr", "tvUrl", "fmtPx", "addTarget", "rowHtml")) + """
const a=rowHtml({ticker:'053300',name:'한국정보인증',memo:'9000 평단 <b>',added:'2026-12-16',price_at_add:9010},0);
const b=rowHtml({ticker:'TEM',name:'Tempus',memo:'',added:'2026-12-01',price_at_add:61.5},1);
console.log(JSON.stringify([addTarget('053300'),addTarget('0013v0'),addTarget('tem'),addTarget('한국정보인증'),addTarget(' '),
  fmtPx(9010,'053300'),fmtPx(61.5,'TEM'),fmtPx(null,'TEM'),a,b]))"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert out[0] == {"ticker": "053300"} and out[1] == {"ticker": "0013V0"} and out[2] == {"ticker": "TEM"}
    assert out[3] == {"lookup": "한국정보인증"} and out[4] is None
    assert out[5] == "9,010원" and out[6] == "$61.50" and out[7] == ""
    a, b = out[8], out[9]
    assert "symbol=KRX%3A053300" in a and 'href="/company?q=053300"' in a and "9,010원" in a
    assert "&lt;b&gt;" in a and "<b>" not in a                  # 메모는 글자로
    assert a.count(">종목<") == 1 and 'data-ui-co="1"' in a       # ui.js가 칩을 하나 더 붙이지 않게
    assert 'onclick="del(0)"' in a and 'onclick="edit(0,true)"' in a
    assert "symbol=TEM" in b and "/company" not in b and "메모 없음" in b
