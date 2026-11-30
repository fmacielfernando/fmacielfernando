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

No modo mt5 cada robô é identificado pelo "magic number" que o EA usa nas
ordens. Ajuste a lista ROBOS abaixo (os ids precisam ser os mesmos do index.html).
"""
import argparse
import asyncio
import json
import random
import time
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
import uvicorn

ROBOS = [
    {"id": "orion", "magic": 1001, "simbolo": "BTCUSD"},
    {"id": "vega", "magic": 1002, "simbolo": "XAUUSD"},
    {"id": "atlas", "magic": 1003, "simbolo": "EURUSD"},
    {"id": "lyra", "magic": 1004, "simbolo": "US500"},
    {"id": "sirius", "magic": 1005, "simbolo": "ETHUSD"},
]

app = FastAPI()
clientes: set[WebSocket] = set()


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
    clientes.add(ws)
    try:
        while True:
            await ws.receive_text()  # mantém a conexão aberta
    except WebSocketDisconnect:
        clientes.discard(ws)


def agora() -> str:
    return datetime.now().strftime("%H:%M")


# ---------------- fonte: simulação ----------------
class FonteSimulada:
    def __init__(self):
        self.e = {r["id"]: {"saldo": 10000.0, "pnlDia": 0.0, "aberto": None, "hist": []} for r in ROBOS}
        self.fim = {}

    def passo(self):
        fechados = []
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
                    e["saldo"] = round(e["saldo"] + p, 2)
                    e["hist"] = ([{"hora": agora(), "lado": e["aberto"]["lado"], "pnl": p}] + e["hist"])[:10]
                    e["aberto"] = None
                    fechados.append((r["id"], p))
        return self.e, fechados


# ---------------- fonte: MetaTrader 5 ----------------
class FonteMT5:
    def __init__(self):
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

        e = {r["id"]: {"saldo": conta.balance, "pnlDia": 0.0, "aberto": None, "hist": []} for r in ROBOS}
        for d in deals:
            rid = por_magic.get(d.magic)
            if rid is None or d.entry != mt5.DEAL_ENTRY_OUT:
                continue
            p = round(d.profit + d.commission + d.swap, 2)
            e[rid]["pnlDia"] = round(e[rid]["pnlDia"] + p, 2)
            lado = "Compra" if d.type == mt5.DEAL_TYPE_SELL else "Venda"  # saída de compra é um deal de venda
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


async def laco(fonte):
    while True:
        estado, fechados = fonte.passo()
        robos = [{"id": rid, **dados} for rid, dados in estado.items()]
        await transmitir({"tipo": "estado", "robos": robos})
        for rid, p in fechados:
            await transmitir({"tipo": "fechou", "id": rid, "pnl": p})
        await asyncio.sleep(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["sim", "mt5"], default="sim")
    ap.add_argument("--porta", type=int, default=8000)
    args = ap.parse_args()
    fonte = FonteMT5() if args.modo == "mt5" else FonteSimulada()

    @app.on_event("startup")
    async def iniciar():
        asyncio.create_task(laco(fonte))

    # entrega index.html e modelos/ (registrado depois do /ws para não encobri-lo)
    app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent, html=True), name="pagina")
    print(f"Abra http://localhost:{args.porta}/?ws=auto")
    uvicorn.run(app, host="127.0.0.1", port=args.porta)
