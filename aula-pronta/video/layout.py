"""Monta o HTML de um quadro (frame) da videoaula. Um quadro = uma frase da narração.

Tipos de cena:
  abertura  título grande + imagem no quadro
  imagem    a imagem da frase no quadro (o padrão)
  lista     imagem à esquerda, tópicos à direita (cada frase acende um tópico)
  texto     uma ideia grande escrita no quadro (definição, conta, palavra)
  pergunta  "Pause e responda", com a pergunta no quadro
  creditos  fontes e créditos das imagens
"""
from __future__ import annotations

import html
from pathlib import Path

from temas import ALTURA, AREAS, LARGURA, ZONA_LIBRAS

FONTES = Path(__file__).resolve().parent / "fontes"


def _e(t) -> str:
    return html.escape(str(t or ""))


def _rgba(hexcor: str, a: float) -> str:
    r, g, b = (int(hexcor[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{a})"


def _padrao(t: dict) -> str:
    """Textura quase invisível: tira a cara de fundo chapado sem poluir."""
    if t["padrao"] == "quadradinhos":
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='120' height='120'>"
               "<rect x='8' y='8' width='104' height='104' rx='22' fill='none' stroke='white' stroke-width='3'/></svg>")
    else:
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64'>"
               "<path d='M0 64 L64 0' stroke='white' stroke-width='1.5'/></svg>")
    return "url(\"data:image/svg+xml;utf8," + svg.replace("<", "%3C").replace(">", "%3E").replace("#", "%23") + "\")"


