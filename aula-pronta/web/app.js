const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const arr = v => Array.isArray(v) ? v : (v ? [v] : []);
const linkSeguro = u => /^https?:\/\//i.test(u || '') ? u : '#';
let CUR, SEQ, ACV, ULTIMO_PLANO, ULTIMO_ROTEIRO;

async function api(url, corpo) {
  const r = await fetch(url, corpo ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(corpo)} : {});
  const d = await r.json();
  if (!r.ok) throw new Error(d.erro || 'erro');
  return d;
}
const lerLS = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d } catch(e) { return d } };
const gravarLS = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); return true } catch(e) { return false } };

// ---------------- abas
function abrir(id) {
  document.querySelectorAll('.aba').forEach(b => b.setAttribute('aria-selected', b.dataset.p === id));
  document.querySelectorAll('.painel').forEach(p => p.classList.toggle('ativo', p.id === id));
  history.replaceState(null, '', '#' + id);
}
document.querySelectorAll('.aba').forEach(b => b.onclick = () => abrir(b.dataset.p));

// ---------------- formulário do plano
function preencherSelect(el, itens) { el.innerHTML = itens.map(i => `<option>${esc(i)}</option>`).join(''); }
function atualizarForm() {
  const seg = $('#seg').value;
  preencherSelect($('#ano'), CUR.segmentos[seg].anos);
  preencherSelect($('#comp'), CUR.componentes[seg]);
  atualizarHabs();
}
function atualizarHabs() {
  const seg = $('#seg').value, comp = $('#comp').value, ano = $('#ano').value;
  let hs = CUR.habilidades.filter(h => h.seg === seg && h.comp === comp);
  const doAno = hs.filter(h => !h.anos || h.anos.includes(ano));
  hs = doAno.length ? doAno : hs;
  $('#habs').innerHTML = hs.length ? hs.map(h => `<label style="font-weight:400;display:flex;gap:8px;align-items:flex-start">
      <input type="checkbox" value="${esc(h.codigo)}" style="width:auto;margin-top:5px"><span><b>${esc(h.codigo)}</b> ${esc(h.texto)}</span></label>`).join('')
    : '<p class="aviso">Ainda não temos habilidades deste ano no banco. A IA vai sugerir pelo tema; confira os códigos na BNCC.</p>';
}

