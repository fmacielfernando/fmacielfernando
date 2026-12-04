"""Narração: uma gravação por frase (assim cada frase casa exatamente com o seu quadro e a sua legenda).

Voz grátis: edge-tts (vozes neurais em português do Brasil). Sem internet, gera silêncio com a duração
estimada da fala, para dar para testar o vídeo mesmo assim (o aviso aparece no info.json).
Tudo fica em cache: refazer o vídeo não grava de novo as frases que não mudaram.
"""
from __future__ import annotations

import asyncio
import hashlib
import subprocess
import wave
from pathlib import Path

CACHE = Path(__file__).resolve().parent / "cache" / "voz"
TAXA = 24000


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


def gravar(frases: list[str], voz: str, ritmo: str = "+0%") -> tuple[list[Path], bool]:
    """Devolve um .wav por frase e se todas saíram com voz de verdade."""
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
