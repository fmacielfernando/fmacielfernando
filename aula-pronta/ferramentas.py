"""
Ferramentas de 1 clique: o professor escolhe em listas, sem precisar escrever pedidos.
Cada ferramenta tem um modelo pronto (funciona sem IA) e, com o Qwen ligado, a IA personaliza.
Saída padrão: {"titulo": str, "blocos": [{"titulo": str, "itens": [..]} ou {"titulo": str, "texto": str}], "imprimir": bool}
"""
from __future__ import annotations

import json

import ia
import re

from gerador import ACERVO, CURRICULO, DIVERSIDADE, _livro_serve, habilidades_para, relevante

# ------------------------------------------------------------------ conteúdo fixo (modo modelo)
INCLUSAO = {
    "TEA (autismo)": {
        "antes": ["Antecipe a rotina da aula com quadro visual (pictogramas ARASAAC): o que vai acontecer e em que ordem.",
                  "Avise mudanças com antecedência; use um cronômetro visual para o tempo de cada etapa.",
                  "Combine um cantinho da calma e um sinal para pedir pausa."],
        "durante": ["Instruções curtas, uma por vez, com apoio visual e modelo pronto do que se espera.",
                    "Use os interesses do estudante como ponte para o conteúdo.",
                    "Reduza estímulos: lugar longe da porta/janela, volume baixo, menos itens na folha.",
                    "Linguagem literal: evite ironias e expressões de duplo sentido."],
        "atividade": ["Mesma atividade com menos itens e mais espaço.", "Respostas por apontar, colar figuras ou montar.", "Par tutor com colega acolhedor."],
        "avaliar": ["Observe o que ele faz, não só o que escreve.", "Registre avanços na comunicação e na interação."],
    },
    "TDAH": {
        "antes": ["Divida a aula em blocos de 10 a 15 minutos com mudança de atividade.", "Deixe o objetivo da aula escrito no canto da lousa."],
        "durante": ["Lugar perto do professor e longe de distrações.", "Dê tarefas com movimento: distribuir material, escrever na lousa.",
                    "Checklist na mesa com as etapas da tarefa para ir marcando.", "Elogie o esforço logo em seguida (reforço imediato)."],
        "atividade": ["Folha com poucos exercícios por página (pode entregar uma parte de cada vez).", "Destaque palavras-chave do enunciado em negrito/cor."],
        "avaliar": ["Tempo extra e possibilidade de prova oral.", "Avaliações mais curtas e frequentes."],
    },
    "Deficiência intelectual": {
        "antes": ["Defina um objetivo essencial da aula para ele (o mesmo conteúdo, em nível mais concreto).", "Prepare material concreto e imagens."],
        "durante": ["Partir do concreto → imagem → símbolo.", "Repetir e retomar com exemplos do dia a dia.", "Modelar: o professor faz, fazemos juntos, ele faz."],
        "atividade": ["Enunciados curtos, com imagem; uma habilidade por atividade.", "Atividades de associar, completar com apoio, recortar e colar."],
        "avaliar": ["Compare o estudante com ele mesmo (antes x depois).", "Registre o nível de apoio necessário (total, parcial, independente)."],
    },
    "Baixa visão / cegueira": {
        "antes": ["Pergunte ao estudante e à família o que funciona melhor (ampliação, contraste, braille).", "Converse com o professor do AEE/sala de recursos."],
        "durante": ["Descreva em voz alta tudo o que escreve ou mostra na lousa (audiodescrição).", "Material ampliado (fonte 24+), alto contraste, sem fundo desenhado.",
                    "Lugar com boa iluminação e sem reflexo.", "Use maquetes e materiais táteis."],
        "atividade": ["Folha ampliada com linhas grossas; relevo com cola quente ou barbante em desenhos.", "Respostas orais ou gravadas."],
        "avaliar": ["Prova ampliada, oral ou em braille.", "Tempo extra."],
    },
    "Surdez / deficiência auditiva": {
        "antes": ["Verifique se há intérprete de Libras e combine o vocabulário da aula com ele.", "Prepare imagens para todos os conceitos-chave."],
        "durante": ["Fale de frente, sem cobrir a boca; não fale escrevendo de costas.", "Vídeos sempre com legenda e, se possível, janela de Libras (VLibras).",
                    "Escreva na lousa as instruções e palavras-chave.", "Ensine para a turma alguns sinais do tema."],
        "atividade": ["Enunciados com imagem; o português é segunda língua para o estudante surdo usuário de Libras.", "Glossário visual do tema."],
        "avaliar": ["Respostas em Libras (gravadas) valem como respostas.", "Corrija pelo conteúdo, não pela estrutura do português."],
    },
    "Dislexia": {
        "antes": ["Material em fonte sem serifa e espaçada (como a Atkinson Hyperlegible ou Arial), corpo 14+."],
        "durante": ["Leia os enunciados em voz alta.", "Evite pedir leitura em voz alta sem preparo na frente da turma.", "Use cores para organizar informações."],
        "atividade": ["Menos texto, mais esquemas; espaçamento 1,5.", "Permitir audiolivros e respostas gravadas."],
        "avaliar": ["Prova lida pelo professor e tempo extra.", "Não descontar ortografia em provas de outras matérias."],
    },
    "Deficiência física": {
        "antes": ["Verifique acessibilidade do espaço (mesa na altura certa, circulação livre).", "Planeje a participação em atividades corporais com adaptação, não dispensa."],
        "durante": ["Materiais fixados na mesa (fita, antiderrapante), engrossadores de lápis.", "Use o computador/tablet quando a escrita for difícil."],
        "atividade": ["Respostas por apontar, ditar ou digitar.", "Em Educação Física, adapte regras para todos jogarem juntos."],
        "avaliar": ["Tempo extra e formas alternativas de registro."],
    },
    "Altas habilidades": {
        "antes": ["Prepare um desafio extra (teto alto) para a mesma aula."],
        "durante": ["Peça que explique o raciocínio ou crie um problema para a turma.", "Ofereça aprofundamento por pesquisa sobre um interesse dele."],
        "atividade": ["Perguntas abertas, de criação e de investigação.", "Projetos com produto final (vídeo, jogo, maquete)."],
        "avaliar": ["Avalie criatividade e profundidade, não só acerto."],
    },
    "Estudante não alfabetizado": {
        "antes": ["Faça uma sondagem de escrita para saber a hipótese dele.", "Prepare a mesma atividade com imagens e banco de palavras."],
        "durante": ["Leia os textos e enunciados para ele.", "Agrupamento produtivo com colega de hipótese próxima (um pouco mais avançada)."],
        "atividade": ["Alfabeto móvel, listas, palavras do tema com imagem.", "Registro por desenho + palavras-chave copiadas do banco."],
        "avaliar": ["Avalie o conteúdo da matéria oralmente; acompanhe a escrita à parte."],
    },
    "Estudante imigrante (pouco português)": {
        "antes": ["Descubra a língua e o país do estudante; valorize a cultura dele na aula.", "Glossário com imagem das palavras-chave do tema."],
        "durante": ["Fale devagar, com gestos e imagens.", "Colega 'padrinho' na turma.", "Aceite respostas na língua materna quando possível (tradutor do celular)."],
        "atividade": ["Atividades visuais e de associação.", "Banco de palavras do tema."],
        "avaliar": ["Avalie o conteúdo com imagens e oralidade; acompanhe o português à parte."],
    },
}