function renderPlano(p, alvo, opcoes = {}) {
  const textoHab = c => (CUR.habilidades.find(h => h.codigo === c) || {}).texto || '';
  const habs = arr(p.habilidades).map(h => typeof h === 'string' ? {codigo:h, texto:textoHab(h)} : h);
  const dua = p.dua || {};
  alvo.innerHTML = `<article class="cartao imprime">
    ${p.aviso ? `<p class="aviso">${esc(p.aviso)}</p>` : ''}
    <h2>${esc(p.titulo)}</h2>
    <p>${[p.ano, p.comp, p.ciclo, p.aulas && (p.aulas + ' aulas')].filter(Boolean).map(x => `<span class="chip">${esc(x)}</span>`).join('')}
       ${p.origem ? `<span class="chip am">gerado por: ${esc(p.origem)}</span>` : ''}</p>
    ${p.resumo ? `<p>${esc(p.resumo)}</p>` : ''}
    <div class="nao-imprime" style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0">
      ${opcoes.salvar !== false ? '<button class="btn peq" data-acao="salvar">⭐ Salvar</button>' : ''}
      <button class="btn peq" data-acao="imprimir">🖨️ Imprimir / PDF</button>
      <button class="btn peq" data-acao="video">🎬 Vídeo deste plano</button>
      <button class="btn peq" data-acao="copiar">📋 Copiar texto</button>
      ${p.jogo ? `<a class="btn peq" href="${esc(p.jogo)}">🎮 Jogo da sequência</a>` : ''}
    </div>
    <h3>Habilidades (BNCC)</h3>
    <ul>${habs.map(h => `<li><b>${esc(h.codigo)}</b> ${esc(h.texto)}</li>`).join('')}</ul>
    <p>${arr(p.saberes).map(s => `<span class="chip az">${esc(s)}</span>`).join('')}${arr(p.ods).map(o => `<span class="chip vd">ODS ${esc(o)}</span>`).join('')}</p>
    ${arr(p.objetivos).length ? `<h3>Objetivos</h3><ul>${arr(p.objetivos).map(o => `<li>${esc(o)}</li>`).join('')}</ul>` : ''}
    <h3>Aula a aula</h3>
    ${arr(p.etapas).map(e => `<div class="etapa"><h4 style="margin:0">Aula ${esc(e.aula)} — ${esc(e.titulo)} ${e.tempo ? `<small>(${esc(e.tempo)})</small>` : ''}</h4>
      ${e.objetivo ? `<p><i>${esc(e.objetivo)}</i></p>` : ''}
      <ol>${arr(e.atividades).map(a => `<li>${esc(a)}</li>`).join('')}</ol>
      ${arr(e.recursos).length ? `<p><b>Materiais:</b> ${arr(e.recursos).map(esc).join(' • ')}</p>` : ''}</div>`).join('')}
    <h3>DUA — Desenho Universal para a Aprendizagem</h3>
    <div class="dua"><div><b>💛 Engajamento</b><p>${esc(dua.engajamento)}</p></div>
      <div><b>👀 Representação</b><p>${esc(dua.representacao)}</p></div>
      <div><b>✋ Ação e expressão</b><p>${esc(dua.acao_expressao)}</p></div></div>
    <h3>♿ Acessibilidade</h3><ul>${arr(p.acessibilidade).map(a => `<li>${esc(a)}</li>`).join('')}</ul>
    <h3>Avaliação</h3><p>${esc(p.avaliacao)}</p>
    ${arr(p.ilustracoes).length ? `<h3>🎨 Ilustrações vetoriais sugeridas</h3><p style="color:var(--suave)">Use no seu programa de desenho vetorial.</p><ul>${arr(p.ilustracoes).map(i => `<li>${esc(i)}</li>`).join('')}</ul>` : ''}
    <h3>📚 Fontes</h3><ul>${arr(p.fontes).map(f => typeof f === 'string' ? `<li>${esc(f)}</li>` :
        `<li><a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a> ${f.tipo ? `<small>(${esc(f.tipo)})</small>` : ''}</li>`).join('')}</ul>
    ${arr(p.educadores).length ? `<h3>🧠 Quem inspira esta sequência</h3>${arr(p.educadores).map(e => `<p><b>${esc(e.nome)}</b>, <i>${esc(e.obra)}</i>: ${esc(e.ideia)}</p>`).join('')}` : ''}
    ${arr(p.dicas_para_criar).length ? `<h3>💡 Para criar suas variações</h3><ul>${arr(p.dicas_para_criar).map(d => `<li>${esc(d)}</li>`).join('')}</ul>` : ''}
    <p style="font-size:.8rem;color:var(--suave)">Confira os objetivos de aprendizagem correspondentes no caderno do Currículo da Cidade (SME-SP) antes de registrar no diário.</p>
  </article>`;
  alvo.querySelectorAll('[data-acao]').forEach(b => b.onclick = () => acaoPlano(b.dataset.acao, p, alvo));
}

function acaoPlano(acao, p, alvo) {
  if (acao === 'imprimir') {
    document.querySelectorAll('.imprime').forEach(el => el.classList.remove('imprime'));
    alvo.querySelector('article').classList.add('imprime');
    window.print();
  }
  if (acao === 'salvar') {
    const lista = lerLS('ap-planos', []);
    lista.unshift({...p, salvo_em: new Date().toLocaleString('pt-BR'), id: Date.now()});
    alert(gravarLS('ap-planos', lista.slice(0, 50)) ? 'Plano salvo em "Meus planos".' : 'Não foi possível salvar neste navegador.');
    renderMeus();
  }
  if (acao === 'video') {
    $('#v-tema').value = p.tema || p.titulo; $('#v-ano').value = p.ano || ''; $('#v-comp').value = p.comp || '';
    ULTIMO_PLANO = p; abrir('video'); $('#v-tema').focus();
  }
  if (acao === 'copiar') navigator.clipboard?.writeText(alvo.innerText).then(() => alert('Texto copiado.'));
}

$('#f-plano').onsubmit = async e => {
  e.preventDefault();
  const res = $('#resultado');
  res.innerHTML = '<div class="cartao"><span class="carregando"></span> Montando sua sequência... (com IA leva até 1 minuto)</div>';
  const corpo = {seg: $('#seg').value, ano: $('#ano').value, comp: $('#comp').value, tema: $('#tema').value,
    aulas: $('#aulas').value, minutos: $('#minutos').value, obs: $('#obs').value,
    habilidades: [...document.querySelectorAll('#habs input:checked')].map(i => i.value),
    saberes: [...document.querySelectorAll('#saberes input:checked')].map(i => i.value),
    ods: [...$('#ods').selectedOptions].map(o => o.value)};
  try { ULTIMO_PLANO = await api('/api/plano', corpo); renderPlano(ULTIMO_PLANO, res); res.scrollIntoView({behavior:'smooth'}); }
  catch (err) { res.innerHTML = `<p class="aviso">Não deu certo: ${esc(err.message)}</p>`; }
};

