"""Claude가 직접 고르는 모의 계좌 — 정의 docs/claude_account.md. 주문은 claude_account.json(더하기만), 체결은 여기서 일봉으로 계산한다. 실제 주문 없음.
실행: python3 scripts/measurements/claude_account.py [--selftest]"""
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PATH = os.path.join(HERE, "claude_account.json")
SEED, RISK, CAP, MAX_POS, BUY, SELL, LIMIT = 10_000_000, 0.01, 1 / 3, 3, 0.002, 0.0025, 20
NEED = 30


def check(o):
    """주문 한 줄 검사 — 손절 없는 주문, 장이 열린 뒤 적은 주문은 받지 않는다."""
    for k in ("id", "made_at", "day", "code", "name", "stop", "target", "max_open", "why", "against"):
        if not o.get(k):
            raise SystemExit(f"[중단] 주문 {o.get('id')} 빠진 칸 {k}")
    if not o["stop"] < o["max_open"] < o["target"]:
        raise SystemExit(f"[중단] 주문 {o['id']} 가격 순서")
    if o["made_at"][:16] >= o["day"] + "T09:00":
        raise SystemExit(f"[중단] 주문 {o['id']} 장이 열린 뒤 적음")
    c = o.get("cancel")                                    # [취소한 시각, 이유] — 장이 열리기 전에만
    if c and (len(c) != 2 or not c[1] or c[0][:16] >= o["day"] + "T09:00"):
        raise SystemExit(f"[중단] 주문 {o['id']} 취소가 늦거나 이유가 없음")


def run(orders, bars, days):
    """orders + {code: {날짜: (시가, 종가)}} + 거래일 → 계좌. 모든 판단은 종가, 체결은 다음 거래 시가."""
    for o in orders:
        check(o)
    cash, pos, closed, skipped, curve = float(SEED), {}, [], [], []
    eq = float(SEED)
    for d in days:
        for c, p in list(pos.items()):
            b = bars[c].get(d)
            if not b or not p["todo"]:
                continue
            n = p["sh"] if p["todo"] != "half" else p["sh"] // 2
            got = n * b[0] * (1 - SELL)
            cash += got
            p["got"] += got
            p["sh"] -= n
            p["ev"].append([d, p["todo"], b[0], n])
            p["half"] = p["half"] or p["todo"] == "half"
            p["todo"] = None
            if p["sh"] == 0:
                closed.append({**{k: p[k] for k in ("id", "name", "day", "stop0", "ev")}, "exit": d, "won": round(p["got"] - p["paid"]), "ret": round((p["got"] / p["paid"] - 1) * 100, 2), "r": round((p["got"] - p["paid"]) / p["risk"], 2)})
                del pos[c]
        for o in [o for o in orders if o["day"] == d]:
            b = bars[o["code"]].get(d)
            px = b[0] * (1 + BUY) if b else 0
            why = "취소: " + o["cancel"][1] if o.get("cancel") else "거래 없음" if not b else "시가가 너무 높음" if b[0] > o["max_open"] else "시가가 손절 아래" if b[0] <= o["stop"] else "자리 없음" if len(pos) >= MAX_POS or o["code"] in pos else None
            sh = 0 if why else math.floor(min(eq * RISK / (px - o["stop"] * (1 - SELL)), eq * CAP / px, cash / px))
            if why or sh < 1:
                skipped.append([o["id"], o["name"], why or "1주도 못 삼"])
                continue
            cash -= sh * px
            pos[o["code"]] = {"id": o["id"], "name": o["name"], "day": d, "sh": sh, "paid": sh * px, "got": 0.0, "stop": o["stop"], "stop0": o["stop"], "target": o["target"], "raises": o.get("raises", []),
                              "risk": sh * (px - o["stop"] * (1 - SELL)), "half": False, "todo": None, "n": 0, "ev": [[d, "buy", b[0], sh]]}
        for c, p in pos.items():
            b = bars[c].get(d)
            if not b:
                continue
            p["n"] += 1
            p["last"] = b[1]
            for at, s in p["raises"]:                      # 손절은 올리기만. 그날 장 전에 적은 것부터
                if at[:16] < d + "T09:00":
                    p["stop"] = max(p["stop"], s)
            cs = [v[1] for k, v in sorted(bars[c].items()) if k <= d][-20:]
            if b[1] < p["stop"]:
                p["todo"] = "stop"
            elif not p["half"] and b[1] >= p["target"]:
                p["todo"] = "half" if p["sh"] > 1 else "target"
            elif p["half"] and b[1] < sum(cs) / len(cs):
                p["todo"] = "trail"
            elif not p["half"] and p["n"] >= LIMIT:
                p["todo"] = "time"
        eq = cash + sum(p["sh"] * p["last"] for p in pos.values())
        curve.append([d, round(eq)])
    return {"eq": round(eq), "cash": round(cash), "pos": pos, "closed": closed, "skipped": skipped, "curve": curve}


