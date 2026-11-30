"""
Servidor de estado do Escritório dos Robôs.

Lê o que cada robô está fazendo e envia para o navegador por WebSocket.
Ele NÃO opera: só observa. Quem abre e fecha ordens são os seus robôs
(EAs no MetaTrader 5, scripts Python etc.).

Modos:
  python servidor.py --modo sim   # dados aleatórios, funciona em qualquer PC
  python servidor.py --modo mt5   # lê um terminal MetaTrader 5 aberto (só Windows)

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
import asyncio
import json
import random
import re
import socket
import threading
import urllib.request
import webbrowser
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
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

@asynccontextmanager
async def ciclo_de_vida(_app):
    tarefa = asyncio.create_task(laco()) if fonte is not None else None
    yield
    if tarefa:
        tarefa.cancel()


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


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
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
    for r in ROBOS:
        pnl, ops = banco.resumo_hoje(r["id"])
        robos[r["id"]] = {
            "hist": [{k: o[k] for k in ("hora", "lado", "pnl")} for o in banco.operacoes(r["id"], inicio_do_dia(), 10)],
            "pnlDia": pnl,
            "opsDia": ops,
            "dias": [{k: d[k] for k in ("data", "pnl", "ops")} for d in banco.dias(r["id"], 7)],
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
        estado, fechados = fonte.passo()
        robos = [{"id": rid, **dados} for rid, dados in estado.items()]
        await transmitir({"tipo": "estado", "robos": robos})
        for rid, p in fechados:
            await transmitir({"tipo": "fechou", "id": rid, "pnl": p})
        if fechados or time.time() - ultimo_ponto >= 10:  # um ponto da curva a cada 10 s
            banco.registrar_curva(sum(d["pnlDia"] for d in estado.values()))
            ultimo_ponto = time.time()
        await asyncio.sleep(1)


def porta_livre(inicial: int) -> int:
    """Devolve a primeira porta livre a partir de `inicial` (tenta 20 seguidas)."""
    for porta in range(inicial, inicial + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", porta))
                return porta
            except OSError:
                continue
    raise SystemExit(f"Nenhuma porta livre entre {inicial} e {inicial + 19}. Use --porta com outro número.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["sim", "mt5"], default="sim")
    ap.add_argument("--porta", type=int, default=8000)
    ap.add_argument("--abrir", action="store_true", help="abre o navegador sozinho")
    ap.add_argument("--banco", default=str(PASTA / "historico.db"), help="arquivo SQLite do histórico")
    args = ap.parse_args()
    banco = Banco(args.banco)
    fonte = FonteMT5(banco) if args.modo == "mt5" else FonteSimulada(banco)

    # entrega index.html e modelos/ (registrado depois do /ws para não encobri-lo)
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent, html=True), name="pagina")
    porta = porta_livre(args.porta)
    if porta != args.porta:
        print(f"A porta {args.porta} já está em uso por outro programa; usando a {porta}.")
    print(f"\n  Abra no navegador:  http://localhost:{porta}/?ws=auto\n")
    if args.abrir:
        threading.Timer(1.5, webbrowser.open, [f"http://localhost:{porta}/?ws=auto"]).start()
    uvicorn.run(app, host="127.0.0.1", port=porta)
