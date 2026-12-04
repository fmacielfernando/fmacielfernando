const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const arr = v => Array.isArray(v) ? v : (v ? [v] : []);
const linkSeguro = u => /^https?:\/\//i.test(u || '') ? u : '#';
let CUR, SEQ, ACV, DIV, ULTIMO_PLANO, ULTIMO_ROTEIRO, INFO = {};

// ---------------- relações étnico-raciais: selos e busca por tema (espelha gerador.py)
const SELO = {afro: ['✊🏾', 'Afro-brasileira e africana', 'afro'], indigena: ['🪶', 'Indígena', 'ind'], diversidade: ['🌈', 'Diversidade', 'div']};
const selos = h => arr(h.destaques).map(d => SELO[d] ? `<span class="chip ${SELO[d][2]}" title="${esc(SELO[d][1])}">${SELO[d][0]} ${esc(SELO[d][1])}</span>` : '').join('');
const semAcento = t => String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
const VAZIAS = new Set('para pelo pela com sem que como mais entre sobre seus suas minha meus ate'.split(' '));
const GATILHOS = {
  afro: ['afro', 'africa', 'negr', 'quilomb', 'escrav', 'racis', 'antirracis', 'capoeira', 'samba', 'jongo', 'maracatu', 'orixa', 'griot',
         'diaspora', 'consciencia negra', 'zumbi', 'dandara', 'abolic', 'crespo', 'black', 'etnico', 'racia'],
  indigena: ['indigen', 'indio', 'originari', 'aldeia', 'guarani', 'tupi', 'yanomami', 'terena', 'kaingang', 'pankararu', 'xavante',
             'pataxo', 'krenak', 'munduruku', 'grafismo', 'etnico', 'racia'],
  diversidade: ['diversidade', 'identidade', 'preconceito', 'discrimina', 'antirracis', 'etnico', 'racia'],
};
const destaquesDoTema = t => { const x = semAcento(t); return Object.keys(GATILHOS).filter(k => GATILHOS[k].some(g => x.includes(g))); };
const palavraBase = w => { for (const [f, t] of [['coes', 'cao'], ['oes', 'ao'], ['aes', 'ao'], ['ais', 'al'], ['eis', 'el'], ['ns', 'm'], ['es', 'e'], ['s', '']])
    if (w.endsWith(f) && w.length - f.length >= 3) return w.slice(0, -f.length) + t; return w; };
const raizes = t => new Set(semAcento(t).split(/[^a-z0-9]+/).filter(w => w.length >= 4 && !VAZIAS.has(w)).map(w => palavraBase(w).slice(0, 5)));
let _DF = null;   // peso das raízes: as raras identificam o tema (espelha gerador.py)
const peso = r => { if (!_DF) { _DF = {}; CUR.habilidades.forEach(h => raizes(h.texto).forEach(x => _DF[x] = (_DF[x] || 0) + 1)); }
  return Math.log((CUR.habilidades.length + 1) / ((_DF[r] || 0) + 1)); };
function relevancia(h, tema) {
  if (!tema) return 0;
  const rt = [...raizes(tema)], rh = raizes(h.texto), tot = rt.reduce((a, r) => a + peso(r), 0);
  const cob = tot ? rt.filter(r => rh.has(r)).reduce((a, r) => a + peso(r), 0) / tot : 0;
  const dt = destaquesDoTema(tema), dh = arr(h.destaques);
  return 10 * cob + (dt.some(d => dh.includes(d)) ? (dt.some(d => d !== 'diversidade' && dh.includes(d)) ? 3 : 1.5) : 0);
}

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
  document.querySelectorAll('nav .aba').forEach(b => b.setAttribute('aria-selected', b.dataset.p === id));
  document.querySelectorAll('.painel').forEach(p => p.classList.toggle('ativo', p.id === id));
  history.replaceState(null, '', '#' + id);
}
document.querySelectorAll('nav .aba').forEach(b => b.onclick = () => abrir(b.dataset.p));

// ---------------- formulário do plano
function preencherSelect(el, itens) { el.innerHTML = itens.map(i => `<option>${esc(i)}</option>`).join(''); }
function atualizarForm() {
  const seg = $('#seg').value;
  preencherSelect($('#ano'), CUR.segmentos[seg].anos);
  preencherSelect($('#comp'), CUR.componentes[seg]);
  atualizarHabs();
}
function atualizarHabs() {
  const seg = $('#seg').value, comp = $('#comp').value, ano = $('#ano').value, tema = $('#tema').value;
  const marcadas = new Set([...document.querySelectorAll('#habs input:checked')].map(i => i.value));
  let hs = CUR.habilidades.filter(h => h.seg === seg && h.comp === comp);
  const doAno = hs.filter(h => !h.anos || h.anos.includes(ano));
  hs = doAno.length ? doAno : hs;
  const total = hs.length, busca = semAcento($('#habs-busca').value.trim());
  if ($('#habs-erer').checked) hs = hs.filter(h => arr(h.destaques).length);
  if (busca) hs = hs.filter(h => marcadas.has(h.codigo) || semAcento(h.codigo + ' ' + h.texto).includes(busca));
  // marcadas primeiro, depois as mais ligadas ao tema; o resto na ordem da BNCC
  hs = hs.map((h, i) => [h, i]).sort((a, b) => (marcadas.has(b[0].codigo) - marcadas.has(a[0].codigo))
    || (relevancia(b[0], tema) - relevancia(a[0], tema)) || (a[1] - b[1])).map(x => x[0]);
  const nErer = doAno.filter(h => arr(h.destaques).length).length;
  $('#habs-info').textContent = `${hs.length} de ${total} habilidades de ${comp} (${ano})` + (nErer ? ` • ${nErer} sobre relações étnico-raciais` : '') + (tema ? ' • as mais ligadas ao tema aparecem primeiro' : '');
  $('#habs').innerHTML = hs.length ? hs.map(h => `<label class="${arr(h.destaques).length ? 'hab-erer' : ''}" style="font-weight:400;display:flex;gap:8px;align-items:flex-start;padding:4px">
      <input type="checkbox" value="${esc(h.codigo)}" ${marcadas.has(h.codigo) ? 'checked' : ''} style="width:auto;margin-top:5px"><span><b>${esc(h.codigo)}</b> ${esc(h.texto)} ${selos(h)}</span></label>`).join('')
    : `<p class="aviso">${$('#habs-erer').checked ? 'Este componente não tem, neste ano, habilidade da BNCC que cite o tema. Desmarque o filtro e traga o tema pelos exemplos, autores e materiais (Leis 10.639 e 11.645), ou veja a aba ✊🏾🪶 Afro e indígena.' : 'Nenhuma habilidade encontrada com essa busca.'}</p>`;
}
let _tHabs; const atualizarHabsDepois = () => { clearTimeout(_tHabs); _tHabs = setTimeout(atualizarHabs, 250); };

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
    <ul>${habs.map(h => `<li><b>${esc(h.codigo)}</b> ${esc(h.texto)} ${selos(CUR.habilidades.find(x => x.codigo === h.codigo) || {})}</li>`).join('')}</ul>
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
  try { ULTIMO_PLANO = await api('/api/plano', corpo); renderPlano(ULTIMO_PLANO, res); barraReacao(res, 'Criar plano'); res.scrollIntoView({behavior:'smooth'}); }
  catch (err) { res.innerHTML = `<p class="aviso">Não deu certo: ${esc(err.message)}</p>`; }
};

// ---------------- sequências prontas
const cartaoSeq = s => `<button class="cartao" data-id="${esc(s.id)}" style="text-align:left;cursor:pointer;font:inherit;color:inherit">
    <span class="chip">${esc(s.ano)}</span><span class="chip az">${esc(s.comp)}</span>${selos(s)}<h3>${esc(s.titulo)}</h3><p>${esc(s.resumo)}</p><b>${s.aulas} aulas →</b></button>`;
