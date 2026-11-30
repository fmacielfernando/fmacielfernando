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

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from agenda import Agenda  # noqa: E402
from atendente import Atendente, dia_bonito, moeda  # noqa: E402

ROBOS = {
    "recepcao": "Recepção", "agenda": "Agenda", "orcamentos": "Orçamentos",
    "lembretes": "Lembretes", "humano": "Ajuda humana",
}
TEMPO_NA_MESA = 25         # segundos que o robô fica na mesa depois da última mensagem (dá tempo de ele chegar)


def mascarar(tel: str) -> str:
    return tel if tel.startswith("sim-") else (tel[:-4].rstrip()[:-4] + "••••" + tel[-4:] if len(tel) > 8 else tel)


class Servico:
    """Um negócio (um andar). O ramo vem do negocio.json: "salao" (agenda) ou "loja" (catálogo, frete, orçamentos)."""

    def __init__(self, pasta_dados: str, autorizado=lambda cookies: True, base=None, slug: str = "atendimento", demo: bool = False):
        self.base = Path(base or AQUI.parent)
        self.slug = slug
        self.demo = demo                                 # demonstração pública: sem Telegram, sem WhatsApp, limites, limpeza
        self.suspenso = False                            # assinatura atrasada/cancelada: robôs param, o dono responde pelo painel
        self.neg = json.load(open(self.base / "negocio.json", encoding="utf-8"))
        if self.neg.get("ramo") == "loja":
            from loja import AtendenteLoja, LojaDados
            self.ag = LojaDados(os.path.join(pasta_dados, f"{slug}.db"), self.neg, str(self.base))
            self.at = AtendenteLoja(self.neg, self.ag, aviso=self._aviso, pasta=str(self.base))
        else:
            self.ag = Agenda(os.path.join(pasta_dados, "atendimento.db" if slug == "atendimento" else f"{slug}.db"), self.neg)
            if self.neg.get("ramo") == "consultorio":
                from consultorio import AtendenteConsultorio
                self.at = AtendenteConsultorio(self.neg, self.ag, aviso=self._aviso, pasta=str(self.base))
            else:
                self.at = Atendente(self.neg, self.ag, aviso=self._aviso, pasta=str(self.base))
        self.autorizado = autorizado
        self.clientes: set[WebSocket] = set()
        self.robos = {r: {"status": "livre", "cliente": None, "ultima": "", "ate": 0.0} for r in self.at.ROBOS_FUNCOES}
        self.chat_sim: dict[str, list] = {}            # conversas do simulador (para a página mostrar)
        self.wa = None if demo else self._config_whatsapp()
        self.limites: dict = {}                          # demo: chave -> [horários das mensagens]
        try:
            import avisos                               # avisos no Telegram do escritório (mesma configuração)
            self.telegram = avisos.Avisos()
        except Exception:
            self.telegram = None
        print(f"{self.neg['nome']}: modo {'IA · ' + self.at.provedor if self.at.modo == 'ia' else 'demonstração (sem IA)'}"
              f"{' · WhatsApp ligado' if self.wa else ' · só simulador (sem whatsapp.json)'}")
        if self.at.erro_ia:
            print("Atendimento:", self.at.erro_ia)

    # ---------- eventos do atendente -> robôs, banco, Telegram ----------
    NOTAS_NO_HISTORICO = {"agendou": "📅 Marcou: ", "cancelou": "🗑️ Cancelou: ", "orcamento": "🧾 Orçamento: ",
                          "chamou_humano": "🙋 Chamou você: ", "erro_ia": "⚠️ Erro da IA: ", "confirmou": "✅ Confirmou: ",
                          "cobranca": "🔁 Acompanhamento do orçamento", "retorno": "💌 Convite para voltar · ",
                          "vaga": "🔔 Vaga oferecida da lista de espera: ", "comprovante": "📷 "}

    def _aviso(self, robo, tipo, tel, nome, texto):
        self.ag.evento(robo, tipo, tel, nome, texto)
        if tel and tipo in self.NOTAS_NO_HISTORICO:
            self.ag.registrar_mensagem(tel, nome, "sistema", self.NOTAS_NO_HISTORICO[tipo] + (texto if tipo != "cobranca" else ""))
        quem = nome or mascarar(tel or "")
        if tipo in ("recebida", "resposta", "agendou", "cancelou", "confirmou", "lembrete", "orcamento", "ferramenta", "cobranca", "retorno", "vaga"):
            r = self.robos.get(robo) or self.robos["recepcao"]
            r.update(status="atendendo", cliente=quem, ultima=texto[:120], ate=time.time() + TEMPO_NA_MESA)
        if tipo == "chamou_humano":
            self.robos["humano"].update(status="mao", cliente=quem, ultima=texto[:120], ate=0)
        if not self.demo and self.telegram and self.telegram.ativo and tipo in ("agendou", "cancelou", "chamou_humano", "erro_ia", "orcamento", "comprovante"):
            icone = {"agendou": "📅", "cancelou": "🗑️", "chamou_humano": "🙋", "erro_ia": "⚠️", "orcamento": "🧾", "comprovante": "📷"}[tipo]
            acao = {"agendou": "marcou", "cancelou": "cancelou", "chamou_humano": "precisa de você",
                    "erro_ia": "recebeu o menu porque a IA deu erro", "orcamento": "recebeu um orçamento", "comprovante": "mandou um anexo"}[tipo]
            link = (os.environ.get("ESCRITORIO_URL") or "").rstrip("/")
            self.telegram.enviar(f"{icone} {self.neg['nome']}: {quem} {acao}. {texto}"
                                 + (f"\nResponder: {link}/painel" if link and tipo in ("chamou_humano", "comprovante") else ""))

    # ---------- canais ----------
    def _config_whatsapp(self):
        try:
            c = json.load(open(self.base / "whatsapp.json", encoding="utf-8"))
            return c if c.get("token") and c.get("phone_number_id") else None
        except Exception:
            return None

    def enviar(self, telefone: str, texto: str, de: str = "robo", botoes: list | None = None):
        """Manda a mensagem pelo canal certo: simulador (telefone 'sim-...') ou WhatsApp. Fica no histórico.
        botoes: até 3 respostas rápidas que o cliente toca em vez de digitar (no WhatsApp: botões da própria mensagem)."""
        botoes = [b[:20] for b in (botoes or [])][:3]
        self.ag.registrar_mensagem(telefone, None, de, texto + (f"  [botões: {' | '.join(botoes)}]" if botoes else ""))
        if telefone.startswith("sim-") or not self.wa:
            m = {"de": "loja", "texto": texto, "hora": time.strftime("%H:%M")}
            if botoes:
                m["botoes"] = botoes
            self.chat_sim.setdefault(telefone, []).append(m)
            return
        if botoes:
            self._postar_whatsapp({"messaging_product": "whatsapp", "to": telefone, "type": "interactive", "interactive": {
                "type": "button", "body": {"text": texto[:1024]},
                "action": {"buttons": [{"type": "reply", "reply": {"id": f"b{i}", "title": b}} for i, b in enumerate(botoes)]}}})
            return
        self._postar_whatsapp({"messaging_product": "whatsapp", "to": telefone, "type": "text", "text": {"body": texto}})

    def _postar_whatsapp(self, dados: dict) -> bool:
        base = (os.environ.get("ESCRITORIO_GRAPH_URL") or "https://graph.facebook.com").rstrip("/")
        url = f"{base}/{self.wa.get('versao', 'v21.0')}/{self.wa['phone_number_id']}/messages"
        req = urllib.request.Request(url, data=json.dumps(dados).encode(),
                                     headers={"Authorization": f"Bearer {self.wa['token']}", "Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=15).read()
            return True
        except Exception as erro:
            print("WhatsApp: falha ao enviar:", erro)
            return False

    # ---------- loja: acompanhamento de orçamentos sem resposta ----------
    def texto_cobranca(self, o: dict) -> str:
        primeiro = (o["nome"] or "").split()[0] if o["nome"] and o["nome"] != "Cliente" else ""
        base = (self.neg.get("url_publica") or os.environ.get("ESCRITORIO_URL") or "").rstrip("/")
        validade = o["validade"][8:10] + "/" + o["validade"][5:7]
        return (f"Oi{', ' + primeiro if primeiro else ''}! Aqui é o {self.neg.get('atendente', 'atendimento')} da {self.neg['nome']}. "
                f"Ficou alguma dúvida no orçamento nº {o['numero']} ({moeda(o['total'])})? Ele vale até {validade}. "
                f"Se quiser, ajusto as quantidades ou fecho o pedido por aqui 🙂 {base}/orcamento/{o['token']}")

    def _enviar_proativo(self, tel: str, texto: str, chave_modelo: str, params: list[str], botoes: list | None = None) -> str:
        """Mensagem que o robô manda por conta própria. No WhatsApp, a Meta só deixa texto livre até 24 h depois da
        última mensagem do cliente; depois disso só com um modelo aprovado (whatsapp.json: chave_modelo).
        Devolve 'enviado', 'sem_modelo' ou 'falhou'."""
        ultima = self.ag.ultima_do_cliente(tel)
        dentro_24h = ultima is not None and (self.ag.agora() - ultima) < timedelta(hours=23, minutes=30)
        if tel.startswith("sim-") or not self.wa or dentro_24h:
            self.enviar(tel, texto, botoes=botoes)
            return "enviado"
        modelo = (self.wa.get(chave_modelo) or "").strip()
        if not modelo:
            return "sem_modelo"
        ok = self._postar_whatsapp({"messaging_product": "whatsapp", "to": tel, "type": "template", "template": {
            "name": modelo, "language": {"code": self.wa.get("idioma_modelo", "pt_BR")},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": v} for v in params]}]}})
        if ok:
            self.ag.registrar_mensagem(tel, None, "robo", f"[modelo {modelo}] {texto}")
        return "enviado" if ok else "falhou"

    def cobrar_orcamentos(self) -> int:
        """Chamado pelo laço a cada minuto. Só no horário da loja."""
        horas = self.neg.get("cobrar_orcamento_horas", 20)
        if not hasattr(self.ag, "para_cobrar") or not horas or not self.ag.aberto_agora():
            return 0
        n = 0
        for o in self.ag.para_cobrar(horas):
            tel, texto = o["telefone"], self.texto_cobranca(o)
            r = self._enviar_proativo(tel, texto, "modelo_cobranca", [(o["nome"] or "cliente").split()[0], str(o["numero"]), moeda(o["total"])])
            if r == "falhou":
                continue
            if r == "sem_modelo":
                self.ag.marcar_cobrado(o["id"], " sem envio")
                self.ag.registrar_mensagem(tel, o["nome"], "sistema", f"🔁 Orçamento nº {o['numero']} sem resposta, mas já passou de 24 h:"
                                           " o WhatsApp só deixa mandar com um modelo de mensagem aprovado (veja a aba WhatsApp).")
                continue
            self.ag.marcar_cobrado(o["id"])
            self.at.contexto[tel] = (f"Você mandou ao cliente esta mensagem de acompanhamento do orçamento nº {o['numero']}: \"{texto}\". "
                                     "Ele pode estar respondendo a ela; use meus_orcamentos se precisar dos detalhes.")
            self._aviso("orcamentos", "cobranca", tel, o["nome"], f"Nº {o['numero']} · {moeda(o['total'])}")
            n += 1
        return n

    def cobrar_de_novo(self) -> int:
        """Segundo (e último) lembrete do orçamento, N dias depois do primeiro (negocio.json: cobrar_de_novo_dias; 0 desliga)."""
        dias = self.neg.get("cobrar_de_novo_dias", 3)
        if not hasattr(self.ag, "para_cobrar_de_novo") or not dias or not self.ag.aberto_agora():
            return 0
        n = 0
        base = (self.neg.get("url_publica") or os.environ.get("ESCRITORIO_URL") or "").rstrip("/")
        for o in self.ag.para_cobrar_de_novo(float(dias)):
            tel = o["telefone"]
            primeiro = (o["nome"] or "").split()[0] if o["nome"] and o["nome"] != "Cliente" else ""
            validade = o["validade"][8:10] + "/" + o["validade"][5:7]
            texto = (f"Oi{', ' + primeiro if primeiro else ''}! Passando só para saber se ainda precisa do material do orçamento nº {o['numero']} "
                     f"({moeda(o['total'])}). Os preços valem até {validade}. Se quiser ajustar algo ou fechar, me chama por aqui 🙂 "
                     f"{base}/orcamento/{o['token']}")
            r = self._enviar_proativo(tel, texto, "modelo_cobranca", [primeiro or "cliente", str(o["numero"]), moeda(o["total"])])
            if r == "falhou":
                continue
            self.ag.marcar_cobrado2(o["id"], " sem envio" if r == "sem_modelo" else "")
            if r == "enviado":
                self.at.contexto[tel] = f"Você mandou ao cliente um segundo lembrete do orçamento nº {o['numero']}: \"{texto}\"."
                self._aviso("orcamentos", "cobranca", tel, o["nome"], f"2º lembrete · Nº {o['numero']} · {moeda(o['total'])}")
                n += 1
        return n

    # ---------- salão: chamar de volta quem sumiu ----------
    def texto_retorno(self, a: dict) -> str:
        primeiro = (a["nome"] or "").split()[0] if a.get("nome") else ""
        semanas = max(1, round(a["dias"] / 7))
        tempo = f"{max(2, round(a['dias'] / 30))} meses" if a["dias"] >= 60 else f"{semanas} semanas"
        servico = f" do seu {a['servico_nome'].lower()}" if a.get("servico_nome") else ""
        com = f" com {a['profissional']}" if a.get("profissional") else ""
        if self.neg.get("ramo") == "consultorio":              # tom de cuidado, não de propaganda
            return (f"Olá{', ' + primeiro if primeiro else ''}! Aqui é a {self.neg.get('atendente', 'recepção')}, do {self.neg['nome']}. "
                    f"Já faz {tempo} desde a sua {a['servico_nome'].lower()}{com}. Quer que eu veja um horário para a sua revisão?")
        return (f"Oi{', ' + primeiro if primeiro else ''}! Aqui é a {self.neg.get('atendente', 'equipe')} do {self.neg['nome']} 😊 "
                f"Já faz umas {tempo}{servico}{com}. Quer que eu veja um horário para você esta semana?")

    def chamar_de_volta(self) -> int:
        """Convida quem não vem há N dias (negocio.json: retorno_dias; 0 desliga). Só no horário do salão."""
        dias = self.neg.get("retorno_dias", 35)
        if hasattr(self.ag, "para_cobrar") or not dias or not self.ag.aberto_agora():
            return 0
        n = 0
        for a in self.ag.para_retorno(int(dias), int(self.neg.get("retorno_por_dia", 10))):
            tel, texto = a["telefone"], self.texto_retorno(a)
            r = self._enviar_proativo(tel, texto, "modelo_retorno", [(a["nome"] or "cliente").split()[0], a.get("servico_nome") or "atendimento"])
            if r == "falhou":
                continue
            if r == "sem_modelo":
                self.ag.marcar_retorno(tel, "sem envio")
                self.ag.registrar_mensagem(tel, a["nome"], "sistema", "💌 Faz tempo que este cliente não vem, mas o WhatsApp só deixa "
                                           "chamar com um modelo de mensagem aprovado (veja a aba WhatsApp).")
                continue
            self.ag.marcar_retorno(tel)
            self.at.contexto[tel] = (f"Você mandou ao cliente este convite para voltar ao salão: \"{texto}\". Ele pode estar "
                                     "respondendo a ele: ofereça horários (horarios_livres), de preferência com o mesmo profissional.")
            self._aviso("lembretes", "retorno", tel, a["nome"], f"Último atendimento há {a['dias']} dias")
            n += 1
        return n

    # ---------- relatório da semana ----------
    def relatorio(self, dias: int = 7) -> dict:
        agora = self.ag.agora()
        ini = (agora - timedelta(days=dias)).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        atual = self.ag.relatorio(ini, agora + timedelta(seconds=1))
        anterior = self.ag.relatorio(ini - timedelta(days=dias), ini)
        return {"de": ini.strftime("%d/%m"), "ate": agora.strftime("%d/%m"), "atual": atual, "anterior": anterior,
                "ramo": "loja" if hasattr(self.ag, "para_cobrar") else "salao", "nome": self.neg["nome"]}

    def texto_relatorio(self, r: dict) -> str:
        a, p = r["atual"], r["anterior"]
        def comp(k):
            d = a[k] - p[k]
            return "" if not p[k] and not a[k] else (f" (▲ {d:g})" if d > 0 else f" (▼ {-d:g})" if d < 0 else " (=)")
        horas = a["minutos_economizados"] / 60
        linhas = [f"📊 {r['nome']} · semana {r['de']} a {r['ate']}",
                  f"👥 {a['clientes']} clientes atendidos{comp('clientes')} · {a['mensagens']} mensagens",
                  f"🌙 {a['fora_do_horario']} mensagens fora do horário respondidas na hora"]
        if r["ramo"] == "loja":
            if a.get("motivos_perda"):
                linhas.append("❌ Não fecharam por: " + ", ".join(f"{m} ({n})" for m, n in a["motivos_perda"].items()))
            linhas += [f"🧾 {a['orcamentos']} orçamentos{comp('orcamentos')} · {moeda(a['valor_orcado'])}",
                       f"✅ {a['vendidos']} marcados como vendidos · {moeda(a['valor_vendido'])}",
                       f"🔁 {a['acompanhamentos']} acompanhamentos enviados · {a['recuperados']} viraram venda ({moeda(a['valor_recuperado'])})"]
        else:
            linhas += [f"📅 {a['horarios']} horários marcados{comp('horarios')} · {moeda(a['receita'])}",
                       f"💌 {a['convites_retorno']} clientes chamados de volta · {a['voltaram']} já marcaram"]
        if a["audios"]:
            linhas.append(f"🎤 {a['audios']} áudios entendidos")
        if a.get("garantido"):
            linhas.insert(1, f"💰 {moeda(a['garantido'])} garantidos pelos robôs"
                          + (" (orçamentos que fecharam depois do acompanhamento)" if r["ramo"] == "loja" else
                             f" (confirmados no lembrete {moeda(a['valor_confirmados'])} · clientes que voltaram {moeda(a['valor_voltaram'])}"
                             f" · vagas da lista de espera {moeda(a['valor_vagas'])})"))
        if a.get("taxa_resposta") is not None:
            linhas.append(f"💬 {a['taxa_resposta']}% das mensagens respondidas"
                          + (f" · resposta típica em {a['tempo_resposta_s']} s" if a.get("tempo_resposta_s") is not None else ""))
        linhas += [f"🙋 {a['chamou_voce']} vezes que precisaram de você",
                   (f"⏱️ cerca de {horas:.1f} h de atendimento poupadas".replace(".", ",") if horas >= 1
                    else f"⏱️ cerca de {a['minutos_economizados']} minutos de atendimento poupados")]
        return "\n".join(linhas)

    def relatorio_automatico(self):
        """Segunda-feira, a partir das 8h: manda o relatório da semana no Telegram (uma vez por semana)."""
        agora = self.ag.agora()
        if self.demo or agora.weekday() != 0 or agora.hour < 8 or not (self.telegram and self.telegram.ativo):
            return
        semana = agora.strftime("%G-%V")
        if self.ag.ajuste("relatorio_semana") == semana:
            return
        self.ag.ajuste("relatorio_semana", semana)
        self.telegram.enviar(self.texto_relatorio(self.relatorio(7)))

    def midia_whatsapp(self, telefone: str, nome: str, tipo: str, media_id: str):
        import audio
        dados, mime = b"", ""
        if media_id and tipo in ("image", "document"):
            try:
                dados, mime = audio.baixar_midia_whatsapp(self.wa, media_id)
            except Exception as erro:
                print("WhatsApp: não consegui baixar o anexo:", erro)
        self.receber_midia(telefone, nome, tipo, dados, mime)

    def audio_whatsapp(self, telefone: str, nome: str, media_id: str):
        import audio
        try:
            dados, mime = audio.baixar_midia_whatsapp(self.wa, media_id)
        except Exception as erro:
            print("WhatsApp: não consegui baixar o áudio:", erro)
            dados, mime = b"", "audio/ogg"
        self.receber_audio(telefone, nome, dados, mime)

    # ---------- áudio ----------
    def receber_audio(self, telefone: str, nome: str, dados: bytes, mime: str) -> str | None:
        import audio
        texto, origem = audio.transcrever(dados, mime, self.at.compat)
        if not texto:
            self.ag.registrar_mensagem(telefone, nome, "cliente", "🎤 (áudio que não deu para entender)")
            self.ag.registrar_mensagem(telefone, nome, "sistema", f"🎤 Não consegui transcrever o áudio: {origem}")
            if telefone.startswith("sim-"):
                self.chat_sim.setdefault(telefone, []).append({"de": "cliente", "texto": "🎤 (áudio)", "hora": time.strftime("%H:%M")})
            resp = "Desculpe, não consegui ouvir o seu áudio por aqui 🙏 Pode me escrever?"
            self.enviar(telefone, resp)
            return resp
        nota = ("O cliente mandou um ÁUDIO; o texto abaixo é a transcrição automática e pode ter pequenos erros de palavras. "
                "Responda normalmente, por escrito.")
        self.at.contexto[telefone] = (self.at.contexto.get(telefone, "") + " " + nota).strip()
        return self.receber(telefone, nome, texto, audio=True)

    def receber(self, telefone: str, nome: str, texto: str, audio: bool = False, prefixo: str = "") -> str | None:
        """Mensagem de cliente (de qualquer canal). Roda fora do laço principal: a IA pode demorar alguns segundos."""
        mostrar = (("🎤 " + texto) if audio else texto) if not prefixo else prefixo + texto
        if telefone.startswith("sim-"):
            self.chat_sim.setdefault(telefone, []).append({"de": "cliente", "texto": mostrar, "hora": time.strftime("%H:%M")})
        self.ag.registrar_mensagem(telefone, nome, "cliente", mostrar)
        if self.suspenso:                                # robôs pausados (assinatura): a conversa vai para o dono
            if not self.ag.conversa(telefone)["pausada"]:
                self.ag.pausar(telefone, True)
            self.ag.evento("humano", "para_dono", telefone, nome, texto)
            if telefone not in self.at.avisou_espera:
                self.at.avisou_espera.add(telefone)
                resp = "Recebemos sua mensagem! Em breve alguém da equipe te responde por aqui."
                self.enviar(telefone, resp)
                return resp
            return None
        if self._pedido_lgpd(texto):
            resp = (f"Pode deixar! Seu pedido para apagar seus dados foi registrado e a equipe do {self.neg['nome']} vai cuidar disso. "
                    "Se tiver um horário ou orçamento em aberto, avisamos antes.")
            self._aviso("humano", "chamou_humano", telefone, nome, "Pedido de LGPD: o cliente quer que os dados dele sejam apagados "
                        "(no painel: Conversas › abrir › Apagar dados deste cliente).")
            self.enviar(telefone, resp)
            return resp
        primeira = self.neg.get("aviso_ia", True) and not self._robo_falou_recentemente(telefone)
        resp = self.at.responder(telefone, nome, texto)
        botoes = self.at.botoes.pop(telefone, None)
        if resp:
            if primeira and not self.ag.conversa(telefone)["pausada"]:
                resp += (f"\n\n🤖 Este é o atendimento virtual do {self.neg['nome']}"
                         f"{' (' + self.neg['atendente'] + ')' if self.neg.get('atendente') else ''}. Se quiser falar com uma pessoa, é só pedir.")
            self.enviar(telefone, resp, botoes=botoes)
        return resp

    def _robo_falou_recentemente(self, telefone: str, horas: int = 12) -> bool:
        desde = (self.ag.agora() - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M:%S")
        with self.ag.trava:
            return bool(self.ag.con.execute("SELECT 1 FROM mensagens WHERE telefone = ? AND de = 'robo' AND ts >= ? LIMIT 1",
                                            (telefone, desde)).fetchone())

    @staticmethod
    def _pedido_lgpd(texto: str) -> bool:
        from atendente import normal
        import re
        t = normal(texto)
        return "lgpd" in t or bool(re.search(r"\b(apag|exclu|delet|remov|tir)\w*\s+(todos\s+)?(os\s+)?meus\s+dados", t))

    def receber_midia(self, telefone: str, nome: str, tipo: str, dados: bytes = b"", mime: str = "") -> str:
        """Foto, PDF ou figurinha. Na loja, a foto da lista de materiais vira orçamento; no salão, o caso mais comum é o
        comprovante do sinal: avisa o dono para conferir."""
        rotulo = {"image": "📷 (foto)", "document": "📎 (arquivo)", "video": "🎬 (vídeo)", "sticker": "(figurinha)"}.get(tipo, "📎 (anexo)")
        if hasattr(self.ag, "para_cobrar") and dados and tipo in ("image", "document"):
            import visao
            texto, origem = visao.ler(dados, mime, self.at.compat, usar_claude=bool(self.at.cliente))
            if texto:
                self.at.contexto[telefone] = (self.at.contexto.get(telefone, "") + " O cliente mandou uma FOTO/ARQUIVO (lista de materiais). "
                                              "A transcrição automática está na mensagem dele e pode ter erros: procure cada item com "
                                              "buscar_produtos, calcule o que faltar, pergunte só o que não der para entender (e o bairro), "
                                              "e monte o orçamento.").strip()
                return self.receber(telefone, nome, "Lista que mandei na foto:\n" + texto, prefixo="📷 ") or ""
            self.ag.registrar_mensagem(telefone, nome, "sistema", f"📷 Não consegui ler a foto: {origem}")
        self.ag.registrar_mensagem(telefone, nome, "cliente", rotulo)
        if tipo == "sticker":
            return ""
        sinal = [a for a in getattr(self.ag, "sinais_pendentes", lambda: [])() if a["telefone"] == telefone]
        if sinal:
            a = sinal[0]
            self._aviso("humano", "comprovante", telefone, nome, f"Comprovante do sinal de {moeda(a['sinal'])} · {a['servico_nome']} {a['quando']}")
            resp = "Recebi o comprovante, obrigada! 🙏 A equipe confere e seu horário fica garantido."
        else:
            self._aviso("humano", "comprovante", telefone, nome, f"Mandou {rotulo}: veja no WhatsApp da empresa")
            resp = "Recebi! Por aqui eu leio só texto e áudio, então já avisei a equipe para ver o que você mandou 🙂"
        self.enviar(telefone, resp)
        return resp

    # ---------- lembretes da véspera ----------
    BOTOES_LEMBRETE = ["Confirmo", "Preciso remarcar", "Cancelar"]

    def lembretes(self):
        for a in self.ag.precisam_lembrete():
            primeiro = a["nome"].split()[0]
            txt = (f"Oi, {primeiro}! Lembrete do {self.neg['nome']}: {a['servico_nome']} {a['quando']} com {a['profissional']}. "
                   "Você confirma?")
            if a.get("sinal") and not a.get("sinal_pago"):
                txt += f" (Falta o sinal de {moeda(a['sinal'])} pelo Pix {self.neg.get('pix_chave', '')}.)"
            r = self._enviar_proativo(a["telefone"], txt, "modelo_lembrete", [primeiro, a["servico_nome"], a["quando"]], self.BOTOES_LEMBRETE)
            if r == "falhou":
                continue
            self.ag.marcar_lembrete(a["id"])
            if r == "sem_modelo":
                self.ag.registrar_mensagem(a["telefone"], a["nome"], "sistema", "⏰ Lembrete não enviado: já passou de 24 h desde a última "
                                           "mensagem do cliente e o WhatsApp exige um modelo aprovado (veja a aba WhatsApp).")
                continue
            self._aviso("lembretes", "lembrete", a["telefone"], a["nome"], txt)

    def confirmacao_no_dia(self):
        """Consultório (negocio.json: confirmar_no_dia): quem não confirmou na véspera recebe uma última confirmação no dia."""
        if not self.neg.get("confirmar_no_dia") or not self.ag.aberto_agora():
            return
        for a in self.ag.precisam_confirmacao_dia():
            primeiro = a["nome"].split()[0]
            txt = f"Bom dia, {primeiro}! Sua {a['servico_nome'].lower()} com {a['profissional']} é hoje às {a['inicio'][11:]}. Continua de pé?"
            r = self._enviar_proativo(a["telefone"], txt, "modelo_lembrete", [primeiro, a["servico_nome"], f"hoje às {a['inicio'][11:]}"],
                                      self.BOTOES_LEMBRETE)
            if r == "falhou":
                continue
            self.ag.marcar_lembrete2(a["id"])
            if r == "enviado":
                self._aviso("lembretes", "lembrete", a["telefone"], a["nome"], txt)

    # ---------- lista de espera: abriu vaga, avisa quem estava esperando ----------
    def oferecer_vagas(self) -> int:
        if hasattr(self.ag, "para_cobrar") or not self.ag.aberto_agora():
            return 0
        n = 0
        for v in self.ag.vagas_para_lista():
            tel, primeiro = v["telefone"], (v["nome"] or "").split()[0] if v["nome"] else ""
            quando = f"{dia_bonito(v['data'])} às {v['hora']}"
            txt = (f"Oi{', ' + primeiro if primeiro else ''}! Abriu um horário para {v['servico_nome']} {quando} com {v['profissional_livre']}. "
                   "Quer que eu marque para você?")
            r = self._enviar_proativo(tel, txt, "modelo_vaga", [primeiro or "cliente", v["servico_nome"], quando], ["Quero esse horário", "Não, obrigado"])
            if r == "falhou":
                continue
            if r == "sem_modelo":
                self.ag.marcar_lista(v["id"], "expirou")
                self.ag.registrar_mensagem(tel, v["nome"], "sistema", "🔔 Abriu uma vaga da lista de espera, mas o WhatsApp exige um modelo "
                                           "aprovado para avisar depois de 24 h (veja a aba WhatsApp).")
                continue
            self.ag.marcar_lista(v["id"], "avisado", f"{v['data']} {v['hora']}")
            self.at.ofertas_vaga[tel] = {"id": v["id"], "servico": v["servico"], "data": v["data"], "hora": v["hora"],
                                         "profissional": v["profissional_livre"], "nome": v["nome"]}
            self.at.contexto[tel] = (f"Você avisou o cliente (lista de espera) que abriu vaga para {v['servico_nome']} em {v['data']} às {v['hora']}. "
                                     "Se ele aceitar com outras palavras, confira com horarios_livres e marque com agendar.")
            self._aviso("agenda", "vaga", tel, v["nome"], f"{v['servico_nome']} {quando}")
            n += 1
        return n

    # ---------- conversa parada: ninguém respondeu o cliente ----------
    def conferir_paradas(self) -> list[dict]:
        paradas = self.ag.conversas_paradas(int(self.neg.get("alerta_sem_resposta_minutos", 5)))
        if not hasattr(self, "_alertadas"):
            self._alertadas = set()
        for p in paradas:
            chave = (p["telefone"], p["desde"])
            if chave in self._alertadas:
                continue
            self._alertadas.add(chave)
            quem = p["nome"] or mascarar(p["telefone"])
            self.ag.evento("humano", "parada", p["telefone"], p["nome"], f"Sem resposta há {p['minutos']} min: \"{p['ultima'][:80]}\"")
            if not self.demo and self.telegram and self.telegram.ativo:
                link = (os.environ.get("ESCRITORIO_URL") or "").rstrip("/")
                self.telegram.enviar(f"⏰ {self.neg['nome']}: {quem} está sem resposta há {p['minutos']} min. \"{p['ultima'][:100]}\""
                                     + (f"\nResponder: {link}/painel" if link else ""))
        self.paradas = paradas
        return paradas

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
            "slug": self.slug, **self.ag.painel(len(pausadas)),
            "robos": {rid: {**{k: v for k, v in r.items() if k != "ate"}, "funcao": self.at.ROBOS_FUNCOES[rid], "hoje": hoje.get(rid, 0)}
                      for rid, r in self.robos.items()},
            "numeros": self.ag.numeros_do_dia(),
            "agenda_hoje": [{"hora": a["inicio"][11:], "cliente": a["nome"], "servico": a["servico_nome"],
                             "profissional": a["profissional"], "status": a["status"], "preco": a["preco"]}
                            for a in self.ag.do_dia()],
            "eventos": [{"ts": e["ts"][11:16], "robo": e["robo"], "tipo": e["tipo"], "cliente": e["nome"] or mascarar(e["telefone"] or ""),
                         "texto": e["texto"]} for e in eventos],
            "pendencias": pausadas,
            "chat_sim": {} if self.demo else self.chat_sim,     # na demo cada visitante só vê a própria conversa
            "demo": self.demo, "suspenso": self.suspenso,
            "contato": os.environ.get("ESCRITORIO_DEMO_CONTATO", "") if self.demo else "",
            "paradas": [] if self.demo else getattr(self, "paradas", []),
            "sinais": [] if self.demo else [{"id": a["id"], "nome": a["nome"], "telefone": a["telefone"], "valor": a["sinal"],
                                             "servico": a["servico_nome"], "quando": a["quando"]}
                                            for a in getattr(self.ag, "sinais_pendentes", lambda: [])()],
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
                if time.time() - ultimo_lembrete > 60 and not self.suspenso:
                    ultimo_lembrete = time.time()
                    await asyncio.to_thread(self.lembretes)
                    await asyncio.to_thread(self.dono_demorou)
                    await asyncio.to_thread(self.cobrar_orcamentos)
                    await asyncio.to_thread(self.chamar_de_volta)
                    await asyncio.to_thread(self.cobrar_de_novo)
                    await asyncio.to_thread(self.oferecer_vagas)
                    await asyncio.to_thread(self.confirmacao_no_dia)
                    await asyncio.to_thread(self.conferir_paradas)
                    await asyncio.to_thread(self.relatorio_automatico)
                    if self.demo and time.time() - getattr(self, "_limpou", 0) > 3600:
                        self._limpou = time.time()
                        await asyncio.to_thread(self.limpar_demo)
                    if not self.demo and time.time() - getattr(self, "_limpou", 0) > 6 * 3600:
                        self._limpou = time.time()       # LGPD: não guardar conversa para sempre
                        await asyncio.to_thread(self.ag.apagar_antigas, int(self.neg.get("guardar_conversas_dias", 180)))
                if self.clientes:
                    await self.transmitir()
            except Exception as erro:
                print("Atendimento: erro no laço:", erro)
            await asyncio.sleep(1)

    # ---------- demonstração pública ----------
    def limite_demo(self, tel: str, ip: str) -> str | None:
        """Protege o gasto com IA: por visitante, por IP e por dia. Devolve a mensagem de limite, ou None se pode."""
        agora = time.time()
        regras = ((f"tel:{tel}", 3600, 25), (f"ip:{ip}", 3600, 60), ("dia", 86400, int(os.environ.get("ESCRITORIO_DEMO_LIMITE", "400"))))
        for chave, janela, maximo in regras:
            lista = [x for x in self.limites.get(chave, []) if agora - x < janela]
            self.limites[chave] = lista
            if len(lista) >= maximo:
                return ("A demonstração chegou ao limite de mensagens por agora 🙂 Volte mais tarde ou fale com a gente para "
                        "ver o atendimento no seu negócio.")
        for chave, _, _ in regras:
            self.limites[chave].append(agora)
        return None

    def limpar_demo(self):
        """Apaga o que tiver mais de 24 h (conversas de visitantes, horários e orçamentos de teste)."""
        if not self.demo:
            return
        corte = (self.ag.agora() - timedelta(days=1))
        c1, c2 = corte.strftime("%Y-%m-%d %H:%M:%S"), corte.strftime("%Y-%m-%d %H:%M")
        with self.ag.trava:
            con = self.ag.con
            con.execute("DELETE FROM mensagens WHERE ts < ?", (c1,))
            con.execute("DELETE FROM eventos WHERE ts < ?", (c1,))
            con.execute("DELETE FROM conversas WHERE atualizado_em < ?", (c2,))
            con.execute("DELETE FROM agendamentos WHERE criado_em < ?", (c2,))
            if hasattr(self.ag, "para_cobrar"):
                con.execute("DELETE FROM orcamentos WHERE criado_em < ?", (c2,))
            con.commit()
        vivos = {r[0] for r in self.ag.con.execute("SELECT DISTINCT telefone FROM mensagens")}
        for tel in [k for k in self.chat_sim if k not in vivos]:
            self.chat_sim.pop(tel, None)

    # ---------- WhatsApp: assinatura da Meta ----------
    def assinatura_ok(self, corpo: bytes, assinatura: str) -> bool:
        segredo = (self.wa or {}).get("app_secret")
        if not segredo and (self.wa or {}).get("origem") == "conectar":      # conectado pelo botão: a chave é a do app da plataforma
            import whatsapp_meta
            segredo = whatsapp_meta.ler_app().get("app_secret")
        if not segredo:
            return True                    # sem app_secret configurado não dá para conferir
        esperado = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        return hmac.compare_digest(esperado, assinatura or "")


PAGINA_ORCAMENTO = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Orçamento nº {numero}</title><style>body{{font:15px/1.5 system-ui,sans-serif;color:#1d1d1f;max-width:820px;margin:0 auto;padding:24px 16px}}
h1{{font-size:24px;margin:0}}.topo{{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;border-bottom:3px solid #ff8c1a;padding-bottom:12px}}
table{{width:100%;border-collapse:collapse;margin:16px 0}}th,td{{padding:8px 6px;border-bottom:1px solid #ddd;text-align:left}}td.n,th.n{{text-align:right;white-space:nowrap}}
.tot td{{font-weight:700;font-size:17px}}.nota{{color:#555;font-size:13px}}button{{margin-top:12px;padding:10px 18px;border:0;border-radius:8px;background:#ff8c1a;color:#fff;font-size:15px;cursor:pointer}}
.scroll{{overflow-x:auto}}@media print{{button{{display:none}}}}</style></head><body>
<div class="topo"><div><h1>{loja}</h1><div class="nota">{endereco} · {telefone}</div></div>
<div><b>Orçamento nº {numero}</b><br><span class="nota">Emitido em {emitido} · válido até {validade}</span></div></div>
<p>Cliente: <b>{cliente}</b> · Entrega: <b>{entrega}</b></p>
<div class="scroll"><table><thead><tr><th>Produto</th><th class="n">Qtd.</th><th class="n">Preço un.</th><th class="n">Total</th></tr></thead><tbody>{linhas}
<tr><td colspan="3" class="n">Subtotal</td><td class="n">{subtotal}</td></tr>{desconto}
<tr><td colspan="3" class="n">Frete</td><td class="n">{frete}</td></tr>
<tr class="tot"><td colspan="3" class="n">Total</td><td class="n">{total}</td></tr></tbody></table></div>
<p class="nota">Peso aproximado: {peso} kg. Preços e estoque sujeitos a alteração após a validade; o estoque não fica reservado até o pagamento.
Orçamento gerado pelo atendimento automático da loja · Escritório dos Robôs. <a href="/privacidade">Privacidade</a></p><button onclick="print()">Imprimir ou salvar em PDF</button></body></html>"""


def pagina_orcamento(s: "Servico", o: dict) -> str:
    from html import escape as e
    linhas = "".join(f"<tr><td>{e(i['produto'])}</td><td class='n'>{i['quantidade']:g} {e(i['unidade'])}</td>"
                     f"<td class='n'>{moeda(i['preco_unitario'])}</td><td class='n'>{moeda(i['total'])}</td></tr>" for i in o["itens"])
    desconto = f"<tr><td colspan='3' class='n'>Desconto</td><td class='n'>− {moeda(o['desconto'])}</td></tr>" if o["desconto"] else ""
    entrega = f"{o['bairro']} (prazo {o['prazo_dias']} dia(s) útil(eis))" if o["prazo_dias"] else (o["bairro"] or "Retirada na loja")
    return PAGINA_ORCAMENTO.format(
        numero=o["numero"], loja=e(s.neg["nome"]), endereco=e(s.neg.get("endereco", "")), telefone=e(s.neg.get("telefone", "")),
        emitido=e(o["criado_em"][8:10] + "/" + o["criado_em"][5:7] + "/" + o["criado_em"][:4]),
        validade=e(o["validade"][8:10] + "/" + o["validade"][5:7] + "/" + o["validade"][:4]), cliente=e(o["nome"]), entrega=e(entrega),
        linhas=linhas, subtotal=moeda(o["subtotal"]), desconto=desconto, frete=moeda(o["frete"]) if o["frete"] else "grátis",
        total=moeda(o["total"]), peso=f"{o['peso_kg']:g}")


_TODOS: list = []           # todos os negócios registrados (a página do orçamento procura em todas as lojas)
REG: dict = {}              # slug -> Servico (também os criados pelo admin com o servidor já rodando)
_ROTAS = {"feitas": False}


def processar_mensagens(s: "Servico", v: dict):
    """Um bloco 'value' de aviso da Meta: entrega cada mensagem recebida ao negócio (chamado dentro de uma rota async)."""
    nomes = {c.get("wa_id"): c.get("profile", {}).get("name", "") for c in v.get("contacts", [])}
    for m in v.get("messages", []):
        tel = m.get("from", "")
        if m.get("type") == "text":
            asyncio.create_task(asyncio.to_thread(s.receber, tel, nomes.get(tel, ""), m["text"]["body"]))
        elif m.get("type") == "interactive" and m.get("interactive", {}).get("type") == "button_reply":
            titulo = m["interactive"]["button_reply"].get("title", "")
            asyncio.create_task(asyncio.to_thread(s.receber, tel, nomes.get(tel, ""), titulo))
        elif m.get("type") == "button" and m.get("button", {}).get("text"):      # botão de um modelo (lembrete etc.)
            asyncio.create_task(asyncio.to_thread(s.receber, tel, nomes.get(tel, ""), m["button"]["text"]))
        elif m.get("type") in ("image", "document", "video", "sticker"):
            mid = (m.get(m["type"]) or {}).get("id", "")
            asyncio.create_task(asyncio.to_thread(s.midia_whatsapp, tel, nomes.get(tel, ""), m["type"], mid))
        elif m.get("type") == "audio" and m.get("audio", {}).get("id"):
            asyncio.create_task(asyncio.to_thread(s.audio_whatsapp, tel, nomes.get(tel, ""), m["audio"]["id"]))


def registrar(app: FastAPI, pasta_dados: str, autorizado, base=None, slug: str = "atendimento", demo: bool = False) -> Servico:
    """Cria o negócio e o coloca no ar. As rotas são genéricas (/api/{slug}/...), então funciona também para clientes
    criados depois que o servidor ligou. autorizado(cookies) ou autorizado(cookies, slug)."""
    import inspect
    if demo:
        checar = lambda cookies: True
    elif len(inspect.signature(autorizado).parameters) >= 2:
        checar = lambda cookies: autorizado(cookies, slug)
    else:
        checar = autorizado
    s = Servico(pasta_dados, checar, base, slug, demo=demo)
    _TODOS.append(s)
    REG[slug] = s
    if not _ROTAS["feitas"]:
        _ROTAS["feitas"] = True
        registrar_rotas(app)
    return s          # o servidor principal chama s.laco() no ciclo de vida dele


def remover(slug: str):
    s = REG.pop(slug, None)
    if s in _TODOS:
        _TODOS.remove(s)
    return s


def _tel_sim(valor, n=24) -> str:
    return "sim-" + "".join(ch for ch in str(valor or "1") if ch.isalnum())[:n]


def registrar_rotas(app: FastAPI):
    def achar(slug):
        s = REG.get(slug)
        if not s:
            raise HTTPException(status_code=404, detail="negócio não encontrado")
        return s

    @app.websocket("/ws/{slug}")
    async def ws_atendimento(ws: WebSocket, slug: str):
        s = REG.get(slug)
        if not s or not s.autorizado(ws.cookies):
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

    @app.post("/api/{slug}/simulador")
    async def simulador(slug: str, request: Request):
        s = achar(slug)
        d = await request.json()
        tel = _tel_sim(d.get("telefone"))
        texto = str(d.get("texto", "")).strip()[:300 if s.demo else 1000]
        if not texto:
            return JSONResponse({"erro": "mensagem vazia"}, status_code=400)
        if s.demo:
            ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else "")
            aviso = s.limite_demo(tel, ip)
            if aviso:
                return {"resposta": aviso, "limite": True}
        resp = await asyncio.to_thread(s.receber, tel, str(d.get("nome", ""))[:40], texto)
        await s.transmitir()
        return {"resposta": resp}

    @app.get("/api/{slug}/simulador-chat")
    async def simulador_chat(slug: str, telefone: str):
        """Demonstração: só a conversa deste visitante (o código dele é longo e aleatório)."""
        s = achar(slug)
        if not s.demo:
            raise HTTPException(status_code=404)
        tel = _tel_sim(telefone)
        return {"mensagens": s.chat_sim.get(tel, [])[-60:], "esperando": any(p["telefone"] == tel for p in s._pausadas())}

    @app.post("/api/{slug}/simulador-midia")
    async def simulador_midia(slug: str, request: Request):
        import base64
        s = achar(slug)
        if s.demo:
            return JSONResponse({"erro": "anexos desligados na demonstração"}, status_code=403)
        d = await request.json()
        tel = _tel_sim(d.get("telefone"))
        try:
            dados = base64.b64decode(str(d.get("dados", "")), validate=False)
        except Exception:
            return JSONResponse({"erro": "arquivo inválido"}, status_code=400)
        mime = str(d.get("mime", "image/jpeg"))[:60]
        tipo = "document" if mime == "application/pdf" else "image"
        s.chat_sim.setdefault(tel, []).append({"de": "cliente", "texto": "📷 (foto enviada)", "hora": time.strftime("%H:%M")})
        resp = await asyncio.to_thread(s.receber_midia, tel, str(d.get("nome", ""))[:40], tipo, dados, mime)
        await s.transmitir()
        return {"resposta": resp}

    @app.post("/api/{slug}/simulador-audio")
    async def simulador_audio(slug: str, request: Request):
        import base64
        s = achar(slug)
        if s.demo:
            return JSONResponse({"erro": "áudio desligado na demonstração"}, status_code=403)
        d = await request.json()
        tel = _tel_sim(d.get("telefone"), 20)
        try:
            dados = base64.b64decode(str(d.get("audio", "")), validate=False)
        except Exception:
            return JSONResponse({"erro": "áudio inválido"}, status_code=400)
        if not dados or len(dados) > 10 * 1024 * 1024:
            return JSONResponse({"erro": "áudio vazio ou maior que 10 MB"}, status_code=400)
        mime = str(d.get("mime", "audio/webm"))[:60]
        resp = await asyncio.to_thread(s.receber_audio, tel, str(d.get("nome", ""))[:40], dados, mime)
        await s.transmitir()
        return {"resposta": resp}

    @app.post("/api/{slug}/dono/responder")
    async def dono_responder(slug: str, request: Request):
        s = achar(slug)
        d = await request.json()
        tel, texto = str(d.get("telefone", "")), str(d.get("texto", "")).strip()[:1000]
        if not tel or not texto:
            return JSONResponse({"erro": "faltou telefone ou texto"}, status_code=400)
        await asyncio.to_thread(s.enviar, tel, texto, "dono")
        s.ag.evento("humano", "dono_respondeu", tel, None, texto)
        await s.transmitir()
        return {"ok": True}

    @app.post("/api/{slug}/dono/resolver")
    async def dono_resolver(slug: str, request: Request):
        s = achar(slug)
        d = await request.json()
        s.at.devolver_ao_robo(str(d.get("telefone", "")))
        s.ag.registrar_mensagem(str(d.get("telefone", "")), None, "sistema", "↩️ Você devolveu a conversa para o robô.")
        s.ag.evento("humano", "resolvido", str(d.get("telefone", "")), None, "Conversa devolvida para o robô.")
        await s.transmitir()
        return {"ok": True}

    @app.get("/orcamento/{token}")
    async def ver_orcamento(token: str):
        from fastapi.responses import HTMLResponse
        for loja in _TODOS:
            if hasattr(loja.ag, "orcamento_por_token"):
                o = loja.ag.orcamento_por_token(token)
                if o:
                    return HTMLResponse(pagina_orcamento(loja, o))
        return PlainTextResponse("Orçamento não encontrado.", status_code=404)

    def servico_do_webhook(slug):
        s = REG.get(slug)
        return None if (not s or s.demo) else s

    async def wa_verificar(request: Request, slug: str):
        s = servico_do_webhook(slug)
        q = request.query_params
        if s and s.wa and q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == s.wa.get("verify_token"):
            return PlainTextResponse(q.get("hub.challenge", ""))
        return PlainTextResponse("recusado", status_code=403)

    async def wa_receber(request: Request, slug: str):
        s = servico_do_webhook(slug)
        corpo = await request.body()
        if not s or not s.wa or not s.assinatura_ok(corpo, request.headers.get("x-hub-signature-256", "")):
            return PlainTextResponse("recusado", status_code=403)
        dados = json.loads(corpo or b"{}")
        for entrada in dados.get("entry", []):
            for mudanca in entrada.get("changes", []):
                processar_mensagens(s, mudanca.get("value", {}))
        return {"ok": True}

    @app.get("/webhook/whatsapp")
    async def wa_verificar_salao(request: Request):
        return await wa_verificar(request, "atendimento")

    @app.post("/webhook/whatsapp")
    async def wa_receber_salao(request: Request):
        return await wa_receber(request, "atendimento")

    @app.get("/webhook/whatsapp-{slug}")
    async def wa_verificar_slug(request: Request, slug: str):
        return await wa_verificar(request, slug)

    @app.post("/webhook/whatsapp-{slug}")
    async def wa_receber_slug(request: Request, slug: str):
        return await wa_receber(request, slug)
