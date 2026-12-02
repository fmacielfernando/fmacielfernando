// Prévia sem servidor: responde às chamadas /api/... no próprio navegador ("modo modelo", sem IA).
// Espelha gerador.py e ferramentas.py. Os dados vêm de dados.js (gerado por construir.py).
(() => {
  const D = window.DADOS, C = D.curriculo, A = D.acervo, F = D.ferr;
  const habilidadesPara = (seg, comp, ano) => { const hs = C.habilidades.filter(h => h.seg === seg && h.comp === comp);
    const doAno = hs.filter(h => !h.anos || h.anos.includes(ano)); return doAno.length ? doAno : hs; };
  const fontesPara = (comp, seg) => [...(A.por_componente[seg === 'EI' ? 'Educação Infantil' : comp] || []), ...A.oficiais.slice(0, 2), ...A.acessibilidade.slice(0, 2)];
  const educadoresPara = (comp, seg) => {
    const pref = {'Língua Portuguesa': ['Magda Soares', 'Joaquim Dolz e Bernard Schneuwly', 'Delia Lerner'], 'Matemática': ['Jo Boaler', 'Kátia Stocco Smole', "Ubiratan D'Ambrosio"],
      'História': ['Kabengele Munanga (org.)', 'Daniel Munduruku', 'Paulo Freire'], 'Geografia': ['Paulo Freire', "Ubiratan D'Ambrosio"], 'Arte': ['Paulo Freire', 'Kabengele Munanga (org.)']};
    const nomes = [...(pref[comp] || ['Paulo Freire']), 'Antoni Zabala', 'Anne Meyer, David Rose e David Gordon (CAST)', 'Jussara Hoffmann'];
    return [...new Set(nomes)].map(n => A.educadores.find(e => e.nome === n)).filter(Boolean).slice(0, 5); };
  const cicloSp = ano => { for (const [c, anos] of Object.entries(C.ciclos_sp)) if (anos.includes(ano)) return 'Ciclo ' + c;
    return C.segmentos.EI.anos.includes(ano) ? 'Educação Infantil' : ''; };
  const distribuir = n => { if (n <= 1) return [[0, 1, 2, 3]]; if (n === 2) return [[0, 1], [2, 3]]; if (n === 3) return [[0], [1], [2, 3]];
    const p = [[0], [1], [2], [3]]; while (p.length < n) p.splice(2, 0, [1]); return p; };
  const fmt = (s, o) => s.replace(/\{(\w+)\}/g, (_, k) => o[k] ?? '');

  function plano(p) {
    const n = Math.max(1, Math.min(10, +p.aulas || 4)), min = +p.minutos || 50, tema = p.tema, hs = habilidadesPara(p.seg, p.comp, p.ano);
    const esc = hs.filter(h => (p.habilidades || []).includes(h.codigo)); const escolhidas = esc.length ? esc : hs.slice(0, 2);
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
      fontes: fontesPara(p.comp, p.seg), educadores: educadoresPara(p.comp, p.seg), dicas_para_criar: F.dicas, origem: 'prévia (modo modelo, sem IA)'};
  }

  function roteiro(d) {
    const tema = d.tema, peq = d.publico === 'pequenos', n = Math.max(3, Math.min(10, +d.cenas || 6));
    const base = peq ? F.roteiro_pequenos : F.roteiro_grandes;
    const cenas = [...base, ...base].slice(0, n).map(([narr, img, tela], i) => ({n: i + 1, duracao_s: 12, narracao: fmt(narr, {tema}),
      imagem: 'Ilustração vetorial plana, alto contraste: ' + fmt(img, {tema}), texto_na_tela: fmt(tela, {tema}), audiodescricao: fmt(img, {tema})}));
    return {titulo: `${tema} em 1 minuto`, ano: d.ano, comp: d.comp, publico: peq ? 'pequenos' : 'grandes', cenas, fontes: fontesPara(d.comp, 'AI').slice(0, 3),
      formato: 'vertical 9:16 ou horizontal 16:9', origem: 'prévia (modo modelo, sem IA)'};
  }

  function ferramenta({tipo, turma: t = {}, params: p = {}}) {
    const seg = t.seg || 'AI', ano = t.ano || '', comp = t.comp || '', tema = p.tema || '';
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
    const hs = habilidadesPara(seg, comp, ano).slice(0, 2);
    if (tipo === 'prova') { const n = +p.questoes || 5;
      return r(`Avaliação: ${tema} (${ano})`, [{titulo: 'Habilidades avaliadas', itens: hs.map(h => h.codigo + ' ' + h.texto)},
        {titulo: 'Questões (complete com o conteúdo — com a IA ligada, vêm prontas)', itens: [...F.questoes, ...F.questoes].slice(0, n).map(m => m.replace('...', `(sobre ${tema})`))},
        {titulo: 'Rubrica de correção', itens: F.rubrica.map(([a, b]) => `${a}: ${b}`)},
        {titulo: 'Versão acessível', texto: 'Fonte 18+, uma questão por bloco, enunciado lido em voz alta, opção de resposta oral.'}]); }
    return r(`Atividade: ${tema} (${ano})`, F.atividade.map(b => b.itens ? {titulo: b.titulo, itens: b.itens.map(i => fmt(i, {tema}))} : b));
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
      case '/api/videoaulas': return json(D.videoaulas);
      case '/api/plano': return corpo.tema ? json(plano(corpo)) : json({erro: 'informe o tema'}, 400);
      case '/api/video/roteiro': return corpo.tema ? json(roteiro(corpo)) : json({erro: 'informe o tema'}, 400);
      case '/api/ferramenta': return json(ferramenta(corpo));
      case '/api/video/enviar': return json({erro: 'Na prévia o envio ao programa de vídeo está desligado.'}, 400);
    }
    return json({erro: 'rota inexistente'}, 404);
  };
})();
