// node ui.js <out.json> : 차트 밖의 버튼·탭·뒤로 가기·심플 전환·읽어 주기·계산기·접기·잠금 화면을 실제로 눌러 본다
const { chromium } = require('playwright');
const fs = require('fs');
const base = process.env.BASE || 'http://localhost:8765/';
const OUT = process.argv[2] || '/tmp/ui.json';
const fails = [], notes = [], stats = { checks: 0 };
let cur = '';
function bad(msg, extra) { fails.push({ where: cur, msg, extra }); console.log('FAIL', cur, msg, extra ? JSON.stringify(extra).slice(0, 300) : ''); }
function ok(c, msg, extra) { stats.checks++; if (!c) bad(msg, extra); return c; }
(async () => {
  const j = async (n) => (await fetch(base + 'data/' + n)).json();
  const tk = await j('tickers.json');
  const b = await chromium.launch();
  const mk = async (mode) => {
    const ctx = await b.newContext({ viewport: { width: 412, height: 860 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true, serviceWorkers: 'block', locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
    await ctx.addInitScript(m => {
      try { if (!sessionStorage.getItem('_init')) { localStorage.clear(); localStorage.setItem('gv_mode', m); sessionStorage.setItem('_init', '1'); } } catch (e) {}
      window.__spoken = [];
      try { const ss = window.speechSynthesis; ss.speak = u => { window.__spoken.push(u.text); }; } catch (e) {}
      try { Object.defineProperty(navigator, 'clipboard', { value: { writeText: async s => { window.__clip = s; } }, configurable: true }); } catch (e) {}
    }, mode);
    return ctx;
  };
  const sleep = (p, ms) => p.waitForTimeout(ms);
  const watch = p => { p.on('pageerror', e => bad('PAGEERROR ' + e.message)); p.on('console', m => { if (m.type() === 'error' && !/Service Worker|status of 404/.test(m.text())) bad('console ' + m.text().slice(0, 200)); }); };
  const tapEl = async (p, sel, i = 0) => { const e = (await p.$$(sel))[i]; if (!e) { bad('missing ' + sel + ' #' + i); return false; } if (!(await e.isVisible())) { bad('not visible ' + sel + ' #' + i); return false; } await e.scrollIntoViewIfNeeded(); try { await e.tap({ timeout: 4000 }); } catch (er) { bad('tap failed ' + sel + ' #' + i, String(er).split('\n').filter(l => /intercepts/.test(l))[0]); return false; } await sleep(p, 250); return true; };
  const toast = p => p.evaluate(() => { const t = document.getElementById('toast'); return t && !t.hidden ? t.textContent : ''; });
  const h1 = p => p.evaluate(() => { const h = document.querySelector('#app h1, #app h2'); return h ? h.textContent.trim().slice(0, 40) : ''; });

  // ---------- 자세히 보기 ----------
  let ctx = await mk('detail'); let p = await ctx.newPage(); watch(p);
  cur = 'nav';
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 400);
  const tabs = ['#/econ', '#/market', '#/news', '#/info', '#/'];
  for (const t of tabs) {
    await tapEl(p, 'nav.tabs a[href="' + t + '"]'); await sleep(p, 300);
    ok(await p.evaluate(() => location.hash) === t, 'tab did not navigate ' + t);
    ok(await p.evaluate(t => { const a = document.querySelector('nav.tabs a[href="' + t + '"]'); return a.classList.contains('on') || a.getAttribute('aria-current') === 'page'; }, t), 'tab not marked current ' + t);
  }
  // 뒤로 가기: 홈 → 종목 → 뒤로
  cur = 'home links + back';
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
  const links = await p.evaluate(() => [...document.querySelectorAll('#app a[href^="#/"]')].filter(a => a.checkVisibility()).map(a => a.getAttribute('href')));
  const homeHead = await p.evaluate(() => document.querySelector('#app').innerText.slice(0, 80));
  let seen = new Set();
  for (let i = 0; i < links.length; i++) {
    const href = links[i]; if (seen.has(href + i)) continue; seen.add(href + i);
    await p.evaluate(() => window.scrollTo(0, 0));
    const el = (await p.$$('#app a[href^="#/"]')).filter(Boolean);
    const vis = []; for (const e of el) if (await e.isVisible()) vis.push(e);
    if (!vis[i]) continue;
    await vis[i].scrollIntoViewIfNeeded();
    // Playwright can scroll again during touch actionability checks (e.g. a sticky header).
    // Measure the actual offset at the navigation click, not before the tap.
    await p.evaluate(() => { window.__departureY = null; document.addEventListener('click', () => { window.__departureY = window.scrollY; }, { capture: true, once: true }); });
    try { await vis[i].tap({ timeout: 4000 }); } catch (er) { bad('home link tap failed ' + href); continue; }
    await sleep(p, 450);
    const y0 = await p.evaluate(() => window.__departureY);
    const h = await p.evaluate(() => location.hash);
    ok(h === href, 'home link did not go to ' + href, { got: h });
    const txt = await p.evaluate(() => document.querySelector('#app').innerText.length);
    ok(txt > 100, 'page after link looks empty ' + href, { txt });
    if (!/@|^#\/market\/./.test(href)) ok(await p.evaluate(() => scrollY) < 50, 'new page did not start at top ' + href, { y: await p.evaluate(() => scrollY) });
    await p.goBack(); await sleep(p, 500);
    ok(await p.evaluate(() => location.hash) === '#/', 'back did not return home from ' + href);
    const y1 = await p.evaluate(() => scrollY);
    ok(Number.isFinite(y0) && Math.abs(y1 - y0) <= 80, 'back from ' + href + ' did not restore scroll', { y0, y1 });
  }
  // 종목 목록(2026-12-22): 25종목 모두 가격이 있고, 좁은 화면에서도 칸이 겹치거나 넘치지 않는다
  cur = 'home ticker rows';
  for (const w of [360, 412]) {
    await p.setViewportSize({ width: w, height: 860 });
    await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
    const rows = await p.evaluate(() => [...document.querySelectorAll('.tkrow')].map(r => {
      const c = [...r.children].map(x => x.getBoundingClientRect()), R = r.getBoundingClientRect();
      return { t: r.querySelector('.tkn b').textContent, px: r.querySelector('.tkp b').textContent, q: r.querySelector('.tkq').textContent.trim(), h: R.height,
        hit: c[0].right > c[1].left + 0.5 || c[1].right > c[2].left + 0.5 || c[2].right > R.right + 0.5, over: [...r.querySelectorAll('.tkp, .tkq')].some(x => x.scrollWidth > x.clientWidth + 1), name: c[0].width };
    }));
    ok(rows.length === tk.tickers.length && new Set(rows.map(r => r.t)).size === rows.length, 'ticker rows do not match the list', { n: rows.length });
    for (const r of rows) {
      const t = tk.tickers.find(x => x.ticker === r.t) || {}, v = typeof t.p_bottom_q === 'number' ? t.p_bottom_q : t.p_top_q;
      ok(r.px !== '–' && r.h >= 44 && !r.hit && !r.over && r.name >= 60, 'ticker row layout ' + w, r);
      ok(typeof v === 'number' ? r.q.endsWith(v + '%') : ['–', '낮음', '상승 중'].includes(r.q), 'ticker row probability ' + r.t, r);
    }
    ok(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'home is wider than the screen ' + w);
  }
  // 확률을 적지 않는 까닭 셋을 갈라 적는다(지금 자료에 없는 상태라 목록만 바꿔 넣어 본다): 오늘이 최고가 / 새 저점 근처 / 과거 시험 미통과
  cur = 'home rows without a probability';
  {
    const own = tk.tickers.filter(t => t.check === '좋음' && typeof t.p_bottom_q === 'number'), up = own[0].ticker, low = own[1].ticker, fail = own[2].ticker, none = { p_bottom_q: null, p_top_q: null, q_demoted: true };
    const fake = Object.assign({}, tk, { tickers: tk.tickers.map(t => t.ticker === up ? Object.assign({}, t, none, { q_phase: 'up', q_forced: false }) : t.ticker === low ? Object.assign({}, t, none, { q_near: true }) : t.ticker === fail ? Object.assign({}, t, none, { q_near: false, check: '참고만' }) : t) });
    await ctx.route('**/data/tickers.json*', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(fake) }));
    await p.setViewportSize({ width: 360, height: 860 });
    await p.goto('about:blank'); await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
    const g = await p.evaluate(() => { const o = {}; document.querySelectorAll('.tkrow').forEach(r => { const q = r.querySelector('.tkq'); o[r.querySelector('.tkn b').textContent] = { q: q.textContent.trim(), over: q.scrollWidth > q.clientWidth + 1 || q.getBoundingClientRect().right > r.getBoundingClientRect().right + 0.5 }; }); return { o, note: document.querySelector('.slist + .tapnote').textContent }; });
    ok(g.o[up].q === '상승 중' && !g.o[up].over, 'new high row', g.o[up]);
    ok(g.o[low].q === '낮음' && !g.o[low].over, 'new low row', g.o[low]);
    ok(g.o[fail].q === '–' && g.note.includes(fail), 'failed row', g.o[fail]);
    ok(/상승 중:/.test(g.note) && /낮음:/.test(g.note) && !new RegExp('\\((?:[^)]*, )?(?:' + up + '|' + low + ')\\b').test(g.note), 'footnote must not say these failed the test', g.note);
    await ctx.unroute('**/data/tickers.json*');
    await p.setViewportSize({ width: 412, height: 860 });
    await p.goto('about:blank');
  }
  // 앱으로 돌아왔을 때: 새 자료가 있으면 보던 자리에서 바뀌고, 없으면 그대로
  cur = 'come back';
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
  await p.evaluate(() => window.scrollTo(0, 900)); await sleep(p, 150);
  const back = async (min) => { await p.evaluate(m => { const n = Date.now; const at = n() + m * 60000; Date.now = () => at; document.dispatchEvent(new Event('visibilitychange')); Date.now = n; }, min); await sleep(p, 900); };
  await back(11);
  ok(!/새 자료/.test(await toast(p)), 'same data: should not refresh');
  const m0 = await j('meta.json');
  await ctx.route('**/data/meta.json*', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(Object.assign({}, m0, { generated_at: '2099-01-01T00:00:00Z', data_time_note: '새 자료 시험' })) }));
  await back(5);
  ok(!/새 자료/.test(await toast(p)), 'came back within 10 minutes: should not refresh');
  await back(40);
  ok(/새 자료로 바꿨/.test(await toast(p)), 'new data: no refresh after coming back', { t: await toast(p) });
  ok(/새 자료 시험/.test(await p.evaluate(() => document.querySelector('.foot').textContent)), 'new data: page still shows the old time');
  ok(Math.abs(await p.evaluate(() => scrollY) - 900) <= 80, 'new data: scroll position lost', { y: await p.evaluate(() => scrollY) });
  // 홈 알림(2026-12-22): 거래일 하나를 통째로 놓쳤을 때만 늦음을 알리고, 발행 전 검사에 잠깐 걸린 것은 띄우지 않는다. 진짜 문제(종가 불일치)는 바로 띄운다
  cur = 'home notices';
  const held = { level: 'warn', check: true, text: '발행 전 검사 시험 글' }, clash = { level: 'warn', kind: 'close_health', text: '두 곳의 종가가 서로 다릅니다: 시험' };
  for (const [h, ws, late, shown] of [[13, [], false, []], [23, [], false, []], [25, [], true, []], [2, [held, clash], false, [clash]], [13, [held], false, [held]]]) {
    await ctx.unroute('**/data/meta.json*');
    await ctx.route('**/data/meta.json*', r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(Object.assign({}, m0, { warnings: ws, generated_at: '2020-01-01T00:00:00Z', next_due: new Date(Date.now() - h * 3600000).toISOString(), late_after: new Date(Date.now() - (h - 24) * 3600000).toISOString() })) }));
    await p.reload({ waitUntil: 'networkidle' }); await sleep(p, 300);
    const tx = await p.evaluate(() => document.querySelector('#app').innerText);
    ok(/들어오지 않았습니다/.test(tx) === late, 'late note at ' + h + 'h');
    for (const w of [held, clash]) ok(tx.includes(w.text) === shown.includes(w), 'notice at ' + h + 'h: ' + w.text);
  }
  await ctx.unroute('**/data/meta.json*');
  // 2026-12-23: 자료가 빠지거나 늦었으면 모든 화면에서 그렇다고 말하고, 결론을 내지 않는다
  cur = 'missing data';
  const look = async (h) => { await p.goto('about:blank'); await p.goto(base + 'index.html' + h, { waitUntil: 'networkidle' }); await sleep(p, 300); return p.evaluate(() => document.querySelector('#app').innerText); };
  const gone = /\/data\/(outlook|econ)\.json/, sick = r => r.fulfill({ status: 404, body: 'x' });
  ok(!/받지 못한 자료/.test(await look('#/')), 'gap note without a gap');
  await ctx.route(gone, sick);
  ok(/받지 못한 자료: 시장 전망, 경제 지표/.test(await look('#/')), 'home does not name the missing data');
  await ctx.unroute(gone, sick);
  const oldMeta = r => r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(Object.assign({}, m0, { next_due: new Date(Date.now() - 50 * 36e5).toISOString(), late_after: new Date(Date.now() - 26 * 36e5).toISOString() })) });
  await ctx.route('**/data/meta.json*', oldMeta);
  for (const h of ['#/t/SOXL', '#/market', '#/econ', '#/news', '#/info']) ok(/들어오지 않았습니다/.test(await look(h)), 'late note missing at ' + h);
  await ctx.unroute('**/data/meta.json*', oldMeta);
  cur = 'held ticker';
  const holdDay = '2026-12-01';
  const heldList = async r => { const j = JSON.parse(JSON.stringify(tk)); j.tickers[0].held = true; j.tickers[0].asof = holdDay; await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(j) }); };
  await ctx.route('**/data/tickers.json*', heldList);
  await look('#/');
  ok(/12월 1일/.test(await p.evaluate(() => document.querySelector('.tkrow').innerText)), 'held ticker shows no date in the list');
  await ctx.unroute('**/data/tickers.json*', heldList);
  await look('#/');
  // 1.73: 며칠 값을 섞은 확률에는 '오늘 가격만 보면' 값이 함께 나온다
  cur = 'steady probability';
  const steadyDoc = async r => { const d = await j('t_VOO.json'); d.quarterly.phase = 'down'; d.quarterly.p_top_in = null; d.quarterly.p_bottom_in = { value: 61, table: { value: 61, day: 47, x_pct: 48, depth_pct: 60, used: true, n_fam: 100, n_pool: 900, base: 45 } }; await r.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(d) }); };
  await ctx.route('**/data/t_VOO.json*', steadyDoc);
  await look('#/t/VOO');
  const bothTxt = await p.evaluate(() => document.querySelector('#both').innerText);
  ok(/61%/.test(bothTxt) && /오늘 가격만 보면 47%/.test(bothTxt), 'mixed probability does not show today alone', { bothTxt: bothTxt.slice(0, 200) });
  ok(await p.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'mixed probability makes the page scroll sideways');
  await ctx.unroute('**/data/t_VOO.json*', steadyDoc);
  // 1.72: 대단위급의 '과거 비율'과 계산값이 같은 이름표로 나란히 나오지 않는다
  cur = 'big frame';
  for (const sym of ['TQQQ', 'SOXL', 'VOO']) {
    const fd = (await j('t_' + sym + '.json')).big || {}, pin = fd.phase === 'up' ? fd.p_top_in : fd.p_bottom_in;
    await look('#/t/' + sym); await tapEl(p, 'button[data-act=frame][data-v=big]'); await sleep(p, 200);
    const folded = await p.evaluate(() => /다른 방법으로 그려 본 후보/.test(document.querySelector('#app').innerText));
    ok(folded === !!(pin && pin.demoted === true), 'big frame: unverified candidates are not set apart', { sym, folded, pin });
    if (folded) ok(!(await p.evaluate(() => [...document.querySelectorAll('table.rank')].some(t => t.checkVisibility()))), 'big frame shows the unverified table unfolded', { sym });
  }
  // 홈 버튼: 알림 닫기, 알림 끄기
  cur = 'home buttons';
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
  const nAl = await p.evaluate(() => document.querySelectorAll('.alertc').length);
  if (nAl) { await tapEl(p, '[data-act=alertclose]'); ok(await p.evaluate(() => document.querySelectorAll('.alertc').length) === nAl - 1, 'alert close did not remove the card'); }
  await p.reload({ waitUntil: 'networkidle' }); await sleep(p, 300);
  ok(await p.evaluate(n => document.querySelectorAll('.alertc').length, nAl) === Math.max(0, nAl - 1), 'closed alert came back after reload');
  if (await p.$('[data-act=alert][data-v=off]')) {
    await tapEl(p, '[data-act=alert][data-v=off]');
    ok(/껐/.test(await toast(p)), 'alert off: no toast');
    ok(await p.evaluate(() => document.querySelectorAll('.alertc').length) === 0, 'alert off: banner still shown');
  }
  // 정보 탭: 알림 다시 켜기, 닫은 알림 다시 보기, 가정, 모드, 복사
  cur = 'info';
  await p.goto(base + 'index.html#/info', { waitUntil: 'networkidle' }); await sleep(p, 400);
  await p.evaluate(() => document.querySelectorAll('#app details').forEach(d => d.open = true)); await sleep(p, 150);
  if (await p.$('[data-act=alert][data-v=on]')) { await tapEl(p, '[data-act=alert][data-v=on]'); ok(/켰/.test(await toast(p)), 'alert on: no toast'); }
  await p.evaluate(() => document.querySelectorAll('#app details').forEach(d => d.open = true)); await sleep(p, 150);
  if (await p.$('[data-act=alertreset]')) { await tapEl(p, '[data-act=alertreset]'); ok(/다시/.test(await toast(p)), 'alert reset: no toast'); }
  await p.evaluate(() => document.querySelectorAll('#app details').forEach(d => d.open = true)); await sleep(p, 150);
  const presets = await p.evaluate(() => [...document.querySelectorAll('[data-act=preset]')].map(x => x.dataset.v));
  for (let i = 0; i < presets.length; i++) { await tapEl(p, '[data-act=preset]', i); ok(await p.evaluate(i => document.querySelectorAll('[data-act=preset]')[i].getAttribute('aria-pressed') === 'true', i), 'preset not pressed ' + presets[i]); }
  if (await p.$('[data-act=copylink]')) { await tapEl(p, '[data-act=copylink]'); ok(/복사/.test(await toast(p)) || await p.$('.hinturl'), 'copylink: no feedback'); }
  if (await p.$('[data-act=copy]')) { await tapEl(p, '[data-act=copy]'); ok(/복사|요약문/.test(await toast(p)), 'copy summary: no feedback', { t: await toast(p) }); }
  // 계산기
  cur = 'info calculator';
  await p.evaluate(() => document.querySelectorAll('#app details').forEach(d => d.open = true)); await sleep(p, 150);
  const fill = async (k, v) => { const e = await p.$('#cf-' + k); await e.scrollIntoViewIfNeeded(); await e.tap(); await e.fill(''); await e.type(v, { delay: 5 }); await sleep(p, 150); };
  await tapEl(p, '[data-act=calcclear]');
  await fill('p', '1억5천만'); await p.keyboard.press('Tab'); await sleep(p, 150);
  ok(await p.evaluate(() => document.getElementById('cf-p').value) === '150,000,000', 'calculator cannot read 1억5천만');
  await fill('p', '1000만'); await fill('r', '7'); await fill('n', '10');
  // 1.62: 시뮬레이션은 입력이 0.5초 멈춘 뒤 한 번만 계산한다. 그 사이엔 '계산 중' 줄(.simwait)
  ok((await p.locator('.simwait').count()) === 2, 'simulation should wait while typing');
  await sleep(p, 2500);
  let f = await p.evaluate(() => document.getElementById('cf-f').value);
  let out = await p.evaluate(() => document.getElementById('calcout').innerText);
  ok(/1,9|19,6|1,96/.test(f) || f.replace(/,/g, '') > 15000000, 'calculator did not fill final amount', { f });
  ok(out.length > 10, 'calculator output empty', { out });
  ok(await p.evaluate(() => document.querySelector('.cf[data-k=f]').classList.contains('auto')), 'auto-filled field not marked');
  const cmp = await p.evaluate(() => document.getElementById('calccmp').innerText);
  ok(/QQQ|SPY/.test(cmp), 'QQQ/SPY comparison empty', { cmp: cmp.slice(0, 80) });
  ok((await p.locator('.simrow').count()) === 2, 'simulation rows missing');
  ok(/물가 뺀 값/.test(cmp) && /20,000번/.test(cmp) && /가운데 값/.test(cmp) && !/P10|P25|명목|실질/.test(cmp), 'new simulation summary missing or jargon', { cmp: cmp.slice(0, 300) });
  ok((await p.locator('.simwait').count()) === 0, 'simulation still waiting');
  const sim0 = await p.locator('.simrow').allTextContents();
  await p.locator('#cf-inflation').fill('3'); await sleep(p, 2500);
  const sim1 = await p.locator('.simrow').allTextContents();
  ok(JSON.stringify(sim0) !== JSON.stringify(sim1), 'inflation did not update simulation');
  ok(await p.locator('#cf-f').inputValue() === f, 'inflation changed nominal manual calculation');
  await p.locator('#cf-inflation').fill('21'); await sleep(p, 150);
  ok(/0~20/.test(await p.locator('#cf-inflation-note').innerText()), 'invalid inflation not flagged');
  ok(JSON.stringify(await p.locator('.simrow').allTextContents()) === JSON.stringify(sim1), 'invalid inflation overwrote valid calculation');
  await p.locator('#cf-inflation').fill('2'); await sleep(p, 300);
  ok(JSON.stringify(await p.locator('.simrow').allTextContents()) === JSON.stringify(sim0), 'fixed seed repeat did not reproduce');
  ok(/펼치면/.test(await p.locator('.simdetail').first().textContent()), 'detail should be computed only when opened');
  await p.locator('.simdetail summary').first().tap(); await sleep(p, 3000);
  const dt = await p.locator('.simdetail').first().innerText();
  ok(/실제 상장 자료/.test(dt) && /상장 전 복원 자료/.test(dt) && /실제\+복원 혼합 자료/.test(dt), 'simulation pools missing');
  ok(/12개월/.test(dt) && /36개월/.test(dt) && /60개월/.test(dt) && /국면별/.test(dt) && /위기 시작/.test(dt), 'simulation methods missing');
  await p.locator('.simdetail summary').first().tap(); await sleep(p, 150);
  await fill('n', '20');
  const f2 = await p.evaluate(() => document.getElementById('cf-f').value);
  ok(f2 !== f && f2.replace(/,/g, '') > f.replace(/,/g, ''), 'changing years did not update final amount', { f, f2 });
  await tapEl(p, '[data-act=calctax][data-v=off]');
  const f3 = await p.evaluate(() => document.getElementById('cf-f').value);
  ok(f3.replace(/,/g, '') > f2.replace(/,/g, ''), 'tax off did not raise final amount', { f2, f3 });
  await tapEl(p, '[data-act=calctax][data-v=on]');
  // 자동 칸을 한 글자씩 다 지우면 비어 있어야 한다(2026-12-15 Hee: 지우면 답이 다시 생기던 버그)
  { const e = await p.$('#cf-f'); await e.scrollIntoViewIfNeeded(); await e.tap(); await p.keyboard.press('End');
    const len = (await e.inputValue()).length; for (let i = 0; i < len; i++) await p.keyboard.press('Backspace'); await sleep(p, 200); }
  ok(await p.evaluate(() => document.getElementById('cf-f').value) === '', 'cleared auto field was filled again', { v: await p.evaluate(() => document.getElementById('cf-f').value) });
  ok(/지웠습니다/.test(await p.evaluate(() => document.getElementById('calcout').innerText)), 'cleared auto field: no message');
  await fill('r', '8');
  ok((await p.evaluate(() => document.getElementById('cf-f').value)).replace(/,/g, '') > 20000000, 'editing another field did not recompute', { v: await p.evaluate(() => document.getElementById('cf-f').value) });
  // 기간을 자동으로 계산해도 가상 시뮬레이션 줄이 나와야 한다
  await tapEl(p, '[data-act=calcclear]');
  await fill('p', '1000만'); await fill('r', '7'); await fill('f', '3000만'); await sleep(p, 2500);
  const nAuto = await p.evaluate(() => document.getElementById('cf-n').value);
  ok(+nAuto > 10 && +nAuto < 25, 'calculator did not solve years', { nAuto });
  const cmpN = await p.evaluate(() => document.getElementById('calccmp').innerText);
  ok(/가상 시뮬레이션 \d+년/.test(cmpN) && /보수적인 수치/.test(cmpN) && !/기간을 넣거나/.test(cmpN), 'simulation row missing when years auto-filled', { cmp: cmpN.slice(0, 400) });
  // 다른 칸 자동 계산: 시작·최종·기간 → 수익률
  await tapEl(p, '[data-act=calcclear]');
  ok(await p.evaluate(() => ['p', 'r', 'n', 'f'].every(k => document.getElementById('cf-' + k).value === '')), 'clear did not empty fields');
  await fill('p', '1000만'); await fill('f', '2000만'); await fill('n', '10');
  const r = await p.evaluate(() => document.getElementById('cf-r').value);
  ok(r && +r > 6 && +r < 9, 'calculator did not solve rate', { r });
  await fill('n', 'abc');
  ok((await p.evaluate(() => document.getElementById('cfn-n').innerText)).length > 0, 'bad input: no message');
  // 금액 칸 쉼표
  await tapEl(p, '[data-act=calcclear]');
  await fill('p', '5000000'); await p.evaluate(() => document.getElementById('cf-r').focus()); await sleep(p, 150);
  ok(await p.evaluate(() => document.getElementById('cf-p').value) === '5,000,000', 'amount not reformatted with commas', { v: await p.evaluate(() => document.getElementById('cf-p').value) });
  // 새로 고침 뒤에도 남는지
  await p.reload({ waitUntil: 'networkidle' }); await sleep(p, 400);
  ok(await p.evaluate(() => document.getElementById('cf-p') && document.getElementById('cf-p').value) === '5,000,000', 'calculator value not kept after reload');
  // 모드 전환(정보 탭 버튼)
  cur = 'mode';
  await p.evaluate(() => document.querySelectorAll('#app details').forEach(d => d.open = true)); await sleep(p, 150);
  if (await p.$('#app [data-act=mode][data-v=simple]')) { await tapEl(p, '#app [data-act=mode][data-v=simple]'); ok(await p.evaluate(() => document.body.classList.contains('simple')), 'info mode button did not switch to simple'); }
  await tapEl(p, 'header [data-mode=detail]');
  ok(await p.evaluate(() => !document.body.classList.contains('simple') && document.querySelector('header [data-mode=detail]').getAttribute('aria-pressed') === 'true'), 'header detail button did not switch');
  await tapEl(p, 'header [data-mode=simple]');
  ok(await p.evaluate(() => document.body.classList.contains('simple') && document.querySelector('header [data-mode=simple]').getAttribute('aria-pressed') === 'true'), 'header simple button did not switch');
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
  const sTxt = await p.evaluate(() => document.querySelector('#app').innerText);
  ok(/그래서 지금은/.test(sTxt), 'simple home not shown after switching', { t: sTxt.slice(0, 60) });
  // 심플 홈의 링크·버튼 전부
  cur = 'simple home';
  const sl = await p.evaluate(() => [...document.querySelectorAll('#app a[href^="#/"], #app [data-act]')].filter(a => a.checkVisibility()).map(a => a.getAttribute('href') || ('act:' + a.dataset.act + ':' + (a.dataset.v || ''))));
  for (let i = 0; i < sl.length; i++) {
    await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 250);
    await p.evaluate(() => { localStorage.setItem('gv_mode', 'simple'); });
    const els = []; for (const e of await p.$$('#app a[href^="#/"], #app [data-act]')) if (await e.isVisible() && await e.evaluate((a, w) => (a.getAttribute('href') || ('act:' + a.dataset.act + ':' + (a.dataset.v || ''))) === w, sl[i])) els.push(e);
    if (!els.length) { notes.push({ where: cur, msg: 'simple item gone', want: sl[i] }); continue; }
    els[i] = els[0];
    await els[i].scrollIntoViewIfNeeded(); try { await els[i].tap({ timeout: 4000 }); } catch (er) { bad('simple tap failed ' + sl[i]); continue; } await sleep(p, 450);
    const h = await p.evaluate(() => location.hash);
    if (sl[i].startsWith('#')) ok(h === sl[i] || sl[i] === '#/', 'simple link did not navigate ' + sl[i], { h });
    if (sl[i].startsWith('act:godetail')) ok(await p.evaluate(() => !document.body.classList.contains('simple')), 'godetail did not switch to detail');
    if (sl[i].startsWith('act:godetail') || sl[i].startsWith('act:mode')) { await p.evaluate(() => { localStorage.setItem('gv_mode', 'simple'); }); await p.reload({ waitUntil: 'networkidle' }); }
  }
  // 읽어 주기
  cur = 'speak';
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 300);
  await tapEl(p, '#speak'); await sleep(p, 1200);
  const spoken = await p.evaluate(() => window.__spoken.join(' '));
  ok(spoken.length > 50, 'speak: nothing spoken', { spoken: spoken.slice(0, 80) });
  ok(await p.evaluate(() => document.getElementById('speak').getAttribute('aria-pressed')) === 'true', 'speak button not pressed while speaking');
  await tapEl(p, '#speak'); await sleep(p, 300);
  ok(await p.evaluate(() => document.getElementById('speak').getAttribute('aria-pressed')) === 'false', 'speak button did not stop');
  // 새로 고침
  cur = 'refresh';
  await tapEl(p, '#refresh'); await sleep(p, 900);
  ok(/새로/.test(await toast(p)), 'refresh: no toast', { t: await toast(p) });
  ok((await p.evaluate(() => document.querySelector('#app').innerText.length)) > 100, 'refresh emptied the page');
  // 모든 화면의 접기 칸(심플/자세히) 눌러 보기 + 바깥 링크
  await ctx.close();
  ctx = await mk('detail'); p = await ctx.newPage(); watch(p);
  const routes = ['#/', '#/news', '#/info', '#/econ', '#/econ/intl', '#/econ/co', '#/market'];
  for (const g of [...new Set(tk.tickers.map(t => t.group))]) routes.push('#/g/' + encodeURIComponent(g));
  for (const r of routes) {
    cur = 'fold ' + decodeURIComponent(r);
    await p.goto(base + 'index.html' + r, { waitUntil: 'networkidle' }); await sleep(p, 350);
    const n = await p.evaluate(() => document.querySelectorAll('#app details > summary').length);
    for (let i = 0; i < n; i++) {
      const vis = await p.evaluate(i => document.querySelectorAll('#app details > summary')[i].checkVisibility(), i);
      if (!vis) continue;
      const s0 = await p.evaluate(i => document.querySelectorAll('#app details > summary')[i].parentNode.open, i);
      const e = (await p.$$('#app details > summary'))[i]; await e.scrollIntoViewIfNeeded(); await e.tap(); await sleep(p, 80);
      const s1 = await p.evaluate(i => document.querySelectorAll('#app details > summary')[i].parentNode.open, i);
      ok(s1 === !s0, 'summary tap did not toggle', { i });
    }
    const ext = await p.evaluate(() => [...document.querySelectorAll('#app a[href^="http"]')].filter(a => !/\.apk$/.test(a.href) && (a.target !== '_blank' || !/noopener/.test(a.rel))).map(a => a.href).slice(0, 5));
    ok(!ext.length, 'external link opens in the app tab (no target=_blank/noopener)', ext);
    const dead = await p.evaluate(() => [...document.querySelectorAll('#app a')].filter(a => !a.getAttribute('href') || a.getAttribute('href') === '#').map(a => a.outerHTML.slice(0, 80)).slice(0, 5));
    ok(!dead.length, 'links without a target', dead);
  }
  // 그룹 화면 링크
  for (const g of [...new Set(tk.tickers.map(t => t.group))]) {
    cur = 'group ' + g;
    await p.goto(base + 'index.html#/g/' + encodeURIComponent(g), { waitUntil: 'networkidle' }); await sleep(p, 300);
    const ls = await p.evaluate(() => [...document.querySelectorAll('#app a[href^="#/t/"]')].map(a => a.getAttribute('href')));
    ok(ls.length > 0, 'group page has no ticker links');
    if (ls.length) { await tapEl(p, '#app a[href^="#/t/"]'); ok(await p.evaluate(() => location.hash) === ls[0], 'group link did not navigate'); await p.goBack(); await sleep(p, 300); }
  }
  // 종목 화면 → 분기급/대단위급 전환 뒤 뒤로 가기, 다른 종목으로 가도 대단위급 유지?
  cur = 'frame + back';
  await p.goto(base + 'index.html#/t/SOXL', { waitUntil: 'networkidle' }); await sleep(p, 300);
  await tapEl(p, 'button[data-act=frame][data-v=big]');
  const bigTxt = await p.evaluate(() => document.querySelector('#app').innerText.slice(0, 2000));
  ok(/대단위급/.test(bigTxt), 'big frame text missing');
  await p.goto(base + 'index.html#/t/VOO', { waitUntil: 'networkidle' }); await sleep(p, 300);
  notes.push({ where: cur, msg: 'frame after moving to another ticker: ' + await p.evaluate(() => [...document.querySelectorAll('button[data-act=frame]')].filter(x => x.getAttribute('aria-pressed') === 'true').map(x => x.textContent).join(',')) });
  // 잠금 화면(코드 틀림·빈칸)
  await ctx.close();
  cur = 'lock';
  ctx = await b.newContext({ viewport: { width: 412, height: 860 }, isMobile: true, hasTouch: true, serviceWorkers: 'block' });
  const real = fs.readFileSync(require('path').join(__dirname, '../../site/access.json'), 'utf8');
  await ctx.route('**/access.json*', r => r.fulfill({ status: 200, contentType: 'application/json', body: real }));
  p = await ctx.newPage(); watch(p);
  await p.goto(base + 'index.html#/', { waitUntil: 'networkidle' }); await sleep(p, 500);
  const locked = await p.$('#lockform');
  if (ok(!!locked, 'lock screen not shown with real access.json')) {
    await tapEl(p, '#lockform button[type=submit], #lockform button');
    const m1 = await p.evaluate(() => document.querySelector('#app').innerText);
    ok(/넣어|입력/.test(m1), 'empty code: no message', { m1: m1.slice(0, 120) });
    await p.fill('#lockcode', 'WRONG123'); await tapEl(p, '#lockform button[type=submit], #lockform button'); await sleep(p, 1500);
    const m2 = await p.evaluate(() => document.querySelector('#app').innerText);
    ok(/맞지|틀|다시/.test(m2), 'wrong code: no message', { m2: m2.slice(0, 160) });
    ok(!(await p.isVisible('nav.tabs')) && !(await p.isVisible('#speak')), 'tabs/speaker visible on lock screen');
    await p.evaluate(() => { location.hash = '#/market'; }); await sleep(p, 400);
    ok(!!(await p.$('#lockform')), 'changing the address bypasses the lock screen');
  }
  await ctx.close();
  fs.writeFileSync(OUT, JSON.stringify({ stats, fails, notes }, null, 1));
  console.log('DONE', JSON.stringify(stats), 'fails', fails.length, 'notes', notes.length);
  await b.close();
})().catch(e => { console.error('CRASH', cur, e); fs.writeFileSync(OUT, JSON.stringify({ stats, fails, notes, crash: String(e) }, null, 1)); process.exit(1); });
