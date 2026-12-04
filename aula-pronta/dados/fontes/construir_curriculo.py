"""
Monta dados/curriculo.json com TODAS as habilidades da BNCC (Educação Infantil + Ensino Fundamental).

Origem: dados/fontes/bncc_habilidades.json, extraído do PDF oficial
(basenacionalcomum.mec.gov.br/images/BNCC_EI_EF_110518_versaofinal_site.pdf, 600 páginas, 1.397 códigos)
por extrair_bncc_pdf.py (precisa do PyMuPDF só para extrair; para montar, basta Python puro).

Uso:  python3 dados/fontes/construir_curriculo.py
O script mantém as outras chaves do curriculo.json (segmentos, temas, necessidades...) e só reescreve
"habilidades", "componentes" e "destaques".
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PASTA = Path(__file__).resolve().parent
CURRICULO = PASTA.parent / "curriculo.json"

COMP_EF = {"LP": "Língua Portuguesa", "MA": "Matemática", "CI": "Ciências", "HI": "História", "GE": "Geografia",
           "AR": "Arte", "EF": "Educação Física", "LI": "Língua Inglesa", "ER": "Ensino Religioso"}
COMP_EI = {"EO": "O eu, o outro e o nós", "CG": "Corpo, gestos e movimentos", "TS": "Traços, sons, cores e formas",
           "EF": "Escuta, fala, pensamento e imaginação", "ET": "Espaços, tempos, quantidades, relações e transformações"}
# faixas da BNCC na EI -> turmas da rede municipal de SP
# EI01 bebês (0 a 1a6m), EI02 crianças bem pequenas (1a7m a 3a11m), EI03 crianças pequenas (4 a 5a11m)
ANOS_EI = {"01": ["Berçário"], "02": ["Berçário", "Mini grupo"], "03": ["Infantil I", "Infantil II"]}
FAIXAS_EF = {"12": "12", "15": "12345", "35": "345", "67": "67", "69": "6789", "89": "89"}

# correções de hifenização que vieram da quebra de linha do PDF
CORRECOES = {"gráfico- visuais": "gráfico-visuais", "gráfico- espacial": "gráfico-espacial", "matérias- primas": "matérias-primas"}

# ---------------------------------------------------------------- destaques: relações étnico-raciais
RX_INDIGENA = re.compile(r"ind[íi]gen|povos origin[áa]rios|origin[áa]rios", re.I)
RX_AFRO = re.compile(r"[áa]fric|afro|\bnegr[oa]s\b|popula[çc][ãa]o negra|quilomb|escraviz|escravid|escravis|racis|[ée]tnico|racia", re.I)
# o texto bate na busca mas o assunto não é a questão étnico-racial
FORA = {"EF07CI16", "EF05GE10", "EF08GE09", "EF08GE13", "EF08GE15", "EF09LI17", "EF06HI17"}
# habilidades sobre diversidade, identidade e combate ao preconceito que são a porta de entrada do tema
DIVERSIDADE = {"EI02EO05", "EI03EO05", "EI03EO06", "EF01ER03", "EF01ER04", "EF05HI04", "EF05HI07", "EF09HI08", "EF09HI36",
               "EF69LP44", "EF15LP15", "EF35LP11", "EF69LP55", "EF03HI04", "EF03HI06", "EF08HI11", "EF05ER04", "EF02ER05",
               "EF03ER05", "EF15AR24"}

DESTAQUES = {
    "afro": {"nome": "História e cultura africana e afro-brasileira", "icone": "✊🏾", "lei": "Lei 10.639/2003",
             "descricao": "Habilidades que tratam da África, da diáspora, da população negra, dos quilombos e do combate ao racismo."},
    "indigena": {"nome": "Povos indígenas", "icone": "🪶", "lei": "Lei 11.645/2008",
                 "descricao": "Habilidades que tratam dos povos indígenas e originários: territórios, saberes, culturas, línguas e direitos."},
    "diversidade": {"nome": "Diversidade e identidade", "icone": "🌈", "lei": "Diretrizes Curriculares Nacionais para a Educação das Relações Étnico-Raciais (2004)",
                    "descricao": "Habilidades sobre identidade, respeito às diferenças e combate ao preconceito: a porta de entrada do tema em qualquer ano."},
}


def anos_de(codigo: str) -> list:
    seg, faixa = codigo[:2], codigo[2:4]
    if seg == "EI":
        return ANOS_EI[faixa]
    digitos = FAIXAS_EF.get(faixa, faixa[1] if faixa[0] == "0" else faixa)
    return [f"{d}º ano" for d in digitos]


def destaques_de(codigo: str, texto: str) -> list:
    if codigo in FORA:
        return []
    d = []
    if RX_AFRO.search(texto):
        d.append("afro")
    if RX_INDIGENA.search(texto):
        d.append("indigena")
    if not d and codigo in DIVERSIDADE:
        d.append("diversidade")
    return d


def main() -> None:
    brutas = json.loads((PASTA / "bncc_habilidades.json").read_text(encoding="utf-8"))
    cur = json.loads(CURRICULO.read_text(encoding="utf-8"))
    habs = []
    for codigo in sorted(brutas, key=lambda c: (c[:2] != "EI", c[4:6], c[2:4], c)):
        texto = brutas[codigo]
        for errado, certo in CORRECOES.items():
            texto = texto.replace(errado, certo)
        sigla = codigo[4:6]
        if codigo.startswith("EI"):
            seg, comp = "EI", COMP_EI[sigla]
        else:
            anos = anos_de(codigo)
            seg, comp = ("AI" if int(anos[0][0]) <= 5 else "AF"), COMP_EF[sigla]
        h = {"codigo": codigo, "seg": seg, "comp": comp, "anos": anos_de(codigo), "texto": texto}
        dest = destaques_de(codigo, texto)
        if dest:
            h["destaques"] = dest
        habs.append(h)
    cur["habilidades"] = habs
    cur["destaques"] = DESTAQUES
    for seg in ("AI", "AF"):
        if "Ensino Religioso" not in cur["componentes"][seg]:
            cur["componentes"][seg].append("Ensino Religioso")
    cur["aviso"] = ("Todas as 1.397 habilidades e objetivos de aprendizagem da BNCC (Educação Infantil e Ensino Fundamental), "
                    "transcritos do documento oficial (basenacionalcomum.mec.gov.br). Os objetivos do Currículo da Cidade de São Paulo "
                    "têm numeração própria: confira o caderno do seu componente no portal da SME-SP antes de registrar no diário.")
    CURRICULO.write_text(json.dumps(cur, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    contagem = {k: sum(k in h.get("destaques", []) for h in habs) for k in DESTAQUES}
    print(f"{len(habs)} habilidades gravadas em {CURRICULO.name}; destaques: {contagem}")


if __name__ == "__main__":
    main()
