"""Banco de imagens das videoaulas: Wikimedia Commons (licenças abertas, sem chave) + pasta própria.

Ordem de escolha para cada frase:
  1. "arquivo_local": imagem da pasta dados/imagens (o banco curado da Aula Pronta)
  2. "commons": nome exato de um arquivo do Commons ("File:...") — para fixar a imagem certa
  3. "busca": pesquisa no Commons (de preferência em inglês, que tem muito mais resultados)

Cada imagem vem com autor e licença; os créditos vão na legenda da imagem e na tela final.
Tudo fica em cache (video/cache/imagens), então a mesma aula não baixa nada de novo.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

PASTA = Path(__file__).resolve().parent
CACHE = PASTA / "cache" / "imagens"
BANCO_LOCAL = PASTA.parent / "dados" / "imagens"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "AulaPronta-video/0.1 (gerador de videoaulas educacionais)"}

LICENCAS_OK = re.compile(r"^(cc0|cc[- ]by(-sa)?([- ]\d\.\d)?|public domain|pd|domínio público|no restrictions)", re.I)
# o que nunca deve aparecer numa aula de criança (título, descrição ou categorias da imagem)
PROIBIDO = re.compile(r"\b(nude|nudity|naked|nu|nua|sex|sexual|erotic|porn|corpse|cadaver|cadáver|gore|dead body|"
                      r"execution|lynching|torture|blood|wound|autopsy|genital|breast)\b", re.I)


ESCANEADOS = re.compile(r"Internet Archive Book Images|Biodiversity Heritage Library|\(\d{4}\)\s*\(1\d{10}\)", re.I)


def _get(params: dict) -> dict:
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": 2})
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def _limpa(t: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", t or "")).strip()


def _info(paginas: list) -> list:
    saida = []
    for p in paginas:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = _limpa(meta.get("LicenseShortName", {}).get("value", ""))
        texto = " ".join([p.get("title", ""), _limpa(meta.get("ImageDescription", {}).get("value", "")),
                          _limpa(meta.get("Categories", {}).get("value", ""))])
        saida.append({
            "titulo": p.get("title", ""), "url": ii.get("thumburl") or ii.get("url"), "mime": ii.get("mime", ""),
            "largura": ii.get("width", 0), "altura": ii.get("height", 0),
            "autor": _limpa(meta.get("Artist", {}).get("value", "")) or "autor desconhecido",
            "licenca": lic, "pagina": ii.get("descriptionurl", ""),
            "ok": bool(LICENCAS_OK.search(lic)) and not PROIBIDO.search(texto),
        })
    return saida


def buscar(termo: str, n: int = 8, largura: int = 1600, _amplo: bool = False) -> list:
    """Candidatas do Commons para um termo, já filtradas (licença aberta, nada impróprio, tamanho bom).
    largura: tamanho da miniatura pedida (1600 para o vídeo, ~400 para a escolha na tela do professor)."""
    d = _get({"action": "query", "generator": "search", "gsrsearch": f"{termo} filetype:bitmap|drawing",
              "gsrnamespace": 6, "gsrlimit": n * 2, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": largura})
    paginas = sorted(d.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0))
    boas = [c for c in _info(paginas) if c["ok"] and c["largura"] >= 600 and c["mime"] in
            ("image/jpeg", "image/png", "image/svg+xml", "image/webp")]
    # termo muito específico traz pouco: completa com uma busca mais ampla (sem a última palavra)
    palavras = termo.split()
    if len(boas) < 4 and len(palavras) > 1 and not _amplo:
        vistos = {c["titulo"] for c in boas}
        boas += [c for c in buscar(" ".join(palavras[:-1]), n, largura, _amplo=True) if c["titulo"] not in vistos]
    # páginas escaneadas de livros antigos quase nunca servem como imagem da cena: vão para o fim
    # e as que têm as palavras do termo no nome do arquivo sobem (a busca do Commons também olha a descrição)
    chaves = {w.lower() for w in palavras if len(w) > 2}
    boas.sort(key=lambda c: (bool(ESCANEADOS.search(c["autor"] + " " + c["titulo"])),
                             -len(chaves & set(re.findall(r"[a-zà-ú]+", c["titulo"].lower())))))
    return boas[:n]


def por_titulo(titulo: str) -> dict | None:
    if not titulo.startswith("File:"):
        titulo = "File:" + titulo
    d = _get({"action": "query", "titles": titulo, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600})
    c = _info(d.get("query", {}).get("pages", []))
    return c[0] if c and c[0]["url"] else None


def _baixar(c: dict) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    nome = hashlib.sha1(c["url"].encode()).hexdigest()[:16]
    ext = ".png" if c["url"].lower().endswith((".png", ".svg.png")) else ".jpg"
    destino = CACHE / (nome + ext)
    if not destino.exists():
        with urllib.request.urlopen(urllib.request.Request(c["url"], headers=UA), timeout=60) as r, open(destino, "wb") as f:
            shutil.copyfileobj(r, f)
    return destino


def _credito(c: dict) -> tuple[str, str]:
    autor = re.sub(r"\s+", " ", c["autor"])[:60]
    nome = c["titulo"].removeprefix("File:").rsplit(".", 1)[0][:70]
    return f"{autor} · {c['licenca']} · Wikimedia Commons", f"“{nome}”, de {autor}. {c['licenca']}. {c['pagina']}"


def obter(pedido: dict, termo_reserva: str = "") -> dict | None:
    """pedido: {"arquivo_local": "x.jpg"} | {"commons": "File:..."} | {"busca": "termo", "escolha": 0}"""
    if not pedido and not termo_reserva:
        return None
    pedido = pedido or {"busca": termo_reserva}
    if pedido.get("arquivo_local"):
        p = (BANCO_LOCAL / pedido["arquivo_local"])
        if p.exists():
            return {"arquivo": str(p), "credito_curto": pedido.get("credito", ""), "credito": pedido.get("credito", "Acervo Aula Pronta")}
    memo = CACHE / ("busca-" + hashlib.sha1(json.dumps(pedido, sort_keys=True).encode()).hexdigest()[:16] + ".json")
    if memo.exists():
        r = json.loads(memo.read_text())
        if Path(r["arquivo"]).exists():
            return r
    c = None
    if pedido.get("commons"):
        c = por_titulo(pedido["commons"])
        if c and not c["ok"]:  # nome fixado à mão também passa pelo filtro de licença e de conteúdo
            raise ValueError(f"{pedido['commons']}: licença não aberta ou conteúdo impróprio")
    if not c and pedido.get("busca"):
        cands = buscar(pedido["busca"])
        if cands:
            c = cands[min(int(pedido.get("escolha", 0)), len(cands) - 1)]
    if not c:
        return None
    curto, longo = _credito(c)
    r = {"arquivo": str(_baixar(c)), "credito_curto": curto, "credito": longo, "titulo": c["titulo"], "pagina": c["pagina"]}
    CACHE.mkdir(parents=True, exist_ok=True)
    memo.write_text(json.dumps(r, ensure_ascii=False))
    return r


if __name__ == "__main__":
    import sys
    for c in buscar(" ".join(sys.argv[1:]) or "fraction pizza"):
        print(f"{c['titulo'][:70]:70} {c['largura']}x{c['altura']} {c['licenca']:12} {c['autor'][:30]}")
