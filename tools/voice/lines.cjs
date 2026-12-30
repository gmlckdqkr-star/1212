// node tools/voice/lines.cjs <사이트 주소> <out.json>
// 앱이 '읽어 주기'로 실제로 읽을 문장을 그대로 뽑는다. 문장을 다른 말(파이썬)로 다시 짜지 않고, 앱 화면을 열어 스피커를 눌러 앱이 넘기는 글을 받는다.
// 알림을 켠 것(기본)으로 뽑는다. 알림을 끈 사람이 듣는 문장은 이 가운데 일부라 녹음이 모두 있다.
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const base = process.argv[2] || 'http://localhost:8765/', out = process.argv[3] || 'lines.json';
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {});
  const ctx = await b.newContext({ serviceWorkers: 'block', locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
  await ctx.route('**/access.json*', (r) => r.fulfill({ json: { enabled: false } }));
  await ctx.route('**/voice/**', (r) => r.fulfill({ status: 404, body: '' }));
  await ctx.addInitScript(() => { window.__said = null; window.GridApp = { speak: (s) => { window.__said = String(s); }, stopSpeak: () => {} }; });
  const p = await ctx.newPage();
  await p.goto(base, { waitUntil: 'load' });
  await p.waitForSelector('#speak', { state: 'visible', timeout: 60000 });
  await p.click('#speak');
  await p.waitForFunction(() => window.__said !== null, null, { timeout: 90000 });
  const lines = (await p.evaluate(() => window.__said)).split('\n').filter((s) => s.trim());
  const asof = await p.evaluate(async () => (await (await fetch('data/meta.json')).json()).asof);
  await b.close();
  if (lines.length < 3) throw new Error('읽을 문장이 너무 적음: ' + lines.length);
  fs.writeFileSync(out, JSON.stringify({ asof, lines }, null, 1));
  console.log(asof + ' 문장 ' + lines.length + '개, ' + lines.join('').length + '자');
})().catch((e) => { console.error(e); process.exit(1); });