FOCO = {
    "pequenos": [
        ("Estátua musical", "Música toca, todos dançam; parou, viram estátua. Termine com estátua 'bem calminha'."),
        ("Respiração da vela e da flor", "Cheira a flor (inspira pelo nariz), apaga a vela (sopra devagar). 5 vezes."),
        ("Siga o mestre em silêncio", "O professor faz gestos sem falar; a turma imita. Vai ficando mais lento até parar."),
        ("Caixa misteriosa", "Um objeto do tema dentro da caixa; perguntas de sim/não para descobrir."),
        ("Chamada cantada", "Cada criança responde a chamada com um gesto ou som do tema da aula."),
        ("Bichos que andam", "Andar como formiga (devagar) até chegar ao lugar e sentar."),
    ],
    "grandes": [
        ("Desafio de 1 minuto", "Uma charada ou problema rápido na lousa; quem resolver explica o raciocínio."),
        ("Palavra proibida", "Explicar um conceito da aula anterior sem usar a palavra principal."),
        ("Mão no ar, boca fechada", "Professor levanta a mão; quem vê levanta também e faz silêncio. Em segundos, todos param."),
        ("3-2-1", "3 coisas que lembro, 2 dúvidas, 1 pergunta: post-it rápido no início."),
        ("Respiração quadrada", "Inspira 4, segura 4, solta 4, segura 4. Três rodadas, luzes apagadas."),
        ("Verdade ou mito", "Frases do tema; turma levanta (verdade) ou senta (mito)."),
    ],
}

