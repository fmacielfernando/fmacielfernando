"""
Monta planos de aula e roteiros de vídeo.
- Com a IA Qwen configurada: a IA escreve, presa às habilidades e fontes reais dos arquivos em dados/.
- Sem IA: "modo modelo", um plano completo montado a partir de uma estrutura de sequência didática
  (Zabala; Dolz e Schneuwly) com DUA e acessibilidade.
"""
from __future__ import annotations

import json
import os

import ia

PASTA = os.path.dirname(os.path.abspath(__file__))


def _ler(nome):
    with open(os.path.join(PASTA, "dados", nome), encoding="utf-8") as f:
        return json.load(f)


CURRICULO = _ler("curriculo.json")
ACERVO = _ler("acervo.json")
SEQUENCIAS = _ler("sequencias.json")


# ---------------------------------------------------------------- apoio
def habilidades_para(seg: str, comp: str, ano: str) -> list:
    hs = [h for h in CURRICULO["habilidades"] if h["seg"] == seg and h["comp"] == comp]
    do_ano = [h for h in hs if not h.get("anos") or ano in h["anos"]]
    return do_ano or hs


def fontes_para(comp: str, seg: str) -> list:
    chave = "Educação Infantil" if seg == "EI" else comp
    return ACERVO["por_componente"].get(chave, []) + ACERVO["oficiais"][:2] + ACERVO["acessibilidade"][:2]


def educadores_para(comp: str, seg: str) -> list:
    preferidos = {
        "Língua Portuguesa": ["Magda Soares", "Joaquim Dolz e Bernard Schneuwly", "Delia Lerner"],
        "Matemática": ["Jo Boaler", "Kátia Stocco Smole", "Ubiratan D'Ambrosio"],
        "História": ["Kabengele Munanga (org.)", "Daniel Munduruku", "Paulo Freire"],
        "Geografia": ["Paulo Freire", "Ubiratan D'Ambrosio"],
        "Arte": ["Paulo Freire", "Kabengele Munanga (org.)"],
    }
    nomes = preferidos.get(comp, ["Paulo Freire"]) + ["Antoni Zabala", "Anne Meyer, David Rose e David Gordon (CAST)", "Jussara Hoffmann"]
    if seg == "AI" and comp == "Língua Portuguesa":
        nomes.insert(1, "Emilia Ferreiro e Ana Teberosky")
    por_nome = {e["nome"]: e for e in ACERVO["educadores"]}
    vistos, saida = set(), []
    for n in nomes:
        if n in por_nome and n not in vistos:
            vistos.add(n)
            saida.append(por_nome[n])
    return saida[:5]


def ciclo_sp(ano: str) -> str:
    for ciclo, anos in CURRICULO["ciclos_sp"].items():
        if ano in anos:
            return f"Ciclo {ciclo}"
    return "Educação Infantil" if ano in CURRICULO["segmentos"]["EI"]["anos"] else ""


# ---------------------------------------------------------------- modo modelo (sem IA)
MOMENTOS = [
    ("Sensibilização: o que já sabemos?", "Despertar o interesse e levantar conhecimentos prévios sobre {tema}.",
     ["Pergunta disparadora sobre {tema} ligada ao dia a dia da turma (roda de conversa).",
      "Imagem, objeto ou vídeo curto (até 2 min) para provocar a curiosidade.",
      "Registro coletivo das hipóteses em cartaz (palavras + desenhos) para retomar no final."]),
    ("Exploração: investigar e experimentar", "Investigar {tema} com material concreto e fontes variadas.",
     ["Estações de aprendizagem em grupos (concreto, imagem, texto curto, áudio/vídeo).",
      "Cada grupo tem papéis: leitor, registrador, guardião do tempo e porta-voz.",
      "Professor circula fazendo perguntas: Como você sabe? E se fosse diferente?"]),
    ("Sistematização: organizar o que aprendemos", "Organizar e nomear os conceitos de {tema}.",
     ["Socialização dos grupos e confronto com as hipóteses do cartaz inicial.",
      "Mapa mental ou quadro-síntese coletivo com ícones e cores.",
      "Atividade individual curta com opções de resposta (escrever, desenhar ou explicar oralmente)."]),
    ("Produção e compartilhamento", "Aplicar o que aprendeu sobre {tema} em uma produção com destinatário real.",
     ["Produção final à escolha: cartaz, vídeo curto, maquete, podcast ou apresentação.",
      "Apresentação para outra turma, para as famílias ou no mural da escola.",
      "Autoavaliação com carinhas/semáforo e roda final: o que mudou no que eu pensava?"]),
]


