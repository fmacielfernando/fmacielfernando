"""Gera previa/dist: a plataforma rodando só no navegador (sem servidor, modo modelo), para ver no celular."""
import json, os, re, shutil, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(AQUI)
sys.path.insert(0, RAIZ)
import ferramentas as f  # noqa: E402
import gerador as g      # noqa: E402

DIST = os.path.join(AQUI, "dist")
shutil.rmtree(DIST, ignore_errors=True)
os.makedirs(os.path.join(DIST, "jogos"))
WEB = os.path.join(RAIZ, "web")

base_p = [("Olá, amiguinhos! Hoje é dia de {tema}!", "Personagem fofo acenando, fundo colorido", "Oba! {tema}!"),
          ("Olhe bem! Você conhece {tema}?", "Objeto grande e colorido do tema no centro", "Você conhece?"),
          ("Vamos fazer juntos? Bata palmas!", "Crianças diversas batendo palmas", "Palmas! 👏"),
          ("Repita comigo: {tema}! Muito bem!", "Balão de fala com a palavra do tema em letra bastão", "{tema}"),
          ("Agora mostre para o amigo do lado!", "Duas crianças sorrindo, uma usando Libras", "Mostre ao amigo!"),
          ("Tchau, tchau! Até a próxima!", "Personagem acenando, confetes", "Tchau! 👋")]
mod = g.plano_modelo({"tema": "{tema}", "seg": "AI", "ano": "5º ano", "comp": "Matemática", "aulas": 4, "minutos": 50})
ativ = f.modelo("atividade", {"seg": "AI", "ano": "", "comp": ""}, {"tema": "{tema}"})["blocos"]
rot_g = [(c["narracao"].replace("{tema}", "{tema}"), c["audiodescricao"], c["texto_na_tela"]) for c in g.roteiro_modelo("{tema}", "", "", 6)["cenas"]]
son = {k: f.modelo("sondagem", t, {})["blocos"][0]["itens"] for k, t in
       {"EI": {"seg": "EI"}, "MA": {"seg": "AI", "comp": "Matemática"}, "LP": {"seg": "AI", "comp": "Língua Portuguesa"}}.items()}
dados = {
    "curriculo": g.CURRICULO, "acervo": g.ACERVO, "sequencias": g.SEQUENCIAS, "diversidade": g.DIVERSIDADE,
    "gatilhos": g._GATILHOS, "focos": {k: sorted(v) for k, v in f.FOCOS.items()},
    "videoaulas": json.load(open(os.path.join(RAIZ, "dados", "videoaulas.json"), encoding="utf-8")),
    "ferr": {"momentos": g.MOMENTOS, "dua": mod["dua"], "acessibilidade": mod["acessibilidade"], "avaliacao": mod["avaliacao"],
             "dicas": mod["dicas_para_criar"], "inclusao": f.INCLUSAO, "foco": f.FOCO, "aula_vaga": f.AULA_VAGA, "aspectos": f.ASPECTOS,
             "niveis": f.NIVEIS_RELATORIO, "recados": f.RECADOS, "rubrica": f.RUBRICA, "atividade": ativ, "sondagem": son,
             "questoes": ["Observe a imagem e responda: ...", "Complete: ...", "Marque a alternativa correta: ...", "Explique com suas palavras: ...",
                          "Resolva e mostre como pensou (desenho, conta ou texto): ...", "Relacione as colunas: ...", "Verdadeiro ou falso? Corrija as falsas: ...", "Crie um exemplo de ...: ..."],
             "roteiro_pequenos": base_p, "roteiro_grandes": rot_g},
}
open(os.path.join(DIST, "dados.js"), "w", encoding="utf-8").write("window.DADOS=" + json.dumps(dados, ensure_ascii=False) + ";")
shutil.copy(os.path.join(AQUI, "api-local.js"), DIST)
for nome in ("estilo.css", "acess.js", "app.js", "offline.js", "opiniao.js"):
    shutil.copy(os.path.join(WEB, nome), DIST)


def links(html, prefixo=""):
    html = html.replace('href="/app#', f'href="{prefixo}index.html#').replace('href="/app"', f'href="{prefixo}index.html"')
    html = html.replace('href="/"', f'href="{prefixo}inicio.html"').replace('href="../app#', 'href="../index.html#')
    return html


app = open(os.path.join(WEB, "app.html"), encoding="utf-8").read()
app = app.replace('<script src="offline.js"></script>', '<script src="dados.js"></script>\n<script src="api-local.js"></script>\n<script src="offline.js"></script>')
app = app.replace('<main class="wrap">', '<main class="wrap">\n  <p class="aviso">👀 Prévia: funciona sem IA (modo modelo). Imprimir, offline real e envio de vídeo só na versão instalada.</p>', 1)
open(os.path.join(DIST, "index.html"), "w", encoding="utf-8").write(links(app))
open(os.path.join(DIST, "inicio.html"), "w", encoding="utf-8").write(links(open(os.path.join(WEB, "index.html"), encoding="utf-8").read()))
open(os.path.join(DIST, "viabilidade.html"), "w", encoding="utf-8").write(links(open(os.path.join(WEB, "viabilidade.html"), encoding="utf-8").read()))
for j in os.listdir(os.path.join(WEB, "jogos")):
    open(os.path.join(DIST, "jogos", j), "w", encoding="utf-8").write(links(open(os.path.join(WEB, "jogos", j), encoding="utf-8").read(), "../"))
print("ok:", sorted(os.listdir(DIST)))