// ---------------- sequências prontas
function renderProntas() {
  const f = ($('#filtro').value || '').toLowerCase();
  const itens = SEQ.filter(s => !f || [s.titulo, s.ano, s.comp, s.resumo].join(' ').toLowerCase().includes(f));
  $('#lista-prontas').innerHTML = itens.map(s => `<button class="cartao" data-id="${esc(s.id)}" style="text-align:left;cursor:pointer;font:inherit;color:inherit">
    <span class="chip">${esc(s.ano)}</span><span class="chip az">${esc(s.comp)}</span><h3>${esc(s.titulo)}</h3><p>${esc(s.resumo)}</p><b>${s.aulas} aulas →</b></button>`).join('')
    || '<p>Nada encontrado. Que tal criar com a IA na aba "Criar plano"?</p>';
  $('#lista-prontas').querySelectorAll('[data-id]').forEach(b => b.onclick = () => {
    const s = SEQ.find(x => x.id === b.dataset.id);
    renderPlano({...s, tema: s.titulo, ciclo: ''}, $('#pronta-aberta'));
    $('#pronta-aberta').scrollIntoView({behavior:'smooth'});
  });
}
$('#filtro').oninput = renderProntas;

// ---------------- guia
const PASSOS = [
  ['🎯', 'Comece pelo fim', 'O que a turma deve saber fazer na última aula? Escolha 1 ou 2 habilidades da BNCC e escreva isso em uma frase.'],
  ['🔍', 'Sondagem', 'Na 1ª aula descubra o que eles já sabem: roda de conversa, desenho ou pergunta-problema. Guarde o registro.'],
  ['🧪', 'Investigação', 'Aulas do meio: material concreto, imagens, experimentos, fontes variadas. Grupos com papéis.'],
  ['🗺️', 'Sistematização', 'Organize o que aprenderam: mapa mental, quadro-síntese, cartaz com ícones.'],
  ['📣', 'Produção com destinatário', 'Termine com algo que outra pessoa vai ver: mural, vídeo, carta, apresentação, jogo.'],
  ['📈', 'Avaliação', 'Compare o registro da 1ª aula com a produção final. Use autoavaliação (semáforo, carinhas).'],
];
const IDEIAS = ['Rotação por estações: 4 mesas, 10 minutos cada, cada uma com um jeito diferente de aprender o mesmo conteúdo.',
  'Sala de aula invertida: um vídeo curto em casa (gere na aba Vídeo) e a aula vira prática.',
  'Júri simulado: a turma julga um personagem histórico ou uma decisão ambiental.',
  'Podcast da turma: em grupos, gravem 2 minutos explicando o conteúdo para crianças menores.',
  'Caça ao tesouro no pátio com pistas que só se resolvem usando o conteúdo.',
  'Museu da turma: cada grupo monta uma "sala" com objetos, desenhos e legendas.',
  'Dramatização: transforme o conteúdo em uma cena de 3 minutos.',
  'Problema do bairro: a turma investiga algo real (lixo, trânsito, água) e propõe soluções.',
  'Varal didático: conceitos em fichas penduradas que a turma organiza em ordem.',
  'Jogo de tabuleiro feito pela turma com perguntas do conteúdo.',
  'Pesquisa com a família: entrevista que traz a vida da casa para a escola (Paulo Freire).',
  'Maquete tátil: representar o conteúdo com texturas, inclusiva para estudantes cegos.',
  'Linha do tempo humana: cada estudante segura um fato e a turma se organiza.',
  'Mapa mental gigante no chão com fita crepe e desenhos.'];
const CHECK = ['Há pelo menos 2 formas de apresentar o conteúdo (imagem, fala, objeto, vídeo)?',
  'O estudante pode escolher como responder (escrever, desenhar, falar, montar)?',
  'A atividade conversa com a vida e a cultura da turma?',
  'Os textos estão em letra ampliada, frases curtas e com ícones?',
  'Vídeos têm legenda? Imagens têm descrição?',
  'Há apoio previsto para estudantes com deficiência, TEA ou dificuldades (tempo extra, par tutor, pictogramas)?',
  'A turma sabe o objetivo da aula e como será avaliada?'];
