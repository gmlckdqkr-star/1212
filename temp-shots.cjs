const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const out = (n, buf) => { const s = buf.toString('base64'); console.log('@@BEGIN ' + n); for (let i = 0; i < s.length; i += 8000) console.log('@@' + s.slice(i, i + 8000)); console.log('@@END ' + n); };
  const shot = async (n, dir, { w = 360, h = 740, dark = false, hash = '#/', mode = 'detail' } = {}) => {
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, colorScheme: dark ? 'dark' : 'light', locale: 'ko-KR', timezoneId: 'Asia/Seoul', serviceWorkers: 'block' });
    const p = await c.newPage(); const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('response', r => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); });
    await p.addInitScript(m => { localStorage.setItem('gv_mode', m); window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({ type: 'layout-shift', buffered: true }); }, mode);
    await p.goto('http://127.0.0.1:8765/' + dir + '/index.html' + hash); await p.addStyleTag({ content: ':root{--font:"Noto Sans CJK KR",sans-serif!important}' }); await p.waitForTimeout(3000);
    const m = await p.evaluate(() => { const r = s => { const e = document.querySelector(s); if (!e || !e.getClientRects().length) return null; const x = e.getBoundingClientRect(); return [x.left, x.top, x.right, x.bottom].map(v => Math.round(v)); }; return { font: getComputedStyle(document.body).fontFamily.slice(0, 24), textW: (() => { const g = document.createRange(); g.selectNodeContents(document.querySelector('.brand')); return Math.round(g.getBoundingClientRect().right); })(), brand: r('.brand'), img: r('.brand img'), act: r('.topact'), refresh: r('#refresh'), w: document.documentElement.scrollWidth, cls: +window.__cls.toFixed(4) }; });
    console.log('INFO', n, JSON.stringify(m), JSON.stringify(errs));
    out(n, await p.screenshot({ type: 'jpeg', quality: 70 })); await c.close();
  };
  await shot('g-lock-360-light', 'lock'); await shot('g-lock-360-dark', 'lock', { dark: true }); await shot('g-home-360-light', 'open'); await shot('g-info-360-dark', 'open', { dark: true, hash: '#/info' });
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
