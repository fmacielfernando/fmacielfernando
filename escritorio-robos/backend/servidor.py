"""
Servidor de estado do Escritório dos Robôs.

Lê o que cada robô está fazendo e envia para o navegador por WebSocket.
Ele NÃO opera: só observa. Quem abre e fecha ordens são os seus robôs
(EAs no MetaTrader 5, scripts Python etc.).

Modos:
  python servidor.py --modo sim       # dados aleatórios, funciona em qualquer PC
  python servidor.py --modo papel     # robôs operam de verdade as estratégias, com preço real e ordens simuladas
  python servidor.py --modo testnet   # idem, com ordens reais na Binance de teste (precisa de chaves)
  python servidor.py --modo mt5       # lê um terminal MetaTrader 5 aberto (só Windows)

As estratégias ficam em estrategias.py; teste antes com:  python backtest.py

Depois abra:  http://localhost:8000/?ws=auto
(o próprio servidor entrega a página; servir por http também é o que
permite o YouTube tocar na TV do escritório)

O histórico (operações fechadas e a curva do dia) fica num banco SQLite,
por padrão backend/historico.db (mude com --banco). Ele sobrevive a recarregar
a página e a reiniciar o servidor. Consultas prontas:
  GET /api/operacoes?robo=orion&dias=7     operações fechadas
  GET /api/dias?n=30                       resultado por dia e por robô

No modo mt5 cada robô é identificado pelo "magic number" que o EA usa nas
ordens. Ajuste a lista ROBOS abaixo (os ids precisam ser os mesmos do index.html).
"""
import argparse
import os
import asyncio
import json
import random
import shutil
import re
import socket
import sys
import threading
import urllib.request
import webbrowser
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi import Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
import hashlib
import hmac
from fastapi.staticfiles import StaticFiles
import uvicorn

from banco import Banco, inicio_do_dia

ROBOS = [
    {"id": "orion", "magic": 1001, "simbolo": "BTCUSD"},
    {"id": "vega", "magic": 1002, "simbolo": "XAUUSD"},
    {"id": "atlas", "magic": 1003, "simbolo": "EURUSD"},
    {"id": "lyra", "magic": 1004, "simbolo": "US500"},
    {"id": "sirius", "magic": 1005, "simbolo": "ETHUSD"},
]

SALDO_INICIAL_SIM = 10000.0
PASTA = Path(__file__).resolve().parent

ATENDIMENTOS = []          # andares de atendimento (salão, loja...): atendimento/backend/servico.py
DEMOS = []                 # negócios de exemplo da demonstração pública (/demo)
PLAT = None                # clientes que assinam (atendimento/backend/plataforma.py); só com --senha faz sentido isolar
ASSINANTES: dict = {}      # slug -> Servico dos clientes
TAREFAS_CLIENTE: dict = {}
BACKUP = None              # cópia de segurança diária (backend/backup.py)
DADOS = os.environ.get("ESCRITORIO_DADOS")       # servidor na nuvem: configurações e bancos ficam fora da pasta do programa
ARQUIVOS_DO_NEGOCIO = ("negocio.json", "conhecimento.md", "catalogo.csv", "frete.csv")


def pasta_negocio(nome: str, origem: Path) -> Path:
    """Sem ESCRITORIO_DADOS: usa a pasta do programa (como sempre). Com ela: usa DADOS/nome, criada a partir do exemplo
    na primeira vez. Assim, atualizar o programa nunca apaga o que o dono configurou pelo painel."""
    if not DADOS:
        return origem
    destino = Path(DADOS) / nome
    if not (destino / "negocio.json").exists():
        destino.mkdir(parents=True, exist_ok=True)
        for arq in ARQUIVOS_DO_NEGOCIO:
            if (origem / arq).exists():
                shutil.copy2(origem / arq, destino / arq)
    return destino


@asynccontextmanager
async def ciclo_de_vida(_app):
    tarefas = []
    if fonte is not None:
        tarefas.append(asyncio.create_task(laco()))
    for a in ATENDIMENTOS + DEMOS:
        tarefas.append(asyncio.create_task(a.laco()))
    for slug, s in list(ASSINANTES.items()):
        TAREFAS_CLIENTE[slug] = asyncio.create_task(s.laco())
    if PLAT is not None:
        tarefas.append(asyncio.create_task(laco_plataforma()))
    if BACKUP is not None:
        tarefas.append(asyncio.create_task(laco_backup()))
    yield
    for t in tarefas + list(TAREFAS_CLIENTE.values()):
        t.cancel()


async def laco_plataforma():
    """A cada 10 minutos: faturas vencidas, fim de teste, cancelamentos agendados -> liga ou pausa os robôs."""
    while True:
        try:
            await asyncio.to_thread(PLAT.sincronizar)          # Asaas: confere as cobranças (se estiver ligado)
            await asyncio.to_thread(aplicar_situacoes)
        except Exception as erro:
            print("Plataforma: erro ao atualizar situações:", erro)
        await asyncio.sleep(600)


def fazer_backup(motivo: str = "automática") -> dict:
    r = BACKUP.fazer(motivo)
    print(f"Cópia de segurança: {r['nome']} ({r['arquivos']} arquivos, {r['tamanho'] // 1024} KB)")
    if BACKUP.config()["telegram"]:
        try:
            import avisos
            r["telegram"] = BACKUP.mandar_telegram(r["nome"], avisos.ler_config())
        except Exception as erro:
            r["telegram"] = f"falhou: {type(erro).__name__}"
        BACKUP._marcar(ultimo_telegram=r["telegram"])
    return r


async def laco_backup():
    """Confere a cada 10 minutos se já é hora da cópia do dia (padrão: 3h da manhã)."""
    await asyncio.sleep(30)
    while True:
        try:
            if BACKUP.precisa():
                await asyncio.to_thread(fazer_backup)
        except Exception as erro:
            print("Cópia de segurança falhou:", erro)
        await asyncio.sleep(600)


app = FastAPI(lifespan=ciclo_de_vida)
clientes: set[WebSocket] = set()
banco: Optional[Banco] = None
fonte = None


async def transmitir(msg: dict) -> None:
    dado = json.dumps(msg)
    for ws in list(clientes):
        try:
            await ws.send_text(dado)
        except Exception:
            clientes.discard(ws)


