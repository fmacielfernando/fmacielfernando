"""Desenhos feitos por código (SVG), nas cores do tema: sempre certos e sem depender de banco de imagens.

No roteiro: "imagem": {"desenho": "pizza", "partes": 4, "pintadas": 1}
  pizza   círculo dividido em partes iguais, algumas pintadas (frações)
  barra   barra dividida em partes iguais (frações, porcentagem)
  reta    reta numérica com marcas e pontos destacados ("de": 0, "ate": 1, "passo": 4, "pontos": ["1/4", "3/4"])
  grupos  quantidades em grupos de bolinhas (multiplicação, divisão, contagem) ("grupos": 3, "cada": 4)
  palavra uma palavra grande separada em sílabas ou letras ("texto": "ca-sa")
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

TIPOS = ("pizza", "barra", "reta", "grupos", "palavra")
CACHE = Path(__file__).resolve().parent / "cache" / "desenhos"
W, H = 1600, 840


def _svg(corpo: str, fundo: str = "#FFFFFF") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">'
            f'<rect width="{W}" height="{H}" fill="{fundo}"/>{corpo}</svg>')


def _txt(x, y, t, tam=64, cor="#1d1d26", peso=800, fonte="Nunito, Lexend, sans-serif") -> str:
    return f'<text x="{x}" y="{y}" font-family="{fonte}" font-size="{tam}" font-weight="{peso}" fill="{cor}" text-anchor="middle">{t}</text>'


def pizza(partes: int, pintadas: int, t: dict, rotulo: bool = True) -> str:
    cx, cy, r = W / 2, H / 2 - (30 if rotulo else 0), 360
    if partes == 1:
        fatias = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{t["c2"] if pintadas else "#F1EFEA"}" stroke="#2a2a35" stroke-width="8"/>'
    else:
        fatias = ""
        for i in range(partes):
            a0, a1 = -math.pi / 2 + 2 * math.pi * i / partes, -math.pi / 2 + 2 * math.pi * (i + 1) / partes
            x0, y0, x1, y1 = cx + r * math.cos(a0), cy + r * math.sin(a0), cx + r * math.cos(a1), cy + r * math.sin(a1)
            grande = 1 if a1 - a0 > math.pi else 0
            cor = t["c2"] if i < pintadas else "#F1EFEA"
            fatias += (f'<path d="M{cx},{cy} L{x0:.1f},{y0:.1f} A{r},{r} 0 {grande} 1 {x1:.1f},{y1:.1f} Z" fill="{cor}" '
                       f'stroke="#2a2a35" stroke-width="8" stroke-linejoin="round"/>')
    lab = _txt(cx, H - 22, f"{pintadas}/{partes}", 76, t["c1"]) if rotulo else ""
    return _svg(fatias + lab)


def barra(partes: int, pintadas: int, t: dict, rotulo: bool = False) -> str:
    x0, y0, w, h = 140, 290 if not rotulo else 250, W - 280, 260
    passo = w / partes
    corpo = "".join(f'<rect x="{x0 + i * passo:.1f}" y="{y0}" width="{passo:.1f}" height="{h}" fill="{t["c2"] if i < pintadas else "#F1EFEA"}" '
                    f'stroke="#2a2a35" stroke-width="8"/>' for i in range(partes))
    if rotulo:
        corpo += _txt(W / 2, y0 + h + 150, f"{pintadas}/{partes}", 84, t["c1"])
    return _svg(corpo)


def reta(de: float, ate: float, passo: int, pontos: list, t: dict) -> str:
    x0, x1, y = 140, W - 140, H / 2
    corpo = f'<line x1="{x0}" y1="{y}" x2="{x1}" y2="{y}" stroke="#2a2a35" stroke-width="8" stroke-linecap="round"/>'
    for i in range(passo + 1):
        x = x0 + (x1 - x0) * i / passo
        corpo += f'<line x1="{x}" y1="{y - 34}" x2="{x}" y2="{y + 34}" stroke="#2a2a35" stroke-width="7"/>'
        if i in (0, passo):
            corpo += _txt(x, y + 120, f"{de if i == 0 else ate:g}", 68)
    for p in pontos:
        n, d = (int(v) for v in str(p).split("/"))
        x = x0 + (x1 - x0) * (n / d - de) / (ate - de)
        corpo += f'<circle cx="{x}" cy="{y}" r="30" fill="{t["acento"]}" stroke="#2a2a35" stroke-width="6"/>'
        corpo += _txt(x, y - 70, p, 64, t["c1"])
    return _svg(corpo)


def grupos(qtd: int, cada: int, t: dict) -> str:
    corpo, por_linha = "", min(qtd, 4)
    linhas = math.ceil(qtd / por_linha)
    gw, gh = (W - 120) / por_linha, (H - 80) / linhas
    for g in range(qtd):
        gx, gy = 60 + (g % por_linha) * gw, 40 + (g // por_linha) * gh
        corpo += f'<rect x="{gx + 14}" y="{gy + 14}" width="{gw - 28}" height="{gh - 28}" rx="40" fill="#F6F3EC" stroke="{t["c2"]}" stroke-width="6"/>'
        col = math.ceil(math.sqrt(cada))
        r = min(gw, gh) / (col * 3.2)
        for b in range(cada):
            bx = gx + gw / 2 + (b % col - (col - 1) / 2) * r * 2.6
            by = gy + gh / 2 + (b // col - (math.ceil(cada / col) - 1) / 2) * r * 2.6
            corpo += f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="{r:.1f}" fill="{t["acento"]}" stroke="#2a2a35" stroke-width="4"/>'
    return _svg(corpo)


def palavra(texto: str, t: dict) -> str:
    partes = texto.split("-")
    tam = min(220, int(1300 / max(1, len(texto))) * 2)
    larg = W / len(partes)
    cores = [t["c1"], t["c2"]]
    corpo = "".join(_txt(larg * i + larg / 2, H / 2 + tam / 3, p, tam, cores[i % 2], 900) for i, p in enumerate(partes))
    return _svg(corpo)


def gerar(pedido: dict, t: dict) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    chave = hashlib.sha1((json.dumps(pedido, sort_keys=True) + t["c1"] + t["c2"] + t["acento"]).encode()).hexdigest()[:16]
    destino = CACHE / f"{chave}.svg"
    tipo = pedido["desenho"]
    if tipo == "pizza":
        svg = pizza(int(pedido["partes"]), int(pedido.get("pintadas", 0)), t, pedido.get("rotulo", False))
    elif tipo == "barra":
        svg = barra(int(pedido["partes"]), int(pedido.get("pintadas", 0)), t, pedido.get("rotulo", False))
    elif tipo == "reta":
        svg = reta(float(pedido.get("de", 0)), float(pedido.get("ate", 1)), int(pedido.get("passo", 4)), pedido.get("pontos", []), t)
    elif tipo == "grupos":
        svg = grupos(int(pedido["grupos"]), int(pedido["cada"]), t)
    elif tipo == "palavra":
        svg = palavra(str(pedido["texto"]), t)
    else:
        raise ValueError(f"desenho desconhecido: {tipo}")
    destino.write_text(svg, encoding="utf-8")
    return {"arquivo": str(destino), "credito_curto": "", "credito": "", "desenho": True}