AULA_VAGA = {
    "EI": ["Contação de história com livro da sala + desenho da parte preferida", "Brincadeiras de roda tradicionais (ciranda, escravos de Jó adaptado, corre cutia)",
           "Massinha livre com desafio: modelar um animal", "Música e movimento: cantigas com gestos"],
    "AI": ["Leitura deleite + reconto em quadrinhos (4 quadros)", "Bingo de tabuada ou de palavras", "Caça ao tesouro de palavras no livro didático",
           "Jogo da forca com palavras do tema da semana", "Desenho de observação do pátio com legenda"],
    "AF": ["Debate rápido sobre uma notícia da semana (com regras de fala)", "Quiz em equipes com o conteúdo do bimestre",
           "Escrita criativa: continue a história a partir de uma frase", "Desafio de lógica e problemas da OBMEP", "Produção de cartaz sobre um ODS"],
}


def _blocos_inclusao(nec: str, tema: str) -> list:
    d = INCLUSAO.get(nec) or INCLUSAO["TEA (autismo)"]
    return [{"titulo": "Antes da aula", "itens": d["antes"]},
            {"titulo": f"Durante a aula{(' de ' + tema) if tema else ''}", "itens": d["durante"]},
            {"titulo": "Como adaptar a atividade", "itens": d["atividade"]},
            {"titulo": "Como avaliar", "itens": d["avaliar"]},
            {"titulo": "Importante", "texto": "Estas orientações não substituem o plano feito com o professor do AEE (Atendimento Educacional "
                                              "Especializado), a família e a equipe. Converse com eles e registre no plano do estudante."}]


NIVEIS_RELATORIO = {"sim": "{n} {acao}", "desenvolvendo": "{n} está em processo de {acao_ger}, avançando com apoio", "nao": "{n} ainda precisa de apoio para {acao_inf}"}
ASPECTOS = {
    "EI": [("interage", "interage com os colegas e adultos", "interagir", "interagir com colegas e adultos"),
           ("expressa", "expressa ideias, desejos e sentimentos", "expressar", "expressar ideias e sentimentos"),
           ("autonomia", "demonstra autonomia nos cuidados pessoais e na rotina", "autonomia", "ganhar autonomia nos cuidados e na rotina"),
           ("brinca", "participa das brincadeiras e propostas", "participação", "participar das brincadeiras"),
           ("movimento", "explora movimentos amplos e finos", "exploração", "explorar movimentos"),
           ("historias", "demonstra interesse por histórias e livros", "interesse", "se envolver com histórias"),
           ("quantidades", "relaciona números e quantidades", "relação", "relacionar números e quantidades")],
    "AI": [("leitura", "lê com autonomia textos adequados ao ano", "desenvolvimento da leitura", "ler com autonomia"),
           ("escrita", "escreve de forma alfabética, organizando suas ideias", "desenvolvimento da escrita", "escrever com autonomia"),
           ("calculo", "resolve problemas e cálculos do ano", "desenvolvimento do raciocínio matemático", "resolver problemas"),
           ("participa", "participa das aulas e realiza as atividades", "participação", "participar e concluir as atividades"),
           ("convivio", "convive com respeito e colabora com os colegas", "construção do convívio", "conviver e colaborar"),
           ("organiza", "organiza seus materiais e tarefas", "organização", "se organizar")],
}
ASPECTOS["AF"] = ASPECTOS["AI"]


def relatorio_modelo(seg: str, marcados: dict) -> dict:
    frases = []
    for chave, acao, ger, inf in ASPECTOS.get(seg, ASPECTOS["AI"]):
        nivel = marcados.get(chave)
        if nivel in NIVEIS_RELATORIO:
            frases.append(NIVEIS_RELATORIO[nivel].format(n="[NOME]", acao=acao, acao_ger=ger, acao_inf=inf) + ".")
    abertura = ("Ao longo deste período, [NOME] viveu experiências de brincadeira, interação e investigação."
                if seg == "EI" else "Ao longo deste período, [NOME] participou das propostas da turma.")
    fecho = ("Seguiremos oferecendo experiências que ampliem suas descobertas, em parceria com a família."
             if seg == "EI" else "Seguiremos acompanhando seus avanços, com propostas que respeitem seu ritmo, em parceria com a família.")
    return {"titulo": "Relatório descritivo", "blocos": [{"titulo": "Texto pronto (troque [NOME] — feito no seu aparelho, o nome não vai para a internet)",
                                                          "texto": " ".join([abertura] + frases + [fecho])}], "imprimir": True}


