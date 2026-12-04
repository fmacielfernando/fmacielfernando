"""Gerente de cores dos desenhos da lousa: pinta cada desenho com as cores de verdade (sol amarelo, árvore verde com
tronco marrom, morango vermelho com folhas verdes...).

Os desenhos em traços (biblioteca_v3) vêm divididos em áreas ("partes"), cada uma com tamanho e posição.
A paleta de cada desenho diz que cor vai em qual área:
  "maior"     a maior área (o corpo do desenho)
  "segundo"   a segunda maior (núcleo da célula, cabeça...)
  "cima<0.35" áreas cujo centro está no terço de cima (folhas da cenoura, telhado)
              (as regras de posição valem na ordem escrita: ponha a mais específica antes, ex. "baixo>0.86" antes de "baixo>0.7")
  "baixo>0.7" áreas cujo centro está embaixo (tronco da árvore, cabo do cogumelo)
  "dentro"    áreas marcadas como "dentro" no desenho (detalhes internos)
  "resto"     todas as outras (se faltar, usa a cor de "maior")
Áreas marcadas como "branco" (brilho dos olhos, sementes) ficam brancas.
Desenho sem paleta fica na cor da matéria, como antes.
"""
from __future__ import annotations

# cores de base, para a paleta ficar coerente
AMARELO, LARANJA, VERMELHO, ROSA, ROXO, LILAS = "#FFD23F", "#F4842D", "#E63946", "#F48FB1", "#8E6CF0", "#C9B6F2"
AZUL, AZUL_CLARO, CEU, VERDE, VERDE_ESCURO, VERDE_CLARO = "#3A86FF", "#A7D8F0", "#CDEBFA", "#5DBB63", "#2E8B57", "#B5E48C"
MARROM, MARROM_CLARO, BEGE, CINZA, CINZA_CLARO, PRETO, BRANCO = "#8B5A2B", "#C68B59", "#F1E3C8", "#8D99AE", "#DDE1E7", "#2B2D42", "#FFFFFF"
PELE, OURO, AGUA = "#F2C9A0", "#F2B705", "#7CC6F2"