def _distribuir(n_aulas: int) -> list:
    """Distribui os 4 momentos nas aulas disponíveis."""
    if n_aulas <= 1:
        return [[0, 1, 2, 3]]
    if n_aulas == 2:
        return [[0, 1], [2, 3]]
    if n_aulas == 3:
        return [[0], [1], [2, 3]]
    plano = [[0], [1], [2], [3]]
    while len(plano) < n_aulas:          # aulas extras: mais exploração
        plano.insert(2, [1])
    return plano


def plano_modelo(p: dict) -> dict:
    tema, seg, ano, comp = p["tema"], p["seg"], p["ano"], p["comp"]
    n, minutos = p["aulas"], p["minutos"]
    hs = habilidades_para(seg, comp, ano)
    escolhidas = [h for h in hs if h["codigo"] in p.get("habilidades", [])] or hs[:2]
    etapas, vezes = [], {}
    for i, momentos in enumerate(_distribuir(n), start=1):
        titulo = " + ".join(MOMENTOS[m][0].split(":")[0] for m in momentos)
        if len(momentos) == 1:
            m = momentos[0]
            vezes[m] = vezes.get(m, 0) + 1
            titulo = MOMENTOS[m][0] + (f" (parte {vezes[m]})" if vezes[m] > 1 else "")
        atividades, objetivos = [], []
        for m in momentos:
            objetivos.append(MOMENTOS[m][1].format(tema=tema))
            atividades += [a.format(tema=tema) for a in MOMENTOS[m][2]]
        etapas.append({"aula": i, "titulo": titulo, "objetivo": " ".join(objetivos), "tempo": f"{minutos} min",
                       "atividades": atividades,
                       "recursos": ["Cartaz/lousa", "Material concreto do tema", "Imagens em alto contraste", "Fichas com pictogramas"]})
    return {
        "titulo": f"{tema} — sequência para {ano} ({comp})",
        "seg": seg, "ano": ano, "comp": comp, "tema": tema, "aulas": n, "minutos": minutos,
        "ciclo": ciclo_sp(ano),
        "habilidades": [{"codigo": h["codigo"], "texto": h["texto"]} for h in escolhidas],
        "saberes": p.get("saberes") or ["Pensamento Científico, Crítico e Criatividade", "Comunicação", "Empatia e Colaboração"],
        "ods": p.get("ods") or [],
        "objetivos": [f"Compreender {tema} a partir de situações do cotidiano.",
                      f"Representar o que aprendeu sobre {tema} de mais de uma forma (oral, escrita, desenho, corpo).",
                      "Trabalhar em grupo respeitando as diferenças de cada colega."],
        "etapas": etapas,
        "dua": {
            "engajamento": "Pergunta ligada à vida da turma, escolha do formato da produção final e papéis no grupo.",
            "representacao": "O mesmo conteúdo em imagem, objeto concreto, texto curto, áudio/vídeo com legenda e Libras quando houver.",
            "acao_expressao": "Responder escrevendo, desenhando, falando, gravando ou montando: a turma escolhe.",
        },
        "acessibilidade": ["Instruções curtas, numeradas e com pictogramas (ARASAAC)",
                           "Letra ampliada (mín. 18 pt) e alto contraste nos materiais",
                           "Vídeos com legenda e janela de Libras (VLibras)",
                           "Descrição oral de imagens (audiodescrição) feita pelo professor ou pela turma",
                           "Tempo extra e possibilidade de resposta oral"],
        "avaliacao": "Avaliação processual: comparar o cartaz de hipóteses inicial com a produção final, observar a participação nos grupos e usar a autoavaliação.",
        "ilustracoes": [f"Ilustração vetorial plana, cores vivas e alto contraste, crianças diversas explorando {tema} em sala de aula",
                        f"Infográfico vetorial simples em 3 passos sobre {tema}, ícones grandes, pouco texto",
                        f"Cartão de vocabulário vetorial: palavra-chave de {tema} + ícone + espaço para o sinal em Libras"],
        "fontes": fontes_para(comp, seg),
        "educadores": educadores_para(comp, seg),
        "dicas_para_criar": [
            "Comece pelo fim: o que a turma deve saber fazer na última aula? Planeje de trás para frente.",
            "Uma sequência tem começo (sondagem), meio (investigação) e fim (produção com destinatário).",
            "Ofereça sempre 2 ou 3 formas de participar e de responder (DUA).",
            "Guarde o cartaz da primeira aula: comparar antes e depois é a melhor avaliação.",
        ],
        "origem": "modelo",
    }


