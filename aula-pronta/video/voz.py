"""Narração: uma gravação por frase (assim cada frase casa exatamente com o seu quadro e a sua legenda).

Narradores:
  kokoro        Kokoro (voz neural local, sem internet; padrão). Roda no ambiente de voz do KlipBolt (KOKORO_PYTHON).
                Fund 1: pf_dora um pouco mais devagar; Fund 2: pm_alex.
  edge          vozes neurais do Microsoft Edge (precisam de internet): Francisca no Fund 1, Antonio no Fund 2.
  minha:<nome>  a voz do professor pelo motor de voz próprio (~/projetos/motor-voz): o Kokoro fala e o conversor põe o timbre
                de uma gravação APROVADA no laboratório de vozes. ~95% parecida com a voz real, ~3x a duração da fala.
  qwen:<voz>    voz clonada do próprio professor (Qwen3-TTS, KlipBolt). Só no processador: ~15x mais lenta que o vídeo.
Se o narrador escolhido falhar, o vídeo sai com o Edge e o aviso vai para o info.json. Sem internet nem Kokoro,
gera silêncio com a duração estimada da fala, para dar para testar o vídeo mesmo assim.
Tudo fica em cache: refazer o vídeo não grava de novo as frases que não mudaram.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
import wave
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CACHE = AQUI / "cache" / "voz"
TAXA = 24000
_KB = Path(os.environ.get("KLIPBOLT_RUNTIME") or Path.home() / "projetos/klipbolt/runtime")
KOKORO_PY = Path(os.environ.get("KOKORO_PYTHON") or _KB / "teste-voz/.venv/bin/python")
KOKORO_MOD = Path(os.environ.get("KOKORO_MODELOS") or _KB / "teste-voz/modelos")
KOKORO_VOZES = {"AI": ("pf_dora", 0.92), "AF": ("pm_alex", 1.0)}
MOTOR_VOZ = Path(os.environ.get("MOTOR_VOZ") or Path.home() / "projetos/motor-voz")
QWEN_PY = Path(os.environ.get("QWEN_TTS_PYTHON") or _KB / "teste-voz/.venv-qwen/bin/python")
QWEN_SCRIPT = _KB / "teste-voz/clona_lote.py"
QWEN_VOZES = _KB / "estudio_canal/vozes"


def narradores() -> list[dict]:
    """Os narradores que funcionam neste computador (para a tela do professor)."""
    lista = []
    if (MOTOR_VOZ / ".venv/bin/python").exists() and (MOTOR_VOZ / "lote.py").exists():
        for m in sorted((MOTOR_VOZ / "referencias").glob("*/meta.json")):
            try:
                d = json.loads(m.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if d.get("aprovada") and (m.parent / "gravacao1.wav").exists():
                lista.append({"id": f"minha:{m.parent.name}", "nome": f"Minha voz: {d.get('autor') or m.parent.name} (Kokoro + conversor)",
                              "ok": True})
    lista += [{"id": "kokoro", "nome": "Kokoro (voz local, sem internet)", "ok": KOKORO_PY.exists() and (KOKORO_MOD / "kokoro-v1.0.onnx").exists()},
             {"id": "edge", "nome": "Microsoft Edge (precisa de internet)", "ok": True}]
    nomes = {}
    try:
        nomes = {v["id"]: v.get("nome", v["id"]) for v in json.loads((_KB / "estudio_canal/dados/vozes.json").read_text(encoding="utf-8"))["vozes"]}
    except (OSError, ValueError, KeyError):
        pass
    if QWEN_PY.exists() and QWEN_SCRIPT.exists() and QWEN_VOZES.is_dir():
        for d in sorted(QWEN_VOZES.iterdir()):
            if (d / "ref.wav").exists() and d.name.startswith("fernando"):
                lista.append({"id": f"qwen:{d.name}", "nome": f"Minha voz: {nomes.get(d.name, d.name)} (Qwen, lenta)", "ok": True, "lenta": True})
    return [n for n in lista if n["ok"]]


def _padronizar(wav: Path) -> None:
    """Deixa o WAV em mono, 16 bits, 24 kHz (o que o juntar espera)."""
    try:
        with wave.open(str(wav)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, TAXA):
                return
    except (wave.Error, EOFError):
        pass
    tmp = wav.with_suffix(".pad.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-ar", str(TAXA), "-ac", "1", "-sample_fmt", "s16", str(tmp)], check=True)
    tmp.replace(wav)


def _lote(frases: list[str], narrador: str, seg: str) -> list[Path]:
    """Kokoro ou Qwen: grava as frases que faltam num processo só (o modelo carrega uma vez)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    if narrador == "kokoro":
        voz, rapidez = KOKORO_VOZES.get(seg, KOKORO_VOZES["AI"])
        marca = f"kokoro|{voz}|{rapidez}"
    elif narrador.startswith("minha:"):
        voz, rapidez = narrador.split(":", 1)[1], 1.0
        ref = MOTOR_VOZ / "referencias" / voz / "gravacao1.wav"
        cfg = (MOTOR_VOZ / "config.json").read_text(encoding="utf-8") if (MOTOR_VOZ / "config.json").exists() else ""
        marca = f"minha|{voz}|{ref.stat().st_mtime_ns if ref.exists() else 0}|{cfg}"  # gravação ou voz de base nova -> grava de novo
    else:
        voz, rapidez = narrador.split(":", 1)[1], 1.0
        marca = f"qwen|{voz}"
    saidas = [CACHE / (hashlib.sha1(f"{marca}|{f}".encode()).hexdigest()[:20] + ".wav") for f in frases]
    faltam = [(str(w), f) for w, f in zip(saidas, frases) if not w.exists()]
    if faltam:
        pedido = CACHE / f"pedido-{hashlib.sha1(marca.encode()).hexdigest()[:8]}-{os.getpid()}.json"
        if narrador == "kokoro":
            pedido.write_text(json.dumps({"modelo": str(KOKORO_MOD / "kokoro-v1.0.onnx"), "vozes": str(KOKORO_MOD / "voices-v1.0.bin"),
                                          "itens": [[w, f, voz, rapidez] for w, f in faltam]}, ensure_ascii=False), encoding="utf-8")
            cmd = [str(KOKORO_PY), str(AQUI / "voz_kokoro.py"), str(pedido)]
        elif narrador.startswith("minha:"):
            pedido.write_text(json.dumps({"voz": "padrao", "timbre": voz, "itens": [[w, f] for w, f in faltam]},
                                         ensure_ascii=False), encoding="utf-8")
            cmd = [str(MOTOR_VOZ / ".venv/bin/python"), str(MOTOR_VOZ / "lote.py"), str(pedido)]
        else:
            ref = QWEN_VOZES / voz
            ref_txt = (ref / "ref.txt").read_text(encoding="utf-8") if (ref / "ref.txt").exists() else ""
            pedido.write_text(json.dumps({"ref": str(ref / "ref.wav"), "ref_texto": ref_txt, "itens": [[w, f] for w, f in faltam]},
                                         ensure_ascii=False), encoding="utf-8")
            cmd = ["nice", "-n", "10", str(QWEN_PY), str(QWEN_SCRIPT), str(pedido)]
        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=6 * 3600,
                           cwd=str(MOTOR_VOZ) if narrador.startswith("minha:") else None)
        finally:
            pedido.unlink(missing_ok=True)
    for w in saidas:
        if not w.exists():
            raise RuntimeError("o narrador não gravou todas as frases")
        _padronizar(w)
    return saidas


