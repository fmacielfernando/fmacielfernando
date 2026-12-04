// Prévia sem servidor: responde às chamadas /api/... no próprio navegador ("modo modelo", sem IA).
// Espelha gerador.py e ferramentas.py. Os dados vêm de dados.js (gerado por construir.py).
(() => {
  const D = window.DADOS, C = D.curriculo, A = D.acervo, F = D.ferr, DV = D.diversidade;
  // relevância ao tema (espelha gerador.relevancia)
  const semAc = t => String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const VAZ = new Set('a o as os um uma uns umas de da do das dos e em no na nos nas para por com sem que se ao aos entre sobre como mais seu sua seus suas ou ate meu minha'.split(' '));
  const pBase = w => { for (const [f, t] of [['coes', 'cao'], ['oes', 'ao'], ['aes', 'ao'], ['ais', 'al'], ['eis', 'el'], ['ns', 'm'], ['es', 'e'], ['s', '']])
    if (w.endsWith(f) && w.length - f.length >= 3) return w.slice(0, -f.length) + t; return w; };
  const raiz = t => new Set(semAc(t).split(/[^a-z0-9]+/).filter(w => w.length >= 4 && !VAZ.has(w)).map(w => pBase(w).slice(0, 5)));
  const destTema = t => { const x = semAc(t); return Object.keys(D.gatilhos).filter(k => D.gatilhos[k].some(g => x.includes(g))); };
  const DF = {}; C.habilidades.forEach(h => raiz(h.texto).forEach(r => DF[r] = (DF[r] || 0) + 1));
  const peso = r => Math.log((C.habilidades.length + 1) / ((DF[r] || 0) + 1));
  const cobert = (h, tema) => { const rt = [...raiz(tema)], rh = raiz(h.texto), tot = rt.reduce((a, r) => a + peso(r), 0);
    return tot ? rt.filter(r => rh.has(r)).reduce((a, r) => a + peso(r), 0) / tot : 0; };
  const bonus = (h, tema) => { const dt = destTema(tema), dh = h.destaques || [];
    return dt.some(d => dh.includes(d)) ? (dt.some(d => d !== 'diversidade' && dh.includes(d)) ? 3 : 1.5) : 0; };
  const relev = (h, tema) => tema ? 10 * cobert(h, tema) + bonus(h, tema) : 0;
  const relevante = (h, tema) => !!tema && (cobert(h, tema) >= 0.5 || bonus(h, tema) >= 3);
  const habilidadesPara = (seg, comp, ano, tema = '') => { const hs = C.habilidades.filter(h => h.seg === seg && h.comp === comp);
    const doAno = hs.filter(h => !h.anos || h.anos.includes(ano)); const l = doAno.length ? doAno : hs;
    return tema ? l.map((h, i) => [h, i]).sort((a, b) => relev(b[0], tema) - relev(a[0], tema) || a[1] - b[1]).map(x => x[0]) : l; };
  const ehInd = f => ['ndígen', 'Aldeias', 'FUNAI'].some(k => f.nome.includes(k));
  const fontesPara = (comp, seg, tema = '') => {
    const base = [...(A.por_componente[seg === 'EI' ? 'Educação Infantil' : comp] || []), ...A.oficiais.slice(0, 2), ...A.acessibilidade.slice(0, 2)];
    const dt = destTema(tema); if (!dt.length) return base;
    const erer = A.relacoes_etnico_raciais || [], ind = erer.filter(ehInd), afro = erer.filter(f => !ehInd(f));
    return [...(dt.includes('indigena') && !dt.includes('afro') ? [...ind, ...afro] : [...afro, ...ind]).slice(0, 5), ...base]; };
  const educadoresPara = (comp, seg, tema = '') => {
    const pref = {'Língua Portuguesa': ['Magda Soares', 'Joaquim Dolz e Bernard Schneuwly', 'Delia Lerner'], 'Matemática': ['Jo Boaler', 'Kátia Stocco Smole', "Ubiratan D'Ambrosio"],
      'História': ['Kabengele Munanga (org.)', 'Daniel Munduruku', 'Paulo Freire'], 'Geografia': ['Paulo Freire', "Ubiratan D'Ambrosio"], 'Arte': ['Paulo Freire', 'Kabengele Munanga (org.)']};
    let nomes = [...(pref[comp] || ['Paulo Freire']), 'Antoni Zabala', 'Anne Meyer, David Rose e David Gordon (CAST)', 'Jussara Hoffmann'];
    const dt = destTema(tema);
    if (dt.length) nomes = [...(dt.includes('indigena') ? ['Daniel Munduruku', 'Ailton Krenak'] : []),
      ...(dt.includes('afro') || dt.includes('diversidade') ? ['Nilma Lino Gomes', 'Kabengele Munanga (org.)'] : []),
      ...(seg === 'EI' ? ['Eliane Cavalleiro'] : []), 'Petronilha Beatriz Gonçalves e Silva', ...nomes];
    if (seg === 'AI' && comp === 'Língua Portuguesa') nomes.splice(1, 0, 'Emilia Ferreiro e Ana Teberosky');
    return [...new Set(nomes)].map(n => A.educadores.find(e => e.nome === n)).filter(Boolean).slice(0, 5); };
  const cicloSp = ano => { for (const [c, anos] of Object.entries(C.ciclos_sp)) if (anos.includes(ano)) return 'Ciclo ' + c;
    return C.segmentos.EI.anos.includes(ano) ? 'Educação Infantil' : ''; };
  const distribuir = n => { if (n <= 1) return [[0, 1, 2, 3]]; if (n === 2) return [[0, 1], [2, 3]]; if (n === 3) return [[0], [1], [2, 3]];
    const p = [[0], [1], [2], [3]]; while (p.length < n) p.splice(2, 0, [1]); return p; };
  const fmt = (s, o) => s.replace(/\{(\w+)\}/g, (_, k) => o[k] ?? '');

  function plano(p) {
    const n = Math.max(1, Math.min(10, +p.aulas || 4)), min = +p.minutos || 50, tema = p.tema, hs = habilidadesPara(p.seg, p.comp, p.ano, p.tema);
    const esc = hs.filter(h => (p.habilidades || []).includes(h.codigo)); const rel = hs.slice(0, 2).filter(h => relevante(h, tema));
    const escolhidas = esc.length ? esc : rel.length ? rel : hs.slice(0, 2);
    const vezes = {};
    const etapas = distribuir(n).map((ms, i) => {
      let titulo = ms.map(m => F.momentos[m][0].split(':')[0]).join(' + ');
      if (ms.length === 1) { const m = ms[0]; vezes[m] = (vezes[m] || 0) + 1; titulo = F.momentos[m][0] + (vezes[m] > 1 ? ` (parte ${vezes[m]})` : ''); }
      return {aula: i + 1, titulo, tempo: `${min} min`, objetivo: ms.map(m => fmt(F.momentos[m][1], {tema})).join(' '),
        atividades: ms.flatMap(m => F.momentos[m][2].map(a => fmt(a, {tema}))),
        recursos: ['Cartaz/lousa', 'Material concreto do tema', 'Imagens em alto contraste', 'Fichas com pictogramas']};
    });
    return {titulo: `${tema} — sequência para ${p.ano} (${p.comp})`, seg: p.seg, ano: p.ano, comp: p.comp, tema, aulas: n, minutos: min, ciclo: cicloSp(p.ano),
      habilidades: escolhidas.map(h => ({codigo: h.codigo, texto: h.texto})),
      saberes: (p.saberes || []).length ? p.saberes : ['Pensamento Científico, Crítico e Criatividade', 'Comunicação', 'Empatia e Colaboração'], ods: p.ods || [],
      objetivos: [`Compreender ${tema} a partir de situações do cotidiano.`, `Representar o que aprendeu sobre ${tema} de mais de uma forma (oral, escrita, desenho, corpo).`, 'Trabalhar em grupo respeitando as diferenças de cada colega.'],
      etapas, dua: F.dua, acessibilidade: F.acessibilidade, avaliacao: F.avaliacao,
      ilustracoes: [`Ilustração vetorial plana, cores vivas e alto contraste, crianças diversas explorando ${tema} em sala de aula`, `Infográfico vetorial simples em 3 passos sobre ${tema}, ícones grandes, pouco texto`, `Cartão de vocabulário vetorial: palavra-chave de ${tema} + ícone + espaço para o sinal em Libras`],
      fontes: fontesPara(p.comp, p.seg, tema), educadores: educadoresPara(p.comp, p.seg, tema), dicas_para_criar: F.dicas, origem: 'prévia (modo modelo, sem IA)'};
  }

  function roteiro(d) {
    const tema = d.tema, peq = d.publico === 'pequenos', n = Math.max(3, Math.min(10, +d.cenas || 6));
    const base = peq ? F.roteiro_pequenos : F.roteiro_grandes;
    const cenas = [...base, ...base].slice(0, n).map(([narr, img, tela], i) => ({n: i + 1, duracao_s: 12, narracao: fmt(narr, {tema}),
      imagem: 'Ilustração vetorial plana, alto contraste: ' + fmt(img, {tema}), texto_na_tela: fmt(tela, {tema}), audiodescricao: fmt(img, {tema})}));
    return {titulo: `${tema} em 1 minuto`, ano: d.ano, comp: d.comp, publico: peq ? 'pequenos' : 'grandes', cenas, fontes: fontesPara(d.comp, 'AI', tema).slice(0, 3),
      formato: 'vertical 9:16 ou horizontal 16:9', origem: 'prévia (modo modelo, sem IA)'};
  }

  function ferramenta({tipo, turma: t = {}, params: p = {}}) {
    const seg = t.seg || 'AI', ano = t.ano || '', comp = t.comp || '', tema = String(p.tema || '').slice(0, 120);
    const r = (titulo, blocos) => ({titulo, blocos, imprimir: true, origem: 'prévia (modo modelo, sem IA)'});
    if (tipo === 'inclusao') { const nec = p.necessidade || 'TEA (autismo)', d = F.inclusao[nec] || F.inclusao['TEA (autismo)'];
      return r(`Adaptação: ${nec}`, [{titulo: 'Antes da aula', itens: d.antes}, {titulo: 'Durante a aula' + (tema ? ' de ' + tema : ''), itens: d.durante},
        {titulo: 'Como adaptar a atividade', itens: d.atividade}, {titulo: 'Como avaliar', itens: d.avaliar},
        {titulo: 'Importante', texto: 'Estas orientações não substituem o plano feito com o professor do AEE (Atendimento Educacional Especializado), a família e a equipe. Converse com eles e registre no plano do estudante.'}]); }
    if (tipo === 'relatorio') {
      const frases = (F.aspectos[seg] || F.aspectos.AI).map(([k, acao, ger, inf]) => { const nv = (p.aspectos || {})[k];
        return F.niveis[nv] ? fmt(F.niveis[nv], {n: '[NOME]', acao, acao_ger: ger, acao_inf: inf}) + '.' : ''; }).filter(Boolean);
      const ab = seg === 'EI' ? 'Ao longo deste período, [NOME] viveu experiências de brincadeira, interação e investigação.' : 'Ao longo deste período, [NOME] participou das propostas da turma.';
      const fe = seg === 'EI' ? 'Seguiremos oferecendo experiências que ampliem suas descobertas, em parceria com a família.' : 'Seguiremos acompanhando seus avanços, com propostas que respeitem seu ritmo, em parceria com a família.';
      return r('Relatório descritivo', [{titulo: 'Texto pronto (troque [NOME] — feito no seu aparelho, o nome não vai para a internet)', texto: [ab, ...frases, fe].join(' ')}]); }
    if (tipo === 'recado') { const [tit, txt0] = F.recados[p.tipo_recado] || F.recados['Reunião de pais'];
      const txt = fmt(txt0, {data: p.data || '___/___', hora: p.hora || '___h'});
      return r(tit, [{titulo: 'Bilhete para a agenda', texto: txt}, {titulo: 'Versão curta para WhatsApp', texto: '📢 ' + txt.split('. ')[0].replace('Senhoras famílias, ', '').replace('Senhora família, ', '') + '. 💛'}]); }
    if (tipo === 'foco') { const fx = seg === 'EI' || ['1º ano', '2º ano'].includes(ano) ? 'pequenos' : 'grandes';
      return r('Dinâmicas de 5 minutos para recuperar a atenção', F.foco[fx].map(([n, d]) => ({titulo: n, texto: d}))); }
    if (tipo === 'aula_vaga') return r(`Aula vaga ou substituição (${ano})`, [{titulo: 'Escolha uma (sem preparo, 50 min)', itens: F.aula_vaga[seg] || F.aula_vaga.AI},
      {titulo: 'Roteiro', itens: ['5 min: acolhida e combinados', '35 min: atividade escolhida', '10 min: roda de conversa / socialização']}]);
    if (tipo === 'sondagem') return r('Sondagem e agrupamentos', [{titulo: 'Como fazer', itens: F.sondagem[seg === 'EI' ? 'EI' : comp === 'Matemática' ? 'MA' : 'LP']},
      {titulo: 'Dica', texto: 'Repita a sondagem a cada bimestre e compare: é a melhor evidência de avanço.'}]);
    if (tipo === 'diversidade') return r(...diversidade(seg, ano, comp, tema, String(p.foco || 'As duas')));
    const hs = habilidadesPara(seg, comp, ano, tema).slice(0, 2).filter(h => relevante(h, tema));
    if (tipo === 'prova') { const n = +p.questoes || 5;
      return r(`Avaliação: ${tema} (${ano})`, [{titulo: 'Habilidades avaliadas', itens: hs.length ? hs.map(h => h.codigo + ' ' + h.texto)
          : [`Nenhuma habilidade do ${ano} cita "${tema}" com essas palavras. Escolha a habilidade na aba 📋 Criar plano (dá para buscar por palavra).`]},
        {titulo: 'Questões (complete com o conteúdo — com a IA ligada, vêm prontas)', itens: [...F.questoes, ...F.questoes].slice(0, n).map(m => m.replace('...', `(sobre ${tema})`))},
        {titulo: 'Rubrica de correção', itens: F.rubrica.map(([a, b]) => `${a}: ${b}`)},
        {titulo: 'Versão acessível', texto: 'Fonte 18+, uma questão por bloco, enunciado lido em voz alta, opção de resposta oral.'}]); }
    return r(`Atividade: ${tema} (${ano})`, F.atividade.map(b => b.itens ? {titulo: b.titulo, itens: b.itens.map(i => fmt(i, {tema}))} : b));
  }

  // espelha ferramentas.diversidade_modelo
  const serve = (faixa, seg, ano) => { if (seg === 'EI') return faixa.includes('EI');
    const n = parseInt(ano) || 0, nums = [...faixa.matchAll(/(\d)º/g)].map(m => +m[1]); if (!nums.length) return false;
    return faixa.includes(' ao ') ? nums[0] <= n && n <= nums[nums.length - 1] : nums.includes(n); };
  function diversidade(seg, ano, comp, tema, foco) {
    const alvo = D.focos[foco] || D.focos['As duas'], amplo = [...alvo, 'diversidade'];
    const marc = hs => hs.filter(h => (h.destaques || []).some(d => amplo.includes(d)))
      .map((h, i) => [h, i]).sort((a, b) => !(a[0].destaques.some(d => alvo.includes(d))) - !(b[0].destaques.some(d => alvo.includes(d))) || a[1] - b[1]).map(x => x[0]);
    const hs = marc(habilidadesPara(seg, comp, ano, tema)), blocos = [];
    if (hs.length) blocos.push({titulo: `Habilidades da BNCC de ${comp} (${ano}) ligadas ao tema`, itens: hs.slice(0, 5).map(h => `${h.codigo} ${h.texto}`)});
    else { const out = marc(C.habilidades.filter(h => h.seg === seg && (h.anos || []).includes(ano)));
      blocos.push({titulo: `${comp} não tem habilidade da BNCC que cite o tema no ${ano}. Conexões com outros componentes do mesmo ano`,
        itens: out.length ? out.slice(0, 5).map(h => `${h.codigo} (${h.comp}) ${h.texto}`) : ['Use as habilidades do seu componente e traga o tema pelos exemplos, autores e materiais: é o que pedem as Leis 10.639 e 11.645.']}); }
    blocos.push({titulo: 'Ideias de aula prontas', itens: (DV.ideias[seg] || []).map(i => `${i.titulo}: ${i.texto} (${i.habilidades.join(', ')})`)});
    const livros = DV.literatura.filter(l => serve(l.faixa, seg, ano));
    if (livros.length) blocos.push({titulo: '📚 Para ler com a turma', itens: livros.slice(0, 8).map(l => `${l.titulo}, de ${l.autor} (${l.tema})`)});
    blocos.push({titulo: '⚠️ Cuidados: evite → faça', itens: DV.cuidados.map(c => `Evite: ${c.evite} Faça: ${c.faca}`)});
    blocos.push({titulo: '📅 Datas para trabalhar ao longo do ano', itens: DV.calendario.map(d => `${d.data} ${d.nome}: ${d.ideia}`)});
    let fs = DV.fontes; if (alvo.length === 1) fs = fs.filter(f => alvo[0] === 'indigena' ? ehInd(f) : !ehInd(f));
    blocos.push({titulo: '🔗 Onde pesquisar', itens: fs.map(f => `${f.nome}: ${f.url}`)});
    blocos.push({titulo: '⚖️ O que diz a lei', itens: DV.leis.slice(0, 3).map(l => `${l.nome}: ${l.texto}`)});
    return [`${tema ? 'Relações étnico-raciais: ' + tema : 'Relações étnico-raciais na sua turma'} (${ano})`, blocos];
  }

  const json = (o, s = 200) => Promise.resolve(new Response(JSON.stringify(o), {status: s, headers: {'Content-Type': 'application/json'}}));
  const original = window.fetch.bind(window);
  window.fetch = (url, opt = {}) => {
    const u = String(url); if (!u.startsWith('/api/')) return original(url, opt);
    const corpo = opt.body ? JSON.parse(opt.body) : {};
    switch (u.split('?')[0]) {
      case '/api/info': return json({ia: 'prévia (modo modelo, sem IA)', ia_ativa: false, video_integrado: false});
      case '/api/curriculo': return json(C);
      case '/api/sequencias': return json(D.sequencias);
      case '/api/acervo': return json(A);
      case '/api/diversidade': return json(DV);
      case '/api/videoaulas': return json(D.videoaulas);
      case '/api/plano': return corpo.tema ? json(plano(corpo)) : json({erro: 'informe o tema'}, 400);
      case '/api/video/roteiro': return corpo.tema ? json(roteiro(corpo)) : json({erro: 'informe o tema'}, 400);
      case '/api/ferramenta': return json(ferramenta(corpo));
      case '/api/video/enviar': return json({erro: 'Na prévia o envio ao programa de vídeo está desligado.'}, 400);
    }
    return json({erro: 'rota inexistente'}, 404);
  };
})();
