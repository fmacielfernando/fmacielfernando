"""
Andar do atendimento: liga o atendente ao servidor do escritório (servidor.py chama registrar()).

Rotas:
  WS   /ws/atendimento                 estado ao vivo para a página (robôs, agenda, números, conversas)
  POST /api/atendimento/simulador      {telefone, nome, texto} -> conversa de teste pela própria página
  POST /api/atendimento/dono/responder {telefone, texto}       -> o dono responde uma conversa pausada
  POST /api/atendimento/dono/resolver  {telefone}              -> devolve a conversa para o robô
  GET/POST /webhook/whatsapp           WhatsApp Cloud API (Meta), configurado em whatsapp.json

WhatsApp (opcional): crie atendimento/whatsapp.json com
  {"token": "...", "phone_number_id": "...", "verify_token": "uma-frase-sua", "app_secret": "...", "versao": "v21.0"}
e cadastre https://SEU-ENDERECO/webhook/whatsapp no painel da Meta. Sem esse arquivo, só o simulador funciona.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from agenda import Agenda  # noqa: E402
from atendente import Atendente, moeda  # noqa: E402

ROBOS = {
    "recepcao": "Recepção", "agenda": "Agenda", "orcamentos": "Orçamentos",
    "lembretes": "Lembretes", "humano": "Ajuda humana",
}
TEMPO_NA_MESA = 25         # segundos que o robô fica na mesa depois da última mensagem (dá tempo de ele chegar)


def mascarar(tel: str) -> str:
    return tel if tel.startswith("sim-") else (tel[:-4].rstrip()[:-4] + "••••" + tel[-4:] if len(tel) > 8 else tel)


class Servico:
    def __init__(self, pasta_dados: str, autorizado=lambda cookies: True):
        self.neg = json.load(open(AQUI.parent / "negocio.json", encoding="utf-8"))
        self.ag = Agenda(os.path.join(pasta_dados, "atendimento.db"), self.neg)
        self.at = Atendente(self.neg, self.ag, aviso=self._aviso)
        self.autorizado = autorizado
        self.clientes: set[WebSocket] = set()
        self.robos = {r: {"status": "livre", "cliente": None, "ultima": "", "ate": 0.0} for r in ROBOS}
        self.chat_sim: dict[str, list] = {}            # conversas do simulador (para a página mostrar)
        self.wa = self._config_whatsapp()
        try:
            import avisos                               # avisos no Telegram do escritório (mesma configuração)
            self.telegram = avisos.Avisos()
        except Exception:
            self.telegram = None
        print(f"Atendimento: modo {'IA · ' + self.at.provedor if self.at.modo == 'ia' else 'demonstração (sem IA)'}"
              f"{' · WhatsApp ligado' if self.wa else ' · só simulador (sem whatsapp.json)'}")
        if self.at.erro_ia:
            print("Atendimento:", self.at.erro_ia)

    # ---------- eventos do atendente -> robôs, banco, Telegram ----------
    def _aviso(self, robo, tipo, tel, nome, texto):
        self.ag.evento(robo, tipo, tel, nome, texto)
        quem = nome or mascarar(tel or "")
        if tipo in ("recebida", "resposta", "agendou", "cancelou", "confirmou", "lembrete"):
            r = self.robos[robo]
            r.update(status="atendendo", cliente=quem, ultima=texto[:120], ate=time.time() + TEMPO_NA_MESA)
        if tipo == "chamou_humano":
            self.robos["humano"].update(status="mao", cliente=quem, ultima=texto[:120], ate=0)
        if self.telegram and self.telegram.ativo and tipo in ("agendou", "cancelou", "chamou_humano", "erro_ia"):
            icone = {"agendou": "📅", "cancelou": "🗑️", "chamou_humano": "🙋", "erro_ia": "⚠️"}[tipo]
            acao = {"agendou": "marcou", "cancelou": "cancelou", "chamou_humano": "precisa de você", "erro_ia": "recebeu o menu porque a IA deu erro"}[tipo]
            self.telegram.enviar(f"{icone} {self.neg['nome']}: {quem} {acao}. {texto}")

    # ---------- canais ----------
    def _config_whatsapp(self):
        try:
            c = json.load(open(AQUI.parent / "whatsapp.json", encoding="utf-8"))
            return c if c.get("token") and c.get("phone_number_id") else None
        except Exception:
            return None

    def enviar(self, telefone: str, texto: str):
        """Manda a mensagem pelo canal certo: simulador (telefone 'sim-...') ou WhatsApp."""
        if telefone.startswith("sim-") or not self.wa:
            self.chat_sim.setdefault(telefone, []).append({"de": "loja", "texto": texto, "hora": time.strftime("%H:%M")})
            return
        url = f"https://graph.facebook.com/{self.wa.get('versao', 'v21.0')}/{self.wa['phone_number_id']}/messages"
        corpo = json.dumps({"messaging_product": "whatsapp", "to": telefone, "type": "text", "text": {"body": texto}}).encode()
        req = urllib.request.Request(url, data=corpo, headers={"Authorization": f"Bearer {self.wa['token']}", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=15).read()
        except Exception as erro:
            print("WhatsApp: falha ao enviar:", erro)

    def receber(self, telefone: str, nome: str, texto: str) -> str | None:
        """Mensagem de cliente (de qualquer canal). Roda fora do laço principal: a IA pode demorar alguns segundos."""
        if telefone.startswith("sim-"):
            self.chat_sim.setdefault(telefone, []).append({"de": "cliente", "texto": texto, "hora": time.strftime("%H:%M")})
        resp = self.at.responder(telefone, nome, texto)
        if resp:
            self.enviar(telefone, resp)
        return resp

    # ---------- lembretes da véspera ----------
    def lembretes(self):
        for a in self.ag.precisam_lembrete():
            txt = (f"Oi, {a['nome'].split()[0]}! Lembrete do {self.neg['nome']}: {a['servico_nome']} {a['quando']} "
                   f"com {a['profissional']}. Responda SIM para confirmar ou CANCELAR se não puder vir.")
            self.enviar(a["telefone"], txt)
            self.ag.marcar_lembrete(a["id"])
            self._aviso("lembretes", "lembrete", a["telefone"], a["nome"], txt)

    # ---------- estado para a página ----------
    def estado(self) -> dict:
        agora = time.time()
        pausadas = self._pausadas()
        for rid, r in self.robos.items():
            if rid == "humano":
                if pausadas:
                    r.update(status="mao", cliente=pausadas[0]["nome"], ultima=pausadas[0]["ultima"])
                elif r["status"] == "mao":
                    r.update(status="livre", cliente=None)
            if r["status"] == "atendendo" and agora > r["ate"]:
                r.update(status="livre", cliente=None)
        hoje = self.ag.contagem_por_robo_hoje()
        eventos = self.ag.eventos_recentes(30)
        return {
            "tipo": "atendimento",
            "negocio": {"nome": self.neg["nome"], "tipo": self.neg["tipo"]},
            "modo": self.at.modo, "provedor": self.at.provedor, "whatsapp": bool(self.wa),
            "erro_ia": self.at.erro_ia or (self.at.ultimo_erro and f"{self.at.ultimo_erro['hora']} · {self.at.ultimo_erro['texto']}"),
            "robos": {rid: {**{k: v for k, v in r.items() if k != "ate"}, "funcao": ROBOS[rid], "hoje": hoje.get(rid, 0)}
                      for rid, r in self.robos.items()},
            "numeros": self.ag.numeros_do_dia(),
            "agenda_hoje": [{"hora": a["inicio"][11:], "cliente": a["nome"], "servico": a["servico_nome"],
                             "profissional": a["profissional"], "status": a["status"], "preco": a["preco"]}
                            for a in self.ag.do_dia()],
            "eventos": [{"ts": e["ts"][11:16], "robo": e["robo"], "tipo": e["tipo"], "cliente": e["nome"] or mascarar(e["telefone"] or ""),
                         "texto": e["texto"]} for e in eventos],
            "pendencias": pausadas,
            "chat_sim": self.chat_sim,
        }

    def _pausadas(self) -> list[dict]:
        with self.ag.trava:
            rows = self.ag.con.execute("SELECT telefone, nome, atualizado_em FROM conversas WHERE pausada = 1 ORDER BY atualizado_em").fetchall()
        out = []
        for r in rows:
            ultimo = self.ag.con.execute("SELECT texto FROM eventos WHERE telefone = ? AND tipo IN ('recebida','chamou_humano','para_dono') "
                                         "ORDER BY id DESC LIMIT 1", (r["telefone"],)).fetchone()
            out.append({"telefone": r["telefone"], "nome": r["nome"] or mascarar(r["telefone"]), "ultima": ultimo[0] if ultimo else ""})
        return out

    async def transmitir(self):
        dado = json.dumps(self.estado(), ensure_ascii=False)
        for ws in list(self.clientes):
            try:
                await ws.send_text(dado)
            except Exception:
                self.clientes.discard(ws)

    def dono_demorou(self):
        """Ninguém respondeu em N minutos? O robô volta, pede desculpas e continua o atendimento."""
        limite = self.neg.get("espera_dono_minutos", 10)
        agora = self.ag.agora()
        for p in self._pausadas():
            with self.ag.trava:
                ultimo = self.ag.con.execute(
                    "SELECT ts, tipo FROM eventos WHERE telefone = ? AND tipo IN ('chamou_humano', 'dono_respondeu') ORDER BY id DESC LIMIT 1",
                    (p["telefone"],)).fetchone()
            if not ultimo or ultimo["tipo"] != "chamou_humano":
                continue                       # o dono já respondeu: a conversa fica com ele até ele devolver
            if agora - datetime.strptime(ultimo["ts"], "%Y-%m-%d %H:%M:%S") >= timedelta(minutes=limite):
                self.at.devolver_ao_robo(p["telefone"])
                txt = "Desculpe a demora! A equipe não conseguiu responder agora. Posso continuar te ajudando por aqui?"
                self.enviar(p["telefone"], txt)
                self._aviso("recepcao", "resposta", p["telefone"], p["nome"], txt)
                self.ag.evento("humano", "resolvido", p["telefone"], p["nome"], f"Ninguém respondeu em {limite} min: voltou para o robô.")

    async def laco(self):
        ultimo_lembrete = 0.0
        while True:
            try:
                if time.time() - ultimo_lembrete > 60:
                    ultimo_lembrete = time.time()
                    await asyncio.to_thread(self.lembretes)
                    await asyncio.to_thread(self.dono_demorou)
                if self.clientes:
                    await self.transmitir()
            except Exception as erro:
                print("Atendimento: erro no laço:", erro)
            await asyncio.sleep(1)

    # ---------- WhatsApp: assinatura da Meta ----------
    def assinatura_ok(self, corpo: bytes, assinatura: str) -> bool:
        segredo = (self.wa or {}).get("app_secret")
        if not segredo:
            return True                    # sem app_secret configurado não dá para conferir
        esperado = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperado, assinatura or "")


def registrar(app: FastAPI, pasta_dados: str, autorizado) -> Servico:
    s = Servico(pasta_dados, autorizado)

    @app.websocket("/ws/atendimento")
    async def ws_atendimento(ws: WebSocket):
        if not s.autorizado(ws.cookies):
            await ws.close(code=1008)
            return
        await ws.accept()
        s.clientes.add(ws)
        try:
            await ws.send_text(json.dumps(s.estado(), ensure_ascii=False))
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            s.clientes.discard(ws)

    @app.post("/api/atendimento/simulador")
    async def simulador(request: Request):
        d = await request.json()
        tel = "sim-" + "".join(ch for ch in str(d.get("telefone", "1")) if ch.isalnum())[:20]
        texto = str(d.get("texto", "")).strip()[:1000]
        if not texto:
            return JSONResponse({"erro": "mensagem vazia"}, status_code=400)
        resp = await asyncio.to_thread(s.receber, tel, str(d.get("nome", ""))[:40], texto)
        await s.transmitir()
        return {"resposta": resp}

    @app.post("/api/atendimento/dono/responder")
    async def dono_responder(request: Request):
        d = await request.json()
        tel, texto = str(d.get("telefone", "")), str(d.get("texto", "")).strip()[:1000]
        if not tel or not texto:
            return JSONResponse({"erro": "faltou telefone ou texto"}, status_code=400)
        await asyncio.to_thread(s.enviar, tel, texto)
        s.ag.evento("humano", "dono_respondeu", tel, None, texto)
        await s.transmitir()
        return {"ok": True}

    @app.post("/api/atendimento/dono/resolver")
    async def dono_resolver(request: Request):
        d = await request.json()
        s.at.devolver_ao_robo(str(d.get("telefone", "")))
        s.ag.evento("humano", "resolvido", str(d.get("telefone", "")), None, "Conversa devolvida para o robô.")
        await s.transmitir()
        return {"ok": True}

    @app.get("/webhook/whatsapp")
    async def wa_verificar(request: Request):
        q = request.query_params
        if s.wa and q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == s.wa.get("verify_token"):
            return PlainTextResponse(q.get("hub.challenge", ""))
        return PlainTextResponse("recusado", status_code=403)

    @app.post("/webhook/whatsapp")
    async def wa_receber(request: Request):
        corpo = await request.body()
        if not s.wa or not s.assinatura_ok(corpo, request.headers.get("x-hub-signature-256", "")):
            return PlainTextResponse("recusado", status_code=403)
        dados = json.loads(corpo or b"{}")
        for entrada in dados.get("entry", []):
            for mudanca in entrada.get("changes", []):
                v = mudanca.get("value", {})
                nomes = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in v.get("contacts", [])}
                for m in v.get("messages", []):
                    if m.get("type") == "text":
                        tel = m.get("from", "")
                        asyncio.create_task(asyncio.to_thread(s.receber, tel, nomes.get(tel, ""), m["text"]["body"]))
        return {"ok": True}

    return s          # o servidor principal chama s.laco() no ciclo de vida dele