RECADOS = {
    "Reunião de pais": ("Convite para reunião", "Senhoras famílias, convidamos para a reunião da turma no dia {data}, às {hora}. Vamos conversar sobre o desenvolvimento das crianças e os próximos projetos. Sua presença é muito importante!"),
    "Passeio / saída pedagógica": ("Saída pedagógica", "Senhoras famílias, no dia {data} faremos uma saída pedagógica, com saída às {hora}. Pedimos que enviem a autorização assinada, lanche e garrafinha de água. Qualquer dúvida, estamos à disposição."),
    "Pedido de material": ("Pedido de material", "Senhoras famílias, para o nosso próximo projeto precisaremos de materiais recicláveis (rolos, caixinhas, tampinhas) limpos. Se puderem, enviem até {data}. Obrigada pela parceria!"),
    "Elogio": ("Um recado especial", "Senhora família, queremos compartilhar que [NOME] tem se destacado em sala: está mais participativo(a) e colaborando com os colegas. Parabéns pelo apoio em casa!"),
    "Comportamento": ("Precisamos conversar", "Senhora família, gostaríamos de conversar sobre algumas situações em sala envolvendo [NOME], para pensarmos juntos em como ajudá-lo(a). Podemos nos encontrar no dia {data}, às {hora}?"),
    "Tarefa de casa": ("Tarefa de casa", "Senhoras famílias, a tarefa desta semana é uma pesquisa em família. Ajudem as crianças a conversar com alguém da casa e registrar com desenho ou escrita. Entregar até {data}."),
    "Festa / evento": ("Convite", "Senhoras famílias, convidamos para o nosso evento no dia {data}, às {hora}, na escola. As crianças prepararam apresentações com muito carinho. Esperamos vocês!"),
}

RUBRICA = [("Avançado", "Faz sozinho, explica como fez e aplica em situações novas."),
           ("Adequado", "Faz sozinho na maior parte das vezes, com pequenas dúvidas."),
           ("Em desenvolvimento", "Faz com apoio do professor ou de colegas."),
           ("Inicial", "Ainda não faz, mesmo com apoio; precisa de retomada.")]


