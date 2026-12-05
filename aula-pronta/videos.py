"""Fila de videoaulas do app: recebe o roteiro da aba 🎬, roda o motor (video/motor.py) em segundo plano e
guarda o resultado em video/saida/app/<id>/. Um vídeo por vez; os outros esperam na fila.

O motor roda no ambiente próprio dele (video/.venv, com edge-tts e Playwright). Sem esse ambiente,
o app continua gerando só o roteiro e avisa como instalar (veja video/LEIA-ME.md).
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import threading
import time
from collections import deque

PASTA = os.path.dirname(os.path.abspath(__file__))
VIDEO = os.path.join(PASTA, "video")
SAIDA = os.path.join(VIDEO, "saida", "app")
PYTHON = os.environ.get("VIDEO_PYTHON") or os.path.join(VIDEO, ".venv", "bin", "python")
MAX_GUARDADOS = 40                 # os mais antigos são apagados
MAX_FILA = 6
TEMPO_LIMITE = 45 * 60             # segundos por vídeo (um de 10 minutos leva uns 10 a 15)
TEMPO_LIMITE_QWEN = 10 * 3600      # com a voz clonada (Qwen, no processador) a narração leva ~15x a duração
PUBLICOS = {"video.mp4", "legendas.srt", "legendas.vtt", "previa.html", "zona-libras.png", "info.json"}

_trava = threading.Lock()
_fila: deque = deque()
_jobs: dict = {}                   # id -> {"estado": fila|fazendo|pronto|erro, "erro": str, "inicio": t}
_trabalhando = False


def disponivel() -> bool:
    return os.path.exists(PYTHON) and shutil.which("ffmpeg") is not None


def _pasta(id_: str) -> str:
    return os.path.join(SAIDA, id_)


def _limpar_antigos() -> None:
    if not os.path.isdir(SAIDA):
        return
    pastas = sorted((os.path.join(SAIDA, n) for n in os.listdir(SAIDA)), key=os.path.getmtime)
    for p in pastas[:-MAX_GUARDADOS]:
        shutil.rmtree(p, ignore_errors=True)


def pedir(roteiro: dict, formato: str) -> dict:
    """Põe o vídeo na fila. Devolve {"id"} ou {"erro"}."""
    global _trabalhando
    if not disponivel():
        return {"erro": "o motor de vídeo não está instalado neste computador (veja video/LEIA-ME.md)"}
    with _trava:
        if len(_fila) >= MAX_FILA:
            return {"erro": "muitos vídeos na fila; tente de novo em alguns minutos"}
        id_ = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
        os.makedirs(_pasta(id_), exist_ok=True)
        with open(os.path.join(_pasta(id_), "roteiro.json"), "w", encoding="utf-8") as f:
            json.dump(roteiro, f, ensure_ascii=False)
        _jobs[id_] = {"estado": "fila", "formato": formato, "inicio": time.time(),
                      "lento": str(roteiro.get("narrador", "")).startswith(("qwen:", "minha:"))}
        _fila.append(id_)
        if not _trabalhando:
            _trabalhando = True
            threading.Thread(target=_trabalhar, daemon=True).start()
    return {"id": id_}


def _trabalhar() -> None:
    global _trabalhando
    while True:
        with _trava:
            if not _fila:
                _trabalhando = False
                return
            id_ = _fila.popleft()
            _jobs[id_]["estado"] = "fazendo"
        pasta = _pasta(id_)
        try:
            r = subprocess.run([PYTHON, os.path.join(VIDEO, "motor.py"), os.path.join(pasta, "roteiro.json"), pasta,
                                "--formato", _jobs[id_]["formato"]],
                               capture_output=True, text=True,
                               timeout=TEMPO_LIMITE_QWEN if _jobs[id_].get("lento") else TEMPO_LIMITE)
            with open(os.path.join(pasta, "motor.log"), "w", encoding="utf-8") as f:
                f.write(r.stdout + "\n--- erros ---\n" + r.stderr)
            if r.returncode == 0 and os.path.exists(os.path.join(pasta, "video.mp4")):
                _jobs[id_]["estado"] = "pronto"
            else:
                linhas = [x for x in r.stderr.strip().splitlines() if "Error" in x or "error" in x] or r.stderr.strip().splitlines() or ["sem detalhes"]
                ultima = linhas[-1]
                _jobs[id_].update(estado="erro", erro=f"o motor parou: {ultima[:300]}")
        except subprocess.TimeoutExpired:
            _jobs[id_].update(estado="erro", erro="o vídeo demorou demais e foi cancelado")
        except Exception as e:  # noqa: BLE001
            _jobs[id_].update(estado="erro", erro=f"{type(e).__name__}: {e}"[:300])
        _jobs[id_]["fim"] = time.time()
        _limpar_antigos()


def estado(id_: str) -> dict:
    if not _id_valido(id_):
        return {"erro": "vídeo não encontrado"}
    j = _jobs.get(id_)
    pasta = _pasta(id_)
    if not j:  # de uma execução anterior do servidor
        if os.path.exists(os.path.join(pasta, "video.mp4")):
            j = {"estado": "pronto"}
        else:
            return {"erro": "vídeo não encontrado"}
    r = {"id": id_, "estado": j["estado"]}
    if j["estado"] == "fila":
        with _trava:
            r["posicao"] = list(_fila).index(id_) + 1 if id_ in _fila else 1
        r.update(etapa=f"Na fila (posição {r['posicao']})", pct=0)
    elif j["estado"] == "fazendo":
        try:
            with open(os.path.join(pasta, "estado.json"), encoding="utf-8") as f:
                r.update(json.load(f))
        except (OSError, ValueError):
            r.update(etapa="Começando", pct=1)
        r["pct"] = min(r.get("pct", 0), 99)
    elif j["estado"] == "erro":
        r["erro"] = j.get("erro", "erro")
    else:
        try:
            with open(os.path.join(pasta, "info.json"), encoding="utf-8") as f:
                info = json.load(f)
            r.update(pct=100, etapa="Pronto", duracao_s=info.get("duracao_s"), formato=info.get("formato"),
                     avisos=info.get("avisos", [])[:8], creditos=info.get("creditos", []), gerado_em_s=info.get("gerado_em_s"))
        except (OSError, ValueError):
            r.update(pct=100, etapa="Pronto")
        r["arquivos"] = {n: f"/api/video/arquivo/{id_}/{n}" for n in sorted(PUBLICOS)}
    return r


def _id_valido(id_: str) -> bool:
    return len(id_) < 40 and all(c.isalnum() or c == "-" for c in id_)


def caminho(id_: str, nome: str) -> str | None:
    """Arquivo que pode ser servido: os da lista e os quadros da prévia (quadros/NNN.png)."""
    if not _id_valido(id_):
        return None
    if nome not in PUBLICOS:
        partes = nome.split("/")
        if not (len(partes) == 2 and partes[0] == "quadros" and partes[1].endswith(".png") and partes[1][:-4].isdigit()):
            return None
    p = os.path.join(_pasta(id_), nome)
    return p if os.path.isfile(p) else None