PALETAS: dict[str, dict] = {
    # céu, tempo e natureza
    "sol": {"maior": AMARELO, "resto": "#FFB703"},
    "lua": {"maior": "#F6E7A8"}, "lua_cheia": {"maior": "#F6E7A8"}, "lua_crescente": {"maior": "#F6E7A8"},
    "estrela": {"maior": AMARELO}, "cometa": {"maior": AMARELO, "resto": "#FFB703"}, "meteoro": {"maior": "#A0522D", "resto": LARANJA},
    "nuvem": {"maior": "#EEF4FA"}, "nuvem_chuva": {"maior": CINZA_CLARO, "baixo>0.65": AGUA},
    "gota": {"maior": AGUA}, "floco_de_neve": {"maior": "#D6EEFF"}, "raio": {"maior": AMARELO}, "tornado": {"maior": CINZA_CLARO},
    "vento": {"maior": CEU}, "arco_iris": {"maior": "#FF6B6B", "segundo": AMARELO, "baixo>0.75": "#EEF4FA", "resto": AZUL_CLARO},
    "rio": {"maior": AGUA, "resto": VERDE}, "lago": {"maior": AGUA, "resto": VERDE}, "onda": {"maior": AGUA},
    "cachoeira": {"maior": AGUA, "resto": "#A9A9A9"}, "praia": {"maior": "#F4D35E", "cima<0.5": AGUA},
    "ilha": {"maior": "#F4D35E", "cima<0.45": VERDE, "resto": AGUA}, "iceberg": {"maior": "#E0F4FF", "resto": AGUA},
    "montanha": {"maior": "#9C8B7A", "cima<0.3": BRANCO}, "vulcao": {"maior": "#7A5C4A", "cima<0.3": "#FF5400", "resto": "#FF8C42"},
    "duna": {"maior": "#E9C46A"}, "caverna": {"maior": "#8D8D8D", "resto": "#3D3D3D"}, "pedra": {"maior": "#A9A9A9"},
    "fossil_na_rocha": {"maior": "#BFA88A", "resto": BEGE},
    # plantas
    "arvore": {"maior": VERDE, "baixo>0.7": MARROM}, "arvore_torta_cerrado": {"maior": VERDE, "baixo>0.6": MARROM},
    "pinheiro": {"maior": VERDE_ESCURO, "baixo>0.8": MARROM}, "palmeira": {"maior": VERDE, "baixo>0.45": MARROM_CLARO},
    "arbusto": {"maior": VERDE}, "arbusto_redondo": {"maior": VERDE}, "arbusto_olhos": {"maior": VERDE},
    "folha": {"maior": VERDE}, "broto": {"maior": VERDE_CLARO, "baixo>0.7": MARROM}, "semente": {"maior": MARROM_CLARO},
    "flor": {"resto": ROSA, "baixo>0.72": VERDE}, "tulipa": {"maior": VERMELHO, "baixo>0.55": VERDE},
    "girassol": {"maior": "#6B4226", "baixo>0.7": VERDE, "resto": AMARELO}, "cacto": {"maior": VERDE, "baixo>0.8": "#D08C60"},
    "cogumelo": {"maior": VERMELHO, "baixo>0.6": BEGE, "resto": BRANCO}, "tronco_oco": {"maior": MARROM},
    "prato_gigante_de_folhas": {"maior": VERDE},
    # frutas, legumes e comida
    "abacate": {"maior": "#6A994E", "segundo": "#D9ED92", "resto": "#7F5539"}, "abacaxi": {"maior": "#F2B705", "cima<0.35": VERDE},
    "banana": {"maior": AMARELO}, "laranja": {"maior": LARANJA, "cima<0.2": VERDE}, "limao": {"maior": "#90BE6D"},
    "maca": {"maior": VERMELHO, "cima<0.25": VERDE}, "manga_mordida": {"maior": "#F9A03F", "resto": "#FFD166"},
    "morango": {"maior": VERMELHO, "cima<0.35": VERDE}, "cereja": {"maior": "#C1121F", "cima<0.4": VERDE},
    "melancia": {"maior": "#EF476F", "baixo>0.7": VERDE, "resto": "#2D6A4F"}, "uva": {"maior": "#7B2CBF", "cima<0.2": VERDE, "resto": "#9D4EDD"},
    "pera": {"maior": "#C5D86D", "cima<0.2": MARROM}, "coco": {"maior": "#7F5539"}, "tomate": {"maior": VERMELHO, "cima<0.3": VERDE},
    "cenoura": {"maior": LARANJA, "cima<0.4": VERDE}, "beterraba": {"maior": "#9D0208", "cima<0.4": VERDE},
    "batata": {"maior": "#C9A36B"}, "cebola": {"maior": "#E9C46A"}, "alface": {"maior": VERDE_CLARO}, "brocolis": {"maior": VERDE_ESCURO, "baixo>0.6": VERDE_CLARO},
    "ervilha": {"maior": VERDE}, "milho": {"maior": AMARELO, "resto": VERDE}, "pimentao": {"maior": VERMELHO, "cima<0.25": VERDE},
    "berinjela": {"maior": "#5A189A", "cima<0.3": VERDE}, "abobora": {"maior": LARANJA, "cima<0.25": VERDE},
    "queijo": {"maior": "#FFD166"}, "leite": {"maior": BRANCO, "resto": AZUL_CLARO}, "ovo_dinossauro": {"maior": BEGE, "resto": VERDE_CLARO},
    "pao": {"maior": "#D4A373"}, "biscoito": {"maior": "#D4A373", "resto": "#6F4E37"}, "chocolate": {"maior": "#6F4E37"},
    "bolo": {"maior": "#F7C59F", "cima<0.35": ROSA, "resto": VERMELHO}, "pizza": {"maior": "#F4D35E", "resto": VERMELHO},
    "hamburguer": {"maior": "#D4A373", "resto": "#7F5539"}, "sorvete": {"maior": ROSA, "baixo>0.55": "#D4A373"},
    "pipoca": {"maior": "#FFF3C4", "baixo>0.55": VERMELHO}, "pirulito": {"maior": ROSA, "baixo>0.6": BRANCO}, "sopa": {"maior": "#E76F51", "resto": BRANCO},
    "pedaco_de_carne": {"maior": "#B5485D", "resto": BRANCO},
    # animais
    "abelha": {"maior": AMARELO, "resto": PRETO, "cima<0.35": AZUL_CLARO}, "aranha": {"maior": PRETO}, "formiga": {"maior": "#7F4F24"},
    "borboleta": {"maior": "#F77F00", "segundo": "#FCBF49", "resto": PRETO}, "joaninha": {"maior": VERMELHO, "resto": PRETO},
    "minhoca": {"maior": "#E5989B"}, "caracol": {"maior": "#C68B59", "resto": "#E9C46A"}, "mosquito": {"maior": "#6C757D"},
    "barata": {"maior": "#7F4F24"}, "grilo": {"maior": VERDE}, "vaga_lume": {"maior": "#6C757D", "baixo>0.6": AMARELO}, "mariposa": {"maior": "#B08968"},
    "arara": {"maior": VERMELHO, "segundo": AMARELO, "resto": AZUL}, "passaro": {"maior": "#4EA8DE", "resto": AMARELO},
    "pato": {"maior": "#FFE066", "resto": LARANJA}, "pintinho": {"maior": AMARELO, "resto": LARANJA}, "galinha": {"maior": BRANCO, "resto": VERMELHO},
    "galo": {"maior": "#C1121F", "segundo": "#F77F00", "resto": "#2D6A4F"}, "coruja": {"maior": "#9C6644", "resto": "#E6CCB2"},
    "pinguim": {"maior": PRETO, "segundo": BRANCO, "resto": LARANJA}, "gato": {"maior": "#F4A261"}, "cachorro": {"maior": "#C68B59", "resto": "#7F5539"},
    "coelho": {"maior": "#E9E3D5", "resto": ROSA}, "rato": {"maior": CINZA, "resto": ROSA}, "hamster": {"maior": "#E9C46A", "resto": BRANCO},
    "vaca": {"maior": BRANCO, "resto": PRETO}, "porco": {"maior": "#F8AFA6"}, "ovelha": {"maior": "#F5F3EE", "resto": "#495057"},
    "cabra": {"maior": "#EDE6DB", "resto": "#6C757D"}, "cavalo": {"maior": "#9C6644", "resto": "#4A2C1A"},
    "leao": {"maior": "#E9A23B", "segundo": "#B5651D"}, "tigre_dentes_de_sabre": {"maior": "#E9A23B", "resto": BRANCO},
    "girafa": {"maior": "#F4C430", "resto": "#9C6644"}, "zebra": {"maior": BRANCO, "resto": PRETO}, "elefante": {"maior": "#A3A9B5"},
    "hipopotamo": {"maior": "#9D8EB5"}, "rinoceronte": {"maior": "#A3A9B5"}, "macaco": {"maior": "#9C6644", "resto": "#E6CCB2"},
    "gorila": {"maior": "#495057", "resto": "#868E96"}, "urso": {"maior": "#8B5A2B"}, "urso_polar": {"maior": "#F8F9FA"},
    "ursinho": {"maior": "#C68B59"}, "raposa": {"maior": LARANJA, "resto": BRANCO}, "lobo": {"maior": "#8D99AE", "resto": BRANCO},
    "lobo_guara": {"maior": "#D9772B", "baixo>0.7": PRETO}, "esquilo": {"maior": "#B5651D"}, "castor": {"maior": "#8B5A2B"},
    "cervo": {"maior": "#B5835A"}, "ourico": {"maior": "#8B5A2B", "resto": "#E6CCB2"}, "tatu": {"maior": "#A68A64"},
    "gamba": {"maior": PRETO, "resto": BRANCO}, "morcego": {"maior": "#5A4E6B"}, "sapo": {"maior": VERDE}, "lagarto": {"maior": "#80B918"},
    "cobra": {"maior": "#70A82B"}, "cobra_naja": {"maior": "#B08968"}, "tartaruga": {"maior": "#6A994E", "resto": "#A7C957"},
    "tartaruga_marinha": {"maior": "#6A994E", "resto": "#A7C957"}, "crocodilo": {"maior": "#4F772D"},
    "peixe": {"maior": "#4EA8DE", "resto": AMARELO}, "peixe_palhaco": {"maior": "#F77F00", "dentro": BRANCO, "resto": "#F77F00"},
    "tubarao": {"maior": "#8D99AE", "resto": BRANCO}, "baleia": {"maior": "#457B9D", "resto": "#A8DADC"}, "golfinho": {"maior": "#8ECAE6"},
    "polvo": {"maior": "#E5989B"}, "caranguejo": {"maior": "#E63946"}, "estrela_do_mar": {"maior": "#F4A261"},
    "agua_viva": {"maior": "#CDB4DB", "resto": "#FFC8DD"}, "cavalo_marinho": {"maior": "#F4A261"}, "foca": {"maior": "#8D99AE"},
    # dinossauros
    "tiranossauro": {"maior": "#6A994E"}, "brontossauro": {"maior": "#8AB17D"}, "brontossauro_comendo_folhas": {"maior": "#8AB17D", "resto": VERDE},
    "estegossauro": {"maior": "#88A0A8", "resto": "#E76F51"}, "velociraptor": {"maior": "#B08968"}, "pterodactilo": {"maior": "#E9C46A"},
    "anquilossauro": {"maior": "#A68A64"}, "espinossauro": {"maior": "#588157", "resto": "#E76F51"}, "parassaurolofo": {"maior": "#5E9C76"},
    "mamute": {"maior": "#8B5A2B", "resto": BRANCO}, "compsognato": {"maior": "#90BE6D"},
    # corpo humano e ciência
    "celula": {"maior": "#EBDDFB", "segundo": "#EBDDFB", "resto": "#B388EB"}, "bacteria": {"maior": "#90BE6D", "resto": "#43AA8B"},
    "virus": {"maior": "#F28482", "resto": "#84A59D"}, "dna": {"maior": AZUL, "resto": ROSA}, "cerebro": {"maior": "#F7A8B8"},
    "coracao_orgao": {"maior": "#D62828", "cima<0.3": "#3A86FF"}, "pulmao": {"maior": "#F4978E"}, "estomago": {"maior": "#F4A6A6"},
    "osso": {"maior": "#F8F4E3"}, "esqueleto": {"maior": "#F8F4E3"}, "dente": {"maior": BRANCO}, "olho": {"maior": BRANCO, "segundo": "#4EA8DE", "resto": PRETO},
    "mao": {"maior": PELE}, "pe": {"maior": PELE}, "nariz": {"maior": PELE}, "orelha": {"maior": PELE},
    "microscopio": {"maior": "#ADB5BD", "resto": "#495057"}, "lupa": {"maior": AZUL_CLARO, "resto": "#6F4E37"}, "ima": {"maior": VERMELHO, "resto": "#ADB5BD"},
    "frasco": {"maior": "#90E0EF", "resto": BRANCO}, "termometro": {"maior": BRANCO, "baixo>0.75": VERMELHO}, "remedio": {"maior": "#E5989B", "resto": BRANCO},
    "seringa": {"maior": "#E0F4FF", "resto": "#ADB5BD"}, "curativo": {"maior": "#F2C9A0"}, "sabonete": {"maior": "#BDE0FE"},
    # espaço
    "planeta_terra": {"maior": "#4EA8DE", "resto": VERDE}, "globo": {"maior": "#4EA8DE", "resto": VERDE}, "marte": {"maior": "#C1440E"},
    "saturno": {"maior": "#E9C46A", "resto": "#C9A36B"}, "foguete": {"maior": BRANCO, "resto": VERMELHO, "baixo>0.8": LARANJA},
    "satelite": {"maior": "#ADB5BD", "resto": AZUL}, "estacao_espacial": {"maior": "#ADB5BD", "resto": AZUL}, "buraco_negro": {"maior": PRETO, "resto": ROXO},
    "telescopio": {"maior": "#495057"}, "ovni": {"maior": "#ADB5BD", "resto": "#90E0EF"}, "capacete_astronauta": {"maior": BRANCO, "resto": "#90E0EF"},
    # casa, cidade, objetos
    "casa": {"maior": "#F4D9A6", "cima<0.35": "#C8553D", "baixo>0.86": VERDE, "baixo>0.7": MARROM, "resto": AZUL_CLARO},
    "escola_predio": {"maior": "#F4A261", "cima<0.25": "#C8553D", "resto": AZUL_CLARO}, "predio": {"maior": "#ADB5BD", "resto": AZUL_CLARO},
    "hospital": {"maior": BRANCO, "resto": VERMELHO}, "castelo": {"maior": "#CDB89A", "resto": "#C8553D"}, "templo": {"maior": "#E9DCC9"},
    "piramide": {"maior": "#E9C46A"}, "fabrica": {"maior": "#A68A64", "resto": "#6C757D"}, "loja": {"maior": "#F4D9A6", "resto": VERMELHO},
    "farol": {"maior": BRANCO, "resto": VERMELHO}, "ponte": {"maior": "#C68B59"}, "moinho_vento": {"maior": "#E9DCC9", "resto": "#8B5A2B"},
    "painel_solar": {"maior": "#1D3557", "resto": "#ADB5BD"}, "porta": {"maior": MARROM}, "janela": {"maior": AZUL_CLARO, "resto": BRANCO},
    "escada": {"maior": "#C68B59"}, "cerca": {"maior": "#C68B59"}, "mesa": {"maior": "#C68B59"}, "cadeira": {"maior": "#C68B59"},
    "cama": {"maior": "#BDE0FE", "resto": "#C68B59"}, "sofa": {"maior": "#E76F51"}, "geladeira": {"maior": "#E9ECEF"}, "fogao": {"maior": "#E9ECEF", "resto": "#495057"},
    "livro": {"maior": "#3A86FF", "resto": BRANCO}, "caderno": {"maior": "#FF6B6B", "resto": BRANCO}, "lapis": {"maior": AMARELO, "cima<0.2": ROSA, "baixo>0.85": "#F2C9A0"},
    "lapis_de_cor": {"maior": AZUL}, "regua": {"maior": "#FFE066"}, "borracha": {"maior": ROSA}, "apontador": {"maior": AZUL},
    "mochila": {"maior": "#3A86FF", "resto": "#FFD166"}, "lousa": {"maior": "#2D6A4F", "resto": "#8B5A2B"}, "relogio": {"maior": BRANCO, "resto": VERMELHO},
    "lampada": {"maior": AMARELO, "baixo>0.7": "#ADB5BD"}, "ampulheta": {"maior": "#F4D35E", "resto": "#8B5A2B"}, "bussola": {"maior": BRANCO, "resto": VERMELHO},
    "mapa": {"maior": "#F4E3B5", "resto": VERDE}, "mapa_brasil": {"maior": VERDE}, "mapa_america_do_norte": {"maior": VERDE},
    "dinheiro": {"maior": "#95D5B2"}, "moedas": {"maior": OURO}, "medalha": {"maior": OURO, "resto": AZUL}, "trofeu": {"maior": OURO},
    "coroa": {"maior": OURO, "resto": VERMELHO}, "presente": {"maior": VERMELHO, "resto": AMARELO}, "balao_festa": {"maior": VERMELHO},
    "guarda_chuva": {"maior": VERMELHO, "baixo>0.6": "#495057"}, "chave": {"maior": OURO}, "cadeado": {"maior": OURO, "resto": "#ADB5BD"},
    "martelo": {"maior": "#ADB5BD", "baixo>0.5": "#C68B59"}, "pa": {"maior": "#ADB5BD", "resto": "#C68B59"}, "regador": {"maior": "#90BE6D"},
    "balde": {"maior": AZUL}, "vassoura": {"maior": "#E9C46A", "resto": "#C68B59"}, "panela": {"maior": "#ADB5BD"}, "xicara": {"maior": BRANCO},
    "copo": {"maior": "#CDEBFA"}, "prato": {"maior": BRANCO}, "garfo": {"maior": "#ADB5BD"}, "colher": {"maior": "#ADB5BD"},
    "tesoura": {"maior": "#ADB5BD", "resto": VERMELHO}, "cola": {"maior": BRANCO, "resto": LARANJA}, "computador": {"maior": "#495057", "resto": "#90E0EF"},
    "celular": {"maior": "#343A40", "resto": "#90E0EF"}, "tv": {"maior": "#343A40", "resto": "#90E0EF"}, "radio": {"maior": "#E76F51"}, "camera": {"maior": "#343A40"},
    "robo": {"maior": "#ADB5BD", "resto": AZUL}, "bateria": {"maior": "#343A40", "cima<0.25": "#F4A261"}, "tomada": {"maior": BRANCO},
    "engrenagem": {"maior": "#ADB5BD"}, "lanterna": {"maior": "#E63946", "resto": AMARELO}, "semaforo": {"maior": "#343A40", "resto": "#90BE6D"},
    "poste_luz": {"maior": "#495057", "resto": AMARELO}, "placa": {"maior": AMARELO, "baixo>0.6": "#ADB5BD"}, "seta": {"maior": LARANJA},
    "interrogacao": {"maior": AZUL}, "nota_musical": {"maior": PRETO}, "violao": {"maior": "#C68B59", "resto": "#6F4E37"}, "piano": {"maior": PRETO, "resto": BRANCO},
    "tambor": {"maior": VERMELHO, "resto": BRANCO}, "flauta": {"maior": "#C68B59"}, "bola": {"maior": VERMELHO, "resto": AMARELO},
    "bola_futebol": {"maior": BRANCO, "resto": PRETO}, "pipa": {"maior": VERMELHO, "resto": AMARELO}, "blocos": {"maior": VERMELHO, "resto": AZUL},
    "quebra_cabeca": {"maior": "#90BE6D"}, "pergaminho": {"maior": "#F1E3C8"}, "bau_tesouro": {"maior": "#8B5A2B", "resto": OURO},
    # transportes
    "carro": {"maior": VERMELHO, "resto": "#343A40"}, "onibus": {"maior": AMARELO, "resto": AZUL_CLARO}, "caminhao": {"maior": AZUL, "resto": "#343A40"},
    "caminhao_bombeiro": {"maior": VERMELHO, "resto": "#343A40"}, "ambulancia": {"maior": BRANCO, "resto": VERMELHO}, "trem": {"maior": VERMELHO, "resto": "#343A40"},
    "aviao": {"maior": BRANCO, "resto": AZUL}, "helicoptero": {"maior": AMARELO, "resto": "#343A40"}, "barco": {"maior": "#C68B59", "cima<0.4": BRANCO},
    "navio": {"maior": BRANCO, "baixo>0.6": "#1D3557"}, "bicicleta": {"maior": AZUL}, "moto": {"maior": VERMELHO}, "trator": {"maior": VERDE, "resto": "#343A40"},
    "patinete": {"maior": AZUL}, "skate": {"maior": LARANJA},
}


