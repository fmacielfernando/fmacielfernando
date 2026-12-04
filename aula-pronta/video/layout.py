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
import re
from pathlib import Path

from temas import ALTURA, AREAS, LARGURA, ZONA_LIBRAS

FONTES = Path(__file__).resolve().parent / "fontes"


def _e(t) -> str:
    return html.escape(str(t or ""))


def _rgba(hexcor: str, a: float) -> str:
    r, g, b = (int(hexcor[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{a})"


def _mistura(a: str, b: str, k: float) -> str:
    """Cor entre a e b (k=0 -> a, k=1 -> b)."""
    ca, cb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * k):02X}" for x, y in zip(ca, cb))


def _padrao(t: dict) -> str:
    """Textura quase invisível: tira a cara de fundo chapado sem poluir."""
    if t["padrao"] == "quadradinhos":
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='120' height='120'>"
               "<rect x='8' y='8' width='104' height='104' rx='22' fill='none' stroke='white' stroke-width='3'/></svg>")
    else:
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64'>"
               "<path d='M0 64 L64 0' stroke='white' stroke-width='1.5'/></svg>")
    return "url(\"data:image/svg+xml;utf8," + svg.replace("<", "%3C").replace(">", "%3E").replace("#", "%23") + "\")"


def _css_fund2(t: dict, x: int, w: int) -> str:
    """Fund 2: linha editorial (documentário), escura, com a cor da matéria como luz e destaque.
    Cantos retos, rótulos em maiúsculas, número da cena, painéis escuros. Combina mais com 11 a 15 anos."""
    pontos = ("url(\"data:image/svg+xml;utf8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='28' height='28'%3E"
              "%3Ccircle cx='2' cy='2' r='1.6' fill='white'/%3E%3C/svg%3E\")")
    ac = t["acento"]
    return f"""
body{{background:
    radial-gradient(1200px 820px at 0% 0%, {_rgba(_mistura(t["c2"], "#FFFFFF", .18), .62)}, transparent 64%),
    radial-gradient(1000px 900px at 100% 100%, {_rgba(_mistura(t["c2"], "#FFFFFF", .10), .50)}, transparent 68%),
    linear-gradient(155deg, {t["c1"]} 0%, {_mistura(t["c1"], "#0B0D13", .55)} 55%, {_mistura(t["c1"], "#0B0D13", .78)} 100%)}}
body::before{{background-image:{pontos};opacity:.07}}
body::after{{content:"";position:absolute;left:0;top:0;width:12px;height:100%;background:linear-gradient({ac}, {_rgba(ac, .15)})}}
.selo{{background:none;border:0;padding:0;border-radius:0;font:600 24px Lexend;letter-spacing:.2em;text-transform:uppercase;color:{ac}}}
.selo em{{font-style:normal;color:rgba(255,255,255,.62)}}
.marca{{font:500 22px Lexend;letter-spacing:.08em;opacity:.7;text-transform:lowercase}}
.marca i{{border-radius:2px;width:12px;height:12px}}
h1{{font:700 56px/1.08 Lexend;letter-spacing:-.01em;text-shadow:none;display:flex;align-items:baseline;gap:22px}}
h1 .t{{min-width:0;overflow:hidden;text-overflow:ellipsis}}
h1 .num{{font:600 30px Lexend;color:#111;background:{ac};padding:4px 12px;border-radius:3px;letter-spacing:.04em;transform:translateY(-8px)}}
.quadro{{border-radius:6px;box-shadow:0 30px 70px -25px rgba(0,0,0,.8), 0 0 0 1px rgba(255,255,255,.14);background:#FFFFFF}}
.faixa{{border-radius:2px;font:700 36px/1.1 Lexend;text-transform:uppercase;letter-spacing:.04em;left:0;top:28px;padding:12px 26px 12px 30px;
  clip-path:polygon(0 0,100% 0,calc(100% - 18px) 100%,0 100%)}}
.credito{{border-radius:2px}}
.legenda{{border-radius:4px;background:rgba(8,10,15,.86);border-left:10px solid {ac};padding-left:32px}}
.progresso{{height:6px;border-radius:0;background:rgba(255,255,255,.14)}}
.progresso i{{border-radius:0}}
.claro{{background:#FFFFFF;color:#1d1f27}}
.ideia{{align-items:flex-start;text-align:left;padding:60px 80px;border-left:14px solid {ac}}}
.ideia b{{font:700 88px/1.05 Lexend;color:#14161D;letter-spacing:-.015em}}
.ideia span{{color:#3a3d48;font:400 42px/1.3 Lexend}}
.lista li{{color:#9a9cab;font:500 38px/1.2 Lexend}}
.lista li::before{{border-radius:2px;background:#d4d6de}}
.lista li.ja{{color:#3a3d48}}
.lista li.agora{{color:#111;font-weight:700}}
.pausa{{background:#FFFFFF;color:#111}}
.pausa .ideia b{{color:{t["c1"]};font:600 32px Lexend;letter-spacing:.2em;text-transform:uppercase}}
.pausa .ideia span{{color:#111;font:700 54px/1.2 Lexend}}
.pausa .icone{{background:{ac};border-radius:6px;width:96px;height:96px}}
.pausa .icone i{{background:#111;width:16px;height:44px;border-radius:2px}}
.creditos{{color:#2b2d36}}
.creditos h3{{color:{t["c1"]};font:600 26px Lexend;letter-spacing:.16em;text-transform:uppercase}}
.abertura h1{{font-size:96px;display:block;letter-spacing:-.02em}}
.abertura .kicker{{position:absolute;left:{x}px;top:236px;font:600 28px Lexend;letter-spacing:.24em;text-transform:uppercase;color:{ac}}}
.abertura .sub{{font:400 40px Lexend;color:rgba(255,255,255,.8);border-left:6px solid {ac};padding-left:24px}}
"""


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
.foto{{position:absolute;inset:26px 26px 44px 26px;width:calc(100% - 52px);height:calc(100% - 70px);object-fit:contain}}
.img{{position:absolute;inset:0;width:100%;height:100%;object-fit:contain}}
.faixa{{position:absolute;left:28px;top:28px;max-width:80%;font:{t["peso_titulo"]} 44px/1.1 '{t["titulo"]}';
  color:#1b1b1b;background:{t["acento"]};padding:14px 28px;border-radius:{max(10, raio // 2)}px;box-shadow:0 10px 24px rgba(0,0,0,.25)}}
.credito{{position:absolute;right:14px;bottom:8px;font:400 17px Atkinson;color:#5a5d68;background:none;
  padding:3px 10px;border-radius:8px;max-width:70%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.legenda{{position:absolute;left:{x}px;top:846px;width:{w}px;min-height:150px;display:flex;align-items:center;
  font:700 40px/1.28 Atkinson;color:#fff;background:rgba(10,10,20,.80);padding:18px 34px;border-radius:{max(12, raio // 2)}px}}
.progresso{{position:absolute;left:{x}px;top:1050px;width:{w}px;height:8px;border-radius:8px;background:{_rgba("#FFFFFF", .22)}}}
.progresso i{{display:block;height:100%;border-radius:8px;background:{t["acento"]}}}
/* quadro de texto, lista e pergunta */
.claro{{background:#FFFFFF;color:#1d1d26}}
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
.creditos p{{margin-bottom:10px;overflow-wrap:anywhere;break-inside:avoid}}
.abertura h1{{top:300px;font-size:92px;white-space:normal;line-height:1.02}}
.abertura .sub{{position:absolute;left:{x}px;top:{300 + 210}px;width:{w}px;font:600 40px '{t["texto"]}';opacity:.92}}
.zona{{position:absolute;left:{ZONA_LIBRAS["x"] + 30}px;top:40px;width:{ZONA_LIBRAS["w"] - 70}px;height:{ALTURA - 80}px;
  border:4px dashed rgba(255,255,255,.7);border-radius:28px;display:flex;align-items:flex-end;justify-content:center;
  padding:30px;font:700 30px Atkinson;text-align:center}}
""" + (_css_fund2(t, x, w) if t["seg"] == "AF" else "")


def _img(q: dict | None) -> str:
    if not q or not q.get("arquivo"):
        return ""
    if q.get("desenho"):  # SVG embutido: assim usa as mesmas letras do vídeo
        svg = Path(q["arquivo"]).read_text(encoding="utf-8").replace("<svg ", '<svg class="img" preserveAspectRatio="xMidYMid meet" ', 1)
        return f'<div style="position:absolute;inset:0;background:#fff"></div><div style="position:absolute;inset:96px 20px 16px 20px">{svg}</div>'
    uri = Path(q["arquivo"]).resolve().as_uri()
    cred = f'<div class="credito">{_e(q.get("credito_curto"))}</div>' if q.get("credito_curto") else ""
    return f'<img class="foto" src="{uri}">{cred}'


ANIMACAO = """
// Animação de entrada do quadro. O motor congela o tempo e fotografa quadro a quadro:
// __anim.preparar() cria as animações (pausadas) e devolve a duração; __anim.tempo(s) leva tudo ao instante s.
window.__anim = {
  preparar() {
    if (!document.body.classList.contains('entra')) return 0;
    const fim = [];
    const ani = (el, kf, o) => { const a = el.animate(kf, Object.assign({fill: 'both', easing: 'cubic-bezier(.2,.8,.2,1)'}, o)); a.pause();
      fim.push(((o.delay || 0) + o.duration) / 1000); };
    document.querySelectorAll('.foto').forEach(el => ani(el, [{opacity: 0, transform: 'scale(.88) translateY(36px)'}, {opacity: 1, transform: 'none'}], {duration: 750}));
    document.querySelectorAll('.quadro svg').forEach(svg => {   // desenho: cada traço é desenhado, depois pintado
      // lousa: só os desenhos novos desta fala são traçados; os outros já estavam lá
      const novos = svg.hasAttribute('data-lousa') || svg.querySelector('[data-novo]') ? [...svg.querySelectorAll('[data-novo]')] : [svg];
      novos.forEach((grupo, g) => {
        const tracos = [...grupo.querySelectorAll('path,line,circle,rect,polyline,polygon,ellipse')]
          .filter(e => (e.getAttribute('stroke') || 'none') !== 'none');
        const n = Math.max(1, tracos.length), total = Math.min(2400, 600 + n * 110), cada = Math.max(380, 1.7 * total / n);
        tracos.forEach((e, k) => {
          const L = e.getTotalLength ? Math.ceil(e.getTotalLength()) + 2 : 2000, d0 = 0.8 * total * k / n;
          e.style.strokeDasharray = L;
          ani(e, [{strokeDashoffset: L}, {strokeDashoffset: 0}], {duration: cada, delay: d0, easing: 'ease-in-out'});
          if ((e.getAttribute('fill') || 'none') !== 'none') ani(e, [{fillOpacity: 0}, {fillOpacity: 1}], {duration: 380, delay: d0 + 0.75 * cada});
        });
        grupo.querySelectorAll('[data-pinta]').forEach(e => ani(e, [{fillOpacity: 0}, {fillOpacity: 1}], {duration: 500, delay: 0.85 * total}));
        grupo.querySelectorAll('image').forEach(e => ani(e, [{opacity: 0, transform: 'scale(.85)', transformOrigin: 'center', transformBox: 'fill-box'}, {opacity: 1, transform: 'none', transformOrigin: 'center', transformBox: 'fill-box'}], {duration: 700}));
        grupo.querySelectorAll('text').forEach(e => ani(e, [{opacity: 0, transform: 'translateY(10px)'}, {opacity: 1, transform: 'none'}], {duration: 420, delay: 0.75 * total}));
      });
    });
    document.querySelectorAll('.faixa').forEach(el => ani(el, [{opacity: 0, transform: 'translateX(-50px)'}, {opacity: 1, transform: 'none'}], {duration: 520, delay: 380}));
    document.querySelectorAll('.lista li.agora').forEach(el => ani(el, [{opacity: .25, transform: 'translateX(26px)'}, {opacity: 1, transform: 'none'}], {duration: 520}));
    document.querySelectorAll('.ideia > *').forEach((el, k) => ani(el, [{opacity: 0, transform: 'translateY(30px)'}, {opacity: 1, transform: 'none'}], {duration: 600, delay: 160 * k}));
    return fim.length ? Math.max(...fim) : 0;
  },
  tempo(s) { document.getAnimations().forEach(a => { a.currentTime = s * 1000; }); }
};
"""


def quadro_html(f: dict, t: dict, formato: str = "libras", previa: bool = False, entrada: bool = False) -> str:
    """f: {tipo, titulo, legenda, imagem, faixa, itens, item_atual, texto, sub, progresso, ano, creditos}"""
    tipo = f.get("tipo", "imagem")
    f2 = t["seg"] == "AF"
    selo = (f'{_e(t["curto"])} <em>/ {_e(f.get("ano"))}</em>' if f2 else f'{_e(f.get("ano"))} · {_e(t["curto"])}')
    topo = (f'<div class="topo"><span class="selo">{selo}</span>'
            f'<span class="marca"><i></i>Aula Pronta</span></div>')
    num = f'<span class="num">{f["cena"] + 1:02d}</span>' if f2 and isinstance(f.get("cena"), int) and tipo not in ("abertura", "creditos") else ""
    titulo = f'<h1>{num}<span class="t">{_e(f.get("titulo"))}</span></h1>'
    if tipo == "abertura":
        kicker = '<div class="kicker">Videoaula</div>' if f2 else ""
        corpo = (f'<div class="abertura">{kicker}<h1>{_e(f.get("titulo"))}</h1><div class="sub">{_e(f.get("sub"))}</div></div>')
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
        # na tela: título, autor, licença e banco (os links completos ficam na prévia e no info.json)
        cs = [re.sub(r"\s*https?://commons\.wikimedia\.org/\S+", " Wikimedia Commons.", c).strip() for c in f.get("creditos", [])]
        ps = "".join(f"<p>{_e(c)}</p>" for c in cs)
        carga = sum(len(c) for c in cs) + 60 * len(cs)  # linhas longas e muitas linhas pedem letra menor
        colunas = 2 if carga > 1100 else 1  # muitos créditos: duas colunas antes de diminuir a letra
        tam = 23 if carga < 1100 * colunas else max(15, int(23 * (1100 * colunas / carga) ** 0.5))
        if colunas == 2:
            tam = min(tam, 19)
        corpo = f'{titulo}<div class="quadro claro"><div class="creditos" style="font-size:{tam}px;column-count:{colunas};column-gap:40px"><h3>Fontes e créditos das imagens</h3>{ps}</div></div>'
    else:
        faixa = f'<div class="faixa">{_e(f.get("faixa"))}</div>' if f.get("faixa") else ""
        corpo = f'{titulo}<div class="quadro">{_img(f.get("imagem"))}{faixa}</div>'
    tam_leg = 40 if len(f.get("legenda") or "") <= 130 else 35 if len(f.get("legenda") or "") <= 175 else 31  # cabe em 3 linhas
    legenda = f'<div class="legenda" style="font-size:{tam_leg}px">{_e(f.get("legenda"))}</div>' if f.get("legenda") and tipo != "abertura" or (tipo == "abertura" and f.get("imagem") and f.get("legenda")) else ""
    prog = f'<div class="progresso"><i style="width:{100 * f.get("progresso", 0):.1f}%"></i></div>'
    zona = ('<div class="zona">Intérprete de Libras<br>(espaço reservado)</div>' if previa and formato == "libras" else "")
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>{css(t, formato)}</style></head>'
            f'<body class="{"entra" if entrada else ""}">{topo}{corpo}{legenda}{prog}{zona}<script>{ANIMACAO}</script></body></html>')
