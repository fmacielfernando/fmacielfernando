"""Motor de videoaulas da Aula Pronta: roteiro (JSON) -> MP4 com narração, legendas e espaço para Libras.

Uso (com o ambiente do vídeo):
  video/.venv/bin/python video/motor.py roteiro.json pasta_de_saida [--formato libras|cheio] [--so-previa]

Tudo é feito por código: o roteiro diz o que se fala e o que aparece; as imagens vêm de desenhos gerados
(desenhos.py), da pasta dados/imagens ou do Wikimedia Commons (imagens.py); a voz é o edge-tts (voz.py);
Chromium desenha cada quadro (layout.py) e o ffmpeg monta o vídeo. Nenhuma IA é obrigatória.

Saída: video.mp4, legendas.srt, legendas.vtt, info.json (tempos, créditos, posição da janela de Libras),
previa.html (todos os quadros com tempo e crédito, para conferir antes de publicar) e quadros/*.png.

Formato do roteiro:
{
 "titulo": "Frações no dia a dia", "ano": "4º ano", "comp": "Matemática", "seg": "AI" (opcional),
 "formato": "libras",          # libras = deixa a faixa direita livre para o intérprete; cheio = sem intérprete
 "cenas": [
  {"tipo": "abertura", "titulo": "...", "sub": "...", "falas": ["...", "..."], "imagem": {...}},
  {"tipo": "imagem", "titulo": "...", "falas": [{"texto": "...", "imagem": {...}, "faixa": "1/2"}, "..."]},
  {"tipo": "lista", "titulo": "...", "itens": ["...", "..."], "imagem": {...}, "falas": ["intro", "item 1", "item 2"]},
  {"tipo": "texto", "titulo": "...", "texto": "1/2", "sub": "metade", "falas": ["..."]},
  {"tipo": "pergunta", "titulo": "...", "texto": "pergunta", "falas": ["..."], "pausa_s": 5}
 ],
 "fontes": [{"nome": "...", "url": "..."}]
}
Uma fala sem "imagem" continua mostrando a imagem anterior da cena. "imagem" aceita
{"desenho": ...}, {"arquivo_local": ...}, {"commons": "File:..."} ou {"busca": "termo"}.
O formato do app também é aceito: cenas com "narracao", "texto_na_tela" e "busca_imagem" (termo para o Commons)
ou "desenho"; cena sem nenhum dos dois vira um cartão com o texto da tela.
"""
from __future__ import annotations

import argparse
import html
import os
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banco_klipbolt  # noqa: E402
import desenhos  # noqa: E402
import imagens  # noqa: E402
import voz  # noqa: E402
from layout import quadro_html  # noqa: E402
from temas import ZONA_LIBRAS, tema  # noqa: E402

FPS = 30
TRANSICAO = 0.35          # segundos de fusão entre quadros
PAUSA_FRASE = 0.30        # respiro depois de cada frase
PAUSA_CENA = 0.80         # respiro maior ao trocar de cena


def frases_de(texto: str) -> list[str]:
    partes = re.split(r"(?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9“\"(])", texto.strip())
    return [p.strip() for p in partes if p.strip()]


def _sem_emoji(t: str) -> str:
    return re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", str(t or "")).strip()


def _estado(saida: Path, etapa: str, pct: int) -> None:
    """Progresso para quem acompanha de fora (o servidor do app lê estado.json)."""
    (saida / "estado.json").write_text(json.dumps({"etapa": etapa, "pct": pct}, ensure_ascii=False), encoding="utf-8")