# ---------------------------------------------------------------- com IA
SISTEMA_PLANO = """Você é uma coordenadora pedagógica experiente da rede municipal de São Paulo.
Escreve planos de aula e sequências didáticas práticos, muito ilustrativos e acessíveis, seguindo:
- a BNCC e o Currículo da Cidade de São Paulo (Matriz de Saberes, ODS, ciclos de Alfabetização/Interdisciplinar/Autoral, educação integral, equidade e inclusão);
- o Desenho Universal para a Aprendizagem (DUA): engajamento, representação, ação e expressão;
- a estrutura de sequência didática de Antoni Zabala e de Dolz e Schneuwly.
REGRAS:
1. Use SOMENTE códigos de habilidades da lista fornecida. Nunca invente códigos.
2. Links de fontes: use SOMENTE os da lista fornecida. Livros: só os da lista de educadores.
3. Não invente citações literais de autores; resuma ideias.
4. Atividades concretas, com materiais baratos, passo a passo, que um professor sem tempo consiga aplicar amanhã.
5. Responda APENAS com um objeto JSON válido, em português do Brasil."""

FORMATO = """{
 "titulo": "...", "objetivos": ["..."],
 "habilidades": [{"codigo": "...", "texto": "..."}],
 "saberes": ["... (da Matriz de Saberes)"], "ods": ["..."],
 "etapas": [{"aula": 1, "titulo": "...", "objetivo": "...", "tempo": "50 min", "atividades": ["..."], "recursos": ["..."]}],
 "dua": {"engajamento": "...", "representacao": "...", "acao_expressao": "..."},
 "acessibilidade": ["..."], "avaliacao": "...",
 "ilustracoes": ["prompt de ilustração vetorial para cada momento-chave"],
 "fontes": [{"nome": "...", "url": "...", "tipo": "..."}],
 "educadores": [{"nome": "...", "obra": "...", "ideia": "..."}],
 "dicas_para_criar": ["dicas para o professor criar suas próprias variações"]
}"""