# ------------------------------------------------------------------ montar
def modelo(tipo: str, t: dict, p: dict) -> dict:
    seg, ano, comp, tema = t.get("seg", "AI"), t.get("ano", ""), t.get("comp", ""), str(p.get("tema") or "")[:120]
    if tipo == "inclusao":
        nec = p.get("necessidade", "TEA (autismo)")
        return {"titulo": f"Adaptação: {nec}", "blocos": _blocos_inclusao(nec, tema), "imprimir": True}
    if tipo == "relatorio":
        return relatorio_modelo(seg, p.get("aspectos", {}))
    if tipo == "diversidade":
        return diversidade_modelo(seg, ano, comp, tema, str(p.get("foco") or "As duas"))
    if tipo == "recado":
        tit, txt = RECADOS.get(p.get("tipo_recado"), RECADOS["Reunião de pais"])
        txt = txt.format(data=p.get("data") or "___/___", hora=p.get("hora") or "___h")
        return {"titulo": tit, "blocos": [{"titulo": "Bilhete para a agenda", "texto": txt},
                                          {"titulo": "Versão curta para WhatsApp", "texto": "📢 " + txt.split(". ")[0].replace("Senhoras famílias, ", "").replace("Senhora família, ", "") + ". 💛"}],
                "imprimir": True}
    if tipo == "foco":
        faixa = "pequenos" if seg == "EI" or ano in ("1º ano", "2º ano") else "grandes"
        return {"titulo": "Dinâmicas de 5 minutos para recuperar a atenção",
                "blocos": [{"titulo": n, "texto": d} for n, d in FOCO[faixa]], "imprimir": True}
    if tipo == "aula_vaga":
        return {"titulo": f"Aula vaga ou substituição ({ano})",
                "blocos": [{"titulo": "Escolha uma (sem preparo, 50 min)", "itens": AULA_VAGA.get(seg, AULA_VAGA["AI"])},
                           {"titulo": "Roteiro", "itens": ["5 min: acolhida e combinados", "35 min: atividade escolhida", "10 min: roda de conversa / socialização"]}],
                "imprimir": True}
    if tipo == "sondagem":
        if seg == "EI":
            itens = ["Observe durante as brincadeiras (não é prova): como fala, desenha, conta, se movimenta.", "Registre com fotos e falas das crianças.",
                     "Use o registro para planejar e para o relatório descritivo."]
        elif comp == "Matemática":
            itens = ["Ditado de números (ex.: 7, 15, 32, 105, 1.000) sem ajuda.", "2 problemas do campo aditivo e 1 do multiplicativo: deixe resolver do jeito que quiser.",
                     "Observe estratégias: desenho, contagem nos dedos, algoritmo, cálculo mental.", "Agrupe estudantes com estratégias próximas para a próxima aula."]
        else:
            itens = ["Ditado de 4 palavras do mesmo campo semântico (polissílaba, trissílaba, dissílaba, monossílaba) e 1 frase.",
                     "Peça que a criança leia apontando o que escreveu.",
                     "Classifique a hipótese: pré-silábica, silábica (com ou sem valor sonoro), silábico-alfabética ou alfabética (Ferreiro e Teberosky).",
                     "Agrupamentos produtivos: duplas com hipóteses próximas (ex.: silábica com valor + silábico-alfabética)."]
        return {"titulo": "Sondagem e agrupamentos", "blocos": [{"titulo": "Como fazer", "itens": itens},
                                                               {"titulo": "Dica", "texto": "Repita a sondagem a cada bimestre e compare: é a melhor evidência de avanço."}], "imprimir": True}
    hs = [h for h in habilidades_para(seg, comp, ano, tema)[:2] if relevante(h, tema)]
    if tipo == "prova":
        n = int(p.get("questoes") or 5)
        modelos = ["Observe a imagem e responda: ...", "Complete: ...", "Marque a alternativa correta: ...", "Explique com suas palavras: ...",
                   "Resolva e mostre como pensou (desenho, conta ou texto): ...", "Relacione as colunas: ...", "Verdadeiro ou falso? Corrija as falsas: ...", "Crie um exemplo de ...: ..."]
        return {"titulo": f"Avaliação: {tema} ({ano})",
                "blocos": [{"titulo": "Habilidades avaliadas", "itens": [f"{h['codigo']} {h['texto']}" for h in hs] or
                            [f"Nenhuma habilidade do {ano} cita \"{tema}\" com essas palavras. Escolha a habilidade na aba 📋 Criar plano (dá para buscar por palavra)."]},
                           {"titulo": "Questões (complete com o conteúdo — com a IA ligada, vêm prontas)", "itens": [m.replace("...", f"(sobre {tema})") for m in (modelos * 2)[:n]]},
                           {"titulo": "Rubrica de correção", "itens": [f"{a}: {b}" for a, b in RUBRICA]},
                           {"titulo": "Versão acessível", "texto": "Fonte 18+, uma questão por bloco, enunciado lido em voz alta, opção de resposta oral."}], "imprimir": True}
    # atividade
    return {"titulo": f"Atividade: {tema} ({ano})",
            "blocos": [{"titulo": "🟢 Nível 1 — com bastante apoio", "itens": [f"Observe a figura sobre {tema} e circule o que você reconhece.", "Ligue cada palavra à sua imagem.", "Desenhe o que você aprendeu."]},
                       {"titulo": "🟡 Nível 2 — com algum apoio", "itens": [f"Complete as frases sobre {tema} usando o banco de palavras.", "Responda em uma frase: o que mais chamou sua atenção?", "Organize as etapas em ordem (recorte e cole)."]},
                       {"titulo": "🔵 Nível 3 — desafio", "itens": [f"Explique {tema} para alguém da sua família, com um exemplo do dia a dia.", "Crie uma pergunta sobre o tema para um colega responder.", "Faça um esquema ou mapa mental."]},
                       {"titulo": "Como usar (DUA)", "texto": "Todos fazem a mesma atividade sobre o mesmo tema, cada um no nível que precisa. O estudante pode escolher subir de nível."}],
            "imprimir": True}


# ------------------------------------------------------------------ relações étnico-raciais
FOCOS = {"Africana e afro-brasileira": {"afro"}, "Indígena": {"indigena"}, "As duas": {"afro", "indigena"}}