def normalizar(rot: dict) -> dict:
    """Aceita o formato antigo do app e deixa toda cena com uma lista de falas {texto, imagem?, faixa?, item?}."""
    cenas = []
    for c in rot.get("cenas", []):
        c = dict(c)
        if "falas" not in c:  # formato do app: narracao + texto_na_tela + busca_imagem/desenho
            c["falas"] = frases_de(c.get("narracao", ""))
            tela = _sem_emoji(c.get("texto_na_tela", ""))
            img = c.get("imagem") if isinstance(c.get("imagem"), dict) else None
            visual = c.get("visual") or ""
            pausa = bool(re.search(r"\bpause\b", (tela + " " + c.get("narracao", "")).lower()) and "?" in c.get("narracao", ""))
            if pausa and not c.get("visual"):  # "pause e responda" fica no quadro de pergunta
                c.pop("desenhos", None)
                visual = "pergunta"
            if not c.get("lousa") and isinstance(c.get("desenhos"), list) and c["desenhos"]:  # a IA escolheu os desenhos da cena
                ids = [it["id"] for it in (banco_klipbolt.resolver(str(n)) for n in c["desenhos"][:6] if str(n).strip().lower() not in ("seta", "setas")) if it]
                if ids:
                    c["lousa"] = list(dict.fromkeys(ids))
                    visual = visual or "desenho"
            if visual == "pergunta":
                pass
            elif not visual and not c.get("sem_imagem") and not str(c.get("commons") or "").startswith("File:") \
                    and not (isinstance(c.get("desenho"), dict) and c["desenho"].get("desenho")) \
                    and len(banco_klipbolt.citados(c.get("narracao", ""), 6)) >= 2:
                visual = "desenho"  # a fala cita vários desenhos do acervo: lousa desenhada ao vivo
            if visual == "desenho" and (c.get("lousa") or banco_klipbolt.citados(c.get("narracao", ""), 6)):
                c["lousa"] = c.get("lousa") or True
                img = None
                c.setdefault("titulo", tela)
                c["tipo"] = "imagem"
            elif c.get("sem_imagem") or visual in ("cartao", "pergunta"):  # sem imagem: só o cartão (ou a pergunta)
                img = None
            elif str(c.get("commons") or "").startswith("File:"):  # imagem escolhida pelo professor
                img = {"commons": c["commons"]}
            elif isinstance(c.get("desenho"), dict) and c["desenho"].get("desenho") in desenhos.TIPOS:
                img = c["desenho"]
            elif str(c.get("busca_imagem") or "").strip():
                img = {"busca": str(c["busca_imagem"]).strip()[:80]}
            if c.get("lousa"):
                c.pop("imagem", None)
            elif img:
                c["imagem"] = img
                c.setdefault("titulo", tela)
            elif re.search(r"\bpause\b", (tela + " " + c.get("narracao", "")).lower()) and "?" in c.get("narracao", ""):
                c.pop("imagem", None)
                c["tipo"] = "pergunta"
                c["titulo"] = tela or "Pause e responda"
                perg = next((f for f in c["falas"] if "?" in f), c["falas"][-1])
                c["texto"] = re.sub(r"(?i)^.{0,30}?\bpause\b.{0,25}?\bresponda\b\s*[:!.,-]?\s*", "", perg) or perg
                c["texto"] = c["texto"][:1].upper() + c["texto"][1:]
            else:  # sem imagem confiável: um cartão com a ideia em letra grande (melhor que uma foto errada)
                c.pop("imagem", None)
                c["tipo"] = "abertura" if not cenas else "texto"
                c["titulo"] = rot.get("titulo", "") if c["tipo"] == "texto" else rot.get("titulo", tela)
                c["texto"] = tela
                c["sub"] = tela if c["tipo"] == "abertura" and tela != c["titulo"] else ""
        falas = []
        for f in c["falas"]:
            f = {"texto": f} if isinstance(f, str) else dict(f)
            for frase in frases_de(f["texto"]) if len(f["texto"]) > 220 else [f["texto"]]:
                falas.append({**f, "texto": frase})
        c["falas"] = falas
        cenas.append(c)
    rot["cenas"] = cenas
    return rot


def _imagem(pedido, t: dict, avisos: list) -> dict | None:
    if not pedido:
        return None
    try:
        if pedido.get("desenho"):
            return desenhos.gerar(pedido, t)
        r = imagens.obter(pedido)
        if not r:
            avisos.append(f"sem imagem para {pedido}")
        return r
    except Exception as e:  # sem internet ou banco fora do ar: segue sem imagem e avisa
        avisos.append(f"imagem {pedido}: {e}")
        return None


