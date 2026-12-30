// node voice.cjs <site 폴더> [app|web] : 읽어 주기 녹음(voice/)을 앱이 바르게 쓰는지 눌러 본다.
// 녹음이 문장과 맞으면 틀기, 다시 누르면 멈춤, 끝나면 버튼 복귀, 하나라도 다르거나 없거나 늦으면 휴대폰 목소리.
// 갤럭시 앱(WebView)처럼 '손으로 누른 소리만 허용'하는 설정으로 띄운다.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const http = require('http'), fs = require('fs'), path = require('path');
const site = path.resolve(process.argv[2] || 'site');
const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.mp3': 'audio/mpeg', '.webp': 'image/webp', '.png': 'image/png', '.webmanifest': 'application/json' };
let voice = {}, fails = 0, checks = 0;          // voice: 주소 → 내용(Buffer) | 'hang'
const ok = (c, m) => { checks++; if (!c) fails++; console.log((c ? 'ok   ' : 'FAIL ') + m); };
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]).replace(/\/$/, '/index.html');
  if (u.startsWith('/voice/')) {
    const v = voice[u.slice(7)];
    if (v === 'hang') return;
    if (v && v.late) return setTimeout(() => { r.writeHead(200, { 'Content-Type': 'audio/mpeg' }); r.end(v.late); }, 6500);   // 손으로 누른 효과(5초)가 지난 뒤
    r.writeHead(v ? 200 : 404, { 'Content-Type': TYPE[path.extname(u)] || 'text/plain' }); return r.end(v || '');
  }
  if (u === '/access.json') { r.writeHead(200, { 'Content-Type': 'application/json' }); return r.end('{"enabled":false}'); }
  const f = path.join(site, u);
  if (!f.startsWith(site) || !fs.existsSync(f)) { r.writeHead(404); return r.end(); }
  r.writeHead(200, { 'Content-Type': TYPE[path.extname(f)] || 'application/octet-stream' }); r.end(fs.readFileSync(f));
});
const tone = (hz, sec) => execFileSync('ffmpeg', ['-v', 'error', '-f', 'lavfi', '-i', `sine=frequency=${hz}:duration=${sec}`, '-c:a', 'libmp3lame', '-b:a', '64k', '-ar', '24000', '-ac', '1', '-write_xing', '0', '-id3v2_version', '0', '-map_metadata', '-1', '-f', 'mp3', 'pipe:1']);
(async () => {
  await new Promise((d) => srv.listen(0, d));
  const base = 'http://localhost:' + srv.address().port + '/';
  const b = await chromium.launch({ ...(process.env.CHROME ? { executablePath: process.env.CHROME } : {}), args: ['--autoplay-policy=user-gesture-required'] });
  // app: 갤럭시 앱처럼 GridApp 이 있는 화면, web: 브라우저 음성만 있는 화면
  const open = async (kind) => {
    const ctx = await b.newContext({ viewport: { width: 412, height: 860 }, isMobile: true, hasTouch: true, serviceWorkers: 'block', locale: 'ko-KR', timezoneId: 'Asia/Seoul' });
    await ctx.addInitScript((kind) => {
      window.__phone = null; window.__a = [];
      if (kind === 'app') window.GridApp = { speak: (s) => { window.__phone = s; }, stopSpeak: () => {} };
      else { const ss = window.speechSynthesis; ss.speak = (u) => { window.__phone = (window.__phone || '') + u.text + '\n'; }; }
      const A = window.Audio; window.Audio = function (u) { const a = new A(u); window.__a.push(a); return a; };
    }, kind);
    const p = await ctx.newPage(); p.on('pageerror', (e) => ok(false, 'PAGEERROR ' + e.message));
    await p.goto(base); await p.waitForSelector('#speak', { state: 'visible' }); await p.waitForTimeout(500);
    return p;
  };
  const st = (p) => p.evaluate(() => { const a = window.__a[0]; return { on: document.getElementById('speak').getAttribute('aria-pressed') === 'true', phone: window.__phone, src: a ? a.src.slice(0, 5) : '', t: a ? a.currentTime : 0, paused: a ? a.paused : true, dur: a ? a.duration : 0 }; });
  for (const kind of process.argv[3] ? [process.argv[3]] : ['app', 'web']) {
    voice = {};
    let p = await open(kind);
    await p.tap('#speak'); await p.waitForFunction(() => window.__phone, null, { timeout: 15000 });
    const lines = (await st(p)).phone.trim().split('\n');
    ok(lines.length >= 3, kind + ': 녹음이 없으면 휴대폰 목소리로 ' + lines.length + '문장');
    const files = Object.fromEntries(lines.map((t, i) => ['c' + i + '.mp3', tone(300 + 40 * i, 0.6)]));
    const clips = Object.fromEntries(lines.map((t, i) => [t, 'c' + i + '.mp3']));
    const put = (c, f) => { voice = { ...f, 'voice.json': Buffer.from(JSON.stringify({ clips: c })) }; };

    put(clips, files); p = await open(kind);
    await p.tap('#speak'); await p.waitForTimeout(1500);
    let s = await st(p);
    ok(s.src === 'blob:' && !s.paused && s.t > 0.3 && s.on && !s.phone, kind + ': 문장이 모두 맞으면 녹음이 나온다 ' + JSON.stringify(s));
    await p.tap('#speak'); await p.waitForTimeout(200); s = await st(p); const t1 = s.t; await p.waitForTimeout(500); s = await st(p);
    ok(!s.on && s.paused && s.t === t1 && !s.phone, kind + ': 다시 누르면 멈춘다');
    await p.tap('#speak'); await p.waitForTimeout(700); s = await st(p); ok(s.on && !s.paused && s.t < 1.5, kind + ': 또 누르면 처음부터');
    await p.waitForFunction(() => document.getElementById('speak').getAttribute('aria-pressed') === 'false', null, { timeout: 1000 * (0.6 * lines.length + 6) });
    s = await st(p); ok(!s.phone && s.t > 0.6 * lines.length - 0.3, kind + ': 끝까지 읽고 버튼이 돌아온다(' + s.t.toFixed(1) + '초)');

    const last = lines[lines.length - 1], odd = { ...clips }; delete odd[last]; odd[last.replace(/.$/, '')] = clips[last];
    put(odd, files); p = await open(kind); await p.tap('#speak'); await p.waitForTimeout(1500); s = await st(p);
    ok(s.phone && s.phone.trim() === lines.join('\n') && s.src !== 'blob:', kind + ': 한 문장이라도 글자가 다르면 전부 휴대폰 목소리로');
    const { 'c1.mp3': gone, ...less } = files;
    put(clips, less); p = await open(kind); await p.tap('#speak'); await p.waitForTimeout(1500); s = await st(p);
    ok(s.phone && s.src !== 'blob:', kind + ': 녹음 파일이 하나 없으면 휴대폰 목소리로');
    put(clips, { ...files, 'c1.mp3': 'hang' }); p = await open(kind); await p.tap('#speak'); await p.waitForTimeout(11500); s = await st(p);
    ok(s.phone && s.src !== 'blob:', kind + ': 녹음이 10초 안에 안 오면 휴대폰 목소리로');
    put(clips, { ...files, 'c1.mp3': { late: files['c1.mp3'] } }); p = await open(kind); await p.tap('#speak'); await p.waitForTimeout(7800); s = await st(p);
    ok(s.src === 'blob:' && !s.paused && s.t > 0.3 && !s.phone, kind + ': 늦게(6.5초) 받아도 녹음이 나온다 ' + JSON.stringify(s));
    put(clips, Object.fromEntries(Object.keys(files).map((k) => [k, Buffer.alloc(3000, 7)]))); p = await open(kind); await p.tap('#speak'); await p.waitForTimeout(2500); s = await st(p);
    ok(!!s.phone, kind + ': 깨진 파일이면 휴대폰 목소리로');
    put(clips, { ...files, 'c1.mp3': 'hang' }); p = await open(kind); await p.tap('#speak'); await p.waitForTimeout(600); await p.tap('#speak'); await p.waitForTimeout(11000); s = await st(p);
    ok(!s.on && !s.phone, kind + ': 받는 중에 멈추면 나중에도 소리가 나지 않는다');
  }
  await b.close(); srv.close(); srv.closeAllConnections();
  console.log(checks + '개 중 실패 ' + fails + '개'); process.exit(fails ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