def _para_wav(mp3: Path, wav: Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", str(TAXA), "-ac", "1", str(wav)], check=True)


def _silencio(wav: Path, segundos: float) -> None:
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(TAXA)
        w.writeframes(b"\0\0" * int(TAXA * segundos))


async def _uma(texto: str, voz: str, ritmo: str, sem: asyncio.Semaphore) -> tuple[Path, bool]:
    CACHE.mkdir(parents=True, exist_ok=True)
    chave = hashlib.sha1(f"{voz}|{ritmo}|{texto}".encode()).hexdigest()[:20]
    wav = CACHE / f"{chave}.wav"
    if wav.exists():
        return wav, True
    async with sem:
        try:
            import edge_tts
            mp3 = CACHE / f"{chave}.mp3"
            for tentativa in range(3):
                try:
                    await edge_tts.Communicate(texto, voz, rate=ritmo).save(str(mp3))
                    break
                except Exception:
                    if tentativa == 2:
                        raise
                    await asyncio.sleep(1.5 * (tentativa + 1))
            _para_wav(mp3, wav)
            mp3.unlink(missing_ok=True)
            return wav, True
        except Exception:
            falso = CACHE / f"{chave}.sem-voz.wav"
            _silencio(falso, max(1.6, len(texto.split()) / 2.4))
            return falso, False


def gravar(frases: list[str], voz: str, ritmo: str = "+0%", narrador: str = "edge", seg: str = "AI",
           avisos: list | None = None) -> tuple[list[Path], bool]:
    """Devolve um .wav por frase e se todas saíram com voz de verdade. voz/ritmo: a voz do Edge (reserva)."""
    if narrador == "kokoro" or narrador.startswith(("qwen:", "minha:")):
        try:
            return _lote(frases, narrador, seg), True
        except Exception as e:  # noqa: BLE001
            if avisos is not None:
                avisos.append(f"O narrador {narrador} falhou ({type(e).__name__}); a narração saiu com a voz do Edge.")
    async def tudo():
        sem = asyncio.Semaphore(4)
        return await asyncio.gather(*(_uma(f, voz, ritmo, sem) for f in frases))
    r = asyncio.run(tudo())
    return [p for p, _ in r], all(ok for _, ok in r)


def duracao(wav: Path) -> float:
    with wave.open(str(wav)) as w:
        return w.getnframes() / w.getframerate()


def juntar(partes: list[tuple[Path, float]], destino: Path) -> float:
    """partes: (wav da frase, pausa em segundos depois dela). Devolve a duração total."""
    total = 0
    with wave.open(str(destino), "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(TAXA)
        for wav, pausa in partes:
            with wave.open(str(wav)) as w:
                quadros = w.readframes(w.getnframes())
                out.writeframes(quadros)
                total += w.getnframes()
            n = int(TAXA * pausa)
            out.writeframes(b"\0\0" * n)
            total += n
    return total / TAXA
