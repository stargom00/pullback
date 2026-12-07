"""미국 내부자 매수 × 바닥 — 사전등록 docs/us_insider_buy_bottom.md (조건 변경 금지).

사용:
  INSIDER_ZIPS=<SEC 분기 zip 폴더> MEAS_CACHE=<주가 pkl> python3 2026-12-07_us_insider_buy_bottom.py [--dry]
  --dry : 사건·비교군 수만 센다(결과값은 계산·출력하지 않는다). 실행 시각 규칙 없이 돌 수 있다.
"""
from __future__ import annotations

import glob
import io
import json
import os
import pickle
import re
import sys
import zipfile
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import harness  # noqa: E402

DRY = "--dry" in sys.argv
ZIP_DIR = os.environ.get("INSIDER_ZIPS", "/home/claude/sec_insider")
CACHE = os.environ.get("MEAS_CACHE", "/home/claude/us_insider_prices.pkl")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "2026-12-07_us_insider_buy_bottom.results.json")

# §1 — 문서와 같은 값(AI 어림값)
WIN_DAYS = 30          # 공시 합산 창(달력일)
MIN_VALUE = 100_000    # $
COOLDOWN_DAYS = 90     # 같은 종목 다음 사건
BOTTOM = 0.6           # 종가 ≤ 252봉 최고 고가 × 0.6
HIGH_LB = 252
LIQ_BARS, LIQ_MIN, PX_MIN = 20, 2_000_000, 2.0
CLEAN_DAYS = 365       # 비교군: 직전 365일 매수 공시 없음
HOLD, HOLD2 = 120, 60
DD = 0.8               # O3: 120봉 안 저가 ≤ 진입가×0.8
VOL_LB, VOL_X, VOL_AVG, VOL_MOVE = 20, 5.0, 50, 0.05   # H2 글의 조건
Z_PASS, N_MIN = 2.24, 100
ROLE_KEYS = ("director", "officer", "tenpercentowner")


def _read_tsv(z, name):
    n = [x for x in z.namelist() if x.upper().endswith(name)][0]
    return pd.read_csv(io.BytesIO(z.read(n)), sep="\t", dtype=str, low_memory=False)


def load_insider():
    zips = sorted(glob.glob(os.path.join(ZIP_DIR, "*_form345.zip")))
    if not zips:
        raise SystemExit(f"[중단] {ZIP_DIR}에 *_form345.zip 없음")
    subs, owners, trans = [], [], []
    for p in zips:
        with zipfile.ZipFile(p) as z:
            s = _read_tsv(z, "SUBMISSION.TSV")[["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERTRADINGSYMBOL"]]
            o = _read_tsv(z, "REPORTINGOWNER.TSV")[["ACCESSION_NUMBER", "RPTOWNER_RELATIONSHIP"]]
            t = _read_tsv(z, "NONDERIV_TRANS.TSV")[["ACCESSION_NUMBER", "TRANS_CODE", "TRANS_SHARES",
                                                   "TRANS_PRICEPERSHARE", "TRANS_ACQUIRED_DISP_CD"]]
        subs.append(s); owners.append(o); trans.append(t)
    s = pd.concat(subs).drop_duplicates("ACCESSION_NUMBER")
    o = pd.concat(owners)
    t = pd.concat(trans)
    s["date"] = pd.to_datetime(s["FILING_DATE"], format="%d-%b-%Y", errors="coerce")
    s["sym"] = s["ISSUERTRADINGSYMBOL"].fillna("").str.strip().str.upper().str.replace(r"[./]", "-", regex=True)
    s = s[s["sym"].str.fullmatch(r"[A-Z]{1,5}(-[A-Z])?") & s["date"].notna()]
    role = o["RPTOWNER_RELATIONSHIP"].fillna("").str.lower().str.replace(" ", "")
    o_ok = set(o.loc[role.apply(lambda r: any(k in r for k in ROLE_KEYS)), "ACCESSION_NUMBER"])
    t = t[(t["TRANS_CODE"] == "P") & (t["TRANS_ACQUIRED_DISP_CD"] == "A")].copy()
    t["v"] = pd.to_numeric(t["TRANS_SHARES"], errors="coerce") * pd.to_numeric(t["TRANS_PRICEPERSHARE"], errors="coerce")
    t = t[t["v"] > 0]
    buys = t.groupby("ACCESSION_NUMBER")["v"].sum().reset_index()
    f4 = s[s["DOCUMENT_TYPE"] == "4"]
    b = f4.merge(buys, on="ACCESSION_NUMBER")
    b = b[b["ACCESSION_NUMBER"].isin(o_ok)]
    meta = {"zips": len(zips), "first": os.path.basename(zips[0]), "last": os.path.basename(zips[-1]),
            "submissions": int(len(s)), "form4_buy_filings": int(len(b)),
            "date_min": str(b["date"].min().date()), "date_max": str(b["date"].max().date())}
    return b[["sym", "date", "v"]].sort_values("date"), sorted(s["sym"].unique()), meta


