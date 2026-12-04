"""Gera um quadro de amostra de cada tema (9 matérias x Fund 1 e Fund 2) e uma folha com todos.

Uso: video/.venv/bin/python video/galeria.py pasta_de_saida [--formato libras|cheio]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import desenhos  # noqa: E402
from desenhar import Desenhista  # noqa: E402
from layout import quadro_html  # noqa: E402
from temas import TEMAS, tema  # noqa: E402

AMOSTRA = {"AI": ("4º ano", {"desenho": "grupos", "grupos": 3, "cada": 4}, "3 grupos de 4"),
           "AF": ("8º ano", {"desenho": "reta", "de": 0, "ate": 1, "passo": 4, "pontos": ["1/4", "3/4"]}, "entre 0 e 1")}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("saida")
    ap.add_argument("--formato", default="libras", choices=["libras", "cheio"])
    a = ap.parse_args()
    saida = Path(a.saida)
    saida.mkdir(parents=True, exist_ok=True)
    arquivos = []
    with Desenhista() as d:
        for seg in ("AI", "AF"):
            ano, desenho, faixa = AMOSTRA[seg]
            for comp in TEMAS[seg]:
                t = tema(seg, comp, ano)
                q = {"tipo": "imagem", "titulo": f"{comp} — {'Fund 1' if seg == 'AI' else 'Fund 2'}", "ano": ano,
                     "legenda": "A legenda acompanha a narração, frase por frase, em letra de alta legibilidade.",
                     "imagem": desenhos.gerar(desenho, t), "faixa": faixa, "progresso": .4}
                nome = saida / f"{seg}-{t['curto'].replace(' ', '_').replace('.', '')}.png"
                arquivos.append(d.png(quadro_html(q, t, a.formato), nome))
                nome.with_suffix(".html").unlink(missing_ok=True)
    lista = saida / "lista.txt"
    lista.write_text("".join(f"file '{p.resolve()}'\n" for p in arquivos))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                    "-vf", "scale=640:-1,tile=3x6", "-frames:v", "1", str(saida / "galeria.png")], check=True)
    lista.unlink()
    print(saida / "galeria.png")
