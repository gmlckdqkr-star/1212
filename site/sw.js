/* CH바닥탐지 service worker
   - 앱 껍데기(html/css/js/아이콘): 캐시에서 바로 보여 주고 뒤에서 갱신
   - data/*.json, access.json: 네트워크 우선, 실패하면 마지막 캐시 (X-SW-Fallback 헤더로 표시) */
/* 이 주소(github.io)는 다른 앱과 저장 공간을 같이 쓴다. 이름을 이 앱 것으로 구별하고, 남의 저장분은 건드리지 않는다(2026-12-22) */
const PREFIX = 'ch1212-';
const SHELL_CACHE = PREFIX + 'shell-v75';
const DATA_CACHE = PREFIX + 'data-v1';
const SLOW_MS = 6000;          /* 저장된 자료가 있는데 새 자료가 이보다 늦으면 저장된 것을 먼저 보여 준다 */
const SHELL = [
  './', 'index.html', 'style.css', 'app.js', 'compound-sim.js', 'manifest.webmanifest',
  'mio.js', 'mio/nap.webp', 'mio/faces.webp', 'icons/mio-192.png', 'icons/apple-touch-icon.png'
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL_CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: 'reload' })))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    moveOld().catch(() => null)
      .then(() => caches.keys())
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith(PREFIX) && k !== SHELL_CACHE && k !== DATA_CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

/* 예전 이름(shell-v70, data-v1)에 남은 이 앱의 저장분을 옮기고 치운다. 같은 이름을 다른 앱이 쓸 수도 있어 이 앱의 주소로 시작하는 것만 */
async function moveOld() {
  const home = new URL('./', self.location.href).pathname;
  for (const name of await caches.keys()) {
    if (!/^(shell-v\d+|data-v1)$/.test(name)) continue;
    const old = await caches.open(name), now = await caches.open(DATA_CACHE);
    for (const req of await old.keys()) {
      const path = new URL(req.url).pathname;
      if (!path.startsWith(home)) continue;
      if (name === 'data-v1' && !(await now.match(req))) await now.put(req, await old.match(req));
      await old.delete(req);
    }
    if (!(await old.keys()).length) await caches.delete(name);
  }
}

/* access.json(초대 코드 목록)도 항상 새로 받아야 코드 끄기·만료가 바로 반영된다 */
function isData(url) {
  return /\/data\/[^/]+\.json$/.test(url.pathname) || /\/access\.json$/.test(url.pathname) || /\/voice\/[^/]+\.json$/.test(url.pathname);
}

function validEconomyResponse(path, body) {
  return !!body && typeof body === 'object' && !Array.isArray(body) && !body.sample &&
    typeof body.asof === 'string' && (!path.endsWith('/econ.json') || Array.isArray(body.groups));
}

async function networkFirst(req, event) {
  const cache = await caches.open(DATA_CACHE);
  const path = new URL(req.url).pathname;
  const key = new Request(path);
  const guard = /\/data\/(econ|meta)\.json$/.test(path);
  const saved = async (why) => {
    const hit = await cache.match(key);
    let validHit = !!hit;
    if (hit && guard) {
      try { validHit = validEconomyResponse(path, await hit.clone().json()); }
      catch (error) { validHit = false; }
    }
    if (!validHit) return null;
    const h = new Headers(hit.headers);
    h.set('X-SW-Fallback', why);
    return new Response(await hit.blob(), { status: hit.status, statusText: hit.statusText, headers: h });
  };
  const live = async () => {
    const res = await fetch(req);
    /* 없는 파일(404)은 그대로 알리고, 서버가 잠깐 탈 난 것(5xx·403·429)은 저장된 자료로 */
    if (!res.ok && res.status !== 404) throw new Error('HTTP ' + res.status);
    if (guard) {
      if (!res.ok || !validEconomyResponse(path, await res.clone().json())) throw new Error('Economy data unavailable');
      try { await cache.put(key, res.clone()); } catch (err) { /* cache failure does not hide live data */ }
    } else if (res.ok) cache.put(key, res.clone()).catch(() => null);
    return res;
  };
  const net = live();
  if (event) event.waitUntil(net.catch(() => null));
  try {
    /* access.json(초대 코드 끄기)은 늦어도 새것을 기다린다 */
    const first = /\/access\.json$/.test(path) ? await net : await Promise.race([net, new Promise((ok) => setTimeout(ok, SLOW_MS, null))]);
    return first || (await saved('slow')) || (await net);
  } catch (err) {
    const hit = await saved('1');
    if (hit) return hit;
    return new Response('null', { status: 503, headers: { 'Content-Type': 'application/json', 'X-SW-Fallback': '1' } });
  }
}

async function staleWhileRevalidate(req, event) {
  const cache = await caches.open(SHELL_CACHE);
  const hit = await cache.match(req, { ignoreSearch: true });
  const net = fetch(req).then((res) => {
    if (res && res.ok) cache.put(req, res.clone());
    return res;
  }).catch(() => null);
  if (hit) {
    event.waitUntil(net);
    return hit;
  }
  const res = await net;
  if (res) return res;
  if (req.mode === 'navigate') {
    const idx = await cache.match('index.html');
    if (idx) return idx;
  }
  return new Response('', { status: 504 });
}

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  /* 녹음 목소리 파일(voice/*.mp3)은 부분 받기(Range)를 쓰므로 서비스 워커가 끼어들지 않는다 */
  if (/\/voice\/[^/]+\.(mp3|m4a|ogg|wav)$/.test(url.pathname)) return;
  if (isData(url)) {
    e.respondWith(networkFirst(req, e));
  } else {
    e.respondWith(staleWhileRevalidate(req, e));
  }
});
