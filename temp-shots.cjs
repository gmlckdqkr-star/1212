const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const b = await chromium.launch();
  const out = (n, buf) => { const s = buf.toString('base64'); console.log('@@BEGIN ' + n); for (let i = 0; i < s.length; i += 8000) console.log('@@' + s.slice(i, i + 8000)); console.log('@@END ' + n); };
  const edit = { nap(k, j) { if (k === 'tickers') j.tickers.forEach(t => { if (t.p_bottom_q >= 70 || t.p_bottom_q < 40) t.p_bottom_q = 58; }); if (k === 'outlook') j.items.forEach(i => { i.p = i.base; }); },
    care(k, j) { if (k === 'outlook') j.items.forEach(i => { if (i.id === 'surge') i.p = i.base; if (i.id === 'crash') i.p = i.base + 9; }); },
    wash(k, j) { if (k === 'meta') { j.next_due = '2026-12-20T00:00:00Z'; j.late_after = '2026-12-21T00:00:00Z'; } } };
  const shot = async (n, { dir = 'open', w = 360, h = 740, dark = false, hash = '#/', mode = 'detail', kind = null, wait = 6500, seq = 0, act = null, reduce = false, was = null } = {}) => {
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, colorScheme: dark ? 'dark' : 'light', locale: 'ko-KR', timezoneId: 'Asia/Seoul', serviceWorkers: 'block', reducedMotion: reduce ? 'reduce' : 'no-preference' });
    const p = await c.newPage(); const errs = [], kb = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'warning' || m.type() === 'error') errs.push(m.text().slice(0, 160)); });
    p.on('response', async r => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); if (/mio/.test(r.url())) kb.push(r.url().split('/').pop() + ':' + Math.round((+r.headers()['content-length'] || 0) / 1024)); });
    if (kind) await p.route('**/data/*.json*', async r => { const k = r.request().url().split('/').pop().split('.')[0]; const q = await r.fetch(); let j; try { j = await q.json(); } catch (e) { return r.fulfill({ response: q }); } edit[kind](k, j); r.fulfill({ response: q, json: j }); });
    await p.addInitScript(([m, w]) => { localStorage.setItem('gv_mode', m); if (w) localStorage.setItem('gv_mio', JSON.stringify(w)); window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({ type: 'layout-shift', buffered: true }); }, [mode, was]);
    await p.goto('http://127.0.0.1:8765/' + dir + '/index.html' + hash); await p.addStyleTag({ content: ':root{--font:"Noto Sans CJK KR",sans-serif!important}' });
    if (seq) { await p.waitForSelector('.miobox.on', { timeout: 15000 }); for (let i = 0; i < seq; i++) { const e = await p.$('.mioband,.lockmio'); out(n + '-' + i, await e.screenshot({ type: 'jpeg', quality: 70 })); await p.waitForTimeout(260); } }
    if (act) await act(p, n); await p.waitForTimeout(wait);
    const m = await p.evaluate(() => { const r = s => { const e = document.querySelector(s); if (!e || !e.getClientRects().length) return null; const x = e.getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom].map(v => Math.round(v)); }; const o = []; document.querySelectorAll('.miosay b,.miosay span').forEach(e => { if (e.scrollWidth > e.clientWidth + 1) o.push(e.textContent); }); return { face: r('.mioface'), act: r('.topact'), band: r('.mioband'), box: r('.miobox'), say: r('.miosay'), w: document.documentElement.scrollWidth, over: o, cls: +window.__cls.toFixed(4), t: (document.querySelector('.miosay') || {}).innerText }; });
    console.log('INFO', n, JSON.stringify(m), JSON.stringify(errs), kb.join(' '));
    out(n, await p.screenshot({ type: 'jpeg', quality: 78 })); await c.close();
  };
  const S = JSON.parse(fs.readFileSync('plan.json')); for (const [n, o] of S) { try { if (o.act) o.act = ACT[o.act]; await shot(n, o); } catch (e) { console.log('INFO', n, 'FAIL', String(e).slice(0, 300)); } }
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
const ACT = { type: async (p) => { await p.fill('#lockcode', '3-ABCD'); }, bad: async (p) => { await p.fill('#lockcode', '3-ABCD-EFGH'); await p.waitForTimeout(900); await p.click('.lockbtn'); }, poke: async (p) => { await p.waitForTimeout(1500); await p.tap('.miobox'); await p.waitForTimeout(700); }, go: async (p) => { await p.waitForTimeout(1500); await p.tap('.miosay'); } };