def fetch_prices(syms):
    import yfinance as yf
    have = {}
    if os.path.exists(CACHE):
        with open(CACHE, "rb") as f:
            have = pickle.load(f)
    todo = [x for x in syms if x not in have]
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]
        df = yf.download(chunk, start="2018-01-01", auto_adjust=True, group_by="ticker",
                         progress=False, threads=True)
        for x in chunk:
            try:
                d = df[x] if len(chunk) > 1 else df
                d = d[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])
            except Exception:
                d = None
            if d is not None and len(d):        # 실패(연결 끊김·폐지)는 캐시에 남기지 않는다 — 다음 실행에서 다시 받는다
                have[x] = d
        if i % 1000 == 0:
            print(f"  prices {i + len(chunk)}/{len(todo)}", flush=True)
            with open(CACHE, "wb") as f:
                pickle.dump(have, f)
    with open(CACHE, "wb") as f:
        pickle.dump(have, f)
    return {k: v for k, v in have.items() if k in set(syms) and v is not None and len(v) > HIGH_LB + HOLD}


def daily_features(df):
    """봉마다: 바닥·유동성·H2 거래량 조건(모두 그 봉까지의 정보만)."""
    c, h, v = df["Close"], df["High"], df["Volume"]
    hi = h.rolling(HIGH_LB, min_periods=HIGH_LB).max().shift(1)
    liq = (c * v).rolling(LIQ_BARS).mean()
    bottom = (c <= hi * BOTTOM) & (liq >= LIQ_MIN) & (c >= PX_MIN)
    avg50 = v.rolling(VOL_AVG).mean().shift(1)
    spike = (v >= avg50 * VOL_X) & ((c / c.shift(1) - 1).abs() <= VOL_MOVE)
    volcond = spike.astype(int).rolling(VOL_LB, min_periods=1).max().astype(bool)
    return bottom, volcond


def outcome(df, i):
    """i = 신호 봉 위치. 다음 봉 시가 진입."""
    if i + HOLD >= len(df):
        return None
    e = df["Open"].iloc[i + 1]
    if not e or e <= 0 or np.isnan(e):
        return None
    c = df["Close"]
    lows = df["Low"].iloc[i + 1:i + 1 + HOLD]
    return {"o1": c.iloc[i + HOLD] / e - 1, "o2": c.iloc[i + HOLD2] / e - 1, "o3": bool((lows <= e * DD).any())}


def month_z(rows):
    if len(rows) < 2:
        return None
    m = pd.DataFrame(rows).groupby("month")["diff"].mean()
    if len(m) < 2 or m.std(ddof=1) == 0:
        return None
    return float(m.mean() / (m.std(ddof=1) / np.sqrt(len(m))))


