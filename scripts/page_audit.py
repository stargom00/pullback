"""모든 화면을 실제 서버로 띄워 점검한다 — 사용자 2026-12-30 "오늘처럼 링크안깨지게. 그리고 데이터 엉뚱한거 받지않고 제대로 불러오는지도".
쓰는 법: PYTHONPATH=. python3 scripts/page_audit.py [화면 …]   (배포 전에 바꾼 화면은 꼭, 큰 변경 뒤에는 전부)
잡는 것: 자바스크립트 오류 · 400 이상 응답 · "못 불러왔어요/불러오는 중/undefined/NaN" 글 · 폭 넘침. 하나라도 있으면 종료 코드 1.
못 잡는 것: 운영 서버의 /data 기록이 있어야 나오는 화면(여기선 빈 화면이 정상) — 그건 배포 뒤 로그로 본다."""
import json
import os
import re
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
BAD = re.compile(r"못 불러|(?:오는|으는|하는|찾는|세는|는) 중(?:…|\.\.\.)|undefined|\bNaN\b|\[object")
QUERY = {"/chart": "?q=360350", "/company": "?q=360350", "/compare": "?a=360350&b=475560"}
PORT = 8124


def pages(src: str) -> list:
    return re.findall(r'@app\.get\("(/[a-z0-9]+)"[^\n]*\)\nasync def \w+\([^)]*\)[^\n]*:\n(?:[^\n]*\n){0,3}?\s+return FileResponse\("static/\w+\.html', src)


def main() -> int:
    import uvicorn
    from playwright.sync_api import sync_playwright

    import app
    app.APP_PASSWORD = ""
    seed = json.load(open("theme_baskets_seed.json", encoding="utf-8"))
    seed = seed.get("baskets", seed) if isinstance(seed, dict) else seed
    app._theme_baskets_load = lambda: seed
    threading.Thread(target=lambda: uvicorn.run(app.app, port=PORT, log_level="error", lifespan="off"), daemon=True).start()
    time.sleep(3)
    want = sys.argv[1:] or pages(open("app.py", encoding="utf-8").read())
    fails = 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        for path in want:
            for w in (1200, 390):
                g = b.new_page(viewport={"width": w, "height": 850})
                err, http = [], []
                g.on("pageerror", lambda e: err.append(str(e)[:150]))
                g.on("response", lambda r: http.append(f"{r.status} {r.url.split(str(PORT))[-1][:80]}") if r.status >= 400 and str(PORT) in r.url else None)
                text = []
                try:
                    g.goto(f"http://127.0.0.1:{PORT}{path}{QUERY.get(path, '')}", timeout=60000, wait_until="domcontentloaded")
                    g.wait_for_timeout(1500)
                    for _ in range(60):       # 느린 첫 조회는 기다린다 — 끝까지 "… 중…"이면 실패
                        g.wait_for_timeout(1000)
                        text = [x.strip()[:90] for x in g.inner_text("body").split("\n") if BAD.search(x)]
                        if not text or any("못 불러" in x for x in text):
                            break
                    over = g.evaluate("document.documentElement.scrollWidth") > w + 1
                except Exception as e:
                    err.append(str(e)[:120])
                    over = False
                g.screenshot(path=f"/tmp/audit_{path.strip('/')}_{w}.png")
                bad = bool(err or http or text or over)
                fails += bad
                print("✗" if bad else "✓", path, w, *(["폭 넘침"] if over else []), *err, *http[:4], *text[:3], flush=True)
                g.close()
    print(f"화면 {len(want)}개 · 문제 {fails}건")
    return 1 if fails else 0


if __name__ == "__main__":
    os._exit(main())
