/* 서비스 워커 시험: 인터넷이 늦거나 서버가 탈 났을 때, 저장분 옮기기, 다른 앱 저장분 보호. 실행: node tests/sw_cache.mjs */
import assert from 'node:assert';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const code = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'site', 'sw.js'), 'utf8').replace(/const SLOW_MS = \d+;/, 'const SLOW_MS = 40;');
const ORIGIN = 'https://x.github.io', HOME = ORIGIN + '/1212/';

function world(net) {
  const store = new Map(), on = {};
  const abs = (r) => new URL(typeof r === 'string' ? r : r.url, HOME).href;
  const box = (name) => {
    if (!store.has(name)) store.set(name, new Map());
    const m = store.get(name);
    return { put: async (r, res) => { m.set(abs(r), res); }, match: async (r) => m.get(abs(r))?.clone(), delete: async (r) => m.delete(abs(r)), keys: async () => [...m.keys()].map((u) => new Request(u)), addAll: async () => {} };
  };
  const caches = { open: async (n) => box(n), keys: async () => [...store.keys()], delete: async (n) => store.delete(n) };
  class Req extends Request { constructor(u, o) { super(new URL(typeof u === 'string' ? u : u.url, HOME), o); } }
  const self = { location: new URL(HOME + 'sw.js'), addEventListener: (t, f) => { on[t] = f; }, skipWaiting() {}, clients: { claim() {} } };
  vm.runInNewContext(code, { self, caches, fetch: net, Request: Req, Response, Headers, URL, setTimeout, Promise, console });
  const go = async (t, extra) => { const waits = []; let out; on[t]({ waitUntil: (p) => waits.push(p), respondWith: (p) => { out = p; }, ...extra }); const r = await out; if (t !== 'fetch') await Promise.all(waits); return r; };
  return { store, box, activate: () => go('activate'), get: (p) => go('fetch', { request: new Request(HOME + p) }), names: () => [...store.keys()].sort() };
}
const json = (o, status = 200) => new Response(JSON.stringify(o), { status });
const DATA = 'ch1212-data-v1';

{ /* 서버 오류·끊김: 저장분을 쓰고, 없는 파일은 없다고 한다 */
  let mode = 'ok';
  const w = world(async () => { if (mode === 'down') throw new Error('x'); return mode === 'ok' ? json({ asof: '2026-12-22' }) : json(null, Number(mode)); });
  assert.equal((await (await w.get('data/t_VOO.json')).json()).asof, '2026-12-22');
  for (mode of ['503', '429', 'down']) {
    const r = await w.get('data/t_VOO.json');
    assert.ok(r.ok && r.headers.get('X-SW-Fallback') === '1', mode);
    assert.equal((await w.get('data/t_NEW.json')).ok, false);
  }
  mode = '404'; assert.equal((await w.get('data/t_VOO.json')).status, 404);
}
{ /* 답이 없는 파일: 저장분이 있으면 먼저 보여 주고, 새것이 오면 저장해 둔다. 초대 코드 목록은 새것을 기다린다 */
  let late = [];
  const w = world(() => new Promise((ok) => late.push(ok)));
  await w.box(DATA).put('/1212/data/econ.json', json({ asof: '2026-12-21', groups: [] }));
  await w.box(DATA).put('/1212/access.json', json({ codes: ['old'] }));
  const r = await w.get('data/econ.json');
  assert.equal(r.headers.get('X-SW-Fallback'), 'slow'); assert.equal((await r.json()).asof, '2026-12-21');
  late.pop()(json({ asof: '2026-12-22', groups: [] })); await new Promise((ok) => setTimeout(ok, 20));
  assert.equal((await (await w.box(DATA).match('/1212/data/econ.json')).json()).asof, '2026-12-22');
  setTimeout(() => late.pop()(json({ codes: ['new'] })), 90);
  assert.deepEqual((await (await w.get('access.json')).json()).codes, ['new']);
}
{ /* 새 판으로 바뀔 때: 예전 이름의 이 앱 자료는 옮기고, 같은 주소를 쓰는 다른 앱의 저장분은 그대로 둔다 */
  const w = world(async () => json({}));
  await w.box('shell-v70').put('/1212/app.js', json(1)); await w.box('ch1212-shell-v1').put('/1212/app.js', json(1));
  await w.box('data-v1').put('/1212/data/meta.json', json({ asof: 'a' })); await w.box('data-v1').put('/other/data/meta.json', json({ asof: 'b' }));
  await w.box('trip-cache').put('/ch-trip/app.js', json(1));
  await w.activate();
  assert.deepEqual(w.names(), [DATA, 'data-v1', 'trip-cache']);
  assert.ok(await w.box(DATA).match('/1212/data/meta.json')); assert.ok(await w.box('data-v1').match('/other/data/meta.json')); assert.ok(!(await w.box('data-v1').match('/1212/data/meta.json')));
}
console.log('ok sw_cache');
