// オフラインでも開けるように、アプリのファイルを端末に置いておく。
// 開くときは手元の版をすぐ表示し、裏で新しい版を取りに行く。中身が変わっていたら画面に知らせる。
const CACHE = 'tarkov-tasks-v4';
const FILES = ['./', 'tasks.json', 'manifest.webmanifest', 'chakra-petch-latin-500-normal.woff2', 'chakra-petch-latin-700-normal.woff2', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png',
  'hideout.json', 'ids.json', 'lib/qrcode.js', 'lib/jsQR.js', 'maps.json', ...['Customs', 'Factory', 'GroundZero', 'Interchange', 'Labs', 'Lighthouse', 'Reserve', 'Shoreline', 'StreetsOfTarkov', 'Terminal', 'Woods'].map(m => `maps/${m}.svg`)];
const URLS = FILES.map(f => new URL(f, self.registration.scope).href);

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE)
    .then(c => c.addAll(URLS.map(u => new Request(u, { cache: 'reload' }))))
    .then(() => self.skipWaiting()));
});

// 同じドメインの別アプリのキャッシュには触らない
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith('tarkov-tasks-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});

async function refresh(key, old, clientId) {
  const r = await fetch(key, { cache: 'no-cache' });
  if (!r.ok || r.redirected) return r;
  const body = await r.clone().text();
  const changed = old && /(\/|\.json)$/.test(key) && body !== await old.text();
  await (await caches.open(CACHE)).put(key, r.clone());
  if (changed) {
    const all = await self.clients.matchAll({ type: 'window' });
    for (const c of all) if (!clientId || c.id === clientId) c.postMessage('updated');
  }
  return r;
}

self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const u = new URL(e.request.url);
  const key = e.request.mode === 'navigate' ? URLS[0] : u.origin + u.pathname;
  if (!URLS.includes(key)) return;
  const hit = caches.open(CACHE).then(c => c.match(key));
  const fresh = hit.then(h => refresh(key, h && h.clone(), e.resultingClientId || e.clientId));
  e.waitUntil(fresh.catch(() => {}));
  e.respondWith(hit.then(h => h || fresh));
});