def _plano_lousa(c: dict) -> list:
    """Para cada fala da cena: (desenhos na lousa, os que aparecem agora, lugares reservados).
    Desenho citado numa fala surge nessa fala. Desenho escolhido pelo professor e nunca citado entra aos poucos,
    para a lousa estar completa na última fala."""
    falas = [f["texto"] for f in c["falas"]]
    citacoes = [banco_klipbolt.citados(texto, 6) for texto in falas]
    if isinstance(c["lousa"], list):
        escolhidos = [it for it in (banco_klipbolt.por_id(str(x)) for x in c["lousa"][:6]) if it]
        ids = {e["id"] for e in escolhidos}
        citacoes = [[it for it in cit if it["id"] in ids] for cit in citacoes]
        citados_alguma_vez = {it["id"] for cit in citacoes for it in cit}
        livres = [e for e in escolhidos if e["id"] not in citados_alguma_vez]
    else:
        livres = []
    na_lousa, plano, livres_postos = [], [], 0
    for i, texto in enumerate(falas):
        entram = [{**it, "rotulo": banco_klipbolt.rotulo(it, texto)} for it in citacoes[i]]
        meta = -(-len(livres) * (i + 1) // len(falas))  # quantos livres já deviam estar na lousa (arredonda para cima)
        while livres_postos < meta:
            entram.append({**livres[livres_postos], "rotulo": banco_klipbolt.rotulo(livres[livres_postos])})
            livres_postos += 1
        if not na_lousa and not entram:  # lousa vazia na primeira fala: já começa com o primeiro desenho da cena
            proximo = next((cit[0] for cit in citacoes[i + 1:] if cit), None) or (livres[livres_postos] if livres_postos < len(livres) else None)
            if proximo:
                entram.append({**proximo, "rotulo": banco_klipbolt.rotulo(proximo)})
                if livres_postos < len(livres) and proximo["id"] == livres[livres_postos]["id"]:
                    livres_postos += 1
        novos = []
        for it in entram:
            palavras = set(it["chave"].split())
            repetido = any(palavras <= set(x["chave"].split()) or set(x["chave"].split()) <= palavras for x in na_lousa)
            if not repetido and len(na_lousa) < 6:  # "nuvem" não entra se "nuvem de chuva" já está na lousa
                na_lousa.append(it)
                novos.append(it["id"])
        plano.append((list(na_lousa), set(novos)))
    return [(itens, novos, len(na_lousa)) for itens, novos in plano]  # len(na_lousa): lugares reservados desde o começo


def _lousa_imagem(estado: tuple, t: dict, seta: bool = False) -> dict | None:
    itens, novos, vagas = estado
    if not itens:
        return None
    import hashlib
    svg = banco_klipbolt.lousa_svg(itens, novos, t, vagas=vagas, seta=seta)
    destino = desenhos.CACHE / ("lousa-" + hashlib.sha1(svg.encode()).hexdigest()[:16] + ".svg")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(svg, encoding="utf-8")
    creditos = sorted({it["credito"] for it in itens if it.get("credito")})
    return {"arquivo": str(destino), "desenho": True, "credito_curto": "", "credito": " | ".join(creditos)}


def planejar(rot: dict, t: dict, formato: str, avisos: list) -> list[dict]:
    """Uma entrada por frase: o que a tela mostra enquanto ela é dita."""
    quadros, n_cenas = [], len(rot["cenas"])
    for ic, c in enumerate(rot["cenas"]):
        tipo = c.get("tipo", "imagem")
        img = _imagem(c.get("imagem"), t, avisos)
        itens = c.get("itens", [])
        intro = 1 if itens and len(c["falas"]) == len(itens) + 1 else 0
        lousa = _plano_lousa(c) if c.get("lousa") else None
        for i, f in enumerate(c["falas"]):
            if lousa:
                img = _lousa_imagem(lousa[i], t, bool(c.get("seta")))
            elif f.get("imagem"):
                img = _imagem(f["imagem"], t, avisos)
            quadros.append({
                "tipo": tipo, "cena": ic, "fim_de_cena": i == len(c["falas"]) - 1,
                "titulo": c.get("titulo") or rot["titulo"], "sub": c.get("sub", ""), "texto": f.get("tela", c.get("texto", "")),
                "legenda": f["texto"], "fala": f["texto"], "imagem": img, "faixa": f.get("faixa", c.get("faixa", "")),
                "itens": itens, "item_atual": f.get("item", i - intro), "ano": rot.get("ano", ""),
                "progresso": (ic + (i + 1) / len(c["falas"])) / n_cenas, "pausa_extra": float(c.get("pausa_s", 0)) if i == len(c["falas"]) - 1 else 0,
            })
    return quadros


def creditos(quadros: list, rot: dict) -> list[str]:
    vistos, linhas = set(), []
    for q in quadros:
        im = q.get("imagem") or {}
        for cred in (im.get("credito") or "").split(" | "):  # a lousa junta os créditos dos seus desenhos
            if cred and cred not in vistos:
                vistos.add(cred)
                linhas.append(cred)
    linhas += [f"Fonte: {f['nome']} — {f.get('url', '')}" for f in rot.get("fontes", [])]
    linhas.append("Desenhos, roteiro e montagem: Aula Pronta. Voz sintetizada.")
    return linhas


def _ts(s: float, sep: str = ",") -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def montar_video(pngs: list[Path], duracoes: list[float], trocas_de_cena: list[bool], audio: Path, destino: Path,
                 animados: list | None = None) -> None:
    """Junta os quadros com fusões suaves; a duração de cada quadro casa com a fala (o áudio manda).
    Quadro com animação de entrada: toca a animação (sequência de JPG) e depois segura o último instante."""
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    n = len(pngs)
    animados = animados or [[] for _ in pngs]
    filtros = []
    for i, (p, d) in enumerate(zip(pngs, duracoes)):
        total = d + (TRANSICAO if i < n - 1 else 0)
        seq = animados[i]
        if seq:
            args += ["-framerate", str(FPS), "-start_number", "0", "-i", str(seq[0].with_name(seq[0].stem[:-3] + "%03d.jpg"))]
            resto = total - len(seq) / FPS
            pre = f"tpad=stop_mode=clone:stop_duration={resto:.3f}," if resto > 0 else ""
            filtros.append(f"[{i}:v]{pre}trim=duration={total:.3f},fps={FPS},format=yuv420p,setsar=1,settb=AVTB,setpts=PTS-STARTPTS[p{i}]")
        else:
            args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{total:.3f}", "-i", str(p)]
            filtros.append(f"[{i}:v]fps={FPS},format=yuv420p,setsar=1,settb=AVTB,setpts=PTS-STARTPTS[p{i}]")
    args += ["-i", str(audio)]
    ultimo, acumulado = "[p0]", 0.0
    for i in range(1, n):
        acumulado += duracoes[i - 1]
        efeito = "smoothleft" if trocas_de_cena[i] else "fade"
        filtros.append(f"{ultimo}[p{i}]xfade=transition={efeito}:duration={TRANSICAO}:offset={acumulado:.3f}[v{i}]")
        ultimo = f"[v{i}]"
    filtros.append(f"{ultimo}format=yuv420p[saida]")
    args += ["-filter_complex", ";".join(filtros), "-map", "[saida]", "-map", f"{n}:a",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
             "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-shortest", str(destino)]
    subprocess.run(args, check=True)
    for seq in animados:  # as sequências só servem para montar
        for q in seq:
            q.unlink(missing_ok=True)


def previa_html(rot: dict, quadros: list, tempos: list, info: dict) -> str:
    linhas = "".join(
        f'<figure><img src="quadros/{i:03d}.png" loading="lazy"><figcaption><b>{_fmt(tempos[i][0])}–{_fmt(tempos[i][1])}</b> '
        f'{html.escape(q["fala"])}<small>{html.escape((q.get("imagem") or {}).get("credito", "") or "")}</small></figcaption></figure>'
        for i, q in enumerate(quadros))
    av = "".join(f"<li>{html.escape(a)}</li>" for a in info["avisos"])
    return (f'<!doctype html><meta charset="utf-8"><title>Prévia: {html.escape(rot["titulo"])}</title>'
            '<style>body{font:16px system-ui;margin:24px;background:#f4f4f6}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:16px}'
            'figure{margin:0;background:#fff;border-radius:12px;overflow:hidden;box-shadow:0 2px 8px #0002}img{width:100%;display:block}'
            'figcaption{padding:10px 12px}small{display:block;color:#666;margin-top:4px}video{max-width:960px;width:100%;border-radius:12px}</style>'
            f'<h1>{html.escape(rot["titulo"])}</h1><p>{info["duracao_s"]:.0f} s · {len(quadros)} quadros · formato {info["formato"]} · voz {info["voz"]}</p>'
            f'{"<ul>" + av + "</ul>" if av else ""}<video src="video.mp4" controls></video><h2>Quadro a quadro</h2><main>{linhas}</main>')


def _fmt(s: float) -> str:
    return f"{int(s // 60)}:{s % 60:04.1f}"


def gerar(rot: dict, saida: Path, formato: str | None = None, so_previa: bool = False, animar: bool = True) -> dict:
    t0 = time.time()
    animar = animar and not so_previa
    rot = normalizar(rot)
    formato = formato or rot.get("formato", "libras")
    t = tema(rot.get("seg", ""), rot.get("comp", ""), rot.get("ano", ""))
    saida.mkdir(parents=True, exist_ok=True)
    pasta_q = saida / "quadros"
    shutil.rmtree(pasta_q, ignore_errors=True)
    pasta_q.mkdir()
    avisos: list = []

    _estado(saida, "Buscando as imagens", 5)
    quadros = planejar(rot, t, formato, avisos)
    quadros.append({"tipo": "creditos", "titulo": "Créditos", "legenda": "", "fala": "", "creditos": creditos(quadros, rot),
                    "ano": rot.get("ano", ""), "progresso": 1, "fim_de_cena": True, "cena": len(rot["cenas"]), "pausa_extra": 0})

    # voz: uma gravação por frase
    falas = [q["fala"] for q in quadros if q["fala"]]
    disponiveis = [n["id"] for n in voz.narradores()]
    narrador = str(rot.get("narrador") or os.environ.get("NARRADOR") or (disponiveis[0] if disponiveis else "edge"))
    if narrador not in disponiveis and narrador != "edge":
        avisos.append(f"O narrador {narrador} não está disponível; usei {disponiveis[0] if disponiveis else 'edge'}.")
        narrador = disponiveis[0] if disponiveis else "edge"
    demora = {"qwen": " com a sua voz clonada (uns 15 minutos por minuto de vídeo)",
              "minha": " com a sua voz (uns 3 minutos por minuto de vídeo)"}.get(narrador.split(":")[0], "")
    _estado(saida, "Gravando a narração" + demora, 25)
    wavs, com_voz = voz.gravar(falas, t["voz"], t["ritmo"], narrador, t["seg"], avisos) if falas else ([], True)
    if not com_voz:
        avisos.append("Sem conexão com o serviço de voz: o vídeo saiu com silêncio no lugar da narração.")
    partes, duracoes, k = [], [], 0
    for q in quadros:
        if q["fala"]:
            pausa = (PAUSA_CENA if q["fim_de_cena"] else PAUSA_FRASE) + q["pausa_extra"]
            d = voz.duracao(wavs[k]) + pausa
            partes.append((wavs[k], pausa))
            k += 1
        else:  # tela de créditos: fica 5 s, em silêncio
            d = 5.0
            silencio = saida / "silencio.wav"
            voz._silencio(silencio, d)
            partes.append((silencio, 0))
        duracoes.append(d)
    audio = saida / "narracao.wav"
    total = voz.juntar(partes, audio)

    tempos, ini = [], 0.0
    for d in duracoes:
        tempos.append((ini, ini + d))
        ini += d

    # quadros: um PNG por frase
    from desenhar import Desenhista
    pngs, animados = [], []
    anterior = None
    with Desenhista() as des:
        for i, q in enumerate(quadros):
            if i % 3 == 0:
                _estado(saida, f"Desenhando e animando os quadros ({i + 1} de {len(quadros)})", 45 + int(25 * i / len(quadros)))
            # anima quando aparece algo novo no quadro (outra imagem, outro tópico, outra cena); só a legenda mudou: quadro parado
            chave = (q["cena"], q["tipo"], (q.get("imagem") or {}).get("arquivo"), q.get("item_atual"), q.get("texto"))
            entra = animar and chave != anterior
            anterior = chave
            seq, _ = des.animacao(quadro_html(q, t, formato, entrada=entra), pasta_q / f"{i:03d}.png", FPS)
            pngs.append(pasta_q / f"{i:03d}.png")
            animados.append(seq)
        if formato == "libras":  # uma imagem de conferência com o espaço do intérprete marcado
            des.png(quadro_html(quadros[min(2, len(quadros) - 1)], t, formato, previa=True), saida / "zona-libras.png")
    for h in pasta_q.glob("*.html"):
        h.unlink()
    (saida / "zona-libras.html").unlink(missing_ok=True)

    trocas = [i > 0 and quadros[i]["cena"] != quadros[i - 1]["cena"] for i in range(len(quadros))]
    if not so_previa:
        _estado(saida, "Montando o vídeo", 75)
        montar_video(pngs, duracoes, trocas, audio, saida / "video.mp4", animados)

    # legendas (os mesmos tempos das frases)
    srt, vtt = [], ["WEBVTT", ""]
    for n, (q, (a, b)) in enumerate(((q, tm) for q, tm in zip(quadros, tempos) if q["fala"]), 1):
        fim = b - (PAUSA_CENA if q["fim_de_cena"] else PAUSA_FRASE) - q["pausa_extra"]
        srt += [str(n), f"{_ts(a)} --> {_ts(fim)}", q["fala"], ""]
        vtt += [f"{_ts(a, '.')} --> {_ts(fim, '.')}", q["fala"], ""]
    (saida / "legendas.srt").write_text("\n".join(srt), encoding="utf-8")
    (saida / "legendas.vtt").write_text("\n".join(vtt), encoding="utf-8")

    info = {"titulo": rot["titulo"], "ano": rot.get("ano"), "comp": rot.get("comp"), "segmento_visual": t["seg"],
            "formato": formato, "duracao_s": round(total, 2), "quadros": len(quadros), "voz": t["voz"], "narrador": narrador,
            "zona_libras": ZONA_LIBRAS if formato == "libras" else None,
            "tempos": [{"inicio": round(a, 2), "fim": round(b, 2), "fala": q["fala"]} for q, (a, b) in zip(quadros, tempos)],
            "creditos": quadros[-1]["creditos"], "avisos": avisos, "gerado_em_s": round(time.time() - t0, 1)}
    (saida / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    (saida / "previa.html").write_text(previa_html(rot, quadros, tempos, info), encoding="utf-8")
    _estado(saida, "Pronto", 100)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("roteiro"), ap.add_argument("saida")
    ap.add_argument("--formato", choices=["libras", "cheio"])
    ap.add_argument("--so-previa", action="store_true", help="só os quadros e a prévia, sem montar o MP4")
    ap.add_argument("--sem-animacao", action="store_true", help="quadros parados (mais rápido)")
    a = ap.parse_args()
    info = gerar(json.loads(Path(a.roteiro).read_text(encoding="utf-8")), Path(a.saida), a.formato, a.so_previa, not a.sem_animacao)
    print(json.dumps({k: info[k] for k in ("titulo", "duracao_s", "quadros", "formato", "avisos", "gerado_em_s")}, ensure_ascii=False, indent=1))
