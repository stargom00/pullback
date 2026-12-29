"""v5.536 텔레그램 소식 검색 — 종목 이름 하나로 공개 투자 채널의 글을 최신순으로 모은다(app.py 미의존).

사용자 2026-12-29 Threads kyu.line "나만의 종목정보 검색창 만들기"(채널 120개에 들어가 두고 검색할 때만 쓴다) 캡처를 보내며
"이거할거야. 그동안 만든거랑 너랑 연결시켜서 활용이 많을것임."

방법: 공개 채널의 웹 미리보기 https://t.me/s/<채널>?q=<말> (로그인·키 없음). 부를 때만 받고 10분 캐시, 저장하지 않는다.
한계: 미리보기를 꺼 둔 채널·비공개 채널은 못 본다(closed). 채널마다 최근 스무 개 안팎까지만 온다. 이 컨테이너에서는 t.me가 막혀 실제 응답은 배포 뒤 확인.
채널 목록: telegram.pe.kr "주식·투자" 1쪽(2026-12-28 저장본)의 구독자 많은 채널 + 캡처에 핸들이 보이는 채널. 고르고 나눈 것은 Claude 판단.
표시 전용 — 점수·판정에 넣지 말 것. 글은 남의 주장이다.
"""
from __future__ import annotations

import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

KST = timezone(timedelta(hours=9))
CHANNELS = (  # (핸들, 이름, 종류)
    ("corevalue", "가치투자클럽", "공시"), ("sejongdata2013", "세종기업데이터", "공시"), ("awake_realtimeCheck", "AWAKE 52주 신고가", "공시"),
    ("meritz_research", "메리츠증권 리서치", "증권사"), ("HanaResearch", "하나증권 리서치", "증권사"), ("KiwoomResearch", "키움증권 리서치", "증권사"),
    ("yuantaresearch", "유안타증권 리서치", "증권사"), ("eqmirae", "미래에셋 유명간", "증권사"), ("SmallCap", "유진 코스닥벤처팀", "증권사"),
    ("HANAStrategy", "하나 주식전략", "증권사"), ("HANAchina", "하나 중국 김경환", "증권사"), ("hedgecat0301", "키움 한지영", "증권사"),
    ("kwusa", "키움 미국주식 톡톡", "증권사"), ("huhpharm", "허혜민 제약바이오", "증권사"), ("bdragon0808", "한양 오병용 바이오", "증권사"),
    ("faststocknews", "주식 급등일보", "속보"), ("FastStockNewsUSA", "급등일보 미국주식", "속보"), ("insidertracking", "US Stocks Insider", "속보"),
    ("realtime_stock_news", "실시간 주식 뉴스", "속보"), ("stock_messenger", "번개맞은뉴스", "속보"), ("YeouidoStory2", "여의도스토리", "속보"),
    ("one_going", "요약하는 고잉", "개인"), ("gaoshoukorea", "재야의 고수들", "개인"), ("HS_academy", "이효석아카데미", "개인"),
    ("bumgore", "시장 이야기 제이슨", "개인"), ("jeilstock", "이지스 리서치", "개인"), ("growthresearch", "그로쓰리서치", "개인"),
    ("TambangVot", "탐방봇", "개인"), ("CTTResearch", "CTT Research", "개인"),
)
KINDS = ("공시", "증권사", "속보", "개인")
TTL, TIMEOUT, WORKERS, MAX_ITEMS, MAX_TEXT = 600, 8, 10, 60, 700      # 전부 어림값
UNSURE = re.compile(r"루머|찌라시|지라시|카더라|미확인|^\s*\(?받\)", re.M)      # "받)" = 시장에서 돌려 받은 글이라는 표시
_JOSA = "은는이가을를의에와과도로만"
_cache: dict = {}
_LOCK = threading.Lock()


def clean_q(q) -> str:
    return re.sub(r"\s+", " ", str(q or "")).strip()[:30]


def matcher(q: str):
    """그 말이 정말 들어 있나. 영문은 낱말 단위, 한글은 앞이 한글이면 다른 낱말로 본다. 두 글자 이하 한글은 뒤도 조사까지만."""
    pat = r"\s*".join(re.escape(c) for c in q.replace(" ", ""))
    if re.fullmatch(r"[A-Za-z0-9.\-& ]+", q):
        return re.compile(rf"(?<![A-Za-z0-9]){pat}(?![A-Za-z0-9])", re.I)
    tail = rf"(?:[^가-힣]|[{_JOSA}]|$)" if len(q.replace(" ", "")) <= 2 else ""
    return re.compile(rf"(?<![가-힣]){pat}{tail}", re.I)


def _text(h: str) -> str:
    t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", h)))
    return re.sub(r"\n{3,}", "\n\n", t.replace("\u200b", "")).strip()


