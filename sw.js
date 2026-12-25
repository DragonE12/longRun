/* Lets Longrun open without a signal, and fast on a slow one. The network is always asked, and its answer is always saved. On a good line it
   comes within 0.15 seconds, so a new version shows up right away; if it takes longer (or fails, or answers with an error) the
   saved copy opens instead, and the new version is there on the next visit. The whole app is one file, so what opens is never a mix of
   two versions. Only the app's own files are kept here. Trails you have looked at are kept by the page itself. */
const CACHE = 'longrun-3';
/* A page reached through a redirect (Cloudflare sends privacy.html to /privacy) can't be shown from the saved copy as it is */
const plain = async r => r.redirected ? new Response(await r.blob(), { status: r.status, headers: r.headers }) : r;
const add = async (c, u) => { const r = await fetch(u); if (!r.ok) throw new Error(u + ' ' + r.status); return c.put(u, await plain(r)); };
self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => Promise.all(['./', 'privacy.html', 'manifest.webmanifest', 'icon-192.png'].map(u => add(c, u)))));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(ks.filter(k => k.startsWith('longrun-') && k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  const own = u.origin === location.origin && !u.pathname.includes('/api/');
  if (r.method !== 'GET' || !own) return;
  /* addresses can carry a sign-in code, so the page is stored without its query */
  const key = u.origin + u.pathname;
  /* keeps the worker awake until the new copy is saved, even if the old one has already been shown */
  let done; e.waitUntil(new Promise(ok => { done = ok; }));
  e.respondWith((async () => {
    const c = await caches.open(CACHE), saved = await c.match(key);
    /* whole: the answer once all of it is here and saved, not just its first bytes */
    const net = fetch(r), whole = net.then(async res => { if (res.status === 200) await plain(res.clone()).then(x => c.put(key, x)).catch(() => {}); return res; });
    done(whole.catch(() => {}));
    const late = new Promise(ok => setTimeout(ok, saved ? 150 : 4000));
    let res;
    try { res = await Promise.race([saved ? whole : net, late]); } catch (err) { /* offline */ }
    if (res && res.status < 500) return res;
    return saved || (r.mode === 'navigate' && await c.match('./')) || res || net;
  })());
});
