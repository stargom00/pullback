"""v5.457 테마 바구니 자동 갱신 — 네이버 테마에 새로 들어온 종목을 바구니에 넣는다.
실데이터: test_fixtures/naver_themes_diff_20261216.json.gz (naver 테마 2026-12-15 · 12-16 실측, 차이 난 테마 + 지역화폐·전자결제)."""
import gzip
import json
import os
import re
import shutil
import subprocess

import pytest

import theme_baskets as tb

HERE = os.path.dirname(os.path.abspath(__file__))
FX = json.load(gzip.open(os.path.join(HERE, "test_fixtures", "naver_themes_diff_20261216.json.gz"), "rt", encoding="utf-8"))
SEED = json.load(open(os.path.join(HERE, "theme_baskets_seed.json"), encoding="utf-8"))


def test_sources_match_seed_notes_and_exist():
    """씨앗 note의 '네이버 테마 128+98' 번호 = SOURCES. 모든 뿌리 번호가 실제 네이버 목록에 있다."""
    n = 0
    for b in SEED:
        m = re.search(r"네이버 테마 ([\d+]+)에서", b["note"])
        if m:
            assert tuple(int(x) for x in m.group(1).split("+")) == tb.SOURCES[b["id"]], b["id"]
            n += 1
    assert n == 18 and set(tb.SOURCES) == {b["id"] for b in SEED}
    assert {x for v in tb.SOURCES.values() for x in v} <= set(FX["all_nos"])


def test_newcomers_real_two_days():
    seen = tb.seen_init(FX["old"])
    fresh, nxt = tb.newcomers(seen, FX["new"])
    assert {k: [m["name"] for m in v] for k, v in fresh.items()} == {111: ["BGF"], 597: ["엠비디"]}
    assert "547" not in seen and "547" in nxt and 547 not in fresh         # 처음 보는 테마(CXL)는 통째로 '본 것'에만
    gone = next(m for t in FX["old"] if t["no"] == 64 for m in t["members"] if m["name"] == "하나기술")
    assert gone["ticker"] in nxt["64"]                                      # 목록에서 빠진 종목도 '본 것'에 남는다
    back, _ = tb.newcomers(nxt, FX["old"])                                  # 빠졌던 종목이 돌아와도 새 종목이 아니다
    assert back == {}
    again, nxt2 = tb.newcomers(nxt, FX["new"])
    assert again == {} and nxt2 == nxt                                      # 같은 목록을 두 번 봐도 다시 안 나온다


def _basket(bid="tb2_localpay", n=15, status="추적"):
    return {"id": bid, "name": "지역화폐·결제", "status": status, "members": [{"ticker": f"{i:06d}.KQ", "name": f"종목{i}"} for i in range(n)]}


def test_auto_add_rules():
    names = {575: "지역화폐", 272: "전자결제(전자화폐)", 64: "2차전지"}
    new = lambda *t: [{"ticker": x, "name": "새" + x[:3]} for x in t]
    r = tb.auto_add(_basket(), {575: new("900001.KQ"), 272: new("900001.KQ", "900002.KS"), 64: new("900009.KQ")}, names)
    assert [(m["ticker"], m["theme"]) for m in r["added"]] == [("900001.KQ", "지역화폐"), ("900002.KS", "전자결제(전자화폐)")] and r["skipped"] is None
    assert tb.auto_add(_basket(), {575: new("000003.KQ")}, names) == {"added": [], "skipped": None}             # 이미 있는 종목
    assert tb.auto_add(_basket(status="종료"), {575: new("900001.KQ")}, names)["added"] == []
    assert tb.auto_add(_basket("my_own"), {575: new("900001.KQ")}, names)["added"] == []                        # 뿌리 테마 없는 바구니
    many = tb.auto_add(_basket(), {575: new(*[f"9{i:05d}.KQ" for i in range(tb.ADD_CAP + 1)])}, names)
    assert many["added"] == [] and "넘어서" in many["skipped"] and len(many["wanted"]) == tb.ADD_CAP + 1
    full = tb.auto_add(_basket(n=tb.MAX_MEMBERS), {575: new("900001.KQ")}, names)
    assert full["added"] == [] and "자리 없음" in full["skipped"]
    assert tb.auto_add(_basket(n=tb.MAX_MEMBERS - 1), {575: new("900001.KQ")}, names)["added"]


