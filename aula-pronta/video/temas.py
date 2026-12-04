"""Identidade visual das videoaulas: um tema para cada matéria, um jeito para o Fund 1 e outro para o Fund 2.

Fund 1 (1º ao 5º ano, e Educação Infantil): cores vivas, cantos bem arredondados, letra Nunito (redonda, amigável).
Fund 2 (6º ao 9º ano): linha editorial (documentário): fundo escuro com luz na cor da matéria, painéis escuros,
cantos retos, rótulos em maiúsculas, número da cena, letra Lexend (feita para leitura fácil). Ver layout._css_fund2.
Legendas sempre em Atkinson Hyperlegible (criada para pessoas com baixa visão), em faixa de alto contraste.

Cada tema tem: c1 e c2 (o degradê do fundo), acento (destaques, números, botões) e o nome da matéria curto.
O fundo nunca é chapado: degradê + duas luzes suaves + um padrão quase transparente (quadradinhos no Fund 1,
linhas finas no Fund 2). O conteúdo fica num quadro claro, onde aparecem as imagens.
"""
from __future__ import annotations

# ---------------------------------------------------------------- tela e áreas (1920 x 1080)
LARGURA, ALTURA = 1920, 1080

# Janela de Libras: à direita, altura inteira, 1/3 da largura.
# A ABNT NBR 15290 pede janela com pelo menos metade da altura e um quarto da largura da tela: esta passa com folga.
ZONA_LIBRAS = {"x": 1260, "y": 0, "w": 660, "h": 1080}

# onde vai o conteúdo em cada formato
AREAS = {
    "libras": {"x": 80, "w": 1140},   # deixa a faixa direita livre para o intérprete (agora ou depois)
    "cheio": {"x": 140, "w": 1640},   # sem intérprete: o quadro ocupa a tela
}

FONTES = {
    "AI": {"titulo": "Nunito", "peso_titulo": 900, "texto": "Nunito", "raio": 34, "borda": 10, "padrao": "quadradinhos"},
    "AF": {"titulo": "Lexend", "peso_titulo": 700, "texto": "Lexend", "raio": 16, "borda": 4, "padrao": "linhas"},
}

# ---------------------------------------------------------------- cores por matéria
TEMAS = {
    "AI": {
        "Língua Portuguesa": {"c1": "#5B3CC4", "c2": "#8E6CF0", "acento": "#FFD166", "curto": "Português", "icone": "📖"},
        "Matemática": {"c1": "#1F5FD1", "c2": "#43A0F5", "acento": "#FFA62B", "curto": "Matemática", "icone": "➗"},
        "Ciências": {"c1": "#0B7660", "c2": "#2FB892", "acento": "#FFE066", "curto": "Ciências", "icone": "🔬"},
        "História": {"c1": "#B9472F", "c2": "#E5865A", "acento": "#FFE0A3", "curto": "História", "icone": "🏺"},
        "Geografia": {"c1": "#0F6D88", "c2": "#3AB4C0", "acento": "#FFC845", "curto": "Geografia", "icone": "🗺️"},
        "Arte": {"c1": "#B32A80", "c2": "#EC6BA6", "acento": "#FFD23F", "curto": "Arte", "icone": "🎨"},
        "Educação Física": {"c1": "#B84A12", "c2": "#F0962F", "acento": "#FFF3B0", "curto": "Ed. Física", "icone": "⚽"},
        "Língua Inglesa": {"c1": "#C53B4C", "c2": "#F07167", "acento": "#FFE066", "curto": "Inglês", "icone": "💬"},
        "Ensino Religioso": {"c1": "#4F55C0", "c2": "#8A8DEB", "acento": "#FFD6A5", "curto": "Ens. Religioso", "icone": "🕊️"},
    },
    "AF": {
        "Língua Portuguesa": {"c1": "#2D1F73", "c2": "#4E3BB0", "acento": "#F4C95D", "curto": "Língua Portuguesa", "icone": "📖"},
        "Matemática": {"c1": "#0F2E52", "c2": "#1D5A92", "acento": "#F28F3B", "curto": "Matemática", "icone": "➗"},
        "Ciências": {"c1": "#0A4F41", "c2": "#14806A", "acento": "#E9D758", "curto": "Ciências", "icone": "🔬"},
        "História": {"c1": "#5A2416", "c2": "#934126", "acento": "#F2C14E", "curto": "História", "icone": "🏺"},
        "Geografia": {"c1": "#0B4250", "c2": "#177585", "acento": "#F4B942", "curto": "Geografia", "icone": "🗺️"},
        "Arte": {"c1": "#4F1640", "c2": "#8C2A6C", "acento": "#FFB703", "curto": "Arte", "icone": "🎨"},
        "Educação Física": {"c1": "#7A3210", "c2": "#B8531A", "acento": "#8ECAE6", "curto": "Educação Física", "icone": "⚽"},
        "Língua Inglesa": {"c1": "#6A1A26", "c2": "#A6323F", "acento": "#F6D365", "curto": "Língua Inglesa", "icone": "💬"},
        "Ensino Religioso": {"c1": "#262864", "c2": "#43459E", "acento": "#FFD6A5", "curto": "Ensino Religioso", "icone": "🕊️"},
    },
}
# Educação Infantil usa o jeito do Fund 1, com a cor do campo de experiência mais próximo
EI = {"O eu, o outro e o nós": "Ensino Religioso", "Corpo, gestos e movimentos": "Educação Física",
      "Traços, sons, cores e formas": "Arte", "Escuta, fala, pensamento e imaginação": "Língua Portuguesa",
      "Espaços, tempos, quantidades, relações e transformações": "Matemática"}

VOZES = {"AI": {"voz": "pt-BR-FranciscaNeural", "ritmo": "-8%"}, "AF": {"voz": "pt-BR-AntonioNeural", "ritmo": "+0%"}}


def segmento_de(ano: str, seg: str = "") -> str:
    """'4º ano' -> AI; '8º ano' -> AF; EI e anos de 1 a 5 usam o visual do Fund 1."""
    if seg in ("AI", "AF"):
        return seg
    if seg == "EI":
        return "AI"
    n = "".join(c for c in ano if c.isdigit())
    return "AF" if n and int(n) >= 6 else "AI"


def tema(seg: str, comp: str, ano: str = "") -> dict:
    s = segmento_de(ano, seg)
    nome = EI.get(comp, comp)
    base = TEMAS[s].get(nome) or TEMAS[s]["Língua Portuguesa"]
    curto = base["curto"] if comp not in EI else comp
    return {**base, **FONTES[s], "seg": s, "comp": comp, "curto": curto, **VOZES[s]}


def _lum(hexcor: str) -> float:
    r, g, b = (int(hexcor[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contraste(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


if __name__ == "__main__":
    # confere o contraste do texto branco sobre a cor mais clara do fundo (títulos grandes pedem 3:1)
    for s, ts in TEMAS.items():
        for comp, t in ts.items():
            print(f"{s} {comp:18} branco/c2 {contraste('#FFFFFF', t['c2']):4.1f}  branco/c1 {contraste('#FFFFFF', t['c1']):4.1f}")