function renderGuia() {
  $('#passos-guia').innerHTML = PASSOS.map(([i, t, d], n) => `<div class="cartao"><div style="font-size:2rem">${i}</div><h3>${n + 1}. ${t}</h3><p>${d}</p></div>`).join('');
  $('#checklist').innerHTML = CHECK.map(c => `<label style="font-weight:400;display:flex;gap:8px"><input type="checkbox" style="width:auto">${c}</label>`).join('');
  $('#sortear').onclick = () => { $('#ideia').textContent = IDEIAS[Math.floor(Math.random() * IDEIAS.length)]; };
}

// ---------------- vídeo
function corCena(n) { return ['#2F5BEA', '#12A07A', '#E5487D', '#7B4FD6', '#FF7A1A', '#0E7F61'][n % 6]; }
function baixar(nome, conteudo, tipo) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([conteudo], {type: tipo})); a.download = nome; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function renderRoteiro(r) {
  ULTIMO_ROTEIRO = r;
  const total = arr(r.cenas).reduce((s, c) => s + (+c.duracao_s || 10), 0);
  $('#v-res').innerHTML = `<div class="cartao">
    ${r.aviso ? `<p class="aviso">${esc(r.aviso)}</p>` : ''}
    <h2>${esc(r.titulo)}</h2><p><span class="chip">${total} s</span><span class="chip">${esc(r.formato || '')}</span><span class="chip am">${esc(r.origem || '')}</span></p>
    <div class="tela-video" id="tela"><div class="txt">▶ Pré-visualizar</div><div class="leg">Narração com a voz do navegador. O vídeo final sai do seu programa de vídeo.</div></div>
    <p style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
      <button class="btn peq" id="v-play">▶ Pré-visualizar</button><button class="btn peq" id="v-parar">⏹ Parar</button>
      <button class="btn peq" id="v-json">⬇ Roteiro (JSON)</button><button class="btn peq" id="v-srt">⬇ Legenda (.srt)</button>
      <button class="btn peq prim" id="v-enviar">🚀 Enviar ao programa de vídeo</button></p>
    <div id="v-msg"></div>
    ${arr(r.cenas).map(c => `<div class="cena"><div style="background:${corCena(c.n)};color:#fff;border-radius:10px;padding:10px;font-weight:700;text-align:center">Cena ${esc(c.n)}<br><small>${esc(c.duracao_s)} s</small></div>
      <div><p><b>🎙️</b> ${esc(c.narracao)}</p><p><b>🎨</b> ${esc(c.imagem)}</p><p><b>🔤 Na tela:</b> ${esc(c.texto_na_tela)}</p>
      <p style="color:var(--suave)"><b>Audiodescrição:</b> ${esc(c.audiodescricao)}</p></div></div>`).join('')}
    <h3>Fontes</h3><ul>${arr(r.fontes).map(f => `<li><a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a></li>`).join('')}</ul></div>`;
  let parar = false;
  $('#v-play').onclick = async () => {
    parar = false; speechSynthesis.cancel();
    for (const c of arr(r.cenas)) {
      if (parar) break;
      const t = $('#tela'); t.style.background = corCena(c.n);
      t.innerHTML = `<div class="txt">${esc(c.texto_na_tela)}</div><div class="leg">${esc(c.narracao)}</div>`;
      await new Promise(ok => { const u = new SpeechSynthesisUtterance(c.narracao); u.lang = 'pt-BR'; u.rate = .95; u.onend = ok; u.onerror = ok;
        speechSynthesis.speak(u); setTimeout(ok, (+c.duracao_s || 10) * 1000 + 4000); });
    }
  };
  $('#v-parar').onclick = () => { parar = true; speechSynthesis.cancel(); };
  $('#v-json').onclick = () => baixar('roteiro-video.json', JSON.stringify(r, null, 2), 'application/json');
  $('#v-srt').onclick = () => baixar('legenda.srt', r.srt || '', 'text/plain');
  $('#v-enviar').onclick = async () => {
    $('#v-msg').innerHTML = '<span class="carregando"></span> Enviando...';
    try { const d = await api('/api/video/enviar', r); $('#v-msg').innerHTML = `<p class="aviso">Enviado! Resposta: ${esc(d.resposta)}</p>`; }
    catch (err) { $('#v-msg').innerHTML = `<p class="aviso">${esc(err.message)}</p>`; }
  };
}
$('#f-video').onsubmit = async e => {
  e.preventDefault();
  $('#v-res').innerHTML = '<div class="cartao"><span class="carregando"></span> Escrevendo o roteiro...</div>';
  const contexto = ULTIMO_PLANO && (ULTIMO_PLANO.tema === $('#v-tema').value || ULTIMO_PLANO.titulo === $('#v-tema').value)
    ? arr(ULTIMO_PLANO.etapas).map(x => x.titulo + ': ' + arr(x.atividades).join('; ')).join(' | ') : '';
  try { renderRoteiro(await api('/api/video/roteiro', {tema: $('#v-tema').value, ano: $('#v-ano').value, comp: $('#v-comp').value, cenas: $('#v-cenas').value, contexto})); }
  catch (err) { $('#v-res').innerHTML = `<p class="aviso">${esc(err.message)}</p>`; }
};