def test_server_updates_baskets_once(monkeypatch, tmp_path, capsys):
    """받은 목록 → 바구니에 넣고 rev를 올리고 기록을 남긴다. 다음 날 같은 목록이면 아무것도 안 한다."""
    import app
    import naver_kr
    for k, f in (("THEME_BASKETS_PATH", "tb.json"), ("THEME_BASKETS_SEEDED_PATH", "seeded.json"), ("NAVER_THEMES_PATH", "nt.json"),
                 ("THEME_BASKET_UPDATES_PATH", "upd.json")):
        monkeypatch.setattr(app, k, str(tmp_path / f))
    old = FX["old"] + [{"no": 9000 + i, "name": f"빈{i}", "members": []} for i in range(100)]
    json.dump({"fetched_at": "2026-12-01T20:15:00+09:00", "themes": old}, open(tmp_path / "nt.json", "w", encoding="utf-8"), ensure_ascii=False)
    new = json.loads(json.dumps(old))
    pay = next(t for t in new if t["no"] == 272)
    pay["members"].append({"ticker": "999990.KQ", "name": "새결제"})
    monkeypatch.setattr(naver_kr, "fetch_themes", lambda: (new, {"failed": 0}))
    before = {b["id"]: b for b in app._theme_baskets_load()}
    assert len(app._naver_themes_blocking()) == len(new)
    after = {b["id"]: b for b in app._theme_baskets_load()}
    lp = after["tb2_localpay"]
    assert lp["members"][-1] == {"ticker": "999990.KQ", "name": "새결제"} and lp["rev"] == before["tb2_localpay"]["rev"] + 1
    assert all(after[i] == before[i] for i in after if i != "tb2_localpay")
    upd = json.load(open(tmp_path / "upd.json", encoding="utf-8"))
    assert len(upd) == 1 and upd[0]["id"] == "tb2_localpay" and upd[0]["added"] == [{"ticker": "999990.KQ", "name": "새결제", "theme": "전자결제(전자화폐)"}]
    assert "바구니에 넣음 1개" in capsys.readouterr().out
    saved = json.load(open(tmp_path / "nt.json", encoding="utf-8"))
    assert "999990.KQ" in saved["seen"]["272"] and saved["fetched_at"][:10] == app.datetime.now(app.KST).strftime("%Y-%m-%d")
    assert len(app._naver_themes_blocking()) == len(new)                    # 같은 날 — 다시 받지 않는다
    saved["fetched_at"] = "2026-12-02T20:15:00+09:00"                        # 사용자가 그 종목을 뺀 뒤 다음 날
    json.dump(saved, open(tmp_path / "nt.json", "w", encoding="utf-8"), ensure_ascii=False)
    bs = app._theme_baskets_load()
    next(b for b in bs if b["id"] == "tb2_localpay")["members"].pop()
    app._rec_list_write(app.THEME_BASKETS_PATH, bs)
    app._naver_themes_blocking()
    assert "999990.KQ" not in [m["ticker"] for b in app._theme_baskets_load() if b["id"] == "tb2_localpay" for m in b["members"]]   # 뺀 종목을 되살리지 않는다
    assert len(json.load(open(tmp_path / "upd.json", encoding="utf-8"))) == 1
    # 갱신이 실패하면 목록 파일을 안 바꾼다(다음 차례에 같은 차이를 다시 본다)
    saved["fetched_at"], saved["seen"]["272"] = "2026-12-03T20:15:00+09:00", [x for x in saved["seen"]["272"] if x != "999990.KQ"]
    json.dump(saved, open(tmp_path / "nt.json", "w", encoding="utf-8"), ensure_ascii=False)
    monkeypatch.setattr(app, "_rec_list_write", lambda *a, **k: (_ for _ in ()).throw(OSError("디스크")))
    app._naver_themes_blocking()
    assert "자동 갱신 실패" in capsys.readouterr().out
    assert json.load(open(tmp_path / "nt.json", encoding="utf-8"))["fetched_at"].startswith("2026-12-03")


