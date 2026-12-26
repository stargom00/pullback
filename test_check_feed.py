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
    assert len(a) == 3 and "2건" in a[-1] and "내 메모" not in "".join(a) and "비밀사진" not in "".join(a) and "옛것" not in "".join(a)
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