function ligarSeqs(lista, alvo) {
  lista.querySelectorAll('[data-id]').forEach(b => b.onclick = () => {
    const s = SEQ.find(x => x.id === b.dataset.id);
    renderPlano({...s, tema: s.titulo, ciclo: ''}, alvo); barraReacao(alvo, 'Sequências prontas');
    alvo.scrollIntoView({behavior:'smooth'});
  });
}
function renderProntas() {
  const f = semAcento($('#filtro').value || ''), so = $('#filtro-erer').getAttribute('aria-pressed') === 'true';
  const itens = SEQ.filter(s => (!so || arr(s.destaques).length) && (!f || semAcento([s.titulo, s.ano, s.comp, s.resumo].join(' ')).includes(f)))
    .sort((a, b) => !!arr(b.destaques).length - !!arr(a.destaques).length);
  $('#lista-prontas').innerHTML = itens.map(cartaoSeq).join('') || '<p>Nada encontrado. Que tal criar com a IA na aba "Criar plano"?</p>';
  ligarSeqs($('#lista-prontas'), $('#pronta-aberta'));
}
$('#filtro').oninput = renderProntas;
$('#filtro-erer').onclick = e => { const b = e.currentTarget; b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true'); renderProntas(); };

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
function renderRoteiro(r) {
  ULTIMO_ROTEIRO = r;
  const total = arr(r.cenas).reduce((s, c) => s + (+c.duracao_s || 10), 0);
  $('#v-res').innerHTML = `<div class="cartao">
    ${r.aviso ? `<p class="aviso">${esc(r.aviso)}</p>` : ''}
    <h2>${esc(r.titulo)}</h2><p><span class="chip">${r.minutos_estimados ? '≈ ' + String(r.minutos_estimados).replace('.', ',') + ' min de narração' : total + ' s'}</span><span class="chip">${esc(r.formato || '')}</span><span class="chip am">${esc(r.origem || '')}</span></p>
    <div class="v-mp4" id="v-mp4">
      <h3 style="margin-top:0">🎞️ Videoaula em MP4</h3>
      <p style="color:var(--suave);margin:4px 0 10px">Narração, imagens, desenhos animados, legenda e o visual da matéria. Fica pronta mais ou menos no tempo do próprio vídeo.</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap" role="radiogroup" aria-label="Formato">
        <label class="opcao"><input type="radio" name="v-formato" value="libras" checked> 🤟 Com espaço para intérprete de Libras</label>
        <label class="opcao"><input type="radio" name="v-formato" value="cheio"> 🖥️ Tela cheia</label>
        ${arr(INFO.narradores).length ? `<p style="margin:10px 0 4px"><b>🎙️ Narrador</b></p>` + arr(INFO.narradores).map((n, k) => `<label class="opcao"><input type="radio" name="v-narrador" value="${esc(n.id)}" ${k === 0 ? 'checked' : ''}> ${esc(n.nome)}</label>`).join('')
          + `<p class="v-img-info">A sua voz clonada roda no processador e demora: uns 15 minutos para cada minuto de vídeo. Dá para deixar gerando e voltar depois.</p>` : ''}
      </div>
      <p style="margin:12px 0 0"><button class="btn prim" id="v-fazer">🎬 Fazer o vídeo</button></p>
      <div id="v-andamento" aria-live="polite"></div>
    </div>
    <details style="margin-top:12px"><summary>Prévia rápida do roteiro (sem narração gravada)</summary><div id="v-player"></div></details>
    ${INFO.video_integrado ? '<p style="margin-top:12px"><button class="btn peq" id="v-enviar">🚀 Enviar ao programa de vídeo</button></p>' : ''}
    <div id="v-msg"></div>
    ${arr(r.cenas).map(c => `<div class="cena"><div style="background:${corCena(c.n)};color:#fff;border-radius:10px;padding:10px;font-weight:700;text-align:center">Cena ${esc(c.n)}<br><small>≈ ${Math.round(String(c.narracao || '').split(/\s+/).length / (r.publico === 'pequenos' ? 140 : 165) * 60)} s</small></div>
      <div><p><b>🎙️</b> ${esc(c.narracao)}</p><div class="v-img" data-i="${arr(r.cenas).indexOf(c)}"></div><p><b>🔤 Na tela:</b> ${esc(c.texto_na_tela)}</p>
      <p style="color:var(--suave)"><b>Audiodescrição:</b> ${esc(c.audiodescricao)}</p></div></div>`).join('')}
    <h3>Fontes</h3><ul>${arr(r.fontes).map(f => `<li><a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a></li>`).join('')}</ul></div>`;
  r.id = r.id || ('gerado-' + Date.now());
  tocar(r, $('#v-player'));
  barraReacao($('#v-player'), 'Vídeo do tema');
  if (!INFO.video_motor) {
    $('#v-mp4').innerHTML = '<p class="aviso">O motor de vídeo não está instalado neste computador. Veja <code>video/LEIA-ME.md</code>. O roteiro e a prévia continuam funcionando.</p>';
  }
  $('#v-fazer') && ($('#v-fazer').onclick = () => fazerVideo(r));
  if (INFO.video_motor) montarImagens(r);
  else document.querySelectorAll('#v-res .v-img').forEach(el => { el.remove(); });
  if ($('#v-enviar')) $('#v-enviar').onclick = async () => {
    $('#v-msg').innerHTML = '<span class="carregando"></span> Enviando...';
    try { const d = await api('/api/video/enviar', r); $('#v-msg').innerHTML = `<p class="aviso">Enviado! Resposta: ${esc(d.resposta)}</p>`; }
    catch (err) { $('#v-msg').innerHTML = `<p class="aviso">${esc(err.message)}</p>`; }
  };
}
// ---- o que aparece no quadro de cada cena (antes de fazer o vídeo): foto, desenho animado (lousa) ou cartão
const BUSCAS_IMG = {};
async function candidatasImg(termo) {
  const k = termo.trim().toLowerCase();
  if (!BUSCAS_IMG[k]) BUSCAS_IMG[k] = api('/api/video/imagens', {termo}).then(d => d.candidatas).catch(e => { delete BUSCAS_IMG[k]; throw e; });
  return BUSCAS_IMG[k];
}
function montarImagens(r) {
  document.querySelectorAll('#v-res .v-img').forEach(async el => {
    const c = arr(r.cenas)[+el.dataset.i];
    if (!c) return;
    if (c.desenho && c.desenho.desenho) { el.innerHTML = `<p class="v-img-info">✏️ Desenho de matemática feito por código (${esc(c.desenho.desenho)}), nas cores da matéria.</p>`; return; }
    el.innerHTML = '<p class="v-img-info"><span class="carregando"></span> Procurando imagens e desenhos…</p>';
    // desenhos do acervo que a narração cita: com 2 ou mais, a cena começa como lousa desenhada
    try { c._citados = (await api('/api/video/desenhos', {texto: c.narracao || ''})).itens; } catch (e) { c._citados = []; }
    const pausa = /\bpause\b/i.test((c.texto_na_tela || '') + ' ' + (c.narracao || '')) && (c.narracao || '').includes('?');
    if (!c.visual && pausa) { c.visual = 'cartao'; c.sem_imagem = true; }  // vira o quadro "Pause e responda"
    if (!c.visual && arr(c.desenhos).length) {  // a IA montou a lousa desta cena (ex.: blocos ➜ casa)
      try {
        const esc_ = (await api('/api/video/desenhos', {nomes: c.desenhos})).itens;
        if (esc_.length) { c.visual = 'desenho'; c.lousa = esc_.map(x => x.id); c._lousa = esc_; }
      } catch (e) { /* segue com a escolha automática */ }
    }
    if (!c.visual) {
      c.visual = c._citados.length >= 2 ? 'desenho' : (c.busca_imagem ? 'foto' : 'cartao');
      if (c.visual === 'desenho') c.lousa = c._citados.map(x => x.id);
      c._lousa = c._citados.slice();
    }
    desenharCena(el, c);
    if (c.busca_imagem && !c.commons) {
      candidatasImg(c.busca_imagem).then(l => {
        if (c.commons) return;
        if (l.length) Object.assign(c, {commons: l[0].titulo, _mini: l[0].miniatura, _cred: l[0].autor + ' · ' + l[0].licenca});
        else c._nada = true;
        desenharCena(el, c);
      }).catch(() => { c._erro = true; desenharCena(el, c); });
    }
  });
}
function desenharCena(el, c) {
  const modo = c.visual || 'foto', i = el.dataset.i;
  const aba = (m, rot) => `<button type="button" class="v-modo${modo === m ? ' sel' : ''}" data-modo="${m}" aria-pressed="${modo === m}">${rot}</button>`;
  el.innerHTML = `<div class="v-modos" role="group" aria-label="O que aparece no quadro">${aba('foto', '📷 Foto')}${aba('desenho', '✏️ Desenho animado')}${aba('cartao', '🔤 Só texto')}</div><div class="v-modo-corpo"></div>`;
  el.querySelectorAll('[data-modo]').forEach(b => b.onclick = () => {
    c.visual = b.dataset.modo; c.sem_imagem = c.visual === 'cartao';
    if (c.visual === 'desenho' && !arr(c.lousa).length) c.lousa = arr(c._lousa || c._citados).map(x => x.id);
    desenharCena(el, c);
  });
  const corpo = el.querySelector('.v-modo-corpo');
  if (modo === 'cartao') { corpo.innerHTML = `<div class="v-img-cartao">🔤 Cartão com o texto<br><b>${esc(c.texto_na_tela || '')}</b></div>`; return; }
  if (modo === 'desenho') return painelLousa(corpo, c, i);
  painelFoto(corpo, c, i);
}
function painelLousa(corpo, c, i) {
  c._lousa = c._lousa || [];
  const ids = arr(c.lousa);
  const itens = ids.map(id => c._lousa.find(x => x.id === id) || arr(c._citados).find(x => x.id === id) || {id, rotulo: id.split(':').pop(), miniatura: '/api/video/desenho?id=' + encodeURIComponent(id)});
  corpo.innerHTML = `<div class="v-lousa${c.seta ? ' com-seta' : ''}">${itens.length ? itens.map(x => `<figure><img src="${esc(x.miniatura)}" alt="${esc(x.rotulo)}"><figcaption>${esc(x.rotulo)}</figcaption>
      <button type="button" class="v-tira" data-tira="${esc(x.id)}" aria-label="Tirar ${esc(x.rotulo)}">✕</button></figure>`).join('')
      : '<p class="v-img-info">Nenhum desenho ainda. Procure abaixo.</p>'}</div>
    <label class="v-seta"><input type="checkbox" ${c.seta ? 'checked' : ''}> ➜ Setas entre os desenhos (partes que formam o todo, etapas, causa e efeito)</label>
    <p class="v-img-info">Os desenhos são traçados no quadro na hora em que a narração fala deles, na ordem acima (até 6 por cena).</p>
    <form class="v-img-busca"><label class="sr" for="vd-${i}">Procurar desenho</label>
      <input id="vd-${i}" placeholder="ex.: sol, coração, vulcão, arara"><button class="btn peq prim">🔎 Procurar desenho</button></form>
    <div class="v-img-grade v-des-grade"></div>`;
  corpo.querySelector('.v-seta input').onchange = e => { c.seta = e.target.checked; };
  corpo.querySelectorAll('[data-tira]').forEach(b => b.onclick = () => { c.lousa = arr(c.lousa).filter(x => x !== b.dataset.tira); painelLousa(corpo, c, i); });
  const grade = corpo.querySelector('.v-des-grade');
  corpo.querySelector('form').onsubmit = async e => {
    e.preventDefault();
    const termo = corpo.querySelector('input').value.trim(); if (!termo) return;
    grade.innerHTML = '<span class="carregando"></span>';
    try {
      const d = await api('/api/video/desenhos', {termo});
      if (!d.acervo) { grade.innerHTML = '<p class="aviso">O acervo de desenhos não está neste computador.</p>'; return; }
      grade.innerHTML = d.itens.length ? d.itens.map((x, k) => `<button type="button" class="v-img-op${arr(c.lousa).includes(x.id) ? ' sel' : ''}" data-k="${k}">
          <img src="${esc(x.miniatura)}" alt="${esc(x.rotulo)}" loading="lazy" style="object-fit:contain;background:#fff"><small>${esc(x.rotulo)}</small></button>`).join('')
        : '<p class="v-img-info">Nada com esse nome no acervo. Tente outra palavra.</p>';
      grade.onclick = ev => {
        const b = ev.target.closest('[data-k]'); if (!b) return;
        const x = d.itens[+b.dataset.k];
        if (arr(c.lousa).includes(x.id) || arr(c.lousa).length >= 6) return;
        c.lousa = [...arr(c.lousa), x.id]; c._lousa.push(x);
        painelLousa(corpo, c, i);
      };
    } catch (err) { grade.innerHTML = `<p class="aviso">${esc(err.message)}</p>`; }
  };
}
function painelFoto(corpo, c, i) {
  const atual = c._mini ? `<img src="${esc(c._mini)}" alt="Imagem escolhida para a cena" loading="lazy">`
    : c._erro ? '<div class="v-img-cartao">⚠️ Banco de imagens fora do ar</div>'
    : (c._nada || !c.busca_imagem) && !c.commons ? '<div class="v-img-cartao">Nenhuma foto escolhida ainda</div>'
    : '<div class="v-img-cartao"><span class="carregando"></span></div>';
  corpo.innerHTML = `<div class="v-img-atual">${atual}<div><p class="v-img-info">${c._mini ? '🖼️ ' + esc(c._cred || '') + ' · Wikimedia Commons' : ''}</p>
      <button type="button" class="btn peq" data-acao="trocar" aria-expanded="false">🔁 Trocar foto</button></div></div>
    <div class="v-img-escolha" hidden>
      <form class="v-img-busca"><label class="sr" for="vb-${i}">Procurar foto</label>
        <input id="vb-${i}" value="${esc(c.busca_imagem || '')}" placeholder="ex.: baobab tree, Map of Brazil">
        <button class="btn peq prim">🔎 Procurar</button></form>
      <p class="v-img-info">Dica: em inglês o banco tem muito mais imagens. Todas têm licença aberta e passam por filtro de conteúdo.</p>
      <div class="v-img-grade" role="list"></div></div>`;
  const painel = corpo.querySelector('.v-img-escolha'), grade = corpo.querySelector('.v-img-grade'), bt = corpo.querySelector('[data-acao="trocar"]');
  let vez = 0;  // só vale a resposta da última busca (uma busca lenta não apaga a mais nova)
  const procurar = async termo => {
    if (!termo.trim()) return;
    const minha = ++vez;
    grade.innerHTML = '<span class="carregando"></span>';
    try {
      const l = await candidatasImg(termo);
      if (minha !== vez) return;
      grade.innerHTML = l.length ? l.map((x, k) => `<button type="button" role="listitem" class="v-img-op${x.titulo === c.commons ? ' sel' : ''}" data-k="${k}" title="${esc(x.titulo.replace('File:', ''))}">
          <img src="${esc(x.miniatura)}" alt="${esc(x.titulo.replace('File:', '').replace(/\.[a-z]+$/i, ''))}" loading="lazy"><small>${esc(x.autor)} · ${esc(x.licenca)}</small></button>`).join('')
        : '<p class="v-img-info">Nada encontrado. Tente outra palavra, de preferência em inglês.</p>';
      grade.onclick = e => {
        const b = e.target.closest('[data-k]'); if (!b) return;
        const x = l[+b.dataset.k];
        Object.assign(c, {commons: x.titulo, _mini: x.miniatura, _cred: x.autor + ' · ' + x.licenca, sem_imagem: false, _nada: false, busca_imagem: termo});
        painelFoto(corpo, c, i);
      };
    } catch (err) { if (minha === vez) grade.innerHTML = `<p class="aviso">${esc(err.message)}</p>`; }
  };
  bt.onclick = () => {
    painel.hidden = !painel.hidden; bt.setAttribute('aria-expanded', String(!painel.hidden));
    if (!painel.hidden && !grade.innerHTML) procurar(corpo.querySelector('input').value);
  };
  corpo.querySelector('form').onsubmit = e => { e.preventDefault(); procurar(corpo.querySelector('input').value); };
}

async function fazerVideo(r) {
  const formato = (document.querySelector('[name="v-formato"]:checked') || {}).value || 'libras';
  const narrador = (document.querySelector('[name="v-narrador"]:checked') || {}).value || '';
  const and = $('#v-andamento'), bt = $('#v-fazer');
  bt.disabled = true;
  and.innerHTML = '<p><span class="carregando"></span> Mandando para a fila...</p>';
  let id;
  try { id = (await api('/api/video/gerar', {roteiro: {...r, ano: r.ano || $('#v-ano').value || turmaPadrao().ano, comp: r.comp || $('#v-comp').value || turmaPadrao().comp, narrador}, formato})).id; }
  catch (err) { and.innerHTML = `<p class="aviso">${esc(err.message)}</p>`; bt.disabled = false; return; }
  const passo = async () => {
    let e;
    try { e = await api('/api/video/estado?id=' + encodeURIComponent(id)); }
    catch (err) { and.innerHTML = `<p class="aviso">${esc(err.message)}</p>`; bt.disabled = false; return; }
    if (e.estado === 'erro') { and.innerHTML = `<p class="aviso">Não deu certo: ${esc(e.erro)}</p>`; bt.disabled = false; return; }
    if (e.estado !== 'pronto') {
      and.innerHTML = `<div class="barra-prog" role="progressbar" aria-valuenow="${e.pct || 0}" aria-valuemin="0" aria-valuemax="100"><i style="width:${e.pct || 0}%"></i></div><p style="margin:6px 0 0;color:var(--suave)">${esc(e.etapa || '')}…</p>`;
      return setTimeout(passo, 2000);
    }
    const a = e.arquivos;
    and.innerHTML = `<video controls preload="metadata" src="${a['video.mp4']}" style="width:100%;border-radius:12px;margin-top:12px;background:#000">
        <track kind="captions" srclang="pt-BR" label="Português" src="${a['legendas.vtt']}"></video>
      <p><span class="chip">${Math.round(e.duracao_s || 0)} s</span><span class="chip">${e.formato === 'cheio' ? 'tela cheia' : 'com espaço para Libras'}</span><span class="chip">feito em ${Math.round(e.gerado_em_s || 0)} s</span></p>
      <p style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn peq prim" href="${a['video.mp4']}" download="${esc(slug(r.titulo))}.mp4">⬇️ Baixar MP4</a>
        <a class="btn peq" href="${a['legendas.srt']}" download="${esc(slug(r.titulo))}.srt">⬇️ Legenda (.srt)</a>
        <a class="btn peq" href="${a['previa.html']}" target="_blank" rel="noopener">🔍 Conferir quadro a quadro</a>
        ${e.formato !== 'cheio' ? `<a class="btn peq" href="${a['zona-libras.png']}" target="_blank" rel="noopener">🤟 Espaço do intérprete</a>` : ''}</p>
      ${arr(e.avisos).length ? `<details><summary>Avisos (${e.avisos.length})</summary><ul>${e.avisos.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}
      <details><summary>Créditos das imagens</summary><ul>${arr(e.creditos).map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>
      <p style="color:var(--suave);font-size:.9rem">Confira as imagens antes de passar para a turma: elas vêm de um banco aberto (Wikimedia Commons).</p>`;
    bt.disabled = false; bt.textContent = '🔁 Fazer de novo';
  };
  passo();
}
const slug = t => String(t || 'videoaula').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-zA-Z0-9]+/g, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 60) || 'videoaula';
$('#f-video').onsubmit = async e => {
  e.preventDefault();
  $('#v-res').innerHTML = '<div class="cartao"><span class="carregando"></span> Escrevendo o roteiro...</div>';
  const contexto = ULTIMO_PLANO && (ULTIMO_PLANO.tema === $('#v-tema').value || ULTIMO_PLANO.titulo === $('#v-tema').value)
    ? arr(ULTIMO_PLANO.etapas).map(x => x.titulo + ': ' + arr(x.atividades).join('; ')).join(' | ') : '';
  try { renderRoteiro(await api('/api/video/roteiro', {tema: $('#v-tema').value, ano: $('#v-ano').value, comp: $('#v-comp').value, minutos: $('#v-minutos').value, publico: $('#v-publico').value, contexto})); }
  catch (err) { $('#v-res').innerHTML = `<p class="aviso">${esc(err.message)}</p>`; }
};

// ---------------- acervo
function renderAcervo() {
  const lista = fs => `<ul>${fs.map(f => `<li><a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a> <small>(${esc(f.tipo)})</small></li>`).join('')}</ul>`;
  $('#acervo-lista').innerHTML = `<p class="aviso">${esc(ACV.aviso)}</p>
    <div class="grade"><div class="cartao"><h3>Documentos oficiais</h3>${lista(ACV.oficiais)}</div>
    <div class="cartao"><h3>♿ Acessibilidade e DUA</h3>${lista(ACV.acessibilidade)}</div>
    ${arr(ACV.relacoes_etnico_raciais).length ? `<div class="cartao"><h3>✊🏾🪶 Relações étnico-raciais e povos indígenas</h3>${lista(ACV.relacoes_etnico_raciais)}<button class="btn peq" onclick="abrir('diversidade')">Ver livros, cuidados e datas →</button></div>` : ''}
    ${Object.entries(ACV.por_componente).map(([c, fs]) => `<div class="cartao"><h3>${esc(c)}</h3>${lista(fs)}</div>`).join('')}</div>
    <h3 style="margin-top:24px">🧠 Educadores e obras de referência</h3>
    <div class="grade">${ACV.educadores.map(e => `<div class="cartao"><h4 style="margin:0">${esc(e.nome)}</h4><i>${esc(e.obra)}</i><p>${esc(e.ideia)}</p><p><b>Na sala:</b> ${esc(e.uso)}</p></div>`).join('')}</div>`;
}

// ---------------- aba Afro e indígena
const FOCO_DIV = {'Todas': null, '✊🏾 Afro': 'afro', '🪶 Indígena': 'indigena', '🌈 Diversidade': 'diversidade'};
function renderDivHabs() {
  const seg = $('#div-seg').value, ano = $('#div-ano').value;
  const g = document.querySelector('[data-chips="div-foco"]'), foco = FOCO_DIV[valoresChips(g)[0] || 'Todas'];
  const hs = CUR.habilidades.filter(h => h.seg === seg && arr(h.anos).includes(ano) && arr(h.destaques).length && (!foco || h.destaques.includes(foco)));
  const porComp = {}; hs.forEach(h => (porComp[h.comp] = porComp[h.comp] || []).push(h));
  $('#div-lista-habs').innerHTML = Object.keys(porComp).length ? Object.entries(porComp).map(([c, l]) => `<h4 style="margin:14px 0 4px">${esc(c)} <small>(${l.length})</small></h4>
    <ul style="margin:0">${l.map(h => `<li><b>${esc(h.codigo)}</b> ${esc(h.texto)} ${selos(h)}</li>`).join('')}</ul>`).join('')
    : '<p>Nenhuma habilidade da BNCC cita o tema neste ano com esse filtro. Use as de identidade e diversidade (🌈) ou traga o tema pelos autores, exemplos e materiais.</p>';
}
const faixaServe = (faixa, seg, ano) => {
  if (seg === 'EI') return faixa.includes('EI');
  const n = parseInt(ano), nums = [...faixa.matchAll(/(\d)º/g)].map(m => +m[1]);
  if (!nums.length) return false;
  return faixa.includes(' ao ') ? nums[0] <= n && n <= nums[nums.length - 1] : nums.includes(n);
};
function renderDivLivros() {
  const seg = $('#div-seg').value, ano = $('#div-ano').value;
  const ls = DIV.literatura.map(l => ({...l, serve: faixaServe(l.faixa, seg, ano)})).sort((a, b) => b.serve - a.serve);
  $('#div-lista-livros').innerHTML = `<p style="color:var(--suave);margin-top:0">Em destaque, os indicados para ${esc(ano)}. Leia o livro inteiro antes de levar para a turma.</p>
    <ul>${ls.map(l => `<li style="${l.serve ? '' : 'opacity:.6'}"><b>${esc(l.titulo)}</b>, ${esc(l.autor)} <span class="chip">${esc(l.faixa)}</span> <small>${esc(l.tema)}</small></li>`).join('')}</ul>`;
}
function renderDiversidade() {
  $('#div-chamada').textContent = DIV.chamada;
  $('#div-aviso').textContent = DIV.aviso;
  $('#div-seg').innerHTML = Object.entries(CUR.segmentos).map(([k, v]) => `<option value="${esc(k)}">${esc(v.nome)}</option>`).join('');
  const t = turmaPadrao(); $('#div-seg').value = t.seg;
  const enche = () => { preencherSelect($('#div-ano'), CUR.segmentos[$('#div-seg').value].anos); };
  enche(); if ([...$('#div-ano').options].some(o => o.value === t.ano)) $('#div-ano').value = t.ano;
  const g = document.querySelector('[data-chips="div-foco"]');
  g.innerHTML = Object.keys(FOCO_DIV).map((k, i) => `<button type="button" class="chipbtn" aria-pressed="${i === 0}" data-v="${esc(k)}">${esc(k)}</button>`).join('');
  ligarChips(g.parentElement); g.addEventListener('click', renderDivHabs);
  $('#div-seg').onchange = () => { enche(); renderDivHabs(); renderDivLivros(); };
  $('#div-ano').onchange = () => { renderDivHabs(); renderDivLivros(); };
  renderDivHabs(); renderDivLivros();
  $('#div-lista-seqs').innerHTML = SEQ.filter(s => arr(s.destaques).length).map(cartaoSeq).join('');
  ligarSeqs($('#div-lista-seqs'), $('#div-seq-aberta'));
  $('#div-lista-cuidados').innerHTML = DIV.cuidados.map(c => `<div class="cartao cuidado"><p style="margin-top:0"><span class="ev">✗ Evite:</span> ${esc(c.evite)}</p><p style="margin-bottom:0"><span class="fz">✓ Faça:</span> ${esc(c.faca)}</p></div>`).join('');
  $('#div-calendario').innerHTML = `<ul style="padding-left:18px">${DIV.calendario.map(d => `<li><b>${esc(d.data)}</b> ${esc(d.nome)}<br><small>${esc(d.ideia)}</small></li>`).join('')}</ul>`;
  $('#div-leis').innerHTML = `<ul style="padding-left:18px">${DIV.leis.map(l => `<li>${l.url ? `<a href="${esc(linkSeguro(l.url))}" target="_blank" rel="noopener"><b>${esc(l.nome)}</b></a>` : `<b>${esc(l.nome)}</b>`}: ${esc(l.texto)}</li>`).join('')}</ul>`;
  $('#div-fontes').innerHTML = `<ul style="padding-left:18px">${DIV.fontes.map(f => `<li><a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a> <small>(${esc(f.tipo)})</small></li>`).join('')}</ul>`;
  $('#div-ferr').onclick = () => { abrir('rapido'); abrirFerramenta(FERR.find(f => f.tipo === 'diversidade')); };
  document.querySelectorAll('#diversidade [data-ir]').forEach(b => b.onclick = () => document.getElementById(b.dataset.ir).scrollIntoView({behavior: 'smooth'}));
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


// ================= Minha turma
let TURMA = lerLS('ap-turma', null), VIDEOS = [];
function turmaPadrao() { return TURMA || {seg: 'AI', ano: '1º ano', comp: 'Língua Portuguesa', nec: []}; }
function resumoTurma() { const t = turmaPadrao(); $('#turma-resumo').textContent = TURMA ? `${t.ano} • ${t.comp}` : 'escolher'; }
function abrirTurma() {
  const t = turmaPadrao();
  $('#t-seg').innerHTML = Object.entries(CUR.segmentos).map(([k, v]) => `<option value="${esc(k)}">${esc(v.nome)}</option>`).join('');
  $('#t-seg').value = t.seg;
  const enche = () => { const sg = $('#t-seg').value; preencherSelect($('#t-ano'), CUR.segmentos[sg].anos); preencherSelect($('#t-comp'), CUR.componentes[sg]); };
  enche(); $('#t-ano').value = t.ano; $('#t-comp').value = t.comp; $('#t-seg').onchange = enche;
  $('#t-nec').innerHTML = chips('nec', CUR.necessidades, true, t.nec || []);
  ligarChips($('#t-nec'));
  $('#dlg-turma').showModal();
}
$('#btn-turma').onclick = abrirTurma;
$('#f-turma').addEventListener('submit', () => {
  TURMA = {seg: $('#t-seg').value, ano: $('#t-ano').value, comp: $('#t-comp').value, nec: valoresChips($('#t-nec'))};
  gravarLS('ap-turma', TURMA); resumoTurma(); aplicarTurmaNoForm();
});
function aplicarTurmaNoForm() {
  if (!TURMA) return;
  $('#seg').value = TURMA.seg; atualizarForm(); $('#ano').value = TURMA.ano; $('#comp').value = TURMA.comp; atualizarHabs();
  if (TURMA.nec?.length && !$('#obs').value) $('#obs').value = 'Estudantes com: ' + TURMA.nec.join(', ');
  temaChips();
}

// ================= chips
function chips(nome, opcoes, multi, marcados = []) {
  return `<div data-chips="${esc(nome)}" data-multi="${multi ? 1 : 0}">` + opcoes.map(o =>
    `<button type="button" class="chipbtn" aria-pressed="${marcados.includes(o)}" data-v="${esc(o)}">${esc(o)}</button>`).join('') + '</div>';
}
function ligarChips(raiz) {
  raiz.querySelectorAll('[data-chips]').forEach(g => g.onclick = e => {
    const b = e.target.closest('.chipbtn'); if (!b) return;
    if (g.dataset.multi !== '1') g.querySelectorAll('.chipbtn').forEach(x => x !== b && x.setAttribute('aria-pressed', 'false'));
    b.setAttribute('aria-pressed', b.getAttribute('aria-pressed') !== 'true');
    g.dispatchEvent(new Event('mudou'));
  });
}
const valoresChips = g => [...(g.matches('[data-chips]') ? g : g.querySelector('[data-chips]')).querySelectorAll('[aria-pressed="true"]')].map(b => b.dataset.v);
const temasDe = comp => (CUR.temas || {})[comp] || [];
function temaChips() {
  const ic = t => { const d = destaquesDoTema(t); return d.includes('indigena') && !d.includes('afro') ? '🪶 ' : d.includes('afro') ? '✊🏾 ' : ''; };
  $('#tema-chips').innerHTML = temasDe($('#comp').value).map(t => `<button type="button" class="chipbtn" data-t="${esc(t)}">${ic(t)}${esc(t)}</button>`).join('');
  $('#tema-chips').onclick = e => { const b = e.target.closest('[data-t]'); if (b) { $('#tema').value = b.dataset.t; atualizarHabs(); } };
}

// ================= ferramentas de 1 clique
const FERR = [
  {tipo: 'aula', ic: '⏰', t: 'Aula de amanhã', d: 'Uma aula completa, pronta para aplicar.', campos: ['tema']},
  {tipo: 'diversidade', ic: '✊🏾', t: 'Aula afro e indígena', d: 'História e cultura afro-brasileira, africana e indígena (Leis 10.639 e 11.645).', campos: ['foco', 'tema_erer']},
  {tipo: 'atividade', ic: '📝', t: 'Atividade para imprimir', d: 'Mesma atividade em 3 níveis (DUA).', campos: ['tema']},
  {tipo: 'inclusao', ic: '♿', t: 'Adaptar para inclusão', d: 'TEA, TDAH, DI, baixa visão, surdez...', campos: ['necessidade', 'tema']},
  {tipo: 'prova', ic: '✅', t: 'Prova + rubrica', d: 'Questões, rubrica e versão acessível.', campos: ['tema', 'questoes']},
  {tipo: 'relatorio', ic: '🗒️', t: 'Relatório descritivo', d: 'Marque o que observou e o texto sai pronto.', campos: ['aspectos']},
  {tipo: 'recado', ic: '📨', t: 'Recado às famílias', d: 'Bilhete para a agenda + versão WhatsApp.', campos: ['tipo_recado', 'data']},
  {tipo: 'foco', ic: '🧘', t: 'Turma agitada?', d: 'Dinâmicas de 5 minutos para a atenção.', campos: []},
  {tipo: 'aula_vaga', ic: '🆘', t: 'Aula vaga / substituição', d: 'Atividade sem preparo, agora.', campos: []},
  {tipo: 'sondagem', ic: '🔎', t: 'Sondagem e agrupamentos', d: 'Como diagnosticar e agrupar a turma.', campos: []},
  {tipo: 'video', ic: '🎬', t: 'Vídeo do tema', d: 'Videoaula curta narrada para projetar.', campos: ['tema', 'publico']},
];
const ASPECTOS_JS = {
  EI: [['interage', 'Interage com colegas e adultos'], ['expressa', 'Expressa ideias e sentimentos'], ['autonomia', 'Autonomia nos cuidados e na rotina'],
       ['brinca', 'Participa das brincadeiras'], ['movimento', 'Explora movimentos'], ['historias', 'Interesse por histórias'], ['quantidades', 'Relaciona números e quantidades']],
  AI: [['leitura', 'Leitura'], ['escrita', 'Escrita'], ['calculo', 'Raciocínio matemático'], ['participa', 'Participação nas atividades'], ['convivio', 'Convívio e colaboração'], ['organiza', 'Organização']],
};
function renderFerramentas() {
  $('#ferramentas').innerHTML = FERR.map(f => `<button class="cartao ferr" data-f="${f.tipo}"><div class="ic">${f.ic}</div><h3>${f.t}</h3><p>${f.d}</p></button>`).join('');
  $('#ferramentas').onclick = e => { const b = e.target.closest('[data-f]'); if (b) abrirFerramenta(FERR.find(f => f.tipo === b.dataset.f)); };
}
function abrirFerramenta(f) {
  const t = turmaPadrao(), aspectos = ASPECTOS_JS[t.seg === 'EI' ? 'EI' : 'AI'];
  let html = `<form class="cartao" id="f-ferr"><h2>${f.ic} ${f.t}</h2><p><span class="chip">${esc(t.ano)}</span><span class="chip az">${esc(t.comp)}</span>
    <button type="button" class="btn peq" onclick="abrirTurma()">trocar turma</button></p>`;
  if (f.campos.includes('necessidade')) html += `<label>Necessidade</label>${chips('necessidade', CUR.necessidades, false, [(t.nec || [])[0] || CUR.necessidades[0]])}`;
  if (f.campos.includes('tema')) html += `<label>Tema</label>${chips('tema', temasDe(t.comp), false, [temasDe(t.comp)[0]])}`;
  if (f.campos.includes('foco')) html += `<label>Foco</label>${chips('foco', ['As duas', 'Africana e afro-brasileira', 'Indígena'], false, ['As duas'])}`;
  if (f.campos.includes('tema_erer')) {
    const ts = temasDe(t.comp).filter(x => destaquesDoTema(x).length);
    html += `<label>Tema</label>${chips('tema', ts.length ? ts : temasDe(t.comp), false, [])}
      <label for="fx-tema">ou escreva o seu</label><input id="fx-tema" placeholder="Ex.: capoeira, Guarani do Jaraguá, Carolina Maria de Jesus">`;
  }
  if (f.campos.includes('questoes')) html += `<label>Quantas questões</label>${chips('questoes', ['3', '5', '8', '10'], false, ['5'])}`;
  if (f.campos.includes('publico')) html += `<label>Para quem</label>${chips('publico', ['pequenos', 'grandes'], false, [t.seg === 'EI' || ['1º ano', '2º ano'].includes(t.ano) ? 'pequenos' : 'grandes'])}`;
  if (f.campos.includes('tipo_recado')) html += `<label>Tipo de recado</label>${chips('tipo_recado', ['Reunião de pais', 'Passeio / saída pedagógica', 'Pedido de material', 'Elogio', 'Comportamento', 'Tarefa de casa', 'Festa / evento'], false, ['Reunião de pais'])}`;
  if (f.campos.includes('data')) html += `<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px"><div><label for="fx-data">Data</label><input id="fx-data" type="date"></div><div><label for="fx-hora">Hora</label><input id="fx-hora" type="time"></div></div>`;
  if (f.campos.includes('aspectos')) html += `<p style="color:var(--suave)">Para cada aspecto: ✔ já faz • ◐ em desenvolvimento • ✗ precisa de apoio. Deixe em branco o que não quiser incluir.</p>` +
    aspectos.map(([k, n]) => `<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:6px 0"><span style="min-width:210px">${esc(n)}</span>
      <div data-chips="asp-${k}" data-multi="0"><button type="button" class="chipbtn" data-v="sim" aria-pressed="false">✔</button><button type="button" class="chipbtn" data-v="desenvolvendo" aria-pressed="false">◐</button><button type="button" class="chipbtn" data-v="nao" aria-pressed="false">✗</button></div></div>`).join('') +
    `<label for="fx-nome">Nome do estudante (fica só no seu aparelho)</label><input id="fx-nome" placeholder="opcional">`;
  html += `<p><button class="btn prim">✨ Pronto, gerar</button></p></form>`;
  $('#ferr-form').innerHTML = html; $('#ferr-res').innerHTML = '';
  ligarChips($('#ferr-form'));
  $('#ferr-form').scrollIntoView({behavior: 'smooth'});
  $('#f-ferr').onsubmit = e => { e.preventDefault(); rodarFerramenta(f, aspectos); };
}
const um = nome => { const g = document.querySelector(`#f-ferr [data-chips="${nome}"]`); return g ? valoresChips(g)[0] || '' : ''; };
async function rodarFerramenta(f, aspectos) {
  const t = turmaPadrao(), res = $('#ferr-res');
  res.innerHTML = '<div class="cartao"><span class="carregando"></span> Preparando...</div>';
  const tema = ($('#fx-tema')?.value || '').trim() || um('tema');
  try {
    if (f.tipo === 'aula') {
      const p = await api('/api/plano', {seg: t.seg, ano: t.ano, comp: t.comp, tema, aulas: 1, minutos: 50, obs: (t.nec || []).length ? 'Estudantes com: ' + t.nec.join(', ') : ''});
      ULTIMO_PLANO = p; renderPlano(p, res); barraReacao(res, f.t);
    } else if (f.tipo === 'video') {
      $('#v-tema').value = tema; $('#v-ano').value = t.ano; $('#v-comp').value = t.comp; $('#v-publico').value = um('publico') || 'grandes';
      res.innerHTML = ''; abrir('video'); $('#f-video').requestSubmit();
    } else {
      const params = {tema, foco: um('foco'), necessidade: um('necessidade'), questoes: um('questoes'), tipo_recado: um('tipo_recado'),
        data: $('#fx-data')?.value ? $('#fx-data').value.split('-').reverse().join('/') : '', hora: $('#fx-hora')?.value || '', aspectos: {}};
      (aspectos || []).forEach(([k]) => { const v = um('asp-' + k); if (v) params.aspectos[k] = v; });
      renderBlocos(await api('/api/ferramenta', {tipo: f.tipo, turma: {seg: t.seg, ano: t.ano, comp: t.comp}, params}), res, $('#fx-nome')?.value || '');
      barraReacao(res, f.t);
    }
    res.scrollIntoView({behavior: 'smooth'});
  } catch (err) { res.innerHTML = `<p class="aviso">Não deu certo: ${esc(err.message)}</p>`; }
}
function renderBlocos(r, alvo, nome) {
  const troca = s => nome ? String(s ?? '').split('[NOME]').join(nome) : s;
  alvo.innerHTML = `<article class="cartao imprime">${r.aviso ? `<p class="aviso">${esc(r.aviso)}</p>` : ''}
    <h2>${esc(troca(r.titulo))}</h2>${r.origem ? `<span class="chip am">gerado por: ${esc(r.origem)}</span>` : ''}
    <div class="nao-imprime" style="display:flex;gap:8px;margin:10px 0"><button class="btn peq" data-a="imp">🖨️ Imprimir</button><button class="btn peq" data-a="cop">📋 Copiar</button></div>
    ${arr(r.blocos).map(b => `<h3>${esc(troca(b.titulo))}</h3>${b.texto ? `<p>${esc(troca(b.texto))}</p>` : ''}${arr(b.itens).length ? `<ul>${arr(b.itens).map(i => `<li>${esc(troca(i))}</li>`).join('')}</ul>` : ''}`).join('')}</article>`;
  alvo.querySelector('[data-a=imp]').onclick = () => { document.querySelectorAll('.imprime').forEach(el => el !== alvo.firstElementChild && el.classList.remove('imprime')); window.print(); };
  alvo.querySelector('[data-a=cop]').onclick = () => navigator.clipboard?.writeText(alvo.querySelector('article').innerText.replace(/🖨️ Imprimir\s*📋 Copiar/, '')).then(() => alert('Copiado.'));
}

// ================= videoaulas (tocador para projetar)
const CORES = ['#2F5BEA', '#12A07A', '#E5487D', '#7B4FD6', '#FF7A1A', '#1E63D6'];
let tocando = 0;
function tocar(v, alvo) {
  const cenas = arr(v.cenas), peq = v.faixa === 'pequenos' || v.publico === 'pequenos';
  const id = ++tocando; let i = 0, pausado = false, legenda = true;
  alvo.innerHTML = `<div class="cartao"><h3 style="margin-top:0">${esc(v.titulo)} ${v.ano ? `<span class="chip">${esc(v.ano)}</span>` : ''}</h3>
    <div class="palco" id="palco" tabindex="0" aria-live="polite"><div class="barra"></div><div class="emo"></div><div class="tt"></div><div class="lg"></div></div>
    <p style="display:flex;gap:8px;flex-wrap:wrap;margin-top:12px">
      <button class="btn peq" data-c="ant">⏮</button><button class="btn peq prim" data-c="play">▶ Iniciar</button><button class="btn peq" data-c="prox">⏭</button>
      <button class="btn peq" data-c="leg">CC Legenda</button><button class="btn peq" data-c="cheia">⛶ Tela cheia</button><button class="btn peq" data-c="off">📥 Deixar offline (2 dias)</button></p>
    <p class="offline-info" style="font-size:.85rem;color:var(--suave);margin:0"></p>
    <p style="font-size:.85rem;color:var(--suave)">Fontes: ${arr(v.fontes).map(f => `<a href="${esc(linkSeguro(f.url))}" target="_blank" rel="noopener">${esc(f.nome)}</a>`).join(' • ')}</p></div>`;
  const palco = alvo.querySelector('#palco'), btnPlay = alvo.querySelector('[data-c=play]');
  const mostrar = () => { const c = cenas[i] || {};
    palco.style.background = c.fundo || CORES[i % CORES.length];
    palco.querySelector('.emo').textContent = c.emojis || '✨';
    palco.querySelector('.tt').textContent = c.texto || c.texto_na_tela || '';
    palco.querySelector('.lg').textContent = c.narracao || ''; palco.querySelector('.lg').style.display = legenda ? '' : 'none';
    palco.querySelector('.barra').style.width = ((i + 1) / cenas.length * 100) + '%'; };
  const falarCena = () => new Promise(ok => {
    try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(cenas[i].narracao); u.lang = 'pt-BR';
      u.rate = peq ? .82 : .98; u.pitch = peq ? 1.25 : 1; u.onend = ok; u.onerror = ok; speechSynthesis.speak(u);
      setTimeout(ok, 25000); } catch (e) { setTimeout(ok, 4000); } });
  const rodar = async () => {
    pausado = false; btnPlay.textContent = '⏸ Pausar';
    while (i < cenas.length && !pausado && id === tocando) {
      mostrar(); await falarCena(); if (pausado || id !== tocando) return;
      const c = cenas[i];
      if (/⏸|pause/i.test((c.texto || c.texto_na_tela || '') + ' ' + c.narracao)) {   // pausa para a turma responder
        pausado = true; btnPlay.textContent = '▶ Continuar'; palco.querySelector('.lg').textContent = '⏸ Turma, pensem e respondam! Clique em Continuar.'; i++; return; }
      await new Promise(ok => setTimeout(ok, 700)); i++;
    }
    if (i >= cenas.length) { btnPlay.textContent = '↺ Ver de novo'; i = 0; pausado = true; }
  };
  alvo.querySelector('p').onclick = e => { const c = e.target.closest('[data-c]')?.dataset.c; if (!c) return;
    if (c === 'play') { if (!pausado && btnPlay.textContent.includes('Pausar')) { pausado = true; speechSynthesis.cancel(); btnPlay.textContent = '▶ Continuar'; } else rodar(); }
    if (c === 'prox' || c === 'ant') { pausado = true; speechSynthesis.cancel(); i = Math.max(0, Math.min(cenas.length - 1, i + (c === 'prox' ? 1 : -1))); mostrar(); btnPlay.textContent = '▶ Continuar'; }
    if (c === 'leg') { legenda = !legenda; mostrar(); }
    if (c === 'cheia') palco.requestFullscreen?.();
    if (c === 'off') alternarOffline(v, alvo); };
  palco.addEventListener('contextmenu', e => e.preventDefault());
  atualizarBotaoOffline(v, alvo);
  mostrar();
}
// ================= offline por 48 h (sem arquivo para baixar)
async function atualizarBotaoOffline(v, alvo) {
  const b = alvo.querySelector('[data-c=off]'), info = alvo.querySelector('.offline-info'); if (!b) return;
  const reg = await Offline.obter(v.id).catch(() => null);
  b.textContent = reg ? '🗑️ Tirar do offline' : '📥 Deixar offline (2 dias)';
  info.textContent = reg ? `✅ Disponível sem internet neste aparelho por mais ${Offline.restante(reg)}. Depois some sozinho.` : '';
}
async function alternarOffline(v, alvo) {
  const reg = await Offline.obter(v.id).catch(() => null);
  try { if (reg) await Offline.remover(v.id); else await Offline.salvar(v); }
  catch (e) { alert('Este navegador não permitiu guardar offline (modo anônimo?).'); }
  atualizarBotaoOffline(v, alvo); renderOffline();
}
async function renderOffline() {
  const lista = await Offline.listar();
  $('#offline-area').innerHTML = lista.length ? `<div class="cartao" style="margin-bottom:16px"><h3 style="margin-top:0">📥 Disponíveis offline neste aparelho</h3>
    ${lista.map(r => `<p style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0"><b>${esc(r.dados.titulo)}</b>
      <span class="chip am">apaga em ${esc(Offline.restante(r))}</span>
      <button class="btn peq" data-tocar="${esc(r.id)}">▶ Tocar</button><button class="btn peq" data-tirar="${esc(r.id)}">🗑️ Tirar</button></p>`).join('')}
    <p style="font-size:.8rem;color:var(--suave);margin:0">Ficam guardadas dentro do app, não viram arquivo. Depois de ${Offline.HORAS} horas são apagadas automaticamente.</p></div>` : '';
  $('#offline-area').querySelectorAll('[data-tocar]').forEach(b => b.onclick = async () => {
    const r = await Offline.obter(b.dataset.tocar); if (r) { tocar(r.dados, $('#player-area')); $('#player-area').scrollIntoView({behavior: 'smooth'}); } else renderOffline(); });
  $('#offline-area').querySelectorAll('[data-tirar]').forEach(b => b.onclick = async () => { await Offline.remover(b.dataset.tirar); renderOffline(); });
}
const marcarRede = () => { $('#status-rede').hidden = navigator.onLine; };
addEventListener('online', marcarRede); addEventListener('offline', marcarRede);
setInterval(renderOffline, 60e3);

function renderVideoteca(faixa = 'todos') {
  const itens = VIDEOS.filter(v => faixa === 'todos' || v.faixa === faixa);
  $('#lista-videos').innerHTML = itens.map(v => `<button class="cartao ferr" data-v="${esc(v.id)}"><div class="ic">${esc((v.cenas[0] || {}).emojis || '🎬')}</div>
    <span class="chip ${v.faixa === 'pequenos' ? 'am' : 'az'}">${v.faixa === 'pequenos' ? '🧸 pequenos' : '🎒 grandes'}</span><h3>${esc(v.titulo)}</h3><p>${esc(v.ano)} • ${esc(v.comp)} • ${v.cenas.length} cenas</p></button>`).join('');
  $('#lista-videos').onclick = e => { const b = e.target.closest('[data-v]'); if (!b) return;
    tocar(VIDEOS.find(v => v.id === b.dataset.v), $('#player-area')); barraReacao($('#player-area'), 'Videoaulas prontas'); $('#player-area').scrollIntoView({behavior: 'smooth'}); };
}
$('#faixas').onclick = e => { const b = e.target.closest('[data-f]'); if (!b) return;
  $('#faixas').querySelectorAll('.aba').forEach(x => x.setAttribute('aria-selected', x === b)); renderVideoteca(b.dataset.f); };


// ================= opinião (teste com professores)
const PERGUNTAS = [
  {k: 'segmento', p: '1. Em que segmento você dá aula?', o: ['Ed. Infantil', 'Anos iniciais', 'Anos finais', 'Outro']},
  {k: 'experiencia', p: '2. Há quanto tempo é professor(a)?', o: ['Até 3 anos', '4 a 10', '11 a 20', 'Mais de 20']},
  {k: 'rede', p: '3. Em que rede?', o: ['Municipal SP', 'Estadual', 'Particular', 'Outra']},
  {k: 'usos', p: '4. Quantas vezes usou a plataforma?', o: ['1', '2 a 4', '5 a 10', 'Mais de 10']},
  {k: 'ferramentas', p: '5. Quais ferramentas mais ajudaram? (pode marcar várias)', multi: true,
   o: ['Aula de amanhã', 'Atividade para imprimir', 'Adaptar para inclusão', 'Prova + rubrica', 'Relatório descritivo', 'Recado às famílias', 'Turma agitada?', 'Aula vaga / substituição', 'Sondagem e agrupamentos', 'Vídeo do tema', 'Videoaulas prontas', 'Sequências prontas', 'Criar plano', 'Jogos']},
  {k: 'tempo', p: '6. Quanto tempo economizou por semana?', o: ['Nada', 'Até 1 h', '1 a 3 h', 'Mais de 3 h']},
  {k: 'qualidade', p: '7. O que saiu da plataforma ficou bom para usar em sala?', o: ['Usei como veio', 'Ajustei pouco', 'Ajustei muito', 'Não usei']},
  {k: 'inclusao', p: '8. As adaptações de inclusão serviram?', o: ['Sim', 'Em parte', 'Não', 'Não usei']},
  {k: 'nps', p: '9. De 0 a 10, quanto recomendaria a um colega?', o: ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10']},
  {k: 'preco', p: '10. Quanto pagaria por mês?', o: ['Não pagaria', 'R$ 19,90', 'R$ 29,90', 'R$ 39,90', 'Mais']},
  {k: 'pagamento', p: '11. Como prefere pagar?', o: ['Mensal', 'Anual com desconto', 'A escola pagar']},
];
function renderFormOpiniao() {
  const f = Opiniao.form || {};
  $('#perguntas').innerHTML = PERGUNTAS.map(q => `<div style="margin:16px 0"><label>${esc(q.p)}</label>${chips('op-' + q.k, q.o, !!q.multi, arr(f[q.k]))}</div>`).join('') +
    `<label for="op-ajudou">12. O que mais ajudou? (opcional)</label><textarea id="op-ajudou" maxlength="600">${esc(f.ajudou || '')}</textarea>
     <label for="op-faltou">13. O que faltou ou atrapalhou? (opcional)</label><textarea id="op-faltou" maxlength="600">${esc(f.faltou || '')}</textarea>
     <label for="op-contato">14. Topa uma conversa de 15 min? Deixe WhatsApp ou e-mail (opcional)</label><input id="op-contato" maxlength="120" value="${esc(f.contato || '')}">
     <label style="font-weight:400;display:flex;gap:8px"><input type="checkbox" id="op-autoriza" style="width:auto" ${f.autoriza ? 'checked' : ''}> Autorizo usarem esse contato só para falar sobre o teste.</label>`;
  ligarChips($('#perguntas'));
  if (f.em) $('#op-msg').textContent = '✅ Você já respondeu. Pode mudar e enviar de novo.';
}
$('#f-opiniao').onsubmit = async e => {
  e.preventDefault();
  const form = {};
  PERGUNTAS.forEach(q => { const v = valoresChips($(`#perguntas [data-chips="op-${q.k}"]`)); form[q.k] = q.multi ? v : (v[0] || ''); });
  form.ajudou = $('#op-ajudou').value.trim(); form.faltou = $('#op-faltou').value.trim();
  form.autoriza = $('#op-autoriza').checked; form.contato = form.autoriza ? $('#op-contato').value.trim() : '';
  if (!form.nps || !form.preco) { $('#op-msg').textContent = 'Responda pelo menos as perguntas 9 e 10, por favor.'; return; }
  $('#op-msg').textContent = 'Enviando...';
  await Opiniao.enviarForm(form);
  $('#op-msg').textContent = Opiniao.modo === 'local' ? '✅ Obrigado! (Guardado neste aparelho.)' : '✅ Obrigado! Sua opinião foi enviada.';
};
function barraReacao(alvo, nome) {
  const d = document.createElement('div'); d.className = 'nao-imprime cartao'; d.style.cssText = 'margin-top:12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:12px 16px';
  d.innerHTML = `<b>Isso te ajudou?</b><button type="button" class="btn peq" data-r="1" aria-label="Sim, ajudou">👍</button><button type="button" class="btn peq" data-r="0" aria-label="Não ajudou">👎</button><span class="r-msg" style="color:var(--suave)"></span>`;
  d.onclick = e => { const b = e.target.closest('[data-r]'); if (!b) return;
    Opiniao.reagir(nome, b.dataset.r === '1'); d.querySelectorAll('[data-r]').forEach(x => x.disabled = true);
    d.querySelector('.r-msg').textContent = b.dataset.r === '1' ? 'Que bom! Obrigado.' : 'Obrigado! Conte o que faltou na aba 💬 Opinião.'; };
  alvo.appendChild(d);
}
async function renderResultados() {
  const alvo = $('#res-conteudo'); alvo.innerHTML = '<span class="carregando"></span>';
  let regs; try { regs = await Opiniao.todos(); } catch (e) { alvo.innerHTML = `<p class="aviso">${esc(e.message)}</p>`; return; }
  const forms = regs.map(r => r.form).filter(Boolean);
  const conta = (k, opcoes) => opcoes.map(o => [o, forms.filter(f => arr(f[k]).includes(o)).length]);
  const barras = (titulo, pares) => { const max = Math.max(1, ...pares.map(p => p[1]));
    return `<div class="cartao"><h3 style="margin-top:0">${esc(titulo)}</h3>${pares.map(([o, n]) => `<div style="display:grid;grid-template-columns:minmax(0,11em) 1fr 2.5em;gap:8px;align-items:center;margin:5px 0">
      <span>${esc(o)}</span><span style="background:var(--linha);border-radius:6px;height:14px"><span style="display:block;height:14px;border-radius:6px;background:var(--azul);width:${n / max * 100}%"></span></span><b style="text-align:right">${n}</b></div>`).join('')}</div>`; };
  const notas = forms.map(f => +f.nps).filter(n => !isNaN(n));
  const nps = notas.length ? Math.round((notas.filter(n => n >= 9).length - notas.filter(n => n <= 6).length) / notas.length * 100) : null;
  const pagaria = forms.filter(f => ['R$ 29,90', 'R$ 39,90', 'Mais'].includes(f.preco)).length;
  const reac = {}; regs.forEach(r => Object.entries(r.reacoes || {}).forEach(([k, v]) => { reac[k] = reac[k] || {up: 0, down: 0}; reac[k].up += v.up || 0; reac[k].down += v.down || 0; }));
  const reacPares = Object.entries(reac).sort((a, b) => (b[1].up + b[1].down) - (a[1].up + a[1].down));
  alvo.innerHTML = `<div class="grade">
      <div class="cartao"><div>Respostas do formulário</div><div style="font:800 2.4rem var(--titulo)">${forms.length}</div><small>${regs.length} professores usaram</small></div>
      <div class="cartao"><div>NPS (meta: 30+)</div><div style="font:800 2.4rem var(--titulo)">${nps ?? '—'}</div><small>% notas 9–10 menos % notas 0–6</small></div>
      <div class="cartao"><div>Pagariam R$ 29,90 ou mais (meta: 40%+)</div><div style="font:800 2.4rem var(--titulo)">${forms.length ? Math.round(pagaria / forms.length * 100) + '%' : '—'}</div></div>
    </div>
    ${forms.length ? `<div class="grade" style="margin-top:16px">${barras('Quanto pagaria', conta('preco', PERGUNTAS[9].o))}${barras('Tempo economizado por semana', conta('tempo', PERGUNTAS[5].o))}
      ${barras('Qualidade para a sala', conta('qualidade', PERGUNTAS[6].o))}${barras('Como prefere pagar', conta('pagamento', PERGUNTAS[10].o))}
      ${barras('Inclusão serviu?', conta('inclusao', PERGUNTAS[7].o))}${barras('Segmento', conta('segmento', PERGUNTAS[0].o))}</div>
      <div style="margin-top:16px">${barras('Ferramentas que mais ajudaram', conta('ferramentas', PERGUNTAS[4].o).sort((a, b) => b[1] - a[1]))}</div>` : '<p class="aviso" style="margin-top:16px">Ainda não há respostas do formulário.</p>'}
    <div class="cartao" style="margin-top:16px"><h3 style="margin-top:0">"Isso te ajudou?" por ferramenta</h3>
      ${reacPares.length ? reacPares.map(([k, v]) => `<p style="margin:4px 0">${esc(k)}: <b>👍 ${v.up}</b> · 👎 ${v.down} <small>(${Math.round(v.up / Math.max(1, v.up + v.down) * 100)}% positivo)</small></p>`).join('') : '<p>Nenhuma reação ainda.</p>'}</div>
    <div class="cartao" style="margin-top:16px"><h3 style="margin-top:0">O que disseram</h3>
      ${forms.filter(f => f.ajudou || f.faltou).map(f => `<div style="border-top:1px solid var(--linha);padding:8px 0"><small>${esc(f.segmento)} · ${esc(f.experiencia)} · nota ${esc(f.nps)}</small>
        ${f.ajudou ? `<p style="margin:4px 0">👍 ${esc(f.ajudou)}</p>` : ''}${f.faltou ? `<p style="margin:4px 0">🛠️ ${esc(f.faltou)}</p>` : ''}</div>`).join('') || '<p>Nenhum comentário ainda.</p>'}</div>
    <div class="cartao" style="margin-top:16px"><h3 style="margin-top:0">Toparam conversar</h3>
      ${forms.filter(f => f.autoriza && f.contato).map(f => `<p style="margin:4px 0">${esc(f.contato)} <small>(${esc(f.segmento)})</small></p>`).join('') || '<p>Ninguém ainda.</p>'}</div>`;
}

// ---------------- início
(async () => {
  [CUR, SEQ, ACV, DIV] = await Promise.all([api('/api/curriculo'), api('/api/sequencias'), api('/api/acervo'), api('/api/diversidade')]);
  api('/api/info').then(i => { INFO = i; $('#status-ia').textContent = i.ia_ativa ? '🤖 ' + i.ia : '📄 modo modelo (sem IA)'; });
  $('#seg').innerHTML = Object.entries(CUR.segmentos).map(([k, v]) => `<option value="${esc(k)}">${esc(v.nome)}</option>`).join('');
  $('#seg').value = 'AI';
  $('#seg').onchange = atualizarForm; $('#comp').onchange = atualizarHabs; $('#ano').onchange = atualizarHabs;
  $('#habs-busca').oninput = atualizarHabsDepois; $('#habs-erer').onchange = atualizarHabs; $('#tema').addEventListener('input', atualizarHabsDepois);
  atualizarForm();
  $('#saberes').innerHTML = CUR.matriz_de_saberes.map(s => `<label style="font-weight:400;display:flex;gap:8px"><input type="checkbox" value="${esc(s.saber)}" style="width:auto">${s.icone} ${esc(s.saber)}</label>`).join('');
  preencherSelect($('#ods'), CUR.ods);
  renderProntas(); renderGuia(); renderAcervo(); renderMeus(); renderFerramentas(); renderDiversidade();
  $('#comp').addEventListener('change', temaChips); temaChips(); resumoTurma(); aplicarTurmaNoForm();
  VIDEOS = await api('/api/videoaulas'); renderVideoteca(); renderOffline(); marcarRede();
  if (!TURMA) setTimeout(abrirTurma, 400);
  Opiniao.pronto.then(async () => { renderFormOpiniao();
    if (await Opiniao.podeVerResultados()) { $('#aba-resultados').hidden = false; $('#aba-resultados').addEventListener('click', renderResultados); if (location.hash === '#resultados') renderResultados(); } });
  const h = location.hash.slice(1);
  abrir(document.getElementById(h)?.classList.contains('painel') ? h : 'rapido');
  // o #aba no endereço é o id da seção: o navegador rola até ela e esconde o topo e as abas
  scrollTo(0, 0);
})();
if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
// o Chrome volta a rolar até a âncora quando a página termina de carregar
addEventListener('load', () => { if (document.getElementById(location.hash.slice(1))?.classList.contains('painel')) scrollTo(0, 0); }, {once: true});