# ---------------- senha (para abrir de outros aparelhos: celular, servidor na nuvem) ----------------
SENHA: Optional[str] = None


def chave_da_senha() -> str:
    return hashlib.sha256(f"escritorio-robos:{SENHA}".encode()).hexdigest()


def autorizado(cookies) -> bool:
    """O administrador (dono da plataforma)."""
    return SENHA is None or hmac.compare_digest(cookies.get("chave", ""), chave_da_senha())


def cliente_da_sessao(cookies):
    return PLAT.sessao(cookies.get("sessao")) if PLAT is not None else None


def autorizado_negocio(cookies, slug) -> bool:
    """Administrador, ou o assinante dono deste negócio."""
    if autorizado(cookies):
        return True
    c = cliente_da_sessao(cookies)
    return bool(c and c["slug"] == slug)


CLIENTE_PODE = ("/", "/index.html", "/painel", "/painel.html", "/painel.webmanifest", "/sw-painel.js", "/icone-192.png",
                "/icone-512.png", "/sair", "/api/painel/negocios", "/api/painel/audio", "/api/conta")


def cliente_pode(caminho: str, metodo: str, slug: str) -> bool:
    if caminho in CLIENTE_PODE or caminho.startswith(("/modelos/", "/api/conta/")):
        return True
    if caminho == "/api/painel/ia":
        return metodo == "GET"                   # a chave da IA é da plataforma: só o administrador troca
    return caminho.startswith((f"/api/painel/{slug}/", f"/api/{slug}/"))


