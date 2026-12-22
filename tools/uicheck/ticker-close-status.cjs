// Browser regression for the production ticker route, with isolated quote fixtures.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.BASE || 'http://localhost:8765/';
const day = '2026-12-18';
const match = { status: 'matched', primary_date: day, secondary_date: day };
const row = { ticker: 'XLE', name: '에너지', price: 60.1, check: '좋음' };
const cases = [
  ['match', match, {asof:day}, '종가 대조 완료', '야후 · 나스닥'],
  ['mismatch', {...match,status:'mismatch'}, {asof:day}, '종가 불일치', '야후 가격 표시'],
  ['stale ticker', {...match,status:'stale',fetch_status:'skipped',secondary_date:'2026-12-15'}, {asof:day}, '야후 종가', '다음 계산에서 다시 견줍니다'],
  ['stale for days', {...match,status:'stale',fetch_status:'skipped',secondary_date:'2026-12-15',since:'2026-12-16'}, {asof:day}, '종가 미검증', '나스닥 조회 생략'],
  ['missing metadata', match, null, '종가 미검증', '최신 자료 기준일 확인 불가'],
  ['newer snapshot', match, {asof:'2026-12-21'}, '종가 미검증', '최신 자료와 기준일이 다름'],
  ['missing ticker', null, {asof:day}, '종가 미검증', '표시 가격 기준일 없음'],
];
(async () => {
 const browser = await chromium.launch();
 try {
  for (const width of [390,1280]) {
   const ctx = await browser.newContext({viewport:{width,height:844},serviceWorkers:'block'});
   await ctx.addInitScript(() => localStorage.setItem('gv_mode','detail'));
   const page = await ctx.newPage();
   const errors = [];
   page.on('pageerror', error => errors.push(String(error)));
   let data;
   await ctx.route('**/data/*.json', route => {
    const key = new URL(route.request().url()).pathname.split('/').pop().slice(0,-5);
    return route.fulfill({contentType:'application/json',body:JSON.stringify(data[key] ?? null)});
   });
   for (const [name,check,meta,label,reason] of cases) {
    data = {t_XLE:check ? {...row,asof:day,close_check:check} : null,meta,tickers:{tickers:[row]}};
    await page.goto(base + '#/t/XLE');
    await page.reload();
    const header = page.locator('header.thead');
    const status = header.locator('.close-status');
    await status.getByText(label,{exact:true}).waitFor({timeout:8000});
    assert.ok((await status.innerText()).includes(reason), name);
    assert.match(await header.innerText(), /과거 확률 검증 통과/);
    assert.equal(await status.evaluate(e => e.scrollWidth <= e.clientWidth), true, name);
    console.log(width, name, label);
   }
   assert.deepEqual(errors, []);
   await ctx.close();
  }
 } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