def css(t: dict, formato: str) -> str:
    a = AREAS[formato]
    x, w = a["x"], a["w"]
    raio, borda = t["raio"], t["borda"]
    return f"""
@font-face{{font-family:Nunito;src:url('{(FONTES / "Nunito.ttf").as_uri()}');font-weight:200 1000}}
@font-face{{font-family:Lexend;src:url('{(FONTES / "Lexend.ttf").as_uri()}');font-weight:100 900}}
@font-face{{font-family:Atkinson;src:url('{(FONTES / "AtkinsonHyperlegible-Regular.ttf").as_uri()}');font-weight:400}}
@font-face{{font-family:Atkinson;src:url('{(FONTES / "AtkinsonHyperlegible-Bold.ttf").as_uri()}');font-weight:700}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{LARGURA}px;height:{ALTURA}px;overflow:hidden}}
body{{font-family:'{t["texto"]}',sans-serif;color:#fff;position:relative;
  background:
    radial-gradient(900px 600px at 12% 8%, {_rgba("#FFFFFF", .16)}, transparent 70%),
    radial-gradient(800px 700px at 92% 96%, {_rgba(t["acento"], .22)}, transparent 70%),
    linear-gradient(135deg, {t["c1"]} 0%, {t["c1"]} 30%, {t["c2"]} 100%);}}
body::before{{content:"";position:absolute;inset:0;background-image:{_padrao(t)};opacity:{.07 if t["padrao"] == "quadradinhos" else .06}}}
.topo{{position:absolute;left:{x}px;top:54px;width:{w}px;display:flex;align-items:center;gap:22px}}
.selo{{font:700 30px '{t["texto"]}';padding:10px 22px;border-radius:999px;background:{_rgba("#FFFFFF", .18)};
  border:2px solid {_rgba("#FFFFFF", .35)};white-space:nowrap}}
.marca{{margin-left:auto;font:800 26px '{t["titulo"]}';opacity:.85;display:flex;align-items:center;gap:10px;white-space:nowrap}}
.marca i{{width:18px;height:18px;border-radius:50%;background:{t["acento"]};display:inline-block}}
h1{{position:absolute;left:{x}px;top:126px;width:{w}px;font:{t["peso_titulo"]} 58px/1.08 '{t["titulo"]}';
  text-shadow:0 3px 18px rgba(0,0,0,.25);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.quadro{{position:absolute;left:{x}px;top:218px;width:{w}px;height:596px;border-radius:{raio}px;overflow:hidden;
  background:#fff;box-shadow:0 30px 60px -20px rgba(0,0,0,.45), 0 0 0 {borda}px {_rgba("#FFFFFF", .28)}}}
.fundoimg{{position:absolute;inset:-40px;background-size:cover;background-position:center;filter:blur(36px) saturate(1.1);opacity:.55}}
.img{{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}}
.faixa{{position:absolute;left:28px;top:28px;max-width:80%;font:{t["peso_titulo"]} 44px/1.1 '{t["titulo"]}';
  color:#1b1b1b;background:{t["acento"]};padding:14px 28px;border-radius:{max(10, raio // 2)}px;box-shadow:0 10px 24px rgba(0,0,0,.25)}}
.credito{{position:absolute;right:14px;bottom:10px;font:400 17px Atkinson;color:#fff;background:rgba(0,0,0,.55);
  padding:3px 10px;border-radius:8px;max-width:70%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.legenda{{position:absolute;left:{x}px;top:846px;width:{w}px;min-height:150px;display:flex;align-items:center;
  font:700 40px/1.28 Atkinson;color:#fff;background:rgba(10,10,20,.80);padding:18px 34px;border-radius:{max(12, raio // 2)}px}}
.progresso{{position:absolute;left:{x}px;top:1050px;width:{w}px;height:8px;border-radius:8px;background:{_rgba("#FFFFFF", .22)}}}
.progresso i{{display:block;height:100%;border-radius:8px;background:{t["acento"]}}}
/* quadro de texto, lista e pergunta */
.claro{{background:#FBFAF7;color:#1d1d26}}
.ideia{{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;
  padding:40px 70px;gap:26px}}
.ideia b{{font:{t["peso_titulo"]} 110px/1.05 '{t["titulo"]}';color:{t["c1"]}}}
.ideia span{{font:500 46px/1.25 '{t["texto"]}';color:#2a2a35}}
.lista{{position:absolute;inset:0;display:grid;grid-template-columns:44% 56%}}
.lista .lado{{position:relative;overflow:hidden}}
.lista ul{{list-style:none;padding:44px 48px 44px 40px;display:flex;flex-direction:column;justify-content:center;gap:22px}}
.lista li{{font:600 40px/1.2 '{t["texto"]}';color:#6b6b78;display:flex;gap:18px;align-items:flex-start}}
.lista li::before{{content:"";flex:0 0 22px;height:22px;margin-top:12px;border-radius:{"50%" if t["seg"] == "AI" else "5px"};background:#d4d4dc}}
.lista li.ja{{color:#2a2a35}}
.lista li.ja::before{{background:{t["c2"]}}}
.lista li.agora{{color:#14141c;font-weight:800}}
.lista li.agora::before{{background:{t["acento"]};box-shadow:0 0 0 6px {_rgba(t["acento"], .35)}}}
.pausa{{background:linear-gradient(135deg,{t["acento"]},#fff 140%);color:#1b1b1b}}
.pausa .ideia b{{color:#1b1b1b;font-size:62px}}
.pausa .ideia span{{font-size:52px;font-weight:700;color:#1b1b1b}}
.pausa .icone{{width:120px;height:120px;border-radius:50%;background:#1b1b1b;display:flex;align-items:center;justify-content:center;gap:16px}}
.pausa .icone i{{width:18px;height:54px;border-radius:5px;background:{t["acento"]}}}
.creditos{{position:absolute;inset:0;padding:40px 54px;color:#24242e;font:400 23px/1.35 Atkinson;overflow:hidden}}
.creditos h3{{font:800 30px '{t["titulo"]}';color:{t["c1"]};margin:0 0 10px;column-span:all}}
.creditos p{{margin-bottom:10px;overflow-wrap:anywhere}}
.abertura h1{{top:300px;font-size:92px;white-space:normal;line-height:1.02}}
.abertura .sub{{position:absolute;left:{x}px;top:{300 + 210}px;width:{w}px;font:600 40px '{t["texto"]}';opacity:.92}}
.zona{{position:absolute;left:{ZONA_LIBRAS["x"] + 30}px;top:40px;width:{ZONA_LIBRAS["w"] - 70}px;height:{ALTURA - 80}px;
  border:4px dashed rgba(255,255,255,.7);border-radius:28px;display:flex;align-items:flex-end;justify-content:center;
  padding:30px;font:700 30px Atkinson;text-align:center}}
"""