PAGINA_ENTRAR = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Escritório dos Robôs</title><style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#0a0f3a;color:#eef1ff;font:16px system-ui,sans-serif}
form{background:#0d1340;border:1.5px solid #c9a54a;border-radius:16px;padding:24px;width:min(320px,90vw)}h1{margin:0 0 14px;font-size:22px}
input,button{width:100%;box-sizing:border-box;height:44px;border-radius:10px;font-size:16px}input{border:1px solid #556;background:#060a2a;color:#fff;padding:0 12px}
button{margin-top:10px;border:1.5px solid #c9a54a;background:#c9a54a;color:#1a1300;font-weight:600}p{color:#ff8a95;min-height:1.2em;margin:8px 0 0}</style></head>
<body><form method="post" action="/entrar"><h1>Escritório dos Robôs</h1><input type="email" name="email" placeholder="E-mail" autocomplete="username" style="margin-bottom:10px">
<input type="password" name="senha" placeholder="Senha" autocomplete="current-password"><small style="display:block;color:#9aa3d0;margin-top:8px">Clientes: entre com o e-mail e a senha que receberam. Administrador: deixe o e-mail em branco.</small>
<button>Entrar</button><p>{erro}</p></form></body></html>"""


@app.middleware("http")
async def exigir_senha(request: Request, call_next):
    caminho = request.url.path
    livre = (caminho in ("/entrar", "/privacidade", "/inicio.html", "/inicio-3d.jpg", "/icone-192.png", "/api/quem-sou",
                         "/radar", "/api/radar/lista", "/api/radar/contagem")
             or (caminho == "/" and "ws" not in request.query_params)                                # página inicial
             or caminho.startswith(("/webhook/", "/orcamento/"))       # Meta e clientes
             or (DEMOS and (caminho in ("/demo", "/demo/", "/icone-192.png") or caminho.startswith("/modelos/")
                            or (caminho.startswith("/api/demo-") and caminho.endswith(("/simulador", "/simulador-chat"))))))
    request.state.admin = autorizado(request.cookies)
    request.state.cliente = None if request.state.admin else cliente_da_sessao(request.cookies)
    if livre or request.state.admin:
        return await call_next(request)
    c = request.state.cliente
    if c:
        if cliente_pode(caminho, request.method, c["slug"]):
            return await call_next(request)
        if caminho.startswith("/api/"):
            return JSONResponse({"erro": "sem permissão"}, status_code=403)
        return RedirectResponse("/painel", status_code=303)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"erro": "senha necessária"}, status_code=401)
    return RedirectResponse("/entrar", status_code=303)


@app.get("/entrar")
async def entrar_pagina():
    return HTMLResponse(PAGINA_ENTRAR.replace("{erro}", ""))


@app.post("/entrar")
async def entrar(request: Request):
    from urllib.parse import parse_qs
    form = parse_qs((await request.body()).decode())
    senha, email = form.get("senha", [""])[0], form.get("email", [""])[0].strip()
    if email:                                      # assinante
        c = PLAT.login(email, senha) if PLAT is not None else None
        if not c:
            await asyncio.sleep(1)
            return HTMLResponse(PAGINA_ENTRAR.replace("{erro}", "E-mail ou senha errados."), status_code=401)
        r = RedirectResponse("/painel", status_code=303)
        r.set_cookie("sessao", PLAT.criar_sessao(c["id"]), max_age=30 * 86400, httponly=True, samesite="lax",
                     secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
        r.delete_cookie("chave")
        return r
    if SENHA is None or not hmac.compare_digest(senha, SENHA):
        await asyncio.sleep(1)                       # atrasa quem tenta adivinhar
        return HTMLResponse(PAGINA_ENTRAR.replace("{erro}", "Senha errada."), status_code=401)
    r = RedirectResponse("/", status_code=303)
    r.set_cookie("chave", chave_da_senha(), max_age=365 * 86400, httponly=True, samesite="lax")
    return r


def _so_admin(request: Request):
    if not getattr(request.state, "admin", False):
        raise HTTPException(403, "Só o administrador.")


@app.get("/api/admin/backups")
async def backups_lista(request: Request):
    _so_admin(request)
    if BACKUP is None:
        return {"ligado": False, "copias": []}
    c = BACKUP.config()
    return {**c, "copias": [{k: v for k, v in x.items() if k != "data"} for x in BACKUP.lista()],
            "pasta": str(BACKUP.pasta)}


@app.post("/api/admin/backups")
async def backups_acao(request: Request):
    _so_admin(request)
    if request.headers.get("x-painel") != "1" or BACKUP is None:
        raise HTTPException(403, "Pedido recusado.")
    d = await request.json()
    if d.get("acao") == "agora":
        try:
            return {"ok": True, **(await asyncio.to_thread(fazer_backup, "feita pelo administrador"))}
        except Exception as erro:
            return {"ok": False, "erro": f"{type(erro).__name__}: {erro}"}
    return {"ok": True, "config": BACKUP.salvar_config(d)}


@app.get("/api/admin/backups/{nome}")
async def backups_baixar(request: Request, nome: str):
    _so_admin(request)
    arq = BACKUP.caminho(nome) if BACKUP is not None else None
    if not arq:
        raise HTTPException(404, "Cópia não encontrada.")
    return FileResponse(arq, media_type="application/zip", filename=nome)


@app.get("/")
async def pagina_inicial(request: Request):
    """Página inicial: visitante vê a apresentação (Entrar / Demonstração); o administrador vê os atalhos;
    o cliente vai para o painel dele. /?ws=auto continua abrindo o escritório 3D."""
    if "ws" in request.query_params:
        if not getattr(request.state, "admin", False) and not getattr(request.state, "cliente", None):
            return RedirectResponse("/entrar", status_code=303)
        return FileResponse(PASTA.parent / "index.html", media_type="text/html")
    return FileResponse(PASTA.parent / "inicio.html", media_type="text/html")


@app.get("/api/quem-sou")
async def quem_sou(request: Request):
    c = getattr(request.state, "cliente", None)
    if getattr(request.state, "admin", False):
        return {"papel": "admin", "com_senha": SENHA is not None}
    return {"papel": "cliente", "negocio": c["negocio"]} if c else {"papel": "visitante"}


@app.get("/sair")
async def sair():
    r = RedirectResponse("/entrar", status_code=303)
    r.delete_cookie("sessao")
    r.delete_cookie("chave")
    return r


def aplicar_situacoes():
    """Liga ou pausa os robôs de cada assinante conforme a assinatura (teste, em dia, atrasado, suspenso, cancelado)."""
    for slug, pausado in PLAT.atualizar_situacoes():
        s = ASSINANTES.get(slug)
        if s is not None:
            s.suspenso = pausado


def ligar_assinante(c: dict):
    import servico as servico_atendimento
    pasta = PLAT.pasta_do_cliente(c["slug"])
    s = servico_atendimento.registrar(app, str(pasta), autorizado_negocio, pasta, c["slug"])
    ASSINANTES[c["slug"]] = s
    return s


async def ao_criar_assinante(c: dict):
    s = ligar_assinante(c)
    TAREFAS_CLIENTE[c["slug"]] = asyncio.create_task(s.laco())


def ao_excluir_assinante(slug: str):
    import servico as servico_atendimento
    servico_atendimento.remover(slug)
    ASSINANTES.pop(slug, None)
    t = TAREFAS_CLIENTE.pop(slug, None)
    if t:
        t.cancel()


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    if not autorizado(ws.cookies):
        await ws.close(code=1008)
        return
    await ws.accept()
    # quem acabou de conectar recebe o histórico guardado no banco
    await ws.send_text(json.dumps(historico()))
    clientes.add(ws)
    try:
        while True:
            await ws.receive_text()  # mantém a conexão aberta
    except WebSocketDisconnect:
        clientes.discard(ws)


def agora() -> str:
    return datetime.now().strftime("%H:%M")


def historico() -> dict:
    robos = {}
    for rid in [r["id"] for r in ROBOS]:
        pnl, ops = banco.resumo_hoje(rid)
        robos[rid] = {
            "hist": [{k: o[k] for k in ("hora", "lado", "pnl")} for o in banco.operacoes(rid, inicio_do_dia(), 10)],
            "pnlDia": pnl,
            "opsDia": ops,
            "dias": [{k: d[k] for k in ("data", "pnl", "ops")} for d in banco.dias(rid, 7)],
        }
    return {"tipo": "historico", "curva": banco.curva_hoje(), "robos": robos}


@app.get("/api/operacoes")
async def api_operacoes(robo: Optional[str] = None, dias: int = 7, limite: int = 500):
    desde = inicio_do_dia() - (dias - 1) * 86400
    return banco.operacoes(robo, desde, limite)


def id_do_canal(html: str) -> Optional[str]:
    for padrao in (
        r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"',
        r'"externalId":"(UC[\w-]{22})"',
        r'"channelId":"(UC[\w-]{22})"',
    ):
        m = re.search(padrao, html)
        if m:
            return m.group(1)
    return None


@app.get("/api/youtube-canal")
async def api_youtube_canal(u: str):
    """Converte youtube.com/@nome (ou /c/, /user/) no ID do canal (UC…), que é o que o player embutido aceita."""
    m = re.search(r"youtube\.com/(@[\w.\-]+|c/[\w.\-]+|user/[\w.\-]+)", u) or re.fullmatch(r"\s*(@[\w.\-]+)\s*", u)
    if not m:
        return JSONResponse({"erro": "link de canal não reconhecido"}, status_code=400)
    req = urllib.request.Request(
        f"https://www.youtube.com/{m.group(1)}",
        headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "pt-BR,pt;q=0.9", "Cookie": "SOCS=CAI"},  # SOCS pula a tela de consentimento
    )
    try:
        html = await asyncio.to_thread(lambda: urllib.request.urlopen(req, timeout=10).read().decode("utf-8", "ignore"))
    except Exception as erro:
        return JSONResponse({"erro": f"não consegui abrir o YouTube: {erro}"}, status_code=502)
    canal = id_do_canal(html)
    if not canal:
        return JSONResponse({"erro": "ID do canal não encontrado na página"}, status_code=404)
    return {"canal": canal}


@app.get("/api/dias")
async def api_dias(robo: Optional[str] = None, n: int = 30):
    return banco.dias(robo, n, incluir_hoje=True)


@app.get("/relatorio")
async def relatorio_pagina():
    """Relatório por dia e por robô (só o administrador: o middleware já barra o resto)."""
    return FileResponse(PASTA.parent / "relatorio.html", media_type="text/html")


# ---------------- fonte: simulação ----------------
class FonteSimulada:
    def __init__(self, banco: Banco):
        self.banco = banco
        self.e = {}
        for r in ROBOS:  # retoma de onde parou, lendo o banco
            pnl, ops = banco.resumo_hoje(r["id"])
            hist = [{k: o[k] for k in ("hora", "lado", "pnl")} for o in banco.operacoes(r["id"], inicio_do_dia(), 10)]
            saldo = round(SALDO_INICIAL_SIM + banco.total_geral(r["id"]), 2)
            self.e[r["id"]] = {"saldo": saldo, "pnlDia": pnl, "opsDia": ops, "aberto": None, "hist": hist}
        self.fim = {}
        self.dia = inicio_do_dia()

    def passo(self):
        fechados = []
        if inicio_do_dia() != self.dia:  # virou o dia: zera o realizado
            self.dia = inicio_do_dia()
            for e in self.e.values():
                e.update(pnlDia=0.0, opsDia=0, hist=[])
        for r in ROBOS:
            e = self.e[r["id"]]
            if e["aberto"] is None:
                if random.random() < 0.02:
                    e["aberto"] = {"lado": random.choice(["Compra", "Venda"]), "pnl": 0.0, "hora": agora()}
                    self.fim[r["id"]] = time.time() + random.uniform(15, 45)
            else:
                e["aberto"]["pnl"] = round(e["aberto"]["pnl"] + random.gauss(0, 1), 2)
                if time.time() > self.fim[r["id"]]:
                    p = e["aberto"]["pnl"]
                    e["pnlDia"] = round(e["pnlDia"] + p, 2)
                    e["opsDia"] += 1
                    e["saldo"] = round(e["saldo"] + p, 2)
                    e["hist"] = ([{"hora": agora(), "lado": e["aberto"]["lado"], "pnl": p}] + e["hist"])[:10]
                    self.banco.registrar_operacao(f"sim-{uuid.uuid4().hex}", r["id"], time.time(), e["aberto"]["lado"], p)
                    e["aberto"] = None
                    fechados.append((r["id"], p))
        return self.e, fechados


# ---------------- fonte: robôs operando estratégias (Binance) ----------------
class FonteBinance:
    """Cada robô roda sua estratégia: decide em toda vela fechada e vigia stop/alvo a cada poucos segundos."""

    CAPITAL_PAPEL = 1000.0     # capital fictício de cada robô no modo papel
    LIMITE_PERDA_DIA = 0.03    # robô para de abrir posições no dia se perder 3% do capital

    def __init__(self, banco: Banco, executor):
        import mercado
        from robos import ROBOS_ESTRATEGIA

        self.mercado, self.banco, self.ex = mercado, banco, executor
        self.cfg = ROBOS_ESTRATEGIA
        self.pos = banco.posicoes()          # posições abertas que sobreviveram a um reinício
        self.velas: dict = {}                 # (simbolo, intervalo) -> (quando buscou, velas)
        self.preco: dict = {}
        self.ult_preco = 0.0
        self.ultima_vela: dict = {}           # robô -> horário da última vela avaliada
        self.aviso: dict = {}
        self.situacao: dict = {}
        self.multi: dict = {}                 # dados de 4h/diário/semanal da estratégia de suporte e resistência
        self.erro_conexao = None
        self.saldo_conta = None
        self.ult_saldo = 0.0
        self.mercado_info = None              # preços reais para a TV e o painel da página
        import avisos
        self.avisos = avisos.Avisos()           # Telegram (desligado se não estiver configurado)
        print("Avisos no Telegram: " + ("ligados" if self.avisos.ativo else "desligados (configure com: backend/avisos.py --configurar)"))
        self.ult_grafico = 0.0
        self.grafico_btc: list = []
        self.e = {}
        for rid in self.cfg:
            pnl, ops = banco.resumo_hoje(rid)
            hist = [{k: o[k] for k in ("hora", "lado", "pnl")} for o in banco.operacoes(rid, inicio_do_dia(), 10)]
            self.e[rid] = {"pnlDia": pnl, "opsDia": ops, "hist": hist}
        self.dia = inicio_do_dia()
        # histórico de acertos e erros de cada estratégia (teste desde 2017), calculado em segundo plano
        self.teste: dict = {}
        import os
        import threading
        import historico_estrategias

        def calcular():
            self.teste = historico_estrategias.carregar_ou_calcular(self.cfg, os.path.dirname(os.path.abspath(banco.caminho)))
        threading.Thread(target=calcular, daemon=True).start()

    def _velas(self, est):
        chave = (est.simbolo, est.intervalo)
        quando, velas = self.velas.get(chave, (0, None))
        prox = velas[-1].t + 2 * self.mercado.MS[est.intervalo] if velas else 0   # quando deve existir vela nova
        if velas is None or (time.time() * 1000 >= prox and time.time() - quando > 20):
            velas = self.mercado.velas_recentes(est.simbolo, est.intervalo, est.aquecimento_total + 60, self.ex.base_dados)
            self.velas[chave] = (time.time(), velas)
        return velas

    def _simbolos(self) -> list:
        out = []
        for c in self.cfg.values():
            out += getattr(c["estrategia"], "simbolos", [c["estrategia"].simbolo])
        return sorted(set(out))

    def _velas_de(self, simbolo, intervalo, n):
        chave = (simbolo, intervalo)
        quando, velas = self.velas.get(chave, (0, None))
        prox = velas[-1].t + 2 * self.mercado.MS[intervalo] if velas else 0
        if velas is None or (time.time() * 1000 >= prox and time.time() - quando > 20):
            velas = self.mercado.velas_recentes(simbolo, intervalo, n, self.ex.base_dados)
            self.velas[chave] = (time.time(), velas)
        return velas

    def _passo_alocacao(self, rid, cfg, limite, fechados):
        """Robô de alocação (uma moeda ou carteira): no fechamento do dia, aplica risco.ajustes(), a MESMA regra do teste."""
        import risco
        est = cfg["estrategia"]
        series = {s: self._velas_de(s, "1d", 260) for s in est.simbolos}
        t = series[est.simbolos[0]][-1].t
        p = self.pos.get(rid) or {"tipo": "alocacao", "gavetas": {}, "hora": agora()}
        gav = p["gavetas"]
        px = {s: self.preco.get(s) for s in est.simbolos}
        if None in px.values():
            return
        w = est.alvos(series)
        if t != self.ultima_vela.get(rid):
            primeira = rid not in self.ultima_vela
            self.ultima_vela[rid] = t
            if not primeira:                                  # não age com sinal antigo ao ligar
                valores = {s: gav.get(s, {}).get("qtd", 0.0) * px[s] for s in est.simbolos}
                caixa = self._caixa(rid, cfg)
                aj = risco.ajustes(valores, caixa, w)
                for s, delta in sorted(aj.items(), key=lambda kv: kv[1]):       # vende antes de comprar
                    g = gav.setdefault(s, {"qtd": 0.0, "custo": 0.0})
                    if delta < 0 and g["qtd"] > 0:
                        frac = min(1.0, -delta / valores[s])
                        x = self.ex.vender(s, g["qtd"] * frac, px[s])
                        base = g["custo"] * frac
                        pnl = round(x.usdt - base, 2)
                        motivo = "saída" if frac >= 0.999 else "ajuste"
                        self.avisos.venda(rid, s, x.preco, pnl, motivo)
                        self.banco.registrar_operacao(f"{self.ex.nome.lower()}-{uuid.uuid4().hex}", rid, time.time(), f"Venda {s.replace('USDT', '')} · {motivo}", pnl)
                        e = self.e[rid]
                        e["pnlDia"] = round(e["pnlDia"] + pnl, 2)
                        e["opsDia"] += 1
                        e["hist"] = ([{"hora": agora(), "lado": f"Venda {s.replace('USDT', '')} · {motivo}", "pnl": pnl}] + e["hist"])[:10]
                        g["qtd"] -= g["qtd"] * frac
                        g["custo"] -= base
                        fechados.append((rid, pnl))
                        caixa += x.usdt
                    elif delta > 0 and not (limite and not any(v["qtd"] for v in gav.values())):
                        valor = min(delta, caixa)
                        if valor >= 10:
                            x = self.ex.comprar(s, valor, px[s])
                            self.avisos.compra(rid, s, x.usdt, x.preco, segunda=g["qtd"] > 0)
                            g["qtd"] += x.qtd
                            g["custo"] += x.usdt
                            caixa -= x.usdt
                for s in [s for s, g in gav.items() if g["qtd"] <= 1e-12]:
                    del gav[s]
                p["custo"] = sum(g["custo"] for g in gav.values())
                if gav:
                    self.pos[rid] = p
                    self.banco.salvar_posicao(rid, p)
                elif rid in self.pos:
                    del self.pos[rid]
                    self.banco.salvar_posicao(rid, None)
        total = self._caixa(rid, cfg) + sum(g["qtd"] * px[s] for s, g in gav.items())
        parte = total / len(est.simbolos)
        aplicado = {s: (gav[s]["qtd"] * px[s] / parte if s in gav and parte else 0.0) for s in est.simbolos}
        self.situacao[rid] = est.situacao(w, aplicado)

    def _caixa(self, rid, cfg) -> float:
        """Dinheiro livre do robô: capital + resultado acumulado − o que está aplicado."""
        aplicado = self.pos[rid]["custo"] if rid in self.pos else 0.0
        return cfg.get("capital", self.CAPITAL_PAPEL) + self.banco.total_geral(rid) - aplicado

    def _comprar(self, rid, est, valor, preco):
        if valor < 10:          # a Binance recusa ordens muito pequenas
            return
        x = self.ex.comprar(est.simbolo, valor, preco)
        p = self.pos.get(rid)
        self.avisos.compra(rid, est.simbolo, x.usdt, x.preco, segunda=bool(p))
        if p:                    # segunda compra (preço médio)
            p["entrada"] = (p["entrada"] * p["qtd"] + x.preco * x.qtd) / (p["qtd"] + x.qtd)
            p["qtd"] += x.qtd
            p["custo"] += x.usdt
        else:
            self.pos[rid] = {"simbolo": est.simbolo, "qtd": x.qtd, "entrada": x.preco, "custo": x.usdt,
                             "aberta_em": time.time(), "velas": 0, "hora": agora()}
        self.banco.salvar_posicao(rid, self.pos[rid])

    def _dados_sr(self, simbolo):
        import suporte_resistencia as sr
        d = self.multi.get(simbolo)
        agora_ms = time.time() * 1000
        if d is None or (agora_ms >= d["v4"][-1].t + 2 * self.mercado.MS["4h"] and time.time() - d["quando"] > 20):
            b = self.ex.base_dados
            v4 = self.mercado.historico(simbolo, "4h", 400, b)
            v1d = d["v1d"] if d and time.time() - d["quando_d"] < 6 * 3600 else self.mercado.historico(simbolo, "1d", 1200, b)
            v1w = d["v1w"] if d and time.time() - d["quando_d"] < 6 * 3600 else self.mercado.historico(simbolo, "1w", 3000, b)
            d = {"v4": v4, "v1d": v1d, "v1w": v1w, "quando": time.time(),
                 "quando_d": d["quando_d"] if d and v1d is d["v1d"] else time.time(),
                 "pvs": sr.pivos(v4, "4h") + sr.pivos(v1d, "1d") + sr.pivos(v1w, "1w")}
            self.multi[simbolo] = d
        return d

    def _passo_sr(self, rid, cfg, limite, fechados):
        """Robô de suporte e resistência: a cada vela de 4h fechada, roda a MESMA MaquinaSR do backtest."""
        import suporte_resistencia as sr
        est = cfg["estrategia"]
        d = self._dados_sr(est.simbolo)
        x = d["v4"][-1]
        if x.t == self.ultima_vela.get(rid):
            return
        primeira = rid not in self.ultima_vela
        self.ultima_vela[rid] = x.t
        maq = est.maquina(self.pos[rid].get("sr") if rid in self.pos else None)
        nv = sr.niveis(d["pvs"], x.t)                  # níveis conhecidos na abertura da vela, como no backtest
        tend = sr.tendencia_diaria_em(d["v1d"], x.t)
        if not primeira:                               # não age na primeira vela vista (sinal antigo)
            for a in maq.vela(x, nv, tend):
                if a.tipo == "compra":
                    if limite and rid not in self.pos:
                        break
                    self._comprar(rid, est, self._caixa(rid, cfg) * a.fracao, a.preco)
                elif rid in self.pos:
                    fechados.append((rid, self._vender(rid, a.preco, a.caminho)))
        elif maq.fase == "livre":
            maq.vela(x, nv, tend)                      # só para mostrar o próximo suporte
        if rid in self.pos:
            self.pos[rid]["sr"] = maq.estado()
            self.banco.salvar_posicao(rid, self.pos[rid])
        self.situacao[rid] = est.situacao(maq, tend)

    def _vender(self, rid, preco, motivo):
        p = self.pos[rid]
        x = self.ex.vender(p["simbolo"], p["qtd"], preco)
        pnl = round(x.usdt - p["custo"], 2)
        self.avisos.venda(rid, p["simbolo"], x.preco, pnl, motivo)
        lado = f"Compra · {motivo}"
        self.banco.registrar_operacao(f"{self.ex.nome.lower()}-{uuid.uuid4().hex}", rid, time.time(), lado, pnl)
        self.banco.salvar_posicao(rid, None)
        del self.pos[rid]
        e = self.e[rid]
        e["pnlDia"] = round(e["pnlDia"] + pnl, 2)
        e["opsDia"] += 1
        e["hist"] = ([{"hora": agora(), "lado": lado, "pnl": pnl}] + e["hist"])[:10]
        return pnl

    def passo(self):
        fechados = []
        if inicio_do_dia() != self.dia:
            self.dia = inicio_do_dia()
            for e in self.e.values():
                e.update(pnlDia=0.0, opsDia=0, hist=[])
        if time.time() - self.ult_preco > 3:
            try:
                self.preco = self.mercado.precos(self._simbolos() + ["BTCUSDT"], self.ex.base_dados)
                self.ult_preco = time.time()
                self.erro_conexao = None
            except Exception as erro:
                self.erro_conexao = f"sem conexão com a Binance ({type(erro).__name__})"
        if time.time() - self.ult_grafico > 300:          # gráfico real do BTC (velas de 1h) para a TV
            try:
                self.grafico_btc = [x.c for x in self.mercado.velas_recentes("BTCUSDT", "1h", 96, self.ex.base_dados)]
            except Exception:
                pass
            self.ult_grafico = time.time()
        if time.time() - self.ult_saldo > 30:
            try:
                self.saldo_conta = self.ex.saldo_usdt()
            except Exception:
                pass
            self.ult_saldo = time.time()

        for rid, cfg in self.cfg.items():
            est = cfg["estrategia"]
            try:
                limite = self.e[rid]["pnlDia"] <= -self.LIMITE_PERDA_DIA * self.CAPITAL_PAPEL
                aviso = "limite de perda do dia atingido: sem novas compras hoje" if limite and rid not in self.pos else None
                if getattr(est, "multi_vela", False):
                    self._passo_sr(rid, cfg, limite, fechados)
                    self.aviso[rid] = aviso
                    continue
                if getattr(est, "alocacao", False):
                    self._passo_alocacao(rid, cfg, limite, fechados)
                    self.aviso[rid] = aviso
                    continue
                velas = self._velas(est)
                preco = self.preco.get(est.simbolo)
                valor = cfg["valor"] or self._caixa(rid, cfg)
                if velas and velas[-1].t != self.ultima_vela.get(rid):
                    primeira = rid not in self.ultima_vela
                    self.ultima_vela[rid] = velas[-1].t
                    ind = est.indicadores(velas)
                    i = len(velas) - 1
                    if rid in self.pos:
                        self.pos[rid]["velas"] += 0 if primeira else 1
                        if not primeira and est.sair(ind, i) and preco:
                            fechados.append((rid, self._vender(rid, preco, "sinal")))
                    elif not primeira and preco and est.pode_entrar(ind, i):
                        # só age em velas que fecharam com o robô ligado (não usa sinal antigo ao iniciar)
                        if not limite:
                            self._comprar(rid, est, valor, preco)
                    self.situacao[rid] = est.situacao(ind, i, rid in self.pos)
                p = self.pos.get(rid)
                if p and preco:
                    if est.stop and preco <= p["entrada"] * (1 - est.stop):
                        fechados.append((rid, self._vender(rid, preco, "stop")))
                    elif est.alvo and preco >= p["entrada"] * (1 + est.alvo):
                        fechados.append((rid, self._vender(rid, preco, "alvo")))
                    elif est.max_velas and p["velas"] >= est.max_velas:
                        fechados.append((rid, self._vender(rid, preco, "tempo")))
                self.aviso[rid] = aviso
            except Exception as erro:
                self.aviso[rid] = f"erro: {erro}"[:160]

        self.avisos.conexao(self.erro_conexao)
        simbolos = sorted(set(self._simbolos()) | {"BTCUSDT"})
        if "BTCUSDT" not in self.preco and self.grafico_btc:
            self.preco["BTCUSDT"] = self.grafico_btc[-1]
        self.mercado_info = {"fonte": "Binance" + (" testnet" if self.ex.nome == "Testnet" else ""),
                             "precos": {s: self.preco[s] for s in simbolos if s in self.preco},
                             "btc_1h": self.grafico_btc}
        estado = {}
        for rid, cfg in self.cfg.items():
            est, p, e = cfg["estrategia"], self.pos.get(rid), self.e[rid]
            preco = self.preco.get(est.simbolo)
            aberto = None
            if p and p.get("tipo") == "alocacao":
                atual = sum(g["qtd"] * self.preco.get(s, 0) * (1 - self.ex.taxa) for s, g in p["gavetas"].items())
                aberto = {"lado": "Compra", "pnl": round(atual - p["custo"], 2), "hora": p["hora"]}
            elif p:
                atual = p["qtd"] * (preco or p["entrada"]) * (1 - self.ex.taxa)
                aberto = {"lado": "Compra", "pnl": round(atual - p["custo"], 2), "hora": p["hora"]}
            saldo = self.saldo_conta if self.saldo_conta is not None else self.CAPITAL_PAPEL + self.banco.total_geral(rid)
            estado[rid] = {**e, "saldo": round(saldo, 2), "aberto": aberto, "preco": preco, "simbolo": est.simbolo, "aviso": self.erro_conexao or self.aviso.get(rid),
                           "conta": f"{self.ex.nome} · {est.simbolo} {est.intervalo}",
                           "capital": round(cfg.get("capital", self.CAPITAL_PAPEL), 2),
                           "estrategia": est.resumo(), "regras": est.regras(), "situacao": self.situacao.get(rid, ""),
                           "teste": self.teste.get(rid), "aoVivo": self.banco.resumo_geral(rid)}
        self.avisos.talvez_resumo(lambda: self._resumo_texto(estado))
        return estado, fechados

    def _resumo_texto(self, estado: dict) -> str:
        import avisos
        p, u = avisos.Avisos._p, avisos.Avisos._usd
        precos = " · ".join(f"{s.replace('USDT', '')} {p(v)}" for s, v in (self.mercado_info or {}).get("precos", {}).items())
        linhas = [f"📊 Resumo do dia · {self.ex.nome}", precos, ""]
        for rid, x in estado.items():
            v = x["aoVivo"]
            pos = f"comprado ({u(x['aberto']['pnl'])} em aberto)" if x["aberto"] else "fora do mercado"
            placar = f"{v['acertos']}✅ {v['erros']}❌ {u(v['total'])}" if v["ops"] else "sem operações ainda"
            linhas.append(f"{avisos.EMOJI.get(rid, '🤖')} {avisos.NOMES.get(rid, rid)}: {pos} · banca US$ {p(x['saldo'])} · {placar}")
            if x.get("situacao"):
                linhas.append(f"   {x['situacao']}")
        return "\n".join(linhas)


# ---------------- fonte: MetaTrader 5 ----------------
class FonteMT5:
    def __init__(self, banco: Banco):
        self.banco = banco
        import MetaTrader5 as mt5  # pip install MetaTrader5 (Windows)

        self.mt5 = mt5
        if not mt5.initialize():
            raise SystemExit(f"Não conectou ao MT5: {mt5.last_error()}")
        self.abertos_antes: dict[int, str] = {}  # ticket -> id do robô

    def passo(self):
        mt5 = self.mt5
        conta = mt5.account_info()
        inicio = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        deals = mt5.history_deals_get(inicio, datetime.now()) or []
        posicoes = mt5.positions_get() or []
        por_magic = {r["magic"]: r["id"] for r in ROBOS}

        e = {r["id"]: {"saldo": conta.balance, "pnlDia": 0.0, "opsDia": 0, "aberto": None, "hist": []} for r in ROBOS}
        for d in deals:
            rid = por_magic.get(d.magic)
            if rid is None or d.entry != mt5.DEAL_ENTRY_OUT:
                continue
            p = round(d.profit + d.commission + d.swap, 2)
            e[rid]["pnlDia"] = round(e[rid]["pnlDia"] + p, 2)
            e[rid]["opsDia"] += 1
            lado = "Compra" if d.type == mt5.DEAL_TYPE_SELL else "Venda"  # saída de compra é um deal de venda
            # grava no banco (a chave é o ticket do deal, então repetir não duplica).
            # Atenção: o horário do MT5 vem no fuso do servidor da corretora.
            self.banco.registrar_operacao(f"mt5-{d.ticket}", rid, d.time, lado, p)
            e[rid]["hist"].insert(0, {"hora": datetime.fromtimestamp(d.time).strftime("%H:%M"), "lado": lado, "pnl": p})
        for rid in e:
            e[rid]["hist"] = e[rid]["hist"][:10]

        abertos_agora = {}
        for pos in posicoes:
            rid = por_magic.get(pos.magic)
            if rid is None:
                continue
            abertos_agora[pos.ticket] = rid
            lado = "Compra" if pos.type == mt5.POSITION_TYPE_BUY else "Venda"
            atual = e[rid]["aberto"]
            pnl = round(pos.profit + pos.swap + (atual["pnl"] if atual else 0), 2)
            e[rid]["aberto"] = {"lado": lado, "pnl": pnl, "hora": datetime.fromtimestamp(pos.time).strftime("%H:%M")}

        fechados = []
        for ticket, rid in self.abertos_antes.items():
            if ticket not in abertos_agora:
                ds = mt5.history_deals_get(position=ticket) or []
                p = round(sum(d.profit + d.commission + d.swap for d in ds), 2)
                fechados.append((rid, p))
        self.abertos_antes = abertos_agora
        return e, fechados


async def laco():
    ultimo_ponto = 0.0
    while True:
        try:
            estado, fechados = await asyncio.to_thread(fonte.passo)  # a Binance responde pela rede: fora do laço principal
        except Exception as erro:
            print("erro no passo:", erro)
            await asyncio.sleep(2)
            continue
        robos = [{"id": rid, **dados} for rid, dados in estado.items()]
        msg = {"tipo": "estado", "robos": robos}
        if getattr(fonte, "mercado_info", None):
            msg["mercado"] = fonte.mercado_info
        await transmitir(msg)
        for rid, p in fechados:
            await transmitir({"tipo": "fechou", "id": rid, "pnl": p})
        if fechados or time.time() - ultimo_ponto >= 10:  # um ponto da curva a cada 10 s
            banco.registrar_curva(sum(d["pnlDia"] for d in estado.values()))
            ultimo_ponto = time.time()
        await asyncio.sleep(1)


def porta_livre(inicial: int, host: str = "127.0.0.1") -> int:
    """Devolve a primeira porta livre a partir de `inicial` (tenta 20 seguidas)."""
    for porta in range(inicial, inicial + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, porta))
                return porta
            except OSError:
                continue
    raise SystemExit(f"Nenhuma porta livre entre {inicial} e {inicial + 19}. Use --porta com outro número.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["sim", "papel", "testnet", "mt5"], default="sim")
    ap.add_argument("--porta", type=int, default=8000)
    ap.add_argument("--host", default="127.0.0.1",
                    help="127.0.0.1 = só este computador; 0.0.0.0 = aceita outros aparelhos (exige --senha)")
    ap.add_argument("--senha", default=os.environ.get("ESCRITORIO_SENHA"),
                    help="senha para abrir a página (ou variável ESCRITORIO_SENHA)")
    ap.add_argument("--abrir", action="store_true", help="abre o navegador sozinho")
    ap.add_argument("--sem-atendimento", action="store_true", help="não liga o andar do atendimento de WhatsApp")
    ap.add_argument("--banco", default=str(Path(DADOS) / "historico.db") if DADOS else str(PASTA / "historico.db"),
                    help="arquivo SQLite do histórico")
    ap.add_argument("--sem-demo", action="store_true", help="não liga a demonstração pública (/demo)")
    args = ap.parse_args()
    banco = Banco(args.banco)
    if args.modo == "mt5":
        fonte = FonteMT5(banco)
    elif args.modo in ("papel", "testnet"):
        import corretora
        fonte = FonteBinance(banco, corretora.Papel() if args.modo == "papel" else corretora.TestnetBinance())
        print(f"Modo {args.modo}: robôs operando as estratégias de estrategias.py")
    else:
        fonte = FonteSimulada(banco)

    # 2º andar: atendimento de WhatsApp (pula sem quebrar os robôs de cripto se faltar algo)
    if not args.sem_atendimento:
        try:
            sys.path.insert(0, str(PASTA.parent / "atendimento" / "backend"))
            import servico as servico_atendimento
            dados = os.path.dirname(os.path.abspath(args.banco))
            ATENDIMENTOS.append(servico_atendimento.registrar(app, dados, autorizado,
                                                              pasta_negocio("salao", PASTA.parent / "atendimento")))  # 2º andar
        except Exception as erro:
            print("Atendimento desligado:", erro)
        if (PASTA.parent / "loja" / "negocio.json").exists():
            try:
                ATENDIMENTOS.append(servico_atendimento.registrar(app, dados, autorizado,
                                                                  pasta_negocio("loja", PASTA.parent / "loja"), "loja"))  # 3º andar
            except Exception as erro:
                print("Loja desligada:", erro)
        if (PASTA.parent / "consultorio" / "negocio.json").exists():
            try:
                ATENDIMENTOS.append(servico_atendimento.registrar(app, dados, autorizado,
                                                                  pasta_negocio("consultorio", PASTA.parent / "consultorio"), "consultorio"))  # 4º andar
            except Exception as erro:
                print("Consultório desligado:", erro)
        try:                                        # clientes que assinam: cada um com o seu negócio e login
            import plataforma
            PLAT = plataforma.Plataforma(Path(DADOS) if DADOS else Path(dados) / "plataforma", PASTA.parent)
            for c in PLAT.clientes():              # cancelados também: o dono ainda vê o histórico (robôs pausados)
                ligar_assinante(c)
            aplicar_situacoes()
            plataforma.registrar_rotas(app, PLAT, lambda r: bool(getattr(r.state, "admin", False)),
                                       lambda r: getattr(r.state, "cliente", None), ao_criar_assinante, aplicar_situacoes, ao_excluir_assinante)
            if ASSINANTES:
                print(f"Plataforma: {len(ASSINANTES)} cliente(s) carregado(s)")
        except Exception as erro:
            print("Plataforma desligada:", erro)
        try:                                        # cópia de segurança diária
            import backup as backup_mod
            if DADOS:
                fontes = [(Path(DADOS), "")]
                pasta_bk = Path(DADOS) / "backups"
            else:
                raiz = PASTA.parent

                def fontes():
                    lista = [(f, f"dados/{f.name}") for f in Path(dados).glob("*.db")]
                    lista += [(Path(dados) / "plataforma", "plataforma"), (PASTA / "telegram.json", "telegram.json"),
                              (Path(dados) / "historico_estrategias.json", "dados/historico_estrategias.json")]
                    for pasta in ("atendimento", "loja", "consultorio"):
                        for arq in ("negocio.json", "conhecimento.md", "catalogo.csv", "frete.csv", "ia.json", "whatsapp.json"):
                            lista.append((raiz / pasta / arq, f"{pasta}/{arq}"))
                    lista.append((raiz / "atendimento" / "meta_app.json", "atendimento/meta_app.json"))
                    return lista
                pasta_bk = PASTA / "backups"
            BACKUP = backup_mod.Backup(pasta_bk, fontes, pasta_bk / "config.json")
        except Exception as erro:
            print("Cópia de segurança desligada:", erro)
        if not args.sem_demo and (PASTA.parent / "demo").exists():
            try:                                    # demonstração pública: negócios de exemplo, separados dos de verdade
                for nome in ("salao", "loja", "consultorio"):
                    DEMOS.append(servico_atendimento.registrar(app, dados, autorizado, pasta_negocio("demo-" + nome, PASTA.parent / "demo" / nome),
                                                               "demo-" + nome, demo=True))

                @app.get("/demo")
                async def demo_pagina():
                    return FileResponse(PASTA.parent / "index.html", media_type="text/html")
            except Exception as erro:
                print("Demonstração desligada:", erro)
        if ATENDIMENTOS:
            try:
                import painel                       # Painel do Dono: /painel (cérebro, planilha, WhatsApp, IA)
                painel.registrar_painel(app, ATENDIMENTOS)
                import whatsapp_meta                # botão "Conectar WhatsApp" (Cadastro incorporado da Meta)
                whatsapp_meta.registrar_rotas(app)
            except Exception as erro:
                print("Painel do Dono desligado:", erro)

    try:                                            # lista de espera do Radar Cripto (página pública /radar)
        import radar
        radar.registrar(app, Path(DADOS) if DADOS else Path(os.path.dirname(os.path.abspath(args.banco))), PASTA.parent,
                        lambda r: bool(getattr(r.state, "admin", False)))
    except Exception as erro:
        print("Lista do Radar desligada:", erro)

    # entrega index.html e modelos/ (registrado depois do /ws para não encobri-lo)
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent, html=True), name="pagina")
    SENHA = args.senha or None
    if args.host != "127.0.0.1" and not SENHA:
        raise SystemExit("Para aceitar outros aparelhos (--host 0.0.0.0) defina uma senha: --senha SUA_SENHA")
    porta = porta_livre(args.porta, args.host)
    if porta != args.porta:
        print(f"A porta {args.porta} já está em uso por outro programa; usando a {porta}.")
    print(f"\n  Página inicial:     http://localhost:{porta}/")
    print(f"  Escritório 3D:      http://localhost:{porta}/?ws=auto")
    if ATENDIMENTOS:
        print(f"  Painel do Dono:     http://localhost:{porta}/painel")
    if DEMOS:
        print(f"  Demonstração:       http://localhost:{porta}/demo   (pública, sem senha)")
    if PLAT is not None:
        print(f"  Administração:      http://localhost:{porta}/admin  (clientes, planos e pagamentos)")
    print()
    if args.abrir:
        threading.Timer(1.5, webbrowser.open, [f"http://localhost:{porta}/"]).start()
    if args.host != "127.0.0.1":
        try:                                   # descobre o IP deste computador na rede (não envia nada)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("10.255.255.255", 1))
                ip = s.getsockname()[0]
        except Exception:
            ip = "IP_DESTE_COMPUTADOR"
        print(f"  No celular (mesma rede Wi-Fi):  http://{ip}:{porta}/   (pede a senha)\n")
    uvicorn.run(app, host=args.host, port=porta, loop="asyncio")   # evita o erro barulhento do uvloop ao desligar (Python 3.14)
