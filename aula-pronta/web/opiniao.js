// Opinião dos professores do teste: formulário + "Isso te ajudou? 👍 👎" + resultados (só para o dono).
// Guarda onde der: no armazenamento da página publicada (prévia no Claude), no servidor (/api/opiniao) ou, sem nada, no aparelho.
const Opiniao = (() => {
  let modo = 'local', ref = null, db = null, usuario = null, fila = Promise.resolve();
  let estado = {form: null, reacoes: {}};
  const lerLS = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch (e) { return d } };
  const gravarLS = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)) } catch (e) {} };
  let idLocal = lerLS('ap-tester-id', null);
  if (!idLocal) { idLocal = 't' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36); gravarLS('ap-tester-id', idLocal); }

  const pronto = (async () => {
    if (window.claude?.use) {                       // prévia publicada no Claude
      try {
        [db, usuario] = await Promise.all([claude.use('db'), claude.use('user')]);
        const id = db && usuario ? await usuario.id() : null;
        if (id) { ref = db.collection('opinioes').doc(id); const s = await ref.get(); if (s.exists) estado = {...estado, ...s.data()}; modo = 'db'; return modo; }
      } catch (e) {}
    }
    try {                                           // versão instalada (servidor)
      const r = await fetch('/api/opiniao?id=' + encodeURIComponent(idLocal));
      if (r.ok) { const d = await r.json(); if (d && d.ok) { estado = {...estado, ...(d.registro || {})}; modo = 'api'; return modo; } }
    } catch (e) {}
    estado = {...estado, ...lerLS('ap-opiniao', {})};
    return modo;
  })();

  function salvar() {
    const copia = JSON.parse(JSON.stringify(estado));
    fila = fila.then(async () => {
      if (modo === 'db') await ref.set(copia);
      else if (modo === 'api') await fetch('/api/opiniao', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: idLocal, registro: copia})});
      else gravarLS('ap-opiniao', copia);
    }).catch(() => {});
    return fila;
  }
  async function enviarForm(form) { await pronto; estado.form = {...form, em: new Date().toISOString()}; return salvar(); }
  async function reagir(nome, valor) {
    await pronto; const r = estado.reacoes[nome] || {up: 0, down: 0};
    r[valor ? 'up' : 'down']++; estado.reacoes[nome] = r; return salvar();
  }
  async function podeVerResultados() {
    await pronto;
    if (modo === 'db') { try { return (await usuario.isOwner()) || (await usuario.canEdit()); } catch (e) { return false; } }
    return modo === 'api' && new URLSearchParams(location.search).has('chave');
  }
  async function todos() {
    await pronto;
    if (modo === 'db') { const snap = await db.collection('opinioes').get(); return snap.docs.map(d => d.data()); }
    if (modo === 'api') { const r = await fetch('/api/opinioes?chave=' + encodeURIComponent(new URLSearchParams(location.search).get('chave') || ''));
      if (!r.ok) throw new Error('chave inválida'); return (await r.json()).registros; }
    return [estado];
  }
  return {pronto, enviarForm, reagir, podeVerResultados, todos, get form() { return estado.form; }, get modo() { return modo; }};
})();