def parse(page: str) -> "tuple[str, list]":
    """미리보기 한 쪽 → (상태, 글 목록). 상태: ok | closed(미리보기 없음). 글이 0개여도 채널 머리가 있으면 ok."""
    if "tgme_channel_info" not in page and "tgme_widget_message_wrap" not in page:
        return "closed", []
    out = []
    for b in page.split("tgme_widget_message_wrap")[1:]:
        m = re.search(r'data-post="([^"/]+/\d+)"', b)
        x = re.search(r'<div class="tgme_widget_message_text[^"]*js-message_text[^"]*"[^>]*>(.*?)</div>', b, re.S)
        d = re.search(r'tgme_widget_message_date[^>]*>\s*<time[^>]*datetime="([^"]+)"', b) or re.search(r'<time[^>]*datetime="([^"]+)"', b)
        if not (m and x and d):
            continue
        try:
            at = datetime.fromisoformat(d.group(1)).astimezone(KST)
        except ValueError:
            continue
        f = re.search(r'tgme_widget_message_forwarded_from_name"[^>]*>(.*?)</', b, re.S)
        out.append({"post": m.group(1), "at": at.isoformat(timespec="minutes"), "text": _text(x.group(1)), "fwd": _text(f.group(1)) if f else None})
    return "ok", out


def _key(t: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", re.sub(r"https?://\S+", "", t))[:60]


def merge(found: list) -> list:
    """같은 글을 여러 채널이 옮긴 것은 하나로 묶는다 — 여러 근거처럼 보이지 않게. 가장 먼저 올린 채널이 대표, 최신순."""
    groups: dict = {}
    for r in sorted(found, key=lambda r: r["at"]):
        k = _key(r["text"]) or r["post"]
        if k in groups:
            g = groups[k]
            if r["channel"] not in [g["channel"], *g["also"]]:
                g["also"].append(r["channel"])
        else:
            groups[k] = {**r, "also": []}
    return sorted(groups.values(), key=lambda r: r["at"], reverse=True)


def snippet(text: str, m) -> str:
    """긴 글은 그 말이 처음 나온 곳 둘레만."""
    if len(text) <= MAX_TEXT:
        return text
    a = max(0, m.start() - 160)
    return ("…" if a else "") + text[a:a + MAX_TEXT].strip() + ("…" if a + MAX_TEXT < len(text) else "")


def _one(ch, q, get):
    try:
        r = get(f"https://t.me/s/{ch[0]}", params={"q": q}, timeout=TIMEOUT, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "ko"})
        if r.status_code != 200:
            return ch, f"http {r.status_code}", []
        st, rows = parse(r.text)
        return ch, st, rows
    except requests.RequestException as e:
        return ch, type(e).__name__, []


def search(q: str, get=requests.get, now=None) -> dict:
    q = clean_q(q)
    if len(q.replace(" ", "")) < 2:
        return {"ok": False, "error": "두 글자 이상 넣어 주세요"}
    now, k = now or datetime.now(KST), q.lower()
    with _LOCK:
        hit = _cache.get(k)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    rx, found, states = matcher(q), [], {}
    with ThreadPoolExecutor(WORKERS) as ex:
        for (h, name, kind), st, rows in ex.map(lambda c: _one(c, q, get), CHANNELS):
            states[h] = st
            for r in rows:
                m = rx.search(r["text"])
                if m:
                    found.append({**r, "channel": name, "kind": kind, "url": f"https://t.me/{r['post']}", "unsure": bool(UNSURE.search(r["text"])), "text": snippet(r["text"], m)})
    items = merge(found)
    ok = [h for h, s in states.items() if s == "ok"]
    fail = {h: s for h, s in states.items() if s not in ("ok", "closed")}
    week = (now - timedelta(days=7)).isoformat()
    print(f"[tele-search] {q} — 채널 {len(CHANNELS)}곳 중 읽음 {len(ok)} · 미리보기 없음 {len(states) - len(ok) - len(fail)} · 실패 {len(fail)} {fail or ''} · 글 {len(items)}건", flush=True)
    if not ok:
        return {"ok": False, "error": "텔레그램 채널을 하나도 못 읽었어요. 잠시 뒤 다시 눌러 주세요."}
    out = {"ok": True, "q": q, "at": now.isoformat(timespec="minutes"), "n_channels": len(CHANNELS), "n_read": len(ok), "n_failed": len(fail),
           "closed": sorted(h for h, s in states.items() if s == "closed"), "n": len(items), "n7": sum(r["at"] >= week for r in items), "items": items[:MAX_ITEMS]}
    with _LOCK:
        if len(_cache) > 80:
            _cache.clear()
        _cache[k] = (time.time(), out)
    return out


PROBE_Q = "삼성전자"      # 거의 모든 채널이 다루는 말 — 0건이면 못 읽는 것이다


def probe_line(d: dict) -> str:
    if not d.get("ok"):
        return f"[tele-search] ⚠️ 점검: {d.get('error')}"
    n = d["items"][0] if d["items"] else None
    warn = "" if n and d["n_read"] >= len(CHANNELS) // 2 else "⚠️ "
    return (f"[tele-search] {warn}점검: 읽음 {d['n_read']}/{d['n_channels']} · 실패 {d['n_failed']} · 미리보기 없음 {', '.join(d['closed']) or '0'} · 글 {d['n']}건(7일 {d['n7']})"
            + (f" · 최신 {n['at']} {n['channel']}: {' '.join(n['text'].split())[:60]}" if n else ""))
