// Service worker mínimo: deixa instalar o Painel do Dono como aplicativo. Não guarda nada em cache
// (as configurações e os robôs ao vivo sempre vêm do servidor).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', () => {});
// toque no aviso ("cliente quer falar com você"): abre o painel
self.addEventListener('notificationclick', e => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then(abas => {
    const aba = abas.find(a => a.url.includes('painel'));
    return aba ? aba.focus() : self.clients.openWindow('painel.html');
  }));
});