def selftest():
    D = [f"2030-01-{i:02d}" for i in range(1, 29)]
    o = {"id": "1", "made_at": "2030-01-01T20:00:00+09:00", "day": D[1], "code": "a", "name": "a", "stop": 95, "target": 110, "max_open": 103, "why": "x", "against": "y"}
    up = {"a": {d: (100, 100) for d in D}}
    a = run([o], {"a": {**up["a"], D[3]: (100, 94), D[4]: (90, 90)}}, D[:10])
    assert a["closed"][0]["exit"] == D[4] and a["closed"][0]["ev"][1][2] == 90 and a["closed"][0]["r"] < -1.5      # 갭이면 더 잃는다
    a = run([o], {"a": {**up["a"], D[3]: (100, 94), D[4]: (95, 95)}}, D[:10])
    assert abs(a["closed"][0]["r"] + 1) < 0.01 and abs(a["closed"][0]["won"] + SEED * RISK) < 110
    a = run([o], {"a": {**up["a"], D[2]: (100, 111), D[3]: (112, 112), D[4]: (112, 99), D[5]: (98, 98)}}, D[:10])
    assert [e[1] for e in a["closed"][0]["ev"]] == ["buy", "half", "trail"]
    a = run([{**o, "raises": [["2030-01-04T20:00:00+09:00", 99]]}], {"a": {**up["a"], D[3]: (100, 98), D[4]: (100, 98), D[5]: (97, 97)}}, D[:10])
    assert a["closed"][0]["exit"] == D[5]                  # 올린 손절은 적은 다음 날부터
    assert run([o], up, D)["closed"][0]["ev"][-1][1] == "time"
    assert run([{**o, "max_open": 99}], up, D[:5])["skipped"][0][2] == "시가가 너무 높음" and run([o], up, D[:1])["eq"] == SEED
    c = [D[0] + "T20:00", "소식"]
    a = run([{**o, "cancel": c}], up, D[:5])
    assert a["eq"] == SEED and not a["pos"] and a["skipped"][0][2] == "취소: 소식"
    for bad in ({"cancel": [D[1] + "T09:00", "x"]}, {"cancel": [D[0], ""]}, {"stop": 0}, {"made_at": D[1] + "T09:01"}):
        try:
            check({**o, **bad})
        except SystemExit:
            continue
        raise AssertionError(bad)
    print("selftest ok")


def main():
    sys.path[:0] = [ROOT, HERE]
    import naver_kr
    st = json.load(open(PATH, encoding="utf-8"))
    now = datetime.now(timezone(timedelta(hours=9)))
    last = now.strftime("%Y-%m-%d") if now.hour * 60 + now.minute >= 20 * 60 + 10 else (now - timedelta(days=1)).strftime("%Y-%m-%d")

    def get(c):
        d = naver_kr.fetch_history(c, days=200)
        d = d[(d["Open"] > 0) & (d["Close"] > 0) & (d["Volume"] > 0)]
        return {str(i)[:10]: (float(a), float(b)) for i, a, b in zip(d.index, d["Open"], d["Close"]) if str(i)[:10] <= last}
    k = get("069500.KS")
    days = [d for d in sorted(k) if d >= st["start"]]
    r = run(st["orders"], {o["code"]: get(o["code"]) for o in st["orders"]}, days)
    print(json.dumps({x: r[x] for x in ("eq", "cash", "pos", "closed", "skipped")}, ensure_ascii=False, indent=1))
    if days:
        print(f"{days[0]}~{days[-1]} 계좌 {(r['eq'] / SEED - 1) * 100:+.2f}% · KODEX 200 {(k[days[-1]][1] / k[days[0]][0] - 1) * 100:+.2f}%")
    print("기다리는 주문", [(o["day"], o["name"]) for o in st["orders"] if not o.get("cancel") and (not days or o["day"] > days[-1])])
    n = len(r["closed"])
    print(f"끝난 매매 {n}/{NEED}" + (f" · 평균 {sum(x['r'] for x in r['closed']) / n:+.2f}R" if n else "") + ("" if n >= NEED else " — 아직 결론 없음"))


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
