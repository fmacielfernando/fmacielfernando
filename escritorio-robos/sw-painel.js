// Service worker mínimo: deixa instalar o Painel do Dono como aplicativo. Não guarda nada em cache
// (as configurações e os robôs ao vivo sempre vêm do servidor).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
