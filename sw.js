/* Lets Longrun open without a signal. The network always comes first, so a new version shows up right away;
   the saved copy is used only when the network fails, answers with an error, or takes more than 4 seconds. Only the app's
   own files are kept here. Trails you have looked at are kept by the page itself. */
const CACHE = 'longrun-2';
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
  e.respondWith((async () => {
    const c = await caches.open(CACHE);
    const net = fetch(r).then(res => { if (res.status === 200) { const copy = res.clone(); plain(copy).then(x => c.put(key, x)).catch(() => {}); } return res; });
    const late = new Promise(ok => setTimeout(ok, 4000));
    let res;
    try { res = await Promise.race([net, late]); } catch (err) { /* offline */ }
    if (res && res.status < 500) return res;
    return (await c.match(key)) || (r.mode === 'navigate' && await c.match('./')) || res || net;
  })());
});