_serve_para = _livro_serve


def diversidade_modelo(seg: str, ano: str, comp: str, tema: str, foco: str) -> dict:
    alvo = FOCOS.get(foco, FOCOS["As duas"])
    amplo = alvo | {"diversidade"}   # identidade e respeito às diferenças entram depois das específicas
    marcadas = lambda hs: sorted([h for h in hs if amplo & set(h.get("destaques", []))],
                                 key=lambda h: not (alvo & set(h.get("destaques", []))))
    hs = marcadas(habilidades_para(seg, comp, ano, tema))
    blocos = []
    if hs:
        blocos.append({"titulo": f"Habilidades da BNCC de {comp} ({ano}) ligadas ao tema", "itens": [f"{h['codigo']} {h['texto']}" for h in hs[:5]]})
    else:   # o componente não tem habilidade marcada neste ano: mostra as de outros componentes do mesmo ano
        outras = marcadas([h for h in CURRICULO["habilidades"] if h["seg"] == seg and ano in h.get("anos", [])])
        blocos.append({"titulo": f"{comp} não tem habilidade da BNCC que cite o tema no {ano}. Conexões com outros componentes do mesmo ano",
                       "itens": [f"{h['codigo']} ({h['comp']}) {h['texto']}" for h in outras[:5]] or
                                ["Use as habilidades do seu componente e traga o tema pelos exemplos, autores e materiais: é o que pedem as Leis 10.639 e 11.645."]})
    ideias = DIVERSIDADE["ideias"].get(seg, [])
    blocos.append({"titulo": "Ideias de aula prontas", "itens": [f"{i['titulo']}: {i['texto']} ({', '.join(i['habilidades'])})" for i in ideias]})
    livros = [l for l in DIVERSIDADE["literatura"] if _serve_para(l["faixa"], seg, ano)]
    if livros:
        blocos.append({"titulo": "📚 Para ler com a turma", "itens": [f"{l['titulo']}, de {l['autor']} ({l['tema']})" for l in livros[:8]]})
    blocos.append({"titulo": "⚠️ Cuidados: evite → faça", "itens": [f"Evite: {c['evite']} Faça: {c['faca']}" for c in DIVERSIDADE["cuidados"]]})
    blocos.append({"titulo": "📅 Datas para trabalhar ao longo do ano", "itens": [f"{d['data']} {d['nome']}: {d['ideia']}" for d in DIVERSIDADE["calendario"]]})
    fontes = DIVERSIDADE["fontes"]
    if alvo == {"indigena"}:
        fontes = [f for f in fontes if any(k in f["nome"] for k in ("ndígen", "Aldeias", "FUNAI"))]
    elif alvo == {"afro"}:
        fontes = [f for f in fontes if not any(k in f["nome"] for k in ("ndígen", "Aldeias", "FUNAI"))]
    blocos.append({"titulo": "🔗 Onde pesquisar", "itens": [f"{f['nome']}: {f['url']}" for f in fontes]})
    blocos.append({"titulo": "⚖️ O que diz a lei", "itens": [f"{l['nome']}: {l['texto']}" for l in DIVERSIDADE["leis"][:3]]})
    titulo = f"Relações étnico-raciais: {tema}" if tema else "Relações étnico-raciais na sua turma"
    return {"titulo": f"{titulo} ({ano})", "blocos": blocos, "imprimir": True}


