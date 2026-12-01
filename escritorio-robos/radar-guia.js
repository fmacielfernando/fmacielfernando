// Guia dos padrões do Radar Cripto: o que cada um é e como a análise técnica clássica costuma descrevê-lo.
// Educativo: não diz o que fazer. Usado pelo radar-app.html (e o resumo curto também pelos avisos do Telegram).
window.GUIA_PADROES = {
  suporte: {
    titulo: 'Suporte',
    oque: 'Uma faixa de preço onde, no passado, as quedas pararam e o preço voltou a subir. O Radar acha essas faixas juntando os fundos do gráfico que ficaram perto uns dos outros; cada fundo é um "toque".',
    historico: 'Na análise técnica clássica, suporte é descrito como uma região onde historicamente apareceu interesse de compra. Quanto mais toques e quanto maior o tempo gráfico (semanal pesa mais que diário), mais conhecida a região costuma ser considerada.',
    observam: 'Se o preço respeita a faixa de novo ou fecha abaixo dela. Um conceito muito citado é a "troca de papéis": um suporte rompido passa a ser observado como resistência.',
  },
  resistencia: {
    titulo: 'Resistência',
    oque: 'Uma faixa de preço onde, no passado, as altas pararam e o preço voltou a cair. O Radar junta os topos que ficaram perto uns dos outros; cada topo é um "toque".',
    historico: 'É descrita como uma região onde historicamente apareceu interesse de venda (muita gente que comprou mais acima e espera "empatar", ou que realiza lucro ali). Mais toques e tempos gráficos maiores costumam deixar a região mais conhecida.',
    observam: 'Se o preço é rejeitado de novo ou fecha acima dela. Pela "troca de papéis", uma resistência rompida passa a ser observada como suporte.',
  },
  testando_sup: { ref: 'suporte', titulo: 'Testando suporte', oque: 'O preço chegou numa faixa de suporte conhecida (ou está bem perto dela).' },
  testando_res: { ref: 'resistencia', titulo: 'Testando resistência', oque: 'O preço chegou numa faixa de resistência conhecida (ou está bem perto dela).' },
  rompeu_res: {
    titulo: 'Rompimento (fechou acima de uma resistência)',
    oque: 'A última vela fechou acima de uma faixa de resistência que a vela anterior ainda não tinha passado.',
    historico: 'Na literatura, um fechamento acima de uma resistência é chamado de rompimento. Também é bem documentado o "rompimento falso": o preço passa do nível e volta para baixo dele pouco depois, algo mais comum em tempos gráficos curtos.',
    observam: 'Se o preço se mantém acima nas velas seguintes, o volume negociado e o chamado "pullback" (quando o preço volta para testar o nível rompido por cima).',
  },
  perdeu_sup: {
    titulo: 'Perda de nível (fechou abaixo de um suporte)',
    oque: 'A última vela fechou abaixo de uma faixa de suporte que a vela anterior ainda segurava.',
    historico: 'É o rompimento para baixo. Assim como no rompimento para cima, a literatura registra muitos casos de "rompimento falso", em que o preço volta para cima do nível pouco depois.',
    observam: 'Se o preço se mantém abaixo nas velas seguintes, o volume e se o antigo suporte passa a funcionar como resistência (o "pullback" por baixo).',
  },
  triangulo_asc: {
    titulo: 'Triângulo ascendente',
    oque: 'Os topos ficaram mais ou menos na mesma altura (uma linha horizontal) e os fundos foram subindo: o preço vai sendo espremido contra o teto.',
    historico: 'Nos livros clássicos de análise técnica (como Edwards e Magee, e os estudos de Thomas Bulkowski), é classificado em geral como um padrão de continuação, mais associado a tendências de alta. Esses mesmos estudos registram que uma parte relevante dos casos termina com saída para baixo.',
    observam: 'Por qual lado o preço sai do triângulo (com fechamento fora dele), o volume na saída e se a saída se mantém.',
  },
  triangulo_desc: {
    titulo: 'Triângulo descendente',
    oque: 'Os fundos ficaram mais ou menos na mesma altura (uma linha horizontal) e os topos foram caindo: o preço vai sendo espremido contra o piso.',
    historico: 'A literatura clássica o classifica em geral como um padrão de continuação, mais associado a tendências de baixa. Também há muitos registros de saída para cima.',
    observam: 'Por qual lado o preço sai, com fechamento fora do triângulo, e o volume nesse momento.',
  },
  triangulo_sim: {
    titulo: 'Triângulo simétrico',
    oque: 'Os topos foram caindo e os fundos foram subindo: a faixa de oscilação está encolhendo (o mercado "comprime").',
    historico: 'É descrito como um padrão de indecisão, sem lado definido. Muitos autores o tratam como continuação da tendência que vinha antes, mas o próprio padrão não aponta direção.',
    observam: 'A saída do triângulo (para qualquer lado), o volume e o fato de que, quanto mais o preço se aproxima do vértice, menos o desenho costuma ser considerado.',
  },
  topo_duplo: {
    titulo: 'Topo duplo',
    oque: 'Dois topos parecidos, com um vale entre eles. O desenho lembra a letra "M".',
    historico: 'Na literatura clássica, é conhecido como um possível padrão de reversão depois de uma alta. Os autores destacam que ele só é considerado "confirmado" quando o preço fecha abaixo do vale entre os topos; antes disso, são apenas dois topos parecidos.',
    observam: 'O nível do vale entre os topos (a chamada "linha do pescoço") e se o preço fecha abaixo ou acima dele.',
  },
  fundo_duplo: {
    titulo: 'Fundo duplo',
    oque: 'Dois fundos parecidos, com um pico entre eles. O desenho lembra a letra "W".',
    historico: 'É conhecido na literatura como um possível padrão de reversão depois de uma queda. Assim como o topo duplo, só costuma ser considerado "confirmado" quando o preço fecha acima do pico entre os fundos.',
    observam: 'O nível do pico entre os fundos (a "linha do pescoço") e se o preço fecha acima ou abaixo dele.',
  },
  canal_alta: {
    titulo: 'Topos e fundos subindo',
    oque: 'O último topo foi mais alto que o anterior, e o último fundo também.',
    historico: 'É a definição clássica de tendência de alta na Teoria de Dow, uma das bases da análise técnica. Por essa teoria, a tendência é considerada em vigor até aparecer um sinal claro do contrário, como um fundo mais baixo que o anterior.',
    observam: 'Se o próximo fundo continua mais alto que o anterior ou se essa sequência é quebrada.',
  },
  canal_baixa: {
    titulo: 'Topos e fundos caindo',
    oque: 'O último topo foi mais baixo que o anterior, e o último fundo também.',
    historico: 'É a definição clássica de tendência de baixa na Teoria de Dow. A tendência é considerada em vigor até aparecer um sinal claro do contrário, como um topo mais alto que o anterior.',
    observam: 'Se o próximo topo continua mais baixo que o anterior ou se essa sequência é quebrada.',
  },
  lateral: {
    titulo: 'Lateralização',
    oque: 'O preço ficou oscilando dentro de uma faixa estreita nas últimas velas, sem subir nem cair de forma clara.',
    historico: 'Também chamada de consolidação ou "range". É descrita como um período de equilíbrio entre compra e venda. É comum ouvir que movimentos maiores costumam vir depois de períodos calmos, mas a lateralização em si não indica o lado.',
    observam: 'Os limites da faixa e se o preço fecha fora deles.',
  },
  linha: {
    titulo: 'Linha de tendência',
    oque: 'Uma reta que liga dois fundos subindo (linha de alta) ou dois topos caindo (linha de baixa) e que o preço respeitou desde então. O Radar mostra por onde ela passa hoje.',
    historico: 'É uma das ferramentas mais antigas da análise técnica. Os autores clássicos dizem que uma linha é mais considerada quanto mais vezes foi tocada e quanto mais tempo durou.',
    observam: 'Se o preço continua respeitando a linha ou fecha do outro lado dela.',
  },
  media200: {
    titulo: 'Média de 200 velas',
    oque: 'A média exponencial dos fechamentos das últimas 200 velas. No gráfico diário, equivale a uns 7 meses.',
    historico: 'É uma das médias mais acompanhadas do mercado, usada como referência de tendência de longo prazo: preço acima dela costuma ser descrito como tendência de longo prazo positiva, e abaixo, como negativa. Ela é muito observada justamente por ser tão conhecida.',
    observam: 'De que lado da média o preço está e quando ele cruza a média.',
  },
};
window.GUIA_AVISO = 'Padrões gráficos não são garantia: o mesmo desenho já foi seguido de movimentos para os dois lados. Esta explicação é educativa e não é uma indicação de compra ou venda.';
// qual explicação vale para cada frase do Radar
window.guiaDaFrase = (f, padroes) => {
  const p = (padroes || []).find(x => f.startsWith(x.nome + ':'));
  if (p) return p.id;
  if (f.startsWith('Suporte mais próximo')) return 'suporte';
  if (f.startsWith('Resistência mais próxima')) return 'resistencia';
  if (f.startsWith('Linha de tendência')) return 'linha';
  if (f.includes('média exponencial de 200')) return 'media200';
  return null;
};
window.guiaPorNome = nome => Object.keys(window.GUIA_PADROES).find(k => window.GUIA_PADROES[k].titulo === nome || window.GUIA_PADROES[k].titulo.startsWith(nome))
  || { 'Testando suporte': 'testando_sup', 'Testando resistência': 'testando_res', 'Rompimento': 'rompeu_res', 'Perda de nível': 'perdeu_sup',
       'Fecharam acima de uma resistência': 'rompeu_res', 'Fecharam abaixo de um suporte': 'perdeu_sup', 'Acima da média de 200 velas': 'media200' }[nome];
