"""섹터 눌림 알림의 전방 기록 — 등록 docs/sector_pull_forward.md (정의 변경 금지).
실행: python3 scripts/measurements/sector_pull_forward.py <Railway 로그 글 파일>  — 파일 안의 '[theme-cal] 날짜 — … 눌림 [...]' 줄에서 사건을 더하고 결과를 채운다.
로그 줄에 있는 것만 사건으로 넣는다(나중에 되짚어 만들지 않는다). 결과 → sector_pull_forward.json"""
import ast
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PATH = os.path.join(HERE, "sector_pull_forward.json")
FIRST, BUY, SELL, HORIZONS, NEED = "2026-12-28", 0.002, 0.0045, (5, 20), 100
LINE = re.compile(r"\[theme-cal\] (\d{4}-\d\d-\d\d) — .*? · 눌림 (\[.*?\]) · 따라가는 종목")


def parse(text: str) -> dict:
    """{날짜: [(이름, 선)]} — 같은 날 줄이 여럿이면 사건을 합친다."""
    out = {}
    for d, body in LINE.findall(text):
        out.setdefault(d, set()).update((n, e) for n, e in ast.literal_eval(body) if isinstance(e, float))
    return {d: sorted(v) for d, v in out.items() if d >= FIRST}


def outcome(o: dict, c: dict, day: str, n: int) -> "tuple | None":
    """닿은 날 다음 봉 시가 매수 → 산 날을 1일째로 센 n일째 종가. (매수일, 매도일, 수익률 %) 또는 아직이면 None."""
    ds = [d for d in sorted(o) if d > day]
    if len(ds) < n:
        return None
    return ds[0], ds[n - 1], (c[ds[n - 1]] * (1 - SELL) / (o[ds[0]] * (1 + BUY)) - 1) * 100


def main():
    sys.path[:0] = [ROOT, HERE]
    import harness
    import naver_kr
    why = harness.check_run_window(["kr"])
    st = json.load(open(PATH, encoding="utf-8")) if os.path.exists(PATH) else {"days": [], "events": []}
    found = parse(open(sys.argv[1], encoding="utf-8").read())
    pages, _ = naver_kr.fetch_market_pages()
    code = {}
    for m, s in pages:
        code.setdefault(str(s.get("stockName")), f"{s['itemCode']}.{'KS' if m == 'KOSPI' else 'KQ'}")
    now = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    bad = []
    for d in sorted(found):
        if d not in st["days"]:
            st["days"].append(d)
            for n, lv in found[d]:
                if n in code:
                    st["events"].append({"day": d, "n": n, "t": code[n], "lv": lv, "added": now})
                else:
                    bad.append((d, n))

    def bars(t):
        df = naver_kr.fetch_history(t, days=400)
        df = df[(df["Open"] > 0) & (df["Close"] > 0) & (df["Volume"] > 0)]
        return {str(i)[:10]: float(x) for i, x in df["Open"].items()}, {str(i)[:10]: float(x) for i, x in df["Close"].items()}
    ko, kc = bars("069500.KS")
    cache, fail = {}, []
    for e in st["events"]:
        if all(f"d{n}" in e for n in HORIZONS):
            continue
        try:
            o, c = cache.setdefault(e["t"], None) or bars(e["t"])
            cache[e["t"]] = (o, c)
        except Exception as x:
            fail.append((e["n"], type(x).__name__))
            continue
        for n in HORIZONS:
            r = None if f"d{n}" in e else outcome(o, c, e["day"], n)
            if r and r[0] in ko and r[1] in kc:
                k = (kc[r[1]] / ko[r[0]] - 1) * 100
                e[f"d{n}"] = {"buy": r[0], "sell": r[1], "ret": round(r[2], 2), "kodex": round(k, 2), "ex": round(r[2] - k, 2)}
    st["days"].sort()
    st.update(stamp=harness.run_stamp(), run_window=why)
    json.dump(st, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("새 날", sorted(found), "· 이름 못 찾음", bad, "· 일봉 실패", fail, "· 사건", len(st["events"]))
    for n in HORIZONS:
        for lv in ("전체", 0.382, 0.5, 0.618):
            v = [e[f"d{n}"] for e in st["events"] if f"d{n}" in e and lv in ("전체", e["lv"])]
            if v:
                print(f"D{n} {lv}: {len(v)}건 · 평균 {np.mean([x['ret'] for x in v]):+.2f}% · KODEX 200 대비 {np.mean([x['ex'] for x in v]):+.2f}%p · 플러스 {100 * np.mean([x['ret'] > 0 for x in v]):.0f}%")
    done = sum("d20" in e for e in st["events"])
    print(f"D20 결과 {done}/{NEED}건" + (" — 아직 결론 없음" if done < NEED else " — 판정 시점(문서 §3)"))


if __name__ == "__main__":
    main()