def plano_ia(p: dict) -> dict:
    hs = habilidades_para(p["seg"], p["comp"], p["ano"])
    pedido = {
        "tema": p["tema"], "segmento": CURRICULO["segmentos"][p["seg"]]["nome"], "ano": p["ano"],
        "ciclo_sp": ciclo_sp(p["ano"]), "componente": p["comp"], "numero_de_aulas": p["aulas"],
        "minutos_por_aula": p["minutos"], "observacoes_do_professor": p.get("obs", ""),
        "habilidades_escolhidas": p.get("habilidades", []),
        "habilidades_disponiveis": [{"codigo": h["codigo"], "texto": h["texto"]} for h in hs],
        "matriz_de_saberes": [s["saber"] for s in CURRICULO["matriz_de_saberes"]],
        "ods": CURRICULO["ods"],
        "fontes_disponiveis": fontes_para(p["comp"], p["seg"]) + ACERVO["acessibilidade"],
        "educadores_disponiveis": ACERVO["educadores"],
    }
    usuario = ("Crie a sequência didática pedida. Dados:\n" + json.dumps(pedido, ensure_ascii=False)
               + f"\n\nCrie exatamente {p['aulas']} etapas (uma por aula). Formato da resposta:\n" + FORMATO)
    texto, uso = ia.conversar(SISTEMA_PLANO, usuario, max_tokens=4000)
    plano = ia.extrair_json(texto)
    # trava de segurança: só habilidades reais e links da lista
    validos = {h["codigo"]: h["texto"] for h in CURRICULO["habilidades"]}
    plano["habilidades"] = [{"codigo": h.get("codigo"), "texto": validos[h.get("codigo")]}
                            for h in plano.get("habilidades", []) if isinstance(h, dict) and h.get("codigo") in validos]
    if not plano["habilidades"]:
        plano["habilidades"] = [{"codigo": h["codigo"], "texto": h["texto"]} for h in hs[:2]]
    urls = {f["url"] for f in pedido["fontes_disponiveis"]}
    plano["fontes"] = [f for f in plano.get("fontes", []) if isinstance(f, dict) and f.get("url") in urls] or fontes_para(p["comp"], p["seg"])
    plano.update({"seg": p["seg"], "ano": p["ano"], "comp": p["comp"], "tema": p["tema"], "aulas": p["aulas"],
                  "minutos": p["minutos"], "ciclo": ciclo_sp(p["ano"]), "origem": ia.descricao(), "uso_tokens": uso})
    return plano


def gerar_plano(p: dict) -> dict:
    if ia.disponivel():
        try:
            return plano_ia(p)
        except Exception as e:        # cai para o modelo, avisando
            plano = plano_modelo(p)
            plano["aviso"] = f"A IA não respondeu ({e}). Mostrando o plano do modo modelo."
            return plano
    return plano_modelo(p)


# ---------------------------------------------------------------- vídeo curto
SISTEMA_VIDEO = """Você roteiriza vídeos didáticos curtos (60 a 90 segundos) para crianças e adolescentes.
Linguagem simples, frases curtas, uma ideia por cena, sempre com legenda e pensando em acessibilidade
(descrição da imagem para audiodescrição). Ilustrações em estilo vetorial plano, alto contraste, personagens diversos.
Use SOMENTE as fontes fornecidas. Responda APENAS com JSON válido."""


def roteiro_modelo(tema: str, ano: str, comp: str, cenas: int = 6, publico: str = "grandes") -> dict:
    base = [
        ("Você já parou para pensar em {tema}? Hoje vamos descobrir juntos!", "Personagem criança curiosa com ponto de interrogação, fundo de sala de aula", "{tema}?"),
        ("{tema} está mais perto de nós do que parece. Olhe ao seu redor!", "Cena do bairro/casa com elementos do tema destacados em cores fortes", "Está ao nosso redor"),
        ("Primeiro, vamos entender a ideia principal.", "Ícone grande de lâmpada com o conceito central em um balão", "Ideia principal"),
        ("Veja um exemplo do dia a dia.", "Ilustração passo a passo (1, 2, 3) de um exemplo concreto do tema", "Exemplo"),
        ("Agora é sua vez: pense em outro exemplo e conte para um colega.", "Duas crianças conversando, uma delas usando Libras", "Sua vez!"),
        ("Muito bem! Lembre: aprender é descobrir o mundo. Até a próxima!", "Turma diversa comemorando, confetes", "Até a próxima!"),
    ]
    if publico == "pequenos":
        base = [
            ("Olá, amiguinhos! Hoje é dia de {tema}!", "Personagem fofo acenando, fundo colorido", "Oba! {tema}!"),
            ("Olhe bem! Você conhece {tema}?", "Objeto grande e colorido do tema no centro", "Você conhece?"),
            ("Vamos fazer juntos? Bata palmas!", "Crianças diversas batendo palmas", "Palmas! 👏"),
            ("Repita comigo: {tema}! Muito bem!", "Balão de fala com a palavra do tema em letra bastão", "{tema}"),
            ("Agora mostre para o amigo do lado!", "Duas crianças sorrindo, uma usando Libras", "Mostre ao amigo!"),
            ("Tchau, tchau! Até a próxima!", "Personagem acenando, confetes", "Tchau! 👋"),
        ]
    sel = (base * 2)[:max(3, min(cenas, 10))]
    lista = []
    for i, (narr, img, tela) in enumerate(sel, 1):
        lista.append({"n": i, "duracao_s": 12, "narracao": narr.format(tema=tema),
                      "imagem": f"Ilustração vetorial plana, alto contraste: {img.format(tema=tema)}",
                      "texto_na_tela": tela.format(tema=tema),
                      "audiodescricao": img.format(tema=tema)})
    return {"titulo": f"{tema} em 1 minuto", "ano": ano, "comp": comp, "cenas": lista,
            "fontes": fontes_para(comp, "EI" if ano in CURRICULO["segmentos"]["EI"]["anos"] else "AI")[:3],
            "publico": publico,
            "voz": "alegre, bem devagar, frases repetidas" if publico == "pequenos" else "calma, ritmo natural, com perguntas para pausar",
            "formato": "vertical 9:16 ou horizontal 16:9", "origem": "modelo"}


