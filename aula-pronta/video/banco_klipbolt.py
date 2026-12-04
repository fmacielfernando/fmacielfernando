"""Acervo de desenhos do KlipBolt, usado pelas videoaulas (só leitura: nada é alterado nem copiado para o repositório).

Três coleções, todas indexadas por nome em português:
  biblioteca_v3     desenhos em traços vetoriais (polilinhas + áreas para pintar): desenhados ao vivo no vídeo
  biblioteca_auto   ícones em traços (Iconify, licenças MIT/Apache/ISC; os de outra licença ficam de fora) + próprios
  biblioteca_figuras figuras recortadas (PNG com transparência, etiquetadas): aparecem com animação

Onde fica: variável KLIPBOLT_BIBLIOTECA ou ~/projetos/klipbolt/runtime/prototipo-boneco.
Sem a pasta, o banco fica vazio e o motor segue com Commons e desenhos de matemática.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import cores

PASTA = Path(os.environ.get("KLIPBOLT_BIBLIOTECA") or Path.home() / "projetos/klipbolt/runtime/prototipo-boneco")
LICENCAS_AUTO = {"MIT", "Apache-2.0", "ISC", "própria"}
# palavras que descrevem o estilo, não o objeto ("gato desenhado" -> "gato")
RUIDO = {"desenhado", "desenhada", "animado", "animada", "sorridente", "feliz", "fofo", "fofa", "simples", "estilizado",
         "estilizada", "grafico", "gráfico", "pictograma", "orgao", "órgão", "de", "do", "da", "dos", "das", "com", "e", "o", "a", "um", "uma"}


def normal(t: str) -> str:
    t = unicodedata.normalize("NFD", str(t).lower())
    return re.sub(r"[^a-z0-9 ]+", " ", "".join(c for c in t if unicodedata.category(c) != "Mn")).strip()


def _singular(w: str) -> str:
    for suf, rep in (("oes", "ao"), ("aes", "ao"), ("ais", "al"), ("eis", "el"), ("res", "r"), ("zes", "z"), ("ns", "m"), ("s", "")):
        if len(w) > 3 and w.endswith(suf):
            return w[: -len(suf)] + rep
    return w


COMPOSTAS = {"arco iris": "arco-íris", "beija flor": "beija-flor", "guarda chuva": "guarda-chuva", "guarda sol": "guarda-sol",
             "bem te vi": "bem-te-vi", "louva a deus": "louva-a-deus", "couve flor": "couve-flor", "girassol": "girassol",
             "peixe boi": "peixe-boi", "tamandua bandeira": "tamanduá-bandeira", "lobo guara": "lobo-guará",
             "mico leao": "mico-leão", "cavalo marinho": "cavalo-marinho", "estrela do mar": "estrela-do-mar",
             "agua viva": "água-viva", "pica pau": "pica-pau", "bicho preguica": "bicho-preguiça"}


def chave(t: str) -> str:
    """'Nuvens de chuva' -> 'nuvem chuva' (sem acento, no singular, sem palavras de estilo)."""
    return " ".join(_singular(w) for w in normal(t).replace("_", " ").split() if w not in RUIDO)


@lru_cache(maxsize=1)
def catalogo() -> list[dict]:
    itens: list[dict] = []
    if not PASTA.is_dir():
        return itens
    for f in sorted((PASTA / "biblioteca_v3").glob("*.json")):
        if f.name.startswith("_"):
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("tracos"):
            itens.append({"id": "v3:" + f.stem, "nome": d.get("nome", f.stem).replace("_", " "), "tipo": "tracos",
                          "arquivo": str(f), "credito": ""})
    for f in sorted((PASTA / "biblioteca_auto").glob("*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("tracos") and d.get("licenca") in LICENCAS_AUTO:
            cred = "" if d.get("licenca") == "própria" else f"Ícone “{d.get('icone', '')}” (Iconify), licença {d['licenca']}. {d.get('url', '')}"
            itens.append({"id": "auto:" + f.stem, "nome": d.get("nome", f.stem).replace("_", " "), "tipo": "tracos",
                          "arquivo": str(f), "credito": cred, "busca": d.get("busca", "")})
    for ix in sorted((PASTA / "biblioteca_figuras").glob("**/index.json")):
        try:
            d = json.loads(ix.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for p in d.get("pecas", []):
            if p.get("tipo", d.get("tipo")) != "objetos" or p.get("status") == "rejected" or not p.get("nome"):
                continue
            arq = ix.parent / p.get("arquivo", "")
            if arq.is_file():
                itens.append({"id": f"fig:{ix.parent.name}/{p['arquivo']}", "nome": p["nome"], "tipo": "figura", "arquivo": str(arq),
                              "credito": "", "tags": p.get("tags") or [], "tema": ix.parent.name})
    for it in itens:
        it["chave"] = chave(it["nome"])
        it["tags_chave"] = [chave(x) for x in it.get("tags", []) if x]
    return [it for it in itens if it["chave"]]


def disponivel() -> bool:
    return bool(catalogo())


def _ordem(it: dict) -> int:  # traços vetoriais primeiro (são desenhados ao vivo), depois ícones, depois figuras
    return {"v3": 0, "auto": 1, "fig": 2}[it["id"].split(":")[0]]


def citados(texto: str, limite: int = 4) -> list[dict]:
    """Desenhos cujo nome aparece no texto da fala (frase inteira do nome, no singular). Os nomes mais longos ganham:
    'estrela do mar' vence 'estrela'."""
    alvo = " " + chave(texto) + " "
    achados, usados = [], set()
    # só desenhos e figuras: os ícones (Iconify) entram quando o professor escolhe, porque nomes soltos como
    # "objeto" ou "forma" trazem ícones abstratos
    for it in sorted((i for i in catalogo() if not i["id"].startswith("auto:")), key=lambda i: (-len(i["chave"]), _ordem(i))):
        k = it["chave"]
        if k in usados or f" {k} " not in alvo:
            continue
        if any(k in u for u in usados):  # já veio um nome maior que contém este
            continue
        usados.add(k)
        achados.append(it)
        if len(achados) >= limite:
            break
    # mantém a ordem em que aparecem na fala
    return sorted(achados, key=lambda i: alvo.find(f" {i['chave']} "))


def buscar(termo: str, n: int = 12) -> list[dict]:
    """Para a tela do professor: nome igual, depois nome que contém o termo, depois etiquetas."""
    k = chave(termo)
    if not k:
        return []
    def nota(it):
        if it["chave"] == k:
            return 0
        if f" {k} " in f" {it['chave']} ":
            return 1
        if any(f" {k} " in f" {t} " for t in it["tags_chave"]):
            return 2
        return 9
    r = sorted((it for it in catalogo() if nota(it) < 9), key=lambda it: (nota(it), _ordem(it), len(it["chave"])))
    return r[:n]


def por_id(ident: str) -> dict | None:
    return next((it for it in catalogo() if it["id"] == ident), None)


# ------------------------------------------------------------------ desenho em SVG
def _tamanho_png(arq: str) -> tuple[int, int]:
    """Largura e altura lidas do cabeçalho do PNG (sem precisar de biblioteca de imagens)."""
    try:
        with open(arq, "rb") as f:
            cab = f.read(24)
        if cab[:8] == b"\x89PNG\r\n\x1a\n":
            return int.from_bytes(cab[16:20], "big"), int.from_bytes(cab[20:24], "big")
    except OSError:
        pass
    return 400, 400


@lru_cache(maxsize=1)
def _acentos() -> dict:
    """'vulcao' -> 'vulcão': vocabulário tirado do currículo do app e dos nomes acentuados do acervo."""
    mapa: dict = {}
    fontes = [it["nome"] for it in catalogo()]
    cur = Path(__file__).resolve().parent.parent / "dados" / "curriculo.json"
    try:
        fontes.append(cur.read_text(encoding="utf-8"))
    except OSError:
        pass
    for texto in fontes:
        for w in re.findall(r"[A-Za-zÀ-ÿ]+", texto):
            wl = w.lower()
            if wl != normal(wl):  # só guarda as que têm acento
                mapa.setdefault(normal(wl), wl)
    return mapa


def rotulo(it: dict, texto: str = "") -> str:
    """Nome para escrever na lousa: as palavras como foram ditas na fala ('nuvens de chuva'); sem fala, o nome acentuado."""
    palavras = re.findall(r"[A-Za-zÀ-ÿ0-9]+", texto)
    toks = [(w, None if normal(w) in RUIDO else _singular(normal(w))) for w in palavras]
    alvo = it["chave"].split()
    chaves = [(i, k) for i, (w, k) in enumerate(toks) if k]
    for j in range(len(chaves) - len(alvo) + 1):
        if [k for _, k in chaves[j:j + len(alvo)]] == alvo:
            a, b = chaves[j][0], chaves[j + len(alvo) - 1][0]
            r = " ".join(w if w.isupper() and len(w) > 1 else w.lower() for w, _ in toks[a:b + 1])
            return r[:1].upper() + r[1:]
    nome = " ".join(w for w in it["nome"].replace("_", " ").split(",")[0].split() if normal(w) not in RUIDO) or it["nome"]
    r = " ".join(_acentos().get(normal(w), w.lower()) for w in nome.split())
    r = COMPOSTAS.get(normal(r), r)
    return r[:1].upper() + r[1:]


def _pontos(pl) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in pl)


def svg_item(it: dict, t: dict, novo: bool = True) -> tuple[str, tuple[float, float, float, float]]:
    """Grupo SVG do item, nas coordenadas próprias dele, e a caixa (x0, y0, x1, y1)."""
    if it["tipo"] == "figura":
        w, h = _tamanho_png(it["arquivo"])
        uri = Path(it["arquivo"]).resolve().as_uri()
        return f'<image href="{uri}" x="0" y="0" width="{w}" height="{h}" preserveAspectRatio="xMidYMid meet"/>', (0, 0, w, h)
    d = json.loads(Path(it["arquivo"]).read_text(encoding="utf-8"))
    pts = [p for tr in d["tracos"] for p in tr]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    caixa = (min(xs), min(ys), max(xs), max(ys))
    claro = _mistura(t["c2"], "#FFFFFF", .62)
    padrao = {"base": claro, "dentro": _mistura(t["acento"], "#FFFFFF", .35), "branco": "#FFFFFF"}
    partes = sorted((pa for pa in d.get("partes", []) if len(pa.get("p", [])) > 2), key=lambda pa: -pa.get("area", 0))
    nome = Path(it["arquivo"]).stem if it["id"].startswith("v3:") else ""
    tintas = cores.cores_das_partes(nome, partes, caixa, padrao)  # gerente de cores: cada desenho com as cores de verdade
    pinta = "".join(f'<polygon data-pinta="1" points="{_pontos(pa["p"])}" fill="{cor}" stroke="none"/>' for pa, cor in zip(partes, tintas))
    tracos = "".join(f'<polyline points="{_pontos(tr)}" fill="none" stroke="#24242E" stroke-width="5" '
                     f'stroke-linecap="round" stroke-linejoin="round"/>'
                     for tr in d["tracos"] if len(tr) > 1)
    return pinta + tracos, caixa


def _mistura(a: str, b: str, k: float) -> str:
    ca, cb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * k):02X}" for x, y in zip(ca, cb))


def nomes_vetoriais() -> list[str]:
    """Nomes dos desenhos em traços (os que são desenhados ao vivo), para a IA escolher."""
    fora = {"seta", "interrogacao"}  # setas e sinais a lousa desenha sozinha (seta: true)
    return sorted({Path(it["arquivo"]).stem for it in catalogo() if it["id"].startswith("v3:")} - fora)


def resolver(nome: str) -> dict | None:
    """'tijolos' ou 'blocos' -> o desenho do acervo (nome exato primeiro)."""
    r = buscar(nome, 1)
    return r[0] if r else None


def lousa_svg(itens: list[dict], novos: set, t: dict, W: int = 1600, H: int = 840, vagas: int = 0, seta: bool = False) -> str:
    """Quadro com até 6 desenhos lado a lado, cada um com o nome embaixo. Os de `novos` são desenhados agora.
    vagas: quantos desenhos a cena terá no fim; os lugares ficam reservados e ninguém muda de posição."""
    n = max(1, len(itens), vagas)
    colunas = n if n <= 3 else (2 if n == 4 else 3)
    linhas = (n + colunas - 1) // colunas
    cw, ch = W / colunas, H / linhas
    corpo = ""
    for i, it in enumerate(itens):
        cx, cy = (i % colunas) * cw, (i // colunas) * ch
        rot_h = 84 if linhas == 1 else 74
        bw, bh = cw - (170 if seta else 60), ch - rot_h - 50
        g, (x0, y0, x1, y1) = svg_item(it, t)
        s = min(bw / max(1, x1 - x0), bh / max(1, y1 - y0))
        g = g.replace('stroke-width="5"', f'stroke-width="{6 / s:.2f}"')  # espessura igual em todos, seja qual for a escala
        tx = cx + (cw - (x1 - x0) * s) / 2 - x0 * s
        ty = cy + 25 + (bh - (y1 - y0) * s) / 2 - y0 * s
        nome = it.get("rotulo") or rotulo(it)
        tam = 60 if linhas == 1 else 54
        marca = ' data-novo="1"' if it["id"] in novos else ""
        flecha = ""
        if seta and i % colunas > 0:  # seta vinda do desenho anterior (partes -> todo, causa -> efeito)
            ya, xa, xb = cy + 25 + bh / 2, cx - 62, cx + 52
            flecha = (f'<path d="M{xa:.0f},{ya:.0f} L{xb:.0f},{ya:.0f} M{xb - 30:.0f},{ya - 26:.0f} L{xb:.0f},{ya:.0f} L{xb - 30:.0f},{ya + 26:.0f}" '
                      f'fill="none" stroke="{t["acento"] if t["acento"] != "#FFF3B0" else t["c1"]}" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>')
        corpo += (f'<g{marca}>{flecha}<g transform="translate({tx:.1f},{ty:.1f}) scale({s:.4f})">{g}</g>'
                  f'<text x="{cx + cw / 2:.1f}" y="{cy + ch - 24:.1f}" font-family="{t["titulo"]}, sans-serif" font-size="{tam}" '
                  f'font-weight="800" fill="{t["c1"]}" text-anchor="middle">{_esc(nome)}</text></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" data-lousa="1" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f'<rect width="{W}" height="{H}" fill="#FFFFFF"/>{corpo}</svg>')


def miniatura_svg(it: dict) -> str:
    """Prévia do desenho para a tela do professor (cores neutras, sem nome)."""
    neutro = {"c1": "#1F5FD1", "c2": "#43A0F5", "acento": "#FFA62B", "titulo": "Nunito"}
    g, (x0, y0, x1, y1) = svg_item(it, neutro)
    m = 0.08 * max(x1 - x0, y1 - y0)
    s = 160 / max(1, x1 - x0, y1 - y0)
    g = g.replace('stroke-width="5"', f'stroke-width="{3 / s:.2f}"')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0 - m:.1f} {y0 - m:.1f} {x1 - x0 + 2 * m:.1f} {y1 - y0 + 2 * m:.1f}" '
            f'width="200" height="200"><rect x="{x0 - m:.1f}" y="{y0 - m:.1f}" width="{x1 - x0 + 2 * m:.1f}" height="{y1 - y0 + 2 * m:.1f}" fill="#fff"/>{g}</svg>')


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


if __name__ == "__main__":
    import sys
    print(len(catalogo()), "desenhos no acervo")
    for frase in sys.argv[1:] or ["O sol aquece a água do mar e forma nuvens de chuva.", "A arara e o tucano vivem na floresta."]:
        print(frase, "->", [(rotulo(i, frase), i["id"]) for i in citados(frase)])
    print([rotulo(i) for i in (por_id("v3:vulcao"), por_id("v3:celula"), por_id("v3:abobora"), por_id("v3:arvore_torta_cerrado")) if i])