def _img(q: dict | None) -> str:
    if not q or not q.get("arquivo"):
        return ""
    if q.get("desenho"):  # SVG embutido: assim usa as mesmas letras do vídeo
        svg = Path(q["arquivo"]).read_text(encoding="utf-8").replace("<svg ", '<svg class="img" preserveAspectRatio="xMidYMid meet" ', 1)
        return f'<div style="position:absolute;inset:0;background:#fff"></div><div style="position:absolute;inset:96px 20px 16px 20px">{svg}</div>'
    uri = Path(q["arquivo"]).resolve().as_uri()
    cred = f'<div class="credito">{_e(q.get("credito_curto"))}</div>' if q.get("credito_curto") else ""
    return f'<div class="fundoimg" style="background-image:url(\'{uri}\')"></div><img class="img" src="{uri}">{cred}'


def quadro_html(f: dict, t: dict, formato: str = "libras", previa: bool = False) -> str:
    """f: {tipo, titulo, legenda, imagem, faixa, itens, item_atual, texto, sub, progresso, ano, creditos}"""
    tipo = f.get("tipo", "imagem")
    topo = (f'<div class="topo"><span class="selo">{_e(f.get("ano"))} · {_e(t["curto"])}</span>'
            f'<span class="marca"><i></i>Aula Pronta</span></div>')
    titulo = f'<h1>{_e(f.get("titulo"))}</h1>'
    if tipo == "abertura":
        corpo = (f'<div class="abertura">{titulo}<div class="sub">{_e(f.get("sub"))}</div></div>')
        if f.get("imagem"):  # abertura com imagem: título em cima, imagem no quadro
            corpo = f'{titulo}<div class="quadro">{_img(f.get("imagem"))}<div class="faixa">{_e(f.get("sub"))}</div></div>'
    elif tipo == "texto":
        corpo = (f'{titulo}<div class="quadro claro"><div class="ideia"><b>{_e(f.get("texto"))}</b>'
                 f'<span>{_e(f.get("sub"))}</span></div></div>')
    elif tipo == "pergunta":
        corpo = (f'{titulo}<div class="quadro pausa"><div class="ideia"><div class="icone"><i></i><i></i></div>'
                 f'<b>Pause o vídeo e responda</b><span>{_e(f.get("texto"))}</span></div></div>')
    elif tipo == "lista":
        itens = f.get("itens") or []
        atual = f.get("item_atual", -1)
        lis = "".join(f'<li class="{"agora" if i == atual else "ja" if i < atual else ""}">{_e(it)}</li>' for i, it in enumerate(itens))
        corpo = (f'{titulo}<div class="quadro claro"><div class="lista"><div class="lado">{_img(f.get("imagem"))}</div>'
                 f'<ul>{lis}</ul></div></div>')
    elif tipo == "creditos":
        ps = "".join(f"<p>{_e(c)}</p>" for c in f.get("creditos", []))
        corpo = f'{titulo}<div class="quadro claro"><div class="creditos"><h3>Fontes e créditos das imagens</h3>{ps}</div></div>'
    else:
        faixa = f'<div class="faixa">{_e(f.get("faixa"))}</div>' if f.get("faixa") else ""
        corpo = f'{titulo}<div class="quadro">{_img(f.get("imagem"))}{faixa}</div>'
    legenda = f'<div class="legenda">{_e(f.get("legenda"))}</div>' if f.get("legenda") and tipo != "abertura" or (tipo == "abertura" and f.get("imagem") and f.get("legenda")) else ""
    prog = f'<div class="progresso"><i style="width:{100 * f.get("progresso", 0):.1f}%"></i></div>'
    zona = ('<div class="zona">Intérprete de Libras<br>(espaço reservado)</div>' if previa and formato == "libras" else "")
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{css(t, formato)}</style></head>'
            f'<body>{topo}{corpo}{legenda}{prog}{zona}</body></html>')