def test_api_and_page(monkeypatch, tmp_path):
    import app
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert '"basket_updates": list(reversed(_theme_basket_updates_load()[-30:]))' in src and app.NAVER_THEMES_TTL_DAYS == 1 and app.VERSION >= "v5.457"
    if not shutil.which("node"):
        pytest.skip("node 없음")
    page = open(os.path.join(HERE, "static", "money.html"), encoding="utf-8").read()
    assert page.count("$('updBox').innerHTML=updHtml(j.basket_updates)") == 1 and page.count('id="updBox"') == 1
    blk = page[page.index("// ── 순수 함수("):page.index("// ── 순수 함수 끝")]
    ups = [{"date": "2026-12-16", "id": "a", "name": "지역화폐·결제", "added": [{"ticker": "999990.KQ", "name": "새결제", "theme": "전자결제"}]},
           {"date": "2026-12-15", "id": "b", "name": "2차전지", "added": [], "skipped": "자리 없음(상한 60개)", "wanted": [{"ticker": "1", "name": "못넣은"}]}]
    r = subprocess.run(["node", "-e", "const esc=s=>String(s==null?'':s);\n" + blk + f"\nconsole.log(JSON.stringify([updHtml({json.dumps(ups, ensure_ascii=False)}),updHtml([])]));"],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    h, empty = json.loads(r.stdout)
    assert "/company?q=999990" in h and "새결제" in h and "(전자결제)" in h and "12-16" in h and "못 넣음 — 자리 없음(상한 60개): 못넣은" in h
    assert "아직 없음" in empty


def test_exclude_samsung_once(monkeypatch, tmp_path):
    """v5.518 — 이미 심긴 자율주행·로봇에서 삼성전자를 한 번만 빼고(반도체는 그대로), 자동 추가도 막는다. 손으로 다시 넣으면 둔다."""
    import app
    monkeypatch.setattr(app, "THEME_BASKETS_PATH", str(tmp_path / "tb.json"))
    monkeypatch.setattr(app, "THEME_BASKETS_SEEDED_PATH", str(tmp_path / "s.json"))
    app._theme_baskets_load()                                                  # 씨앗을 심은 뒤 운영과 같은 옛 상태를 만든다
    sam = {"ticker": "005930.KS", "name": "삼성전자"}
    bs = app._rec_list_load(app.THEME_BASKETS_PATH)
    for b in bs:
        if b["id"] in tb.EXCLUDE:
            b["members"].insert(3, dict(sam))
    app._rec_list_write(app.THEME_BASKETS_PATH, bs)
    json.dump([b["id"] for b in bs], open(tmp_path / "s.json", "w"))
    old = {b["id"]: json.loads(json.dumps(b)) for b in bs}
    has = lambda b: sam["ticker"] in [m["ticker"] for m in b["members"]]
    now = {b["id"]: b for b in app._theme_baskets_load()}
    assert not has(now["tb2_autodrive"]) and not has(now["tb2_robot"]) and has(now["tb2_semi"])
    for i, b in now.items():
        want = [m for m in old[i]["members"] if i not in tb.EXCLUDE or m["ticker"] != sam["ticker"]]
        assert b["members"] == want and b["rev"] == old[i]["rev"] + (i in tb.EXCLUDE)
    b = now["tb2_robot"]
    b["members"].append(dict(sam))
    app._rec_list_write(app.THEME_BASKETS_PATH, list(now.values()))
    assert has(next(x for x in app._theme_baskets_load() if x["id"] == "tb2_robot"))
    assert tb.auto_add(now["tb2_autodrive"], {362: [sam]}, {362: "자율주행차"})["added"] == []