def main():
    why = None if DRY else harness.check_run_window(["us"])
    buys, syms, meta = load_insider()
    print("insider", meta, flush=True)
    px = fetch_prices(syms)
    print(f"prices usable {len(px)}/{len(syms)}", flush=True)

    # 종목별 매수 공시(날짜, 금액)
    by_sym = defaultdict(list)
    for r in buys.itertuples():
        by_sym[r.sym].append((r.date, r.v))

    # 사건 찾기
    events = []
    for sym, lst in by_sym.items():
        if sym not in px:
            continue
        dates = pd.Series([d for d, _ in lst]); vals = pd.Series([v for _, v in lst])
        last_ev = None
        for k, d in enumerate(dates):
            if last_ev is not None and (d - last_ev).days < COOLDOWN_DAYS:
                continue
            tot = vals[(dates > d - pd.Timedelta(days=WIN_DAYS)) & (dates <= d)].sum()
            if tot >= MIN_VALUE:
                events.append((sym, d, float(tot)))
                last_ev = d

    # 종목별 특징과 날짜 인덱스
    feat, last_buy = {}, {}
    for sym, df in px.items():
        df = df[~df.index.duplicated()]
        df.index = pd.to_datetime(df.index).tz_localize(None)
        px[sym] = df
        feat[sym] = daily_features(df)
    buy_dates = {s: pd.DatetimeIndex(sorted(d for d, _ in l)) for s, l in by_sym.items()}

    def clean(sym, d):
        bd = buy_dates.get(sym)
        if bd is None or not len(bd):
            return True
        j = bd.searchsorted(d, side="right")
        return j == 0 or (d - bd[j - 1]).days > CLEAN_DAYS

    # 날짜별 비교군 후보: 바닥인 종목(신호 봉 = 공시일 당일 또는 그 직전 거래일)
    def pos_at(df, d):
        j = df.index.searchsorted(d, side="right") - 1
        return j if j >= 0 else None

    first_ok = pd.Timestamp("2020-01-01")   # 비교군 365일 조건이 2019 공시로 채워진 뒤
    ev_rows, ctl_cache = [], {}
    n_bottom_ev = 0
    for sym, d, tot in events:
        if d < first_ok:
            continue
        df = px[sym]; i = pos_at(df, d)
        if i is None or i < HIGH_LB:
            continue
        bottom, volcond = feat[sym]
        if not bool(bottom.iloc[i]) or i + HOLD >= len(df):
            continue
        n_bottom_ev += 1
        oc = None if DRY else outcome(df, i)
        if not DRY and oc is None:
            continue
        key = d.normalize()
        if key not in ctl_cache:
            cs, cs_vol = [], []
            for s2, df2 in px.items():
                if s2 == sym:
                    continue
                j = pos_at(df2, key)
                if j is None or j < HIGH_LB or j + HOLD >= len(df2):
                    continue
                b2, v2 = feat[s2]
                if not bool(b2.iloc[j]) or not clean(s2, key):
                    continue
                o2 = None if DRY else outcome(df2, j)
                if not DRY and o2 is None:
                    continue
                cs.append(o2); (cs_vol.append(o2) if bool(v2.iloc[j]) else None)
            ctl_cache[key] = (cs, cs_vol)
        cs, cs_vol = ctl_cache[key]
        ev_rows.append({"sym": sym, "date": str(key.date()), "month": key.strftime("%Y-%m"), "value": tot,
                        "vol": bool(volcond.iloc[i]), "oc": oc, "nc": len(cs), "nc_vol": len(cs_vol),
                        "c": cs, "cv": cs_vol})

    h1 = [r for r in ev_rows if r["nc"] >= 5]
    h2 = [r for r in ev_rows if r["vol"] and r["nc_vol"] >= 1]
    counts = {"events_all": len(events), "events_bottom": n_bottom_ev, "h1_n": len(h1), "h2_n": len(h2),
              "dates": len(ctl_cache), "median_controls": float(np.median([r["nc"] for r in ev_rows])) if ev_rows else 0}
    print("counts", counts, flush=True)
    if DRY:
        return

    def judge(rows, ckey):
        if len(rows) < N_MIN:
            return {"n": len(rows), "verdict": "판단 불가(표본 부족)"}
        d = []
        for r in rows:
            c = r[ckey]
            d.append({"month": r["month"], "date": r["date"],
                      "diff": r["oc"]["o1"] - np.mean([x["o1"] for x in c]),
                      "diff2": r["oc"]["o2"] - np.mean([x["o2"] for x in c]),
                      "i_o1": r["oc"]["o1"], "c_o1": float(np.mean([x["o1"] for x in c])),
                      "i_o3": r["oc"]["o3"], "c_o3": float(np.mean([x["o3"] for x in c])), "value": r["value"]})
        d.sort(key=lambda x: x["date"])
        half = len(d) // 2
        z = month_z(d)
        a, b = np.mean([x["diff"] for x in d[:half]]), np.mean([x["diff"] for x in d[half:]])
        ok = z is not None and z >= Z_PASS and a > 0 and b > 0
        dv = pd.DataFrame(d)
        return {"n": len(d), "months": int(dv["month"].nunique()), "z": z,
                "diff_mean": float(dv["diff"].mean()), "diff_median": float(dv["diff"].median()),
                "half": [float(a), float(b)], "verdict": "채택" if ok else "기각",
                "i_o1_mean": float(dv["i_o1"].mean()), "c_o1_mean": float(dv["c_o1"].mean()),
                "record": {"o2_diff_mean": float(dv["diff2"].mean()),
                           "o3_i": float(dv["i_o3"].mean()), "o3_c": float(dv["c_o3"].mean()),
                           "diff_by_value": {"10만~100만": float(dv[dv.value < 1e6]["diff"].mean()) if (dv.value < 1e6).any() else None,
                                             "100만+": float(dv[dv.value >= 1e6]["diff"].mean()) if (dv.value >= 1e6).any() else None},
                           "n_by_value": {"10만~100만": int((dv.value < 1e6).sum()), "100만+": int((dv.value >= 1e6).sum())}}}

    res = {"H1": judge(h1, "c"), "H2": judge(h2, "cv")}
    out = {"meta": meta, "counts": counts, "result": res, "run_window": why, "stamp": harness.run_stamp()}
    with open(OUT, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=str)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
