// Videoaulas offline por 48 horas, guardadas DENTRO do app (IndexedDB + Cache do navegador).
// Não gera arquivo para o professor baixar. Depois de 48 h o conteúdo é apagado automaticamente.
const Offline = (() => {
  const HORAS = 48, DB = 'aula-pronta', LOJA = 'videos', CACHE_MIDIA = 'ap-videos-v1';
  const abrirDB = () => new Promise((ok, erro) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(LOJA, {keyPath: 'id'});
    r.onsuccess = () => ok(r.result); r.onerror = () => erro(r.error);
  });
  const tx = async (modo, fn) => { const db = await abrirDB();
    return new Promise((ok, erro) => { const t = db.transaction(LOJA, modo), s = t.objectStore(LOJA), r = fn(s);
      t.oncomplete = () => ok(r && r.result); t.onerror = () => erro(t.error); }); };

  async function limparVencidos() {
    let todos = [];
    try { todos = await tx('readonly', s => s.getAll()) || []; } catch (e) { return []; }
    const agora = Date.now(), vivos = [];
    for (const v of todos) {
      if (v.expira <= agora) await remover(v.id); else vivos.push(v);
    }
    return vivos;
  }
  async function salvar(video) {
    const id = video.id || ('gerado-' + Date.now());
    const midias = (video.cenas || []).flatMap(c => [c.audio, c.imagem_url, c.video_url]).filter(u => u && /^\/|^https?:/.test(u));
    if (midias.length && 'caches' in window) {            // vídeos/áudios reais do seu programa de vídeo (quando ligado)
      const cache = await caches.open(CACHE_MIDIA);
      await Promise.all(midias.map(u => cache.add(u).catch(() => {})));
    }
    const reg = {id, dados: {...video, id}, midias, salvo: Date.now(), expira: Date.now() + HORAS * 3600e3};
    await tx('readwrite', s => s.put(reg));
    return reg;
  }
  async function remover(id) {
    let reg = null;
    try { reg = await tx('readonly', s => s.get(id)); } catch (e) {}
    if (reg?.midias?.length && 'caches' in window) { const cache = await caches.open(CACHE_MIDIA); await Promise.all(reg.midias.map(u => cache.delete(u))); }
    try { await tx('readwrite', s => s.delete(id)); } catch (e) {}
  }
  async function obter(id) {
    const reg = await tx('readonly', s => s.get(id)).catch(() => null);
    if (!reg) return null;
    if (reg.expira <= Date.now()) { await remover(id); return null; }
    return reg;
  }
  const restante = reg => { const ms = reg.expira - Date.now(), h = Math.floor(ms / 3600e3), m = Math.floor(ms % 3600e3 / 60e3);
    return h > 0 ? `${h} h ${m} min` : `${m} min`; };

  // registra o "service worker" (faz o app abrir sem internet) e limpa vencidos de tempos em tempos
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').then(reg => {
    if ('periodicSync' in reg) reg.periodicSync.register('limpar-offline', {minInterval: 6 * 3600e3}).catch(() => {});
  }).catch(() => {});
  limparVencidos(); setInterval(limparVencidos, 5 * 60e3);
  return {salvar, remover, obter, listar: limparVencidos, restante, HORAS};
})();