def roteiro_video(dados: dict) -> dict:
    tema, ano, comp = dados["tema"], dados.get("ano", ""), dados.get("comp", "")
    cenas = int(dados.get("cenas") or 6)
    publico = dados.get("publico", "grandes")
    if not ia.disponivel():
        return roteiro_modelo(tema, ano, comp, cenas, publico)
    fontes = fontes_para(comp, "AI") if comp else ACERVO["oficiais"]
    estilo = ("PÚBLICO PEQUENO (Educação Infantil, 1º e 2º ano): frases de no máximo 10 palavras, repetição, "
              "convite a gestos e respostas em voz alta, personagens fofos, cores vivas." if publico == "pequenos" else
              "PÚBLICO MAIOR (3º ao 9º ano): uma curiosidade para abrir, conceitos corretos, exemplo do cotidiano de SP, "
              "uma cena 'Pause e responda' com pergunta desafiadora.")
    usuario = (f"{estilo}\nTema: {tema}. Ano: {ano}. Componente: {comp}. Número de cenas: {cenas}. "
               f"Contexto do plano: {dados.get('contexto', '')[:1500]}\nFontes disponíveis: {json.dumps(fontes, ensure_ascii=False)}\n"
               'Formato: {"titulo":"...","cenas":[{"n":1,"duracao_s":10,"narracao":"...","imagem":"prompt vetorial",'
               '"texto_na_tela":"...","audiodescricao":"..."}],"fontes":[{"nome":"...","url":"..."}],"voz":"..."}')
    try:
        texto, uso = ia.conversar(SISTEMA_VIDEO, usuario, max_tokens=2000)
        r = ia.extrair_json(texto)
        urls = {f["url"] for f in fontes}
        r["fontes"] = [f for f in r.get("fontes", []) if isinstance(f, dict) and f.get("url") in urls] or fontes[:3]
        r.update({"ano": ano, "comp": comp, "publico": publico, "formato": "vertical 9:16 ou horizontal 16:9", "origem": ia.descricao()})
        return r
    except Exception as e:
        r = roteiro_modelo(tema, ano, comp, cenas, publico)
        r["aviso"] = f"A IA não respondeu ({e}). Roteiro do modo modelo."
        return r


def legenda_srt(roteiro: dict) -> str:
    def ts(s):
        return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d},000"
    t, linhas = 0, []
    for c in roteiro.get("cenas", []):
        d = int(c.get("duracao_s") or 10)
        linhas += [str(c.get("n")), f"{ts(t)} --> {ts(t + d)}", c.get("narracao", ""), ""]
        t += d
    return "\n".join(linhas)
