// node interact.js <out.json> [routeFilterRegex]
// 휴대폰 크기 + 터치로 모든 차트·버튼을 실제로 눌러 보고, 상태가 바뀌었는지 확인한다.
const { chromium } = require('playwright');
const fs = require('fs');
const base = process.env.BASE || 'http://localhost:8765/';
const OUT = process.argv[2] || '/tmp/interact.json';
const FILT = process.argv[3] ? new RegExp(process.argv[3]) : null;
const fails = [], notes = [], stats = { charts: 0, checks: 0 };
let cur = '';
function bad(msg, extra) { fails.push({ where: cur, msg, extra }); console.log('FAIL', cur, msg, extra ? JSON.stringify(extra).slice(0, 300) : ''); }
function ok(cond, msg, extra) { stats.checks++; if (!cond) bad(msg, extra); return cond; }
function pd(s) { // '25.12.11' | '25.12' -> ms
  const m = /^(\d{2}|\d{4})\.(\d{2})(?:\.(\d{2}))?$/.exec(s.trim()); if (!m) return NaN;
  const y = m[1].length === 4 ? +m[1] : 2000 + +m[1]; return Date.UTC(y, +m[2] - 1, m[3] ? +m[3] : 15);
}
(async () => {
  const j = async (n) => (await fetch(base + 'data/' + n)).json();
  const tk = await j('tickers.json'), outlook = await j('outlook.json'), market = await j('market.json');
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 412, height: 860 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true, serviceWorkers: 'block', locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
  await ctx.addInitScript(() => {
    try { if (!sessionStorage.getItem('_init')) { localStorage.setItem('gv_mode', 'detail'); sessionStorage.setItem('_init', '1'); } } catch (e) {}
    window.__spoken = [];
  });
  const p = await ctx.newPage();
  p.on('pageerror', e => bad('PAGEERROR ' + e.message));
  p.on('console', m => { if (m.type() === 'error' && !/Service Worker|status of 404/.test(m.text())) bad('console ' + m.text().slice(0, 200)); });
  const cdp = await ctx.newCDPSession(p);
  const T = async (type, pts) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map(q => ({ x: q[0], y: q[1], id: q[2] })) });
  const sleep = ms => p.waitForTimeout(ms);
  let tid = 10;
  async function drag(x0, y0, x1, y1, steps = 8) {
    const id = ++tid;
    await T('touchStart', [[x0, y0, id]]); await sleep(20);
    for (let i = 1; i <= steps; i++) { await T('touchMove', [[x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps, id]]); await sleep(16); }
    await T('touchEnd', []); await sleep(90);
  }
  async function tap(x, y) { const id = ++tid; await T('touchStart', [[x, y, id]]); await sleep(40); await T('touchEnd', []); }
  async function pinch(xa, xb, y, xa2, xb2, outY) { // finger A xa->xa2 (and optional y offset to leave the chart), finger B xb->xb2
    const a = ++tid, c = ++tid;
    await T('touchStart', [[xa, y, a]]); await sleep(25);
    await T('touchStart', [[xa, y, a], [xb, y, c]]); await sleep(25);
    for (let i = 1; i <= 8; i++) { await T('touchMove', [[xa + (xa2 - xa) * i / 8, y + (outY || 0) * i / 8, a], [xb + (xb2 - xb) * i / 8, y, c]]); await sleep(18); }
    await T('touchEnd', [[xb2, y, c]]); await sleep(25); await T('touchEnd', []); await sleep(120);
  }
  async function st(id) {
    return p.evaluate(id => {
      const r = document.getElementById(id); if (!r) return null;
      const svg = r.querySelector('svg'), rc = svg.getBoundingClientRect();
      const rng = (r.querySelector('.icrng') || {}).textContent || '';
      const btns = [...r.querySelectorAll('[data-act=icper]')];
      const ic = window.__ics && window.__ics[id];
      return { dom: ic ? ic.dom.slice() : null, rng, per: btns.filter(x => x.getAttribute('aria-pressed') === 'true').map(x => x.textContent).join(','), pers: btns.map(x => x.textContent),
        reset: r.querySelector('.icreset') ? !r.querySelector('.icreset').hidden : false, tip: !r.querySelector('.ictip').hidden,
        box: { x: rc.left, y: rc.top, w: rc.width, h: rc.height }, sy: window.scrollY, vh: window.innerHeight, paths: svg.querySelectorAll('path.ln').length };
    }, id);
  }
  // 보이는 기간: 점검용 훅이 있으면 차트가 실제로 쓰는 범위(dom), 없으면 아래 글의 날짜
  const span = s => { if (s.dom) return s.dom[1] - s.dom[0]; const m = s.rng.split('~'); return m.length === 2 ? pd(m[1]) - pd(m[0]) : NaN; };
  const ends = s => { if (s.dom) return s.dom; const m = s.rng.split('~'); return m.length === 2 ? [pd(m[0]), pd(m[1])] : [NaN, NaN]; };
  async function show(id) { await p.evaluate(id => document.getElementById(id).scrollIntoView({ block: 'center' }), id); await sleep(120); return st(id); }
  async function tapSel(sel) { const e = await p.$(sel); if (!e) { bad('missing ' + sel); return false; } if (!(await e.isVisible())) { bad('not visible ' + sel); return false; } await e.scrollIntoViewIfNeeded(); await e.tap({ timeout: 4000 }); await sleep(130); return true; }
  async function testChart(id, light) {
    stats.charts++;
    let s = await show(id);
    if (!s || s.box.h < 20 || s.box.w < 100) { bad('chart not visible/sized', s && s.box); return; }
    const label = id + ' ' + (s.pers.join('/') || '-');
    if (/(^|\s)\d{4}\./.test(s.rng) === false && /^\d{2}\./.test(s.rng) && /[6-9]\d\.\d{2}/.test(s.rng.split('~')[0])) notes.push({ where: cur, label, msg: 'two-digit year may be 1900s: ' + s.rng });
    const per0 = s.per;
    const byPer = {};
    // 1) 기간 버튼: 누를 때마다 눌린 표시와 보이는 기간이 바뀌어야 한다
    const order = s.pers.slice().reverse().concat(s.pers);
    let prev = s;
    for (const L of order) {
      await tapSel('#' + id + ' [data-act=icper]:text-is("' + L + '")');
      const q = await st(id);
      ok(q.per === L, 'period button not pressed: ' + L, { label, got: q.per });
      if (L !== prev.per && byPer[L] == null && byPer[prev.per] != null) {
        // 서로 다른 기간이면 보이는 범위가 달라야 한다 (짧은 자료에서 같은 범위가 되는 경우는 따로 적음)
        if (q.rng === prev.rng) notes.push({ where: cur, label, msg: 'period ' + prev.per + '->' + L + ' same range ' + q.rng });
      }
      ok(!q.reset, 'reset button shown right after period tap ' + L, { label });
      byPer[L] = q.rng; prev = q;
    }
    if (!s.pers.length) byPer[''] = s.rng;
    for (const L of s.pers) ok(byPer[L] === undefined || byPer[L] === byPer[L], 'x');
    const longest = s.pers.length ? s.pers[s.pers.length - 1] : '';
    if (s.pers.length) await tapSel('#' + id + ' [data-act=icper]:text-is("' + longest + '")');
    s = await show(id);
    const B = s.box, cy = B.y + B.h * 0.5, cx = B.x + B.w * 0.55;
    // 2) 두 손가락 벌리기 → 기간이 줄어야 한다
    const sp0 = span(s);
    await pinch(cx - 30, cx + 30, cy, cx - 110, cx + 110);
    let z = await st(id);
    ok(span(z) < sp0 * 0.8, 'pinch-out did not zoom in', { label, before: s.rng, after: z.rng });
    ok(z.reset, 'reset button hidden after zoom', { label });
    // 3) 확대한 뒤 한 손가락으로 오른쪽으로 밀기 → 더 앞 날짜로 이동, 기간 길이는 그대로
    const spz = span(z), ez = ends(z);
    await drag(cx - 70, cy, cx + 70, cy);
    let m1 = await st(id);
    const e1 = ends(m1);
    ok(e1[1] < ez[1] && Math.abs(span(m1) - spz) <= Math.max(spz * 0.12, 3 * 864e5), 'drag right after zoom did not pan to earlier dates (same span)', { label, before: z.rng, after: m1.rng, d0: z.dom, d1: m1.dom });
    await drag(cx + 70, cy, cx - 70, cy);
    let m2 = await st(id);
    ok(ends(m2)[1] > e1[1] && Math.abs(span(m2) - spz) <= Math.max(spz * 0.12, 3 * 864e5), 'drag left did not pan to later dates (same span)', { label, before: m1.rng, after: m2.rng });
    // 4) 두 손가락 모으기 → 기간이 늘어야 한다
    await pinch(cx - 110, cx + 110, cy, cx - 30, cx + 30);
    let z2 = await st(id);
    ok(span(z2) > span(m2) * 1.2, 'pinch-in did not zoom out', { label, before: m2.rng, after: z2.rng });
    if (!light) {
      // 5) 확대 중 한 손가락이 차트 밖에서 떨어진 뒤 → 한 손가락 밀기는 이동이어야 한다(확대가 아니라)
      await tapSel('#' + id + ' [data-act=icper]:text-is("' + longest + '")');
      s = await show(id);
      const cands = await p.evaluate(id => { const svg = document.getElementById(id).querySelector('svg'); const r = svg.getBoundingClientRect(); const out = [];
        for (let fx = 0.95; fx > 0.5; fx -= 0.03) for (let fy = 0.2; fy < 0.9; fy += 0.05) { const x = r.left + r.width * fx, y = r.top + r.height * fy; const e = document.elementFromPoint(x, y); if (e && e !== svg && svg.contains(e)) out.push([x, y, e.tagName + '.' + (e.getAttribute('class') || '')]); }
        return out.slice(0, 1); }, id);
      const fa = cands[0] || [s.box.x + s.box.w * 0.8, s.box.y + s.box.h * 0.5, 'svg'];
      await pinch(fa[0], s.box.x + s.box.w * 0.3, fa[1], fa[0] + 20, s.box.x + s.box.w * 0.1, s.box.h + 120);
      let k1 = await st(id);
      await drag(cx - 60, cy, cx + 60, cy);
      let k2 = await st(id);
      if (span(k1) < (span(s) || 1e15) * 0.95) ok(Math.abs(span(k2) - span(k1)) <= Math.max(span(k1) * 0.12, 3 * 864e5), 'after a pinch where a finger left the chart, one-finger drag changed the zoom', { label, start: fa[2], afterPinch: k1.rng, afterDrag: k2.rng });
      else notes.push({ where: cur, label, msg: 'stale test pinch did not zoom', k1: k1.rng });
      // 6) 확대·이동한 뒤 기간 버튼 → 그 기간으로 돌아가야 한다
      for (const L of s.pers.slice(0, 2)) {
        await tapSel('#' + id + ' [data-act=icper]:text-is("' + L + '")');
        const q = await st(id);
        ok(q.rng === byPer[L] && q.per === L, 'period button after zoom/pan did not restore period ' + L, { label, want: byPer[L], got: q.rng });
      }
      // 7) 이동한 뒤 ↺ 원래대로
      s = await show(id);
      await pinch(cx - 30, cx + 30, cy, cx - 100, cx + 100);
      await drag(cx - 60, cy, cx + 60, cy);
      let r1 = await st(id);
      if (ok(r1.reset, 'reset button not shown after zoom+pan', { label, rng: r1.rng })) {
        await tapSel('#' + id + ' .icreset');
        let r2 = await st(id);
        ok(!r2.reset && r2.rng === byPer[r2.per], 'reset button did not restore', { label, want: byPer[r2.per], got: r2.rng });
      }
      // 8) 두 번 누르기 → 원래대로
      await pinch(cx - 30, cx + 30, cy, cx - 100, cx + 100);
      await tap(cx, cy); await sleep(60); await tap(cx, cy); await sleep(150);
      let d2 = await st(id);
      ok(!d2.reset && d2.rng === byPer[d2.per], 'double tap did not reset', { label, got: d2.rng, want: byPer[d2.per] });
      // 9) 한 번 누르기 → 값 상자, 차트 밖 누르기 → 닫힘
      await sleep(400);
      await tap(cx, cy); await sleep(150);
      let t1 = await st(id);
      ok(t1.tip, 'tap did not show value box', { label });
      await tap(5, 70); await sleep(120);
      let t2 = await st(id);
      ok(!t2.tip, 'tap outside did not close value box', { label });
      // 10) 세로로 밀기 → 화면이 스크롤, 차트 기간은 그대로
      const before = await st(id);
      await drag(cx, cy - 60, cx + 4, cy + 90, 10); await sleep(250);
      const after = await st(id);
      ok(after.rng === before.rng, 'vertical swipe changed the chart range', { label, before: before.rng, after: after.rng });
      if (after.sy === before.sy) notes.push({ where: cur, label, msg: 'vertical swipe did not scroll (sy ' + before.sy + ')' });
      // 11) 누른 채 옆으로(스크럽): 값 상자가 따라와야 한다
      if (s.pers.length) await tapSel('#' + id + ' [data-act=icper]:text-is("' + s.pers[0] + '")');
      const s3 = await show(id); const scx = s3.box.x + s3.box.w * 0.55, scy = s3.box.y + s3.box.h * 0.5;
      const sid = ++tid;
      await T('touchStart', [[scx - 50, scy, sid]]); await sleep(350);
      const tipA = await p.evaluate(id => document.querySelector('#' + id + ' .ictip').textContent, id);
      for (let i = 1; i <= 6; i++) { await T('touchMove', [[scx - 50 + i * 15, scy, sid]]); await sleep(16); }
      const tipB = await p.evaluate(id => document.querySelector('#' + id + ' .ictip').textContent, id);
      const rngS = await st(id);
      await T('touchEnd', []); await sleep(100);
      ok(tipA && tipB && tipA !== tipB, 'long-press scrub did not move the value box', { label, tipA: tipA.slice(0, 30), tipB: tipB.slice(0, 30) });
      ok(rngS.rng === byPer[s.pers[0]] || !s.pers.length, 'long-press scrub moved the chart', { label, got: rngS.rng });
    }
    // 원래 기간으로 돌려 둠
    if (per0) await tapSel('#' + id + ' [data-act=icper]:text-is("' + per0 + '")');
  }
  async function chartsHere(light) {
    const ids = await p.evaluate(() => [...document.querySelectorAll('.ic')].filter(e => e.checkVisibility()).map(e => e.id));
    for (const id of ids) { try { await testChart(id, light); } catch (e) { bad('test crashed: ' + String(e).slice(0, 150), { id }); } }
    // 여러 선 차트: 이름 버튼
    const ms = await p.evaluate(() => [...document.querySelectorAll('.icmulti')].map(e => e.id));
    for (const id of ms) {
      const n = await p.evaluate(id => document.querySelectorAll('#' + id + ' [data-act=icser]').length, id);
      for (let i = 0; i < n; i++) {
        const sel = '#' + id + ' [data-act=icser] >> nth=' + i;
        const e = await p.$(sel); await e.scrollIntoViewIfNeeded(); await e.tap(); await sleep(100);
        const pr = await p.evaluate(([id, i]) => [...document.querySelectorAll('#' + id + ' [data-act=icser]')].map(x => x.getAttribute('aria-pressed')), [id, i]);
        ok(pr[i] === 'true' && pr.filter(x => x === 'true').length === 1, 'legend button not pressed', { id, i, pr });
        const dims = await p.evaluate(id => document.querySelectorAll('#' + id + ' path.ln.dim').length, id);
        ok(i === 0 ? dims === 0 : dims === n - 2, 'legend did not dim other lines', { id, i, dims });
      }
      await p.$('#' + id + ' [data-act=icser] >> nth=0').then(e => e.tap());
    }
  }
  async function go(r) { cur = decodeURIComponent(r); console.log('ROUTE', cur); await p.goto(base + 'index.html' + r, { waitUntil: 'networkidle' }); await sleep(350); }
  async function toggles(act) {
    const n = await p.evaluate(a => document.querySelectorAll('#app [data-act=' + a + ']').length, act);
    for (let i = 0; i < n; i++) {
      const sel = '#app [data-act=' + act + '] >> nth=' + i;
      const e = await p.$(sel); await e.scrollIntoViewIfNeeded(); await e.tap(); await sleep(200);
      const info = await p.evaluate(([a, i]) => { const b = document.querySelectorAll('#app [data-act=' + a + ']')[i]; const k = b.dataset.k;
        const box = document.getElementById((a === 'eitem' ? 'ec-' : a === 'mtrend' ? 'mc-' : 'cc-') + k);
        return { k, exp: b.getAttribute('aria-expanded'), hidden: box ? box.hidden : null, ic: box ? [...box.querySelectorAll('.ic')].map(x => x.id) : [], txt: box ? box.innerText.slice(0, 60) : '' }; }, [act, i]);
      ok(info.exp === 'true' && info.hidden === false, act + ' did not open', info);
      if (!info.ic.length) notes.push({ where: cur, msg: act + ' ' + info.k + ' opened without chart: ' + info.txt });
      for (const id of info.ic) { try { await testChart(id, act === 'cotrend'); } catch (e) { bad('test crashed: ' + String(e).slice(0, 150), { id }); } }
      // 대체 자료 버튼(malt)
      if (act === 'mtrend') {
        const alts = await p.evaluate(k => [...document.querySelectorAll('#mc-' + k + ' [data-act=malt]')].map(x => x.dataset.v), info.k);
        for (const v of alts) { await tapSel('#mc-' + info.k + ' [data-act=malt][data-v="' + v + '"]'); const ics = await p.evaluate(k => document.querySelectorAll('#mc-' + k + ' .ic').length, info.k); ok(ics > 0, 'malt left no chart', { k: info.k, v }); }
      }
      const e2 = await p.$(sel); await e2.scrollIntoViewIfNeeded(); await e2.tap(); await sleep(150);
      const closed = await p.evaluate(([a, i]) => { const b = document.querySelectorAll('#app [data-act=' + a + ']')[i]; return b.getAttribute('aria-expanded'); }, [act, i]);
      ok(closed === 'false', act + ' did not close', { i });
    }
  }
  async function summaries() {
    const n = await p.evaluate(() => document.querySelectorAll('#app details > summary').length);
    for (let i = 0; i < n; i++) {
      const s0 = await p.evaluate(i => { const s = document.querySelectorAll('#app details > summary')[i]; return s.checkVisibility() ? s.parentNode.open : null; }, i);
      if (s0 === null) continue;
      const e = await p.$('#app details > summary >> nth=' + i); await e.scrollIntoViewIfNeeded(); await e.tap(); await sleep(80);
      const s1 = await p.evaluate(i => document.querySelectorAll('#app details > summary')[i].parentNode.open, i);
      ok(s1 === !s0, 'details summary tap did not toggle', { i, s0, s1 });
      if (s0) { const e2 = await p.$('#app details > summary >> nth=' + i); await e2.scrollIntoViewIfNeeded(); await e2.tap(); await sleep(60); }
    }
    // 펼친 칸 안의 차트도 폭에 맞게 그려졌는지
    const z = await p.evaluate(() => [...document.querySelectorAll('.ic')].filter(e => e.checkVisibility()).map(e => { const s = e.querySelector('svg'); return [e.id, Math.round(s.getBoundingClientRect().width), Math.round(e.querySelector('.icplot').clientWidth)]; }).filter(a => Math.abs(a[1] - a[2]) > 3));
    ok(!z.length, 'chart width does not match its box after opening', z);
  }
  const tickers = tk.tickers.map(t => t.ticker);
  const want = r => !FILT || FILT.test(decodeURIComponent(r));
  // 티커 화면: 분기급/대단위급 × 차트
  for (const t of tickers) {
    const r = '#/t/' + t; if (!want(r)) continue;
    await go(r);
    await chartsHere(false);
    await summaries();
    await chartsHere(true);
    for (const a of ['goto', 'topos', 'toscore']) {
      const n = await p.evaluate(a => document.querySelectorAll('#app [data-act=' + a + ']').length, a);
      for (let i = 0; i < n; i++) {
        await p.evaluate(() => window.scrollTo(0, 0)); await sleep(60);
        const e = await p.$('#app [data-act=' + a + '] >> nth=' + i); if (!(await e.isVisible())) { notes.push({ where: cur, msg: a + ' ' + i + ' not visible' }); continue; } await e.scrollIntoViewIfNeeded(); const y0 = await p.evaluate(() => scrollY); try { await e.tap({ timeout: 4000 }); } catch (er) { bad(a + ' button could not be tapped: ' + String(er).split('\n').filter(l => /intercepts/.test(l))[0]); continue; } await sleep(500);
        const y1 = await p.evaluate(() => scrollY); ok(y1 !== y0, a + ' button did not scroll', { i, y0, y1 });
      }
    }
    const big = await p.$('button[data-act=frame][data-v=big]');
    if (big) {
      cur = r + ' [대단위급]';
      await big.scrollIntoViewIfNeeded(); await big.tap(); await sleep(300);
      ok(await p.evaluate(() => document.querySelector('button[data-act=frame][data-v=big]').getAttribute('aria-pressed') === 'true'), 'frame button not pressed');
      await chartsHere(false);
      const q = await p.$('button[data-act=frame]:not([data-v=big])'); await q.scrollIntoViewIfNeeded(); await q.tap(); await sleep(300);
      ok(await p.evaluate(() => document.querySelector('button[data-act=frame]:not([data-v=big])').getAttribute('aria-pressed') === 'true'), 'frame back button not pressed');
      await chartsHere(true);
    }
  }
  for (const it of outlook.items) { const r = '#/outlook/' + it.id; if (!want(r)) continue; await go(r); await summaries(); await chartsHere(false); }
  if (want('#/market')) { await go('#/market'); await summaries(); await toggles('mtrend'); }
  for (const c of market.cards) { const r = '#/market/' + c.id; if (!want(r)) continue; await go(r); await chartsHere(false); }
  if (want('#/econ')) { await go('#/econ'); await summaries(); await toggles('eitem'); }
  if (want('#/econ/intl')) { await go('#/econ/intl'); await summaries(); await chartsHere(false); }
  if (want('#/econ/co')) { await go('#/econ/co'); await toggles('cotrend'); }
  fs.writeFileSync(OUT, JSON.stringify({ stats, fails, notes }, null, 1));
  console.log('DONE', JSON.stringify(stats), 'fails', fails.length, 'notes', notes.length);
  await b.close();
})().catch(e => { console.error('CRASH', cur, e); fs.writeFileSync(OUT, JSON.stringify({ stats, fails, notes, crash: String(e) }, null, 1)); process.exit(1); });