def cores_das_partes(nome: str, partes: list, caixa: tuple, padrao: dict) -> list[str]:
    """Uma cor para cada área do desenho. padrao: cores da matéria ({"base", "dentro", "branco"}) para desenho sem paleta."""
    pal = PALETAS.get(nome)
    if not pal:
        return [padrao.get(pa.get("papel"), padrao["base"]) for pa in partes]
    x0, y0, x1, y1 = caixa
    altura = max(1e-6, y1 - y0)
    ordem = sorted(range(len(partes)), key=lambda i: -partes[i].get("area", 0))
    rank = {i: k for k, i in enumerate(ordem)}
    regras_pos = [(k, float(k[k.index("<") + 1:] if "<" in k else k[k.index(">") + 1:])) for k in pal if k[:4] in ("cima", "baix")]
    saida = []
    for i, pa in enumerate(partes):
        if pa.get("papel") == "branco":
            saida.append(BRANCO)
            continue
        rel_y = ((pa.get("centro") or [0, (y0 + y1) / 2])[1] - y0) / altura
        if rank[i] == 0 and "maior" in pal:
            cor = pal["maior"]
        elif rank[i] == 1 and "segundo" in pal:
            cor = pal["segundo"]
        else:
            cor = next((pal[k] for k, lim in regras_pos
                        if (k.startswith("cima") and rel_y < lim) or (k.startswith("baix") and rel_y > lim)), None)
            if cor is None and pa.get("papel") == "dentro" and "dentro" in pal:
                cor = pal["dentro"]
            if cor is None:
                cor = pal.get("resto", pal.get("maior", padrao["base"]))
        saida.append(cor)
    return saida
