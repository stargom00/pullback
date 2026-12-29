"""v5.525 근거 체크 재료 — 바뀐 것만 · 메모와 사진은 안 남김 · 하루 한 번 · 0건도 한 줄 · 실패하면 다시."""
import asyncio
import json
from datetime import datetime

import app
import check_feed as cf


def test_feed(monkeypatch, tmp_path, capsys):
    clock = {"t": datetime(2026, 12, 26, 18, 0, tzinfo=app.KST)}

    class DT(datetime):
        @classmethod
        def now(cls, tz=None):
            return clock["t"]
    monkeypatch.setattr(app, "datetime", DT)
    for k, n in (("CHECK_FEED_PATH", "s.json"), ("DIARY_PATH", "d.json"), ("ONE_PICK_PATH", "p.json")):
        monkeypatch.setattr(app, k, str(tmp_path / n))
    import tele_search
    monkeypatch.setattr(tele_search, "search", lambda q: {"ok": False, "error": "막힘"})
    base = {"code": "053300", "name": "한국정보인증", "mkt": "KR", "sells": [], "stop": 8700.0, "buy_mood": 3, "buy_reasons": ["섹터가 강함"], "photos": ["비밀사진"]}
    recs = [{**base, "id": 1, "buys": [{"d": "2026-12-24", "px": 9960.0, "qty": 10.0}], "buy_why": "눌림\n둘째 줄", "updated_at": "2026-12-26T16:53:43+09:00"},
            {**base, "id": 2, "buys": [{"d": "2026-12-01", "px": 1.0, "qty": 1.0}], "buy_why": "옛것", "updated_at": "2026-12-01T10:00:00+09:00"},
            {"id": 3, "kind": "note", "text": "내 메모", "updated_at": "2026-12-26T16:00:00+09:00"}]
    (tmp_path / "d.json").write_text(json.dumps(recs))
    (tmp_path / "p.json").write_text(json.dumps({"records": {"2026-12-24": {"day": "2026-12-24", "code": "437730", "name": "삼현", "why": "4파", "wrong_px": 70000.0,
                                                                            "updated_at": "2026-12-26T16:32:37+09:00"}}}))

    def run():
        asyncio.run(app._maybe_check_feed())
        return [x for x in capsys.readouterr().out.splitlines() if cf.TAG in x]
    a = run()                                                             # 처음은 21시 전에도 돈다
    assert len(a) == 5 and "2건" in a[-1] and [json.loads(x[len(cf.TAG):])["q"] for x in a[2:4]] == ["한국정보인증", "삼현"] and "내 메모" not in "".join(a) and "비밀사진" not in "".join(a) and "옛것" not in "".join(a)
    p, t = (json.loads(x[len(cf.TAG):]) for x in a[:2])
    assert (p["name"], p["wrong_px"]) == ("삼현", 70000) and (t["avg"], t["left"], t["buy_mood"], t["buys"]) == (9960, 10, "보통", [["2026-12-24", 9960, 10]])
    assert run() == []                                                    # 21시 전엔 다시 안 돈다
    clock["t"] = clock["t"].replace(hour=21, minute=3)
    b = run()
    assert len(b) == 1 and "0건" in b[0] and run() == []                   # 0건도 한 줄, 하루 한 번
    clock["t"] = datetime(2026, 12, 27, 21, 1, tzinfo=app.KST)
    (tmp_path / "d.json").write_text("{깨짐")
    c = run()
    assert len(c) == 1 and "실패" in c[0]
    (tmp_path / "d.json").write_text(json.dumps(recs))
    assert "0건" in run()[-1]


def test_news_line_and_targets():
    rows = [{"kind": "pick", "code": "486990", "name": "노타", "updated_at": "2"}, {"kind": "trade", "code": "486990", "name": "노타", "updated_at": "3"},
            {"kind": "trade", "code": "IONQ", "name": "아이온큐", "updated_at": "4"}, {"kind": "study", "updated_at": "5"}, {"kind": "pick", "code": "005930", "name": "삼성전자", "updated_at": "0"}]
    assert cf.news_targets(rows, "1") == ["IONQ", "노타"]
    it = {"at": "2026-12-29T10:00+09:00", "channel": "방", "also": ["둘"], "unsure": True, "text": "가\n나" * 300}
    x = json.loads(cf.news_line("노타", {"ok": True, "n7": 9, "n_read": 20, "items": [it] * 9})[len(cf.TAG):])
    assert (len(x["items"]), len(x["items"][0]["text"]), x["items"][0]["unsure"], x["items"][0]["also"]) == (4, 220, True, 1)
    assert json.loads(cf.news_line("노타", {"ok": False, "error": "e"})[len(cf.TAG):])["error"] == "e"


def test_tele_probe_line():
    import tele_search as ts
    it = {"at": "2026-12-29T10:00+09:00", "channel": "방", "text": "글"}
    d = {"ok": True, "n_read": 25, "n_channels": 29, "n_failed": 1, "closed": ["x"], "n": 1, "n7": 1, "items": [it]}
    assert "⚠️" not in ts.probe_line(d) and "⚠️" in ts.probe_line({**d, "items": [], "n": 0}) and "⚠️" in ts.probe_line({"ok": False, "error": "e"})


def test_trade_row_says_open_or_closed():
    import check_feed as cf
    import diary
    r = {"id": 1, "code": "053300", "name": "한국정보인증", "mkt": "KR", "stop": 8700, "target": 10100, "buys": [{"d": "2026-12-16", "px": 9000, "qty": 10}], "sells": []}
    a = cf.trade_row(r, diary.calc(r), diary.MOODS)
    r["sells"] = [{"d": "2026-12-28", "px": 10070, "qty": 10}]
    b = cf.trade_row(r, diary.calc(r), diary.MOODS)
    assert (a["closed"], a["target"], b["closed"]) == (False, 10100, True) and "다 판" in b["guide"] and "들고" in a["guide"]
