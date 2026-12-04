"""Grava frases com o Kokoro (voz neural local, sem internet) num ambiente Python à parte (o do KlipBolt).

Uso (chamado pelo voz.py, não precisa rodar à mão):
  <python com kokoro-onnx> voz_kokoro.py pedido.json
pedido.json = {"modelo": ".../kokoro-v1.0.onnx", "vozes": ".../voices-v1.0.bin",
               "itens": [["saida.wav", "texto", "pf_dora", 0.95], ...]}
Carrega o modelo uma vez. Números viram palavras (o Kokoro lê "1375" mal) com o normalizador do KlipBolt, se houver.
Saída: WAV mono 16 bits na taxa do modelo (24 kHz).
"""
import json
import os
import sys
from pathlib import Path

import soundfile as sf
from kokoro_onnx import Kokoro

normaliza = None
_kb = os.environ.get("KLIPBOLT_PROTOTIPO", str(Path.home() / "projetos/klipbolt/runtime/prototipo-boneco"))
if Path(_kb, "fala_pt.py").exists():
    sys.path.insert(0, _kb)
    try:
        from fala_pt import normaliza  # noqa: F811  (números por extenso, só leitura do KlipBolt)
    except Exception:  # noqa: BLE001
        normaliza = None

p = json.load(open(sys.argv[1], encoding="utf-8"))
faltam = [i for i in p["itens"] if not Path(i[0]).exists()]
if faltam:
    k = Kokoro(p["modelo"], p["vozes"])
    for n, (saida, texto, voz, rapidez) in enumerate(faltam, 1):
        fala = texto
        if normaliza:
            try:
                fala = normaliza(texto)
            except Exception:  # noqa: BLE001
                pass
        audio, taxa = k.create(fala, voice=voz, speed=float(rapidez), lang="pt-br")
        tmp = Path(saida).with_suffix(".tmp.wav")
        sf.write(tmp, audio, taxa, subtype="PCM_16")
        tmp.replace(saida)
        print(f"ok {n}/{len(faltam)}", flush=True)
