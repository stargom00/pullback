"""v5.491 종목 이름은 전부 차트 링크 — 사용자 2026-12-22 "모든 종목 이름은 누르면 트뷰 차트로 연결되게해줘"."""
import glob
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
rd = lambda f: open(os.path.join(HERE, "static", f), encoding="utf-8").read()      # noqa: E731


def test_linked_everywhere():
    m = rd("mock.html")
    assert m.count('<span class="nm">${nmLink(') == 4 and '<span class="nm">${esc(' not in m
    c = rd("company.html")
    assert c.count("${tvName(") == 3 and 'class="nm">${esc(j.name)' not in c
    i = rd("index.html")
    assert i.count("${tvNameLink(") == 6 and "<b>${p.name}</b> <span" not in i
    assert rd("runs.html").count('class="ui-byname"') == 1 and rd("lynch.html").count('class="ui-byname"') == 1
    vs = {v for f in glob.glob(os.path.join(HERE, "static", "*.html")) for v in re.findall(r"/static/ui\.js\?v=([\d.]+)", open(f, encoding="utf-8").read())}
    assert len(vs) == 1, vs                       # 한 페이지만 옛 ui.js를 물고 있으면 이름 링크가 안 된다


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_helpers():
    s, i = rd("mock.html"), rd("index.html")
    nm = re.search(r"^function nmLink\(.*$", s, re.M).group(0)
    tv = i[i.index("function tvNameLink("):i.index("function tvUrl(tickerOrObj")]
    js = "const esc=s=>String(s).replace(/</g,'&lt;');const tvUrl=(t,m)=>m+':'+t;" + nm + tv + \
        "console.log(JSON.stringify([nmLink('033230','인<성'),nmLink('','가'),tvNameLink('005930.KS','삼'),tvNameLink('TEM','템'),tvNameLink('','x')]))"
    o = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert "symbol=KRX:033230" in o[0] and "인&lt;성</a>" in o[0] and o[1] == "가" and "kr:005930.KS" in o[2] and "us:TEM" in o[3] and o[4] == "x"
