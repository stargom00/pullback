/* v5.410(v5.411 스캐너 설명 접기 추가) 공통 화면 틀 — 사용자 2026-12-03 "간결하고 한눈에 보기쉽게, 메뉴도 찾기쉽게 … 아이폰 화면처럼 … 서로 연결".
   모든 페이지 아래에 같은 탭 4칸(홈·종목·내 선·일지), 설명 글은 ⓘ로 접기, 국장 종목 이름 옆에 "종목" 칩(→ /chart, v5.530).
   <script src="/static/ui.js" defer></script> 한 줄로 붙인다. <body data-ui-help>면 .help 글을 ⓘ 버튼으로 접는다. */
(function () {
  const TABS = [
    ['/hub', '홈', 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10'],
    ['/chart', '종목', 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM21 21l-5-5'],
    ['/track', '내 선', 'M4 20L20 4M4 14l6 6M14 4l6 6'],
    ['/diary', '일지', 'M6 3h11a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6zM6 3v18M10 8h5M10 12h5'],
  ];
  // v5.543 합친 화면은 위쪽 탭으로 — 홈 아이콘 하나에 든 것을 여기서 전부 보인다(숨기지 않는다). 새 화면을 만들면 알맞은 묶음에 한 줄 더한다.
  const GROUPS = [
    ['섹터', [['/sectors', '한 표'], ['/jisu', '지수'], ['/calendar', '달력'], ['/top30', '오늘 몰린 곳'], ['/money', '오늘 돈 배수'], ['/leaders', '흐름·수급'], ['/flow', '한 달 수급'], ['/stage', '단계'], ['/january', '1월'], ['/#tab=업종/테마', '업종별 종목']]],
    ['눌림', [['/pullback', '눌림 추적'], ['/pulls', '눌림 판단']]],
    ['종목 찾기', [['/screen', '조건검색'], ['/screen#tmr', '내일 후보'], ['/near', '돌파 후보'], ['/keybar', '기준봉'], ['/auction', '동시호가']]],
    ['내 종목', [['/watch', '관찰종목'], ['/track', '내 선'], ['/board', '알림 종목판']]],
    ['연습', [['/drill', '돌파 연습'], ['/replay', '1분봉 훈련']]],
  ];
  function groupOf(path) { return GROUPS.find(g => g[1].some(t => t[0].split('#')[0] === path && path !== '/')) || null; }
  function groupOn(g, path, hash) { const h = decodeURIComponent(hash || ''); return (g[1].find(t => t[0] === path + h) || g[1].find(t => t[0] === path) || [])[0]; }
  function groupBar() {
    const g = groupOf(location.pathname);
    if (!g) return;
    const nav = document.createElement('nav');
    nav.className = 'ui-group'; nav.setAttribute('aria-label', g[0] + ' 화면들');
    const paint = () => {
      const on = groupOn(g, location.pathname, location.hash);
      nav.innerHTML = `<div><b>${g[0]}</b>${g[1].map(([href, lab]) => `<a href="${href}"${href === on ? ' aria-current="page"' : ''}>${lab}</a>`).join('')}</div>`;
      const a = nav.querySelector('[aria-current]'); if (a) if (a.offsetLeft + a.offsetWidth > nav.firstChild.clientWidth) nav.firstChild.scrollLeft = a.offsetLeft - 90;
    };
    document.body.prepend(nav); paint();
    window.addEventListener('hashchange', paint);
  }
  const css = `
.ui-group{background:var(--n-panel,var(--panel,#fff));border-bottom:1px solid var(--n-line2,var(--line,#d6dbd5));font-family:'IBM Plex Sans KR',-apple-system,sans-serif}
.ui-group div{position:relative;display:flex;gap:4px;align-items:center;overflow-x:auto;scrollbar-width:none;max-width:1180px;margin:0 auto;padding:7px max(12px,env(safe-area-inset-left))}.ui-group div::-webkit-scrollbar{display:none}
.ui-group b{flex:none;font-size:15px;margin-right:8px;color:var(--n-text,inherit)}
.ui-group a{flex:none;font-size:14px;line-height:1.4;padding:6px 11px;border-radius:9px;text-decoration:none;color:var(--n-muted,var(--muted,#5f6b65))}
.ui-group a[aria-current]{background:var(--n-accent,var(--accent,#1d6b58));color:var(--on,#fff);font-weight:600}
html[data-theme=dark] .ui-group a[aria-current]{color:#0d1a15}
.ui-group a:focus-visible{outline:2px solid var(--n-accent,#1d6b58);outline-offset:1px}
.ui-tabbar{position:fixed;left:0;right:0;bottom:0;z-index:90;display:flex;justify-content:space-around;
  background:var(--n-panel,var(--panel,#fff));border-top:1px solid var(--n-line2,var(--line,#d6dbd5));
  padding:6px 0 calc(6px + env(safe-area-inset-bottom,0px))}
.ui-tabbar a{flex:1;display:flex;flex-direction:column;align-items:center;gap:2px;font-size:11px;text-decoration:none;
  color:var(--n-muted,var(--muted,#5f6b65));font-family:'IBM Plex Sans KR',-apple-system,sans-serif}
.ui-tabbar a.busy{opacity:.45}
.ui-tabbar a.on{color:var(--n-accent,var(--accent,#1d6b58));font-weight:700}
.ui-tabbar svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
body.ui-has-tabbar{padding-bottom:calc(64px + env(safe-area-inset-bottom,0px))}
body.ui-has-tabbar #journalConflictBar{bottom:calc(76px + env(safe-area-inset-bottom,0px))!important}
body.ui-has-tabbar #saveErrorBar{bottom:calc(60px + env(safe-area-inset-bottom,0px))!important}
body[data-ui-help]:not(.ui-help-on) .help{display:none!important}
.hdr-strip .ui-help-btn{width:24px;height:24px;font-size:12px;flex:none}
.ui-help-btn{font:inherit;font-size:13px;border:1px solid var(--n-line2,#d6dbd5);background:transparent;color:var(--n-muted,#5f6b65);
  border-radius:999px;width:28px;height:28px;cursor:pointer;line-height:1}
body.ui-help-on .ui-help-btn{background:var(--n-accent,#1d6b58);color:var(--on,#fff);border-color:var(--n-accent,#1d6b58)}
a.ui-co{display:inline-block;margin-left:4px;padding:0 5px;border-radius:5px;font-size:10px;line-height:15px;vertical-align:1px;
  text-decoration:none;color:var(--n-accent,var(--accent,#1d6b58));border:1px solid currentColor;font-weight:600;opacity:.85}
a.ui-co:hover{opacity:1}
.ui-tabbar a.ui-tvapp.on2{color:var(--n-accent,var(--accent,#1d6b58));font-weight:700}
.ui-toast{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(80px + env(safe-area-inset-bottom,0px));z-index:99;
  background:#1b2320;color:#fff;font:13px/1.45 'IBM Plex Sans KR',-apple-system,sans-serif;padding:9px 14px;border-radius:10px;
  max-width:90vw;box-shadow:0 4px 14px rgba(0,0,0,.25)}
.ui-steps{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(66px + env(safe-area-inset-bottom,0px));z-index:89;display:flex;align-items:center;gap:10px;
  width:min(440px,calc(100vw - 20px));box-sizing:border-box;padding:8px 8px 8px 14px;border-radius:14px;background:#17262b;color:#fff;font:600 14px/1.3 'IBM Plex Sans KR',-apple-system,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.28)}
.ui-steps span{flex:1;min-width:0}.ui-steps i{font-style:normal;margin-right:8px;font-variant-numeric:tabular-nums;color:#7fd6bb}
.ui-steps button{font:inherit;border:0;border-radius:10px;padding:9px 14px;background:#7fd6bb;color:#10231d;cursor:pointer;white-space:nowrap}
body.ui-has-steps{padding-bottom:calc(128px + env(safe-area-inset-bottom,0px))!important}`;

  function current() {
    const p = location.pathname, h = decodeURIComponent(location.hash || '');
    if (p === '/' && h.includes('tab=추추일지')) return '/diary';
    return TABS.some(t => t[0] === p) ? p : null;
  }
  function tabbar() {
    const cur = current();
    const nav = document.createElement('nav');
    nav.className = 'ui-tabbar';
    nav.setAttribute('aria-label', '아래 메뉴');
    nav.innerHTML = TABS.map(([href, lab, d]) =>
      `<a href="${href}" class="${href === cur ? 'on' : ''}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>${lab}</a>`).join('');
    // v5.478 트레이딩뷰 맥 앱 — 사용자 2026-12-21 "내 맥에 트뷰 앱있는데 그걸로 연결도 가능해?" 맥 앱은 링크를 바로 받지 못한다
    // (TradingView 도움말: macOS·Linux 데스크톱 앱엔 in-app link handling이 없고 "Open link from clipboard" 메뉴로 연다).
    // 그래서 "앱" 모드면 트레이딩뷰 링크를 누를 때 열지 않고 주소를 복사해 두고 안내만 띄운다. 모드는 이 브라우저에 기억.
    const tv = document.createElement('a');
    tv.href = '#'; tv.className = 'ui-tvapp' + (tvAppOn() ? ' on2' : '');
    tv.title = '트레이딩뷰 링크를 웹으로 열기 / 맥 앱용으로 복사하기';
    const paint = () => { tv.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 17l5-6 4 4 8-9M15 6h5v5"/></svg>${tvAppOn() ? 'TV 앱' : 'TV 웹'}`; tv.classList.toggle('on2', tvAppOn()); };
    paint();
    tv.addEventListener('click', e => {
      e.preventDefault(); e.stopPropagation();
      try { localStorage.setItem('uiTvApp', tvAppOn() ? '0' : '1'); } catch (x) {}
      paint();
      toast(tvAppOn() ? '이제 차트 링크를 누르면 주소만 복사돼요 → 트레이딩뷰 앱 메뉴에서 Open link from clipboard' : '이제 차트 링크는 브라우저 새 탭으로 열려요');
    });
    nav.appendChild(tv);
    document.body.appendChild(nav);
    document.body.classList.add('ui-has-tabbar');
    // v5.412: 누르는 즉시 표시 — 서버가 스캔 중이면 다음 페이지가 1~2초 늦게 열려(로컬 실측) "안 눌렸다"로 보였다.
    nav.addEventListener('click', e => {
      const a = e.target.closest('a');
      if (!a) return;
      nav.querySelectorAll('a').forEach(x => x.classList.toggle('on', x === a));
      a.classList.add('busy');
      setTimeout(() => a.classList.remove('busy'), 4000);
    });
    window.addEventListener('pageshow', () => nav.querySelectorAll('a.busy').forEach(x => x.classList.remove('busy')));
    window.addEventListener('hashchange', () => {
      const c = current();
      nav.querySelectorAll('a').forEach(a => { a.classList.toggle('on', a.getAttribute('href') === c); a.classList.remove('busy'); });
    });
  }
  function tvAppOn() { try { return localStorage.getItem('uiTvApp') === '1'; } catch (e) { return false; } }
  function toast(msg) {
    const old = document.querySelector('.ui-toast'); if (old) old.remove();
    const t = document.createElement('div'); t.className = 'ui-toast'; t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 3500);
  }
  function isTvChart(href) { return /^https:\/\/(www\.)?tradingview\.com\/chart\//.test(href || ''); }
  window.uiIsTvChart = isTvChart;
  function tvAppClicks() {
    document.addEventListener('click', e => {
      if (!tvAppOn()) return;
      const a = e.target.closest && e.target.closest('a[href]');
      if (!a || !isTvChart(a.href)) return;
      e.preventDefault();
      const done = () => toast('주소 복사됨 → 트레이딩뷰 앱 메뉴에서 Open link from clipboard');
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(a.href).then(done, () => { window.open(a.href, '_blank', 'noopener'); });
      else window.open(a.href, '_blank', 'noopener');
    }, true);
  }
  function helpToggle() {
    if (!document.body.hasAttribute('data-ui-help')) return;
    // 작은 페이지는 .top 머리줄, 스캐너(index)는 헤더 띠(#hdrStrip) 테마 버튼 앞 — v5.411
    const top = document.querySelector('.top') || document.getElementById('hdrStrip');
    if (!top) return;
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'ui-help-btn'; b.textContent = 'ⓘ';
    b.title = '설명 보기/숨기기'; b.setAttribute('aria-label', '설명 보기');
    let on = false;
    try { on = localStorage.getItem('uiHelp') === '1'; } catch (e) {}
    document.body.classList.toggle('ui-help-on', on);
    b.onclick = () => {
      on = !on;
      document.body.classList.toggle('ui-help-on', on);
      try { localStorage.setItem('uiHelp', on ? '1' : '0'); } catch (e) {}
    };
    const theme = top.querySelector('#themeToggle');
    if (theme) top.insertBefore(b, theme); else top.appendChild(b);
  }
  // 국장 TradingView 링크 옆에 "종목" 칩 — 이름은 그대로 차트로, 칩은 종목 페이지로
  function krCode(href) {
    const m = /symbol=KRX(?::|%3A)([0-9][0-9A-Z]{5})/i.exec(href || '');
    return m ? m[1].toUpperCase() : null;
  }
  window.uiKrCode = krCode;
  // v5.472 종목 이름 → 차트로 바로 — 사용자 2026-12-20 "버튼을 하나 더 만들어줘. 차트랑 종목 이렇게. 차트만 보고싶을때가 더 많은데
  // 많은 링크가 종목검색으로 연결되서 시간이 더 오래걸리고 버튼을 두번 눌러야돼." 페이지마다 고치지 않고 여기 한 곳에서:
  // 이름이 /company?q=코드 로 가는 링크는 이름 = 트레이딩뷰, 옆 "종목" 칩 = 종목 페이지로 바꾼다(새 페이지도 자동으로 따른다).
  // "종목"·"정보"·"종목 정보 ›"처럼 이름이 아닌 버튼은 그대로 둔다.
  function coToChart(href, text) {
    const m = /^\/company\?q=([0-9][0-9A-Za-z]{5})(?:\.K[SQ])?$/.exec(href || '');
    const t = (text || '').trim();
    if (!m || !t || /^(종목|정보)(\s|$)|^종목 정보/.test(t)) return null;
    const code = m[1].toUpperCase();
    return { code, chart: 'https://www.tradingview.com/chart/?symbol=KRX:' + code };
  }
  window.uiCoToChart = coToChart;
  function nameLinks(root) {
    if (location.pathname === '/company' || location.pathname === '/chart') return;
    (root || document).querySelectorAll('a[href^="/company?q="]').forEach(a => {
      if (a.dataset.uiCo || a.classList.contains('ui-co')) return;
      a.dataset.uiCo = '1';
      const r = coToChart(a.getAttribute('href'), a.textContent);
      if (!r) return;
      a.href = r.chart; a.target = '_blank'; a.rel = 'noopener';
      a.title = '트레이딩뷰 차트';
      const c = document.createElement('a');
      c.className = 'ui-co'; c.href = '/chart?q=' + r.code; c.textContent = '종목';
      c.title = '종목 한 화면 — 차트·계획·내 기록·회사';
      c.addEventListener('click', e => e.stopPropagation());
      a.insertAdjacentElement('afterend', c);
    });
  }
  function chips(root) {
    if (location.pathname === '/company' || location.pathname === '/chart') return;
    (root || document).querySelectorAll('a[href*="symbol=KRX"]').forEach(a => {
      if (a.dataset.uiCo || a.classList.contains('ui-co') || a.classList.contains('mc') || a.classList.contains('ui-nochip')) return;
      const code = krCode(a.getAttribute('href'));
      a.dataset.uiCo = '1';
      if (!code || !a.textContent.trim() || /트레이딩뷰|차트|TradingView/i.test(a.textContent)) return;
      const c = document.createElement('a');
      c.className = 'ui-co'; c.href = '/chart?q=' + code; c.textContent = '종목';
      c.title = '종목 한 화면 — 차트·계획·내 기록·회사';
      c.addEventListener('click', e => e.stopPropagation());
      a.insertAdjacentElement('afterend', c);
    });
  }
  // v5.491 코드를 모르는 이름(class ui-byname, href=/company?q=이름) — 누르면 이름으로 코드를 찾아 차트로. 못 찾으면 종목 페이지로.
  function byName() {
    document.addEventListener('click', async e => {
      const a = e.target.closest && e.target.closest('a.ui-byname');
      if (!a || e.metaKey || e.ctrlKey) return;
      e.preventDefault();
      const app = tvAppOn(), w = app ? null : window.open('', '_blank');      // 새 탭은 누른 순간 열어야 막히지 않는다
      let url = a.href;
      try { const j = await (await fetch('/api/resolve?' + new URL(a.href).searchParams)).json(); if (j.ok) url = 'https://www.tradingview.com/chart/?symbol=KRX:' + j.code; } catch (x) {}
      if (w) { w.opener = null; w.location = url; }
      else if (app && isTvChart(url) && navigator.clipboard) navigator.clipboard.writeText(url).then(() => toast('주소 복사됨 → 트레이딩뷰 앱 메뉴에서 Open link from clipboard'), () => { location.href = url; });
      else location.href = url;
    });
  }
  // v5.528~529 오늘 할 일 이어가기 — 할 일 화면에서 끝내면 바로 다음 것으로. 홈으로 돌아가 찾지 않아도 되게.
  // 순수 함수(test_routine.py가 node로 실행): /api/routine 답 + 지금 경로·해시 → 줄에 넣을 것, 없으면 null
  function stepBar(j, path, hash) {
    if (!j || !j.ok) return null;
    const ts = j.blocks.flatMap(b => b.tasks.map(t => ({ ...t, block: b.key })));
    const at = ts.filter(t => { const [p, h] = t.href.split('#'); return p === path && (!h || '#' + h === hash); });
    const cur = at.find(t => !t.done) || at[0];
    if (!cur || (cur.block === 'post' && j.trading && j.min < 930)) return null;      // 장 끝나고 할 일은 아직
    const count = j.score.done + '/' + j.score.total, id = j.order.find(x => x !== cur.id), next = ts.find(t => t.id === id);
    if (!cur.done && cur.href === '/study') return null;      // 수업은 답을 써야 끝난다
    if (!cur.done) return { count, text: cur.short, btn: '했어요', check: cur.id };
    return next ? { count, text: cur.short + ' 끝', btn: '다음: ' + next.short, href: next.href }
      : { count, text: j.score.done === j.score.total ? '오늘 할 일 끝!' : '여기까지 끝', btn: '홈으로', href: '/hub' };
  }
  async function steps() {
    if (['/', '/hub', '/chart'].includes(location.pathname)) return;
    let el = null, last = '';
    async function paint() {
      if (document.hidden) return;
      let s;
      try {
        const j = await (await fetch('/api/routine', { cache: 'no-store' })).json();
        s = stepBar(j, location.pathname, location.hash);
        // 할 일에 없는 화면이면 더 묻지 않는다
        if (!s && j.ok && !j.blocks.some(b => b.tasks.some(t => t.href.split('#')[0] === location.pathname))) clearInterval(timer);
      } catch (e) { return; }
      const key = JSON.stringify(s);
      if (key === last) return;
      last = key;
      if (el) el.remove();
      el = null;
      document.body.classList.toggle('ui-has-steps', !!s);
      if (!s) return;
      el = document.createElement('div');
      el.className = 'ui-steps'; el.setAttribute('role', 'status');
      const t = document.createElement('span'), d = document.createElement('i'), b = document.createElement('button');
      d.textContent = s.count; t.append(d, s.text); b.type = 'button'; b.textContent = s.btn;
      b.onclick = async () => {
        b.disabled = true;
        if (s.check) {
          try {
            const j = await (await fetch('/api/routine/check', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: s.check, on: true }) })).json();
            if (!j.ok) throw new Error(j.error);
          } catch (e) { b.disabled = false; toast('체크를 저장 못 했어요'); return; }
          last = ''; paint(); return;      // 바로 넘기지 않는다 — 쓰던 글이 있으면 잃는다
        }
        const same = s.href.split('#')[0] === location.pathname;
        location.href = s.href;
        if (same) setTimeout(() => { last = ''; paint(); }, 300);
      };
      el.append(t, b); document.body.appendChild(el);
    }
    const timer = setInterval(paint, 8000); paint();
    window.addEventListener('hashchange', paint);
    window.addEventListener('ui-done', paint);
    document.addEventListener('visibilitychange', paint);
  }
  function start() {
    const st = document.createElement('style');
    st.textContent = css;
    document.head.appendChild(st);
    // v5.460 ?embed=1 — /market이 기존 페이지를 안에 띄울 때 아래 탭 줄을 또 그리지 않는다(바깥 페이지에 이미 있다). 안에서 누른 링크는 바깥 창으로 연다.
    const embed = new URLSearchParams(location.search).get('embed') === '1' && window.top !== window;
    if (embed) { const base = document.createElement('base'); base.target = '_top'; document.head.appendChild(base); }
    else tabbar();
    if (!embed) { groupBar(); steps(); }
    helpToggle();
    tvAppClicks();
    byName();
    nameLinks();
    chips();
    let pend = false;
    new MutationObserver(() => {
      if (pend) return;
      pend = true;
      requestAnimationFrame(() => { pend = false; nameLinks(); chips(); });
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
