// Service worker: o app abre sem internet e apaga as videoaulas offline vencidas (48 h).
const SHELL = 'ap-shell-v3', CACHE_MIDIA = 'ap-videos-v1';
const ARQUIVOS = ['/app', '/app.html', '/app.js', '/offline.js', '/estilo.css', '/acess.js',
  '/api/curriculo', '/api/sequencias', '/api/acervo', '/api/diversidade', '/api/videoaulas', '/api/info'];

self.addEventListener('install', e => { e.waitUntil(caches.open(SHELL).then(c => c.addAll(ARQUIVOS)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => { e.waitUntil(Promise.all([self.clients.claim(), limparVencidos(),
  caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('ap-shell-') && k !== SHELL).map(k => caches.delete(k))))])); });
self.addEventListener('periodicsync', e => { if (e.tag === 'limpar-offline') e.waitUntil(limparVencidos()); });

self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET') return;
  // motor de vídeo (MP4 em pedaços, miniaturas, andamento): sempre direto do servidor, nunca do cache
  if (url.origin === location.origin && url.pathname.startsWith('/api/video/')) return;
  if (url.origin === location.origin) {
    // mídia de videoaula offline: só do cache (e só enquanto não venceu)
    e.respondWith(caches.open(CACHE_MIDIA).then(c => c.match(req)).then(r => r || rede(req)));
    return;
  }
  if (/fonts\.(googleapis|gstatic)\.com$/.test(url.hostname)) e.respondWith(rede(req));
});

// rede primeiro (para sempre ter a versão nova); sem internet, usa a cópia guardada
async function rede(req) {
  const cache = await caches.open(SHELL);
  try {
    const r = await fetch(req);
    if (r.ok || r.type === 'opaque') cache.put(req, r.clone());
    return r;
  } catch (err) {
    return (await cache.match(req, {ignoreSearch: true})) || new Response(JSON.stringify({erro: 'sem internet'}),
      {status: 503, headers: {'Content-Type': 'application/json'}});
  }
}

function limparVencidos() {
  return new Promise(ok => {
    const r = indexedDB.open('aula-pronta', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('videos', {keyPath: 'id'});
    r.onerror = () => ok();
    r.onsuccess = () => {
      const db = r.result, t = db.transaction('videos', 'readwrite'), s = t.objectStore('videos'), agora = Date.now(), midias = [];
      s.openCursor().onsuccess = ev => { const c = ev.target.result; if (!c) return;
        if (c.value.expira <= agora) { midias.push(...(c.value.midias || [])); c.delete(); } c.continue(); };
      t.oncomplete = async () => { const cache = await caches.open(CACHE_MIDIA); await Promise.all(midias.map(u => cache.delete(u))); ok(); };
      t.onerror = () => ok();
    };
  });
}
