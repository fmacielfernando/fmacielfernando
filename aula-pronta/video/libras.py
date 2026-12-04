"""Coloca o intérprete de Libras num vídeo que já está pronto (feito no formato "libras").

O vídeo pronto deixa a faixa direita livre (ZONA_LIBRAS, 1/3 da largura, altura inteira). O intérprete grava
assistindo ao vídeo, de preferência com fundo verde (chroma key), enquadrado da cintura para cima, com as mãos
sempre dentro do quadro. Depois:

  python3 video/libras.py video.mp4 interprete.mp4 saida.mp4 [--fundo verde|azul|nenhum] [--atraso 0.0] [--moldura]

  --fundo verde   tira o fundo verde e o intérprete aparece "dentro" do cenário (como no IFSC Bilíngue)
  --fundo nenhum  usa a gravação como está, numa janela com cantos arredondados (bom para gravação em sala)
  --atraso 1.2    o intérprete começa 1,2 s depois (ou use negativo para adiantar)
  --moldura       desenha uma borda suave em volta da janela
  --corte 0.18    força do recorte do verde: suba se sobrar verde em volta, desça se sumir parte da roupa

O áudio continua o da narração. A faixa do intérprete é ajustada à altura da zona e cortada no centro na largura.
Só precisa do ffmpeg (sem bibliotecas Python).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from temas import ZONA_LIBRAS  # noqa: E402

CORES = {"verde": "0x00B140", "azul": "0x0047BB"}


def inserir(video: Path, interprete: Path, saida: Path, fundo: str = "verde", atraso: float = 0.0, moldura: bool = False,
            corte: float = 0.18) -> None:
    z = ZONA_LIBRAS
    margem = 0 if fundo in CORES else 30
    w, h = z["w"] - 2 * margem, z["h"] - 2 * margem
    x, y = z["x"] + margem, z["y"] + margem
    cadeia = f"[1:v]scale=-2:{h},crop={w}:{h}"
    if fundo in CORES:
        cadeia += f",colorkey={CORES[fundo]}:{corte}:0.08,despill=type={'green' if fundo == 'verde' else 'blue'}"
    else:  # janela com cantos arredondados
        r = 28
        cadeia += (f",format=yuva420p,geq=lum='p(X,Y)':cb='p(X,Y)':cr='p(X,Y)':"
                   f"a='if(gt(abs(W/2-X),W/2-{r})*gt(abs(H/2-Y),H/2-{r}),"
                   f"if(lte(hypot({r}-(W/2-abs(W/2-X)),{r}-(H/2-abs(H/2-Y))),{r}),255,0),255)'")
    cadeia += "[int]"
    entrada_int = ["-itsoffset", f"{atraso}", "-i", str(interprete)] if atraso else ["-i", str(interprete)]
    filtros = [cadeia]
    base = "[0:v]"
    if moldura:
        filtros.append(f"[0:v]drawbox=x={x - 6}:y={y - 6}:w={w + 12}:h={h + 12}:color=white@0.35:t=6[base]")
        base = "[base]"
    filtros.append(f"{base}[int]overlay={x}:{y}:eof_action=pass,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), *entrada_int,
                    "-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "0:a",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", "-movflags", "+faststart",
                    str(saida)], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Insere o intérprete de Libras num vídeo pronto.")
    ap.add_argument("video"), ap.add_argument("interprete"), ap.add_argument("saida")
    ap.add_argument("--fundo", default="verde", choices=["verde", "azul", "nenhum"])
    ap.add_argument("--atraso", type=float, default=0.0)
    ap.add_argument("--moldura", action="store_true")
    ap.add_argument("--corte", type=float, default=0.18, help="força do recorte do fundo (0.10 a 0.30); suba se sobrar verde, desça se sumir roupa")
    a = ap.parse_args()
    inserir(Path(a.video), Path(a.interprete), Path(a.saida), a.fundo, a.atraso, a.moldura, a.corte)
    print("ok:", a.saida)