INSTRUCOES = {
    "atividade": "Crie uma folha de atividades para imprimir sobre o tema, em 3 níveis (🟢 com bastante apoio, 🟡 com algum apoio, 🔵 desafio), com enunciados prontos e conteúdo real do tema (palavras, números, exemplos). 3 a 4 itens por nível.",
    "prova": "Crie uma avaliação com o número de questões pedido, com conteúdo real, gabarito, rubrica de 4 níveis e versão acessível.",
    "inclusao": "Crie adaptações específicas da aula/tema para a necessidade informada: antes, durante, atividade adaptada (com exemplo concreto do tema) e avaliação. Lembre que não substitui o AEE.",
    "relatorio": "Escreva um relatório descritivo acolhedor, sem rótulos, usando [NOME] no lugar do nome, a partir dos aspectos marcados (sim / desenvolvendo / nao). Um parágrafo de 8 a 12 linhas.",
    "recado": "Escreva um bilhete curto e cordial para a agenda e uma versão curta para WhatsApp, em linguagem para as famílias: sem códigos da BNCC nem termos técnicos.",
    "foco": "Sugira 6 dinâmicas de até 5 minutos para recuperar a atenção, adequadas à idade e, se possível, ligadas ao tema.",
    "aula_vaga": "Sugira 4 atividades sem preparo para aula vaga/substituição, com roteiro de tempo.",
    "sondagem": "Explique como fazer a sondagem adequada ao ano e componente e como formar agrupamentos produtivos.",
    "diversidade": ("Crie uma aula sobre o tema na perspectiva da educação das relações étnico-raciais (Leis 10.639/2003 e 11.645/2008), "
                    "adequada ao ano e ao componente, com passo a passo concreto. Mostre pessoas negras e indígenas como protagonistas, "
                    "fale de povos indígenas no presente e respeite os cuidados do modelo de referência. Indique SOMENTE livros e sites "
                    "que estão no modelo de referência; não invente obras nem links. Mantenha os blocos de cuidados e de datas."),
}


_VAZOU = re.compile(r"\s*\((?:refer[êe]ncias? d[oa] )?(?:modelo|rascunho)(?: de refer[êe]ncia)?\)", re.I)
_CODIGO = re.compile(r"\b(E[FI]\d{2}[A-Z]{2}\d{2})\b")


def _conferir(r: dict) -> dict:
    """Limpa termos internos que a IA às vezes repete e marca códigos de habilidade que não existem na BNCC."""
    validos = {h["codigo"] for h in CURRICULO["habilidades"]}
    ruins = set()

    def limpa(t):
        t = _VAZOU.sub("", str(t))
        ruins.update(c for c in _CODIGO.findall(t) if c not in validos)
        return t
    for b in r.get("blocos", []):
        if isinstance(b, dict):
            if "titulo" in b:
                b["titulo"] = limpa(b["titulo"])
            if "texto" in b:
                b["texto"] = limpa(b["texto"])
            if isinstance(b.get("itens"), list):
                b["itens"] = [limpa(i) for i in b["itens"]]
    if ruins:
        r["aviso"] = f"Confira estes códigos na BNCC: {', '.join(sorted(ruins))} (não estão na lista oficial)."
    return r


def executar(tipo: str, turma: dict, params: dict) -> dict:
    if tipo not in INSTRUCOES:
        raise ValueError("ferramenta desconhecida")
    base = modelo(tipo, turma, params)
    if not ia.disponivel():
        base["origem"] = "modelo"
        return base
    contexto = {"turma": turma, "parametros": params,
                "habilidades_disponiveis": [{"codigo": h["codigo"], "texto": h["texto"]} for h in
                                            habilidades_para(turma.get("seg", "AI"), turma.get("comp", ""), turma.get("ano", ""), str(params.get("tema") or ""))[:25]],
                "rascunho_de_referencia": base}
    sistema = ("Você é uma coordenadora pedagógica da rede municipal de São Paulo, especialista em DUA e inclusão. "
               "Escreva em português do Brasil, linguagem simples e prática. Nunca invente códigos de habilidade. "
               "Nunca use nomes reais de estudantes. Quando citar habilidades, leia os textos de habilidades_disponiveis e use só as que "
               "tratam de verdade do tema (o rascunho de referência pode ter escolhido mal). Uma aula tem 50 minutos, salvo pedido. "
               "Não escreva as palavras 'rascunho', 'modelo' ou 'referência' no texto para o professor. Responda APENAS com JSON no formato "
               '{"titulo":"...","blocos":[{"titulo":"...","itens":["..."]},{"titulo":"...","texto":"..."}]}')
    try:
        qual_ia = ia.modelo_ferramentas()
        texto, _ = ia.conversar(sistema, INSTRUCOES[tipo] + "\nDados:\n" + json.dumps(contexto, ensure_ascii=False), max_tokens=2500, modelo=qual_ia)
        r = _conferir(ia.extrair_json(texto))
        if not isinstance(r.get("blocos"), list) or not r["blocos"]:
            raise ValueError("resposta sem blocos")
        r["imprimir"] = True
        r["origem"] = ia.descricao(qual_ia)
        return r
    except Exception as e:
        base["origem"] = "modelo"
        base["aviso"] = f"A IA não respondeu ({e}); mostrando o modelo pronto."
        return base