// ---------------- acervo
function renderAcervo() {
  const lista = fs => `<ul>${fs.map(f => `<li><a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a> <small>(${esc(f.tipo)})</small></li>`).join('')}</ul>`;
  $('#acervo-lista').innerHTML = `<p class="aviso">${esc(ACV.aviso)}</p>
    <div class="grade"><div class="cartao"><h3>Documentos oficiais</h3>${lista(ACV.oficiais)}</div>
    <div class="cartao"><h3>♿ Acessibilidade e DUA</h3>${lista(ACV.acessibilidade)}</div>
    ${Object.entries(ACV.por_componente).map(([c, fs]) => `<div class="cartao"><h3>${esc(c)}</h3>${lista(fs)}</div>`).join('')}</div>
    <h3 style="margin-top:24px">🧠 Educadores e obras de referência</h3>
    <div class="grade">${ACV.educadores.map(e => `<div class="cartao"><h4 style="margin:0">${esc(e.nome)}</h4><i>${esc(e.obra)}</i><p>${esc(e.ideia)}</p><p><b>Na sala:</b> ${esc(e.uso)}</p></div>`).join('')}</div>`;
}

// ---------------- meus planos
function renderMeus() {
  const lista = lerLS('ap-planos', []);
  $('#meus-lista').innerHTML = lista.length ? lista.map(p => `<div class="cartao"><span class="chip">${esc(p.ano)}</span><h3>${esc(p.titulo)}</h3><small>${esc(p.salvo_em)}</small>
    <p><button class="btn peq" data-abrir="${p.id}">Abrir</button> <button class="btn peq" data-apagar="${p.id}">Apagar</button></p></div>`).join('')
    : '<p>Nenhum plano salvo ainda.</p>';
  $('#meus-lista').querySelectorAll('[data-abrir]').forEach(b => b.onclick = () => renderPlano(lista.find(p => p.id == b.dataset.abrir), $('#meu-aberto'), {salvar: false}));
  $('#meus-lista').querySelectorAll('[data-apagar]').forEach(b => b.onclick = () => {
    if (confirm('Apagar este plano?')) { gravarLS('ap-planos', lista.filter(p => p.id != b.dataset.apagar)); renderMeus(); $('#meu-aberto').innerHTML = ''; } });
}

// ---------------- início
(async () => {
  [CUR, SEQ, ACV] = await Promise.all([api('/api/curriculo'), api('/api/sequencias'), api('/api/acervo')]);
  api('/api/info').then(i => { $('#status-ia').textContent = i.ia_ativa ? '🤖 ' + i.ia : '📄 modo modelo (sem IA)'; });
  $('#seg').innerHTML = Object.entries(CUR.segmentos).map(([k, v]) => `<option value="${esc(k)}">${esc(v.nome)}</option>`).join('');
  $('#seg').value = 'AI';
  $('#seg').onchange = atualizarForm; $('#comp').onchange = atualizarHabs; $('#ano').onchange = atualizarHabs;
  atualizarForm();
  $('#saberes').innerHTML = CUR.matriz_de_saberes.map(s => `<label style="font-weight:400;display:flex;gap:8px"><input type="checkbox" value="${esc(s.saber)}" style="width:auto">${s.icone} ${esc(s.saber)}</label>`).join('');
  preencherSelect($('#ods'), CUR.ods);
  renderProntas(); renderGuia(); renderAcervo(); renderMeus();
  const h = location.hash.slice(1);
  abrir(document.getElementById(h)?.classList.contains('painel') ? h : 'criar');
})();
