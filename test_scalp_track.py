"""v5.486 스캘핑 걸린 뒤 기록 — 손으로 셀 수 있는 분봉 + 꿈비 실데이터 + 서버 작업 + 화면 함수(node)."""
import gzip
import json
import os
import shutil
import subprocess
from datetime import datetime

import pytest

import app
import minute_bank as mb
import scalp_track as st

HERE = os.path.dirname(os.path.abspath(__file__))


def _hm(m):
    return f"{m // 60:02d}{m % 60:02d}"


def _bars(start=600, n=60, px=100.0):
    return [[_hm(start + k), px, px, px, px, 1000] for k in range(n)]


HIT = {"code": "1", "name": "가", "first_at": "1005", "first_chg": 9.0}


def test_entry_is_two_minutes_after_hit_and_windows():
    b = _bars()
    b[4][5] = 500
    b[5] = ["1005", 100, 110, 100, 105, 2000]          # 윗꼬리 5/10 = 50% · 거래량 4배
    b[6] = ["1006", 1, 999, 1, 1, 1]                    # 알림 오는 중 — 결과에 들어가면 안 된다
    b[7][1] = 100.0
    b[16] = ["1016", 100, 103, 100, 101, 10]            # 10분 구간(10:07~10:16)의 마지막 봉
    b[17] = ["1017", 100, 105, 97, 100, 10]             # 11번째 분 — 30분에만
    r = st.record(HIT, b)
    assert (r["entry_at"], r["entry"], r["wick"], r["g"], r["chg"], r["why"]) == ("1007", 100.0, 50.0, 4.0, 9.0, None)
    assert r["m10"] == {"ret": 1.0, "up": 3.0, "dn": 0.0}
    assert r["m30"] == {"ret": 0.0, "up": 5.0, "dn": -3.0}
    assert r["first"] == "up"
    assert r["off"] == pytest.approx((110 / 105 - 1) * 100, abs=0.01)
    assert r["value"] == round((100 * 1000 * 4 + 100 * 500 + 105 * 2000) / 1e8, 1)


def test_same_minute_counts_as_loss_first():
    b = _bars()
    b[8] = ["1008", 100, 102, 98, 100, 10]
    assert st.record(HIT, b)["first"] == "dn"


def test_unmeasurable_is_named():
    assert st.record({**HIT, "first_at": "0959"}, _bars())["why"] == "no_bar"
    assert st.record({**HIT, "first_at": "1059"}, _bars())["why"] == "no_entry"
    late = st.record({**HIT, "first_at": "1455"}, _bars(start=890, n=41))     # 산 때 14:57 → 10분은 재고 30분(15:26까지)은 동시호가에 걸림
    assert late["m10"] is not None and late["m30"] is None and "first" not in late
    s = st.summary({"d": {"rows": [late, st.record({**HIT, "first_at": "0959"}, _bars())]}})
    assert s["skipped"] == {"late": 1, "no_bar": 1} and s["all"]["n"] == 0 and s["ready"] is False


def test_groups_cover_every_row_once():
    for key, _, bins in st.GROUPS:
        for (_, _, hi), (_, lo, _) in zip(bins, bins[1:]):
            assert hi == lo, key
    r = st.record(HIT, _bars())
    s = st.summary({"d": {"rows": [r]}})
    got = {g["key"]: (sum(c["n"] for c in g["cells"]), g["miss"]) for g in s["groups"]}
    assert got["g"] == (0, 1)                             # 배수 1 — 구간 밖이면 miss로 드러난다
    assert all(v == (1, 0) for k, v in got.items() if k != "g")


def test_job_real_minutes_end_to_end(monkeypatch, tmp_path):
    """꿈비 실제 1분봉으로 — 파일 읽기 → 기록 → API. 분봉이 모자라면 저장하지 않는다."""
    raw = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "kumbi_20261006_minutes.json.gz"), "rt"))["minutes"]["2026-10-06"]
    day = "2026-10-06"
    bars = [b for b in mb.compact(raw, day) if "0930" <= b[0] <= "1400"]
    hit = {"code": "407400", "name": "꿈비", "first_at": bars[0][0], "first_chg": 5.0}
    monkeypatch.setattr(app, "SCALP_PATH", str(tmp_path / "h.json"))
    monkeypatch.setattr(app, "SCALP_TRACK_PATH", str(tmp_path / "t.json"))
    json.dump({"days": {day: {"hits": {"407400": hit}}}}, open(tmp_path / "h.json", "w"))

    class W:
        ret = None

        @classmethod
        def fetch_minutes(cls, code, d):
            return cls.ret
    monkeypatch.setattr(app, "_lp_watch_mod", lambda: W)
    before, now = datetime(2026, 10, 6, 15, 39, tzinfo=app.KST), datetime(2026, 10, 6, 15, 40, tzinfo=app.KST)
    assert app._scalp_track_todo(before) == [] and app._scalp_track_todo(now) == [day]
    assert "저장 안 함" in app._scalp_track_blocking(now, [day]) and app._scalp_track_todo(now) == [day]
    W.ret = raw
    app._scalp_track_blocking(now, [day])
    row = app._scalp_track_load()["days"][day]["rows"][0]
    assert row["m30"] is not None and row["entry"] > 0 and app._scalp_track_todo(now) == []


@pytest.mark.skipif(not shutil.which("node"), reason="node 없음")
def test_track_html_runs():
    src = open(os.path.join(HERE, "static", "screen.html"), encoding="utf-8").read()

    def fn(name):
        i = src.index("function " + name + "(")
        j = src.index("{", i)
        d = 0
        for k in range(j, len(src)):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                return src[i:k + 1]
    t = st.summary({"d": {"rows": [st.record(HIT, _bars())]}})
    js = "".join(fn(n) for n in ("esc", "sgn", "trackRow", "trackHtml")) + f"console.log(JSON.stringify([trackHtml({json.dumps(t)}),trackHtml({{days:0}})]))"
    a, b = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)
    assert "아직 결론 아님 — 1/20거래일" in a and "100~300억" in a and "undefined" not in a and "null" not in a and "아직 기록이 없어" in b
