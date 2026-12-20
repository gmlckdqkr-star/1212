/* CH바닥탐지 service worker
   - 앱 껍데기(html/css/js/아이콘): 캐시에서 바로 보여 주고 뒤에서 갱신
   - data/*.json, access.json: 네트워크 우선, 실패하면 마지막 캐시 (X-SW-Fallback 헤더로 표시) */
const SHELL_CACHE = 'shell-v68';
const DATA_CACHE = 'data-v1';
const SHELL = [
  './', 'index.html', 'style.css', 'app.js', 'compound-sim.js', 'manifest.webmanifest',
  'icons/icon.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/apple-touch-icon.png'
];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL_CACHE).then((c) => c.addAll(SHELL.map((u) => new Request(u, { cache: 'reload' })))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL_CACHE && k !== DATA_CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

/* access.json(초대 코드 목록)도 항상 새로 받아야 코드 끄기·만료가 바로 반영된다 */
function isData(url) {
  return /\/data\/[^/]+\.json$/.test(url.pathname) || /\/access\.json$/.test(url.pathname) || /\/voice\/[^/]+\.json$/.test(url.pathname);
}

function validEconomyResponse(path, body) {
  return !!body && typeof body === 'object' && !Array.isArray(body) && !body.sample &&
    typeof body.asof === 'string' && (!path.endsWith('/econ.json') || Array.isArray(body.groups));
}

async function networkFirst(req) {
  const cache = await caches.open(DATA_CACHE);
  const path = new URL(req.url).pathname;
  const key = new Request(path);
  const guard = /\/data\/(econ|meta)\.json$/.test(path);
  try {
    const res = await fetch(req);
    if (guard) {
      if (!res.ok || !validEconomyResponse(path, await res.clone().json())) throw new Error('Economy data unavailable');
      try { await cache.put(key, res.clone()); } catch (err) { /* cache failure does not hide live data */ }
    } else if (res.ok) cache.put(key, res.clone());
    return res;
  } catch (err) {
    const hit = await cache.match(key);
    let validHit = !!hit;
    if (hit && guard) {
      try { validHit = validEconomyResponse(path, await hit.clone().json()); }
      catch (error) { validHit = false; }
    }
    if (validHit) {
      const h = new Headers(hit.headers);
      h.set('X-SW-Fallback', '1');
      return new Response(await hit.blob(), { status: hit.status, statusText: hit.statusText, headers: h });
    }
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
    e.respondWith(networkFirst(req));
  } else {
    e.respondWith(staleWhileRevalidate(req, e));
  }
});
