"""
Botão "Conectar WhatsApp" (Cadastro incorporado da Meta / Embedded Signup) para os clientes da plataforma.

Você (a plataforma) cadastra UMA VEZ o seu app da Meta, já aprovado como Provedor de Tecnologia, em
Admin › Configurações › WhatsApp da plataforma. Depois cada cliente conecta o próprio número pelo painel:
abre a janela da Meta, entra com o Facebook, escolhe a empresa e confirma o número por SMS. O servidor então:
  1. troca o código da janela por um token só daquele cliente;
  2. assina os avisos (webhook) da conta do WhatsApp dele no seu app;
  3. registra o número na API (com um PIN de 6 dígitos guardado no servidor);
  4. manda para aprovação os modelos de mensagem (lembrete, vaga, retorno e, na loja, cobrança de orçamento);
  5. salva tudo no whatsapp.json do negócio. O cliente nunca vê token nenhum.

Todas as mensagens dos números conectados assim chegam num endereço só: /webhook/meta (cadastrado no seu app).

Rotas:
  GET  /api/admin/meta                         configuração do app (sem mostrar a chave secreta)
  POST /api/admin/meta                         {app_id, app_secret, config_id, versao} | {desligar: true}
  GET  /api/painel/{slug}/whatsapp/conectar    o que o botão precisa (app_id, config_id) e a situação do número
  POST /api/painel/{slug}/whatsapp/conectar    {code, waba_id, phone_number_id, coexistencia}
  POST /api/painel/{slug}/whatsapp/modelos     confere na Meta a situação dos modelos (e manda os que faltam)
  GET/POST /webhook/meta                       avisos da Meta de todos os números conectados pelo botão

Teste sem a Meta: ESCRITORIO_GRAPH_URL=http://localhost:PORTA aponta para uma Meta de mentira.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

VERSAO = "v21.0"
ARQUIVO = Path(os.environ["ESCRITORIO_DADOS"]) / "meta_app.json" if os.environ.get("ESCRITORIO_DADOS") \
    else Path(__file__).resolve().parent.parent / "meta_app.json"


def graph() -> str:
    return (os.environ.get("ESCRITORIO_GRAPH_URL") or "https://graph.facebook.com").rstrip("/")


# ---------------- configuração do app da plataforma ----------------
def ler_app() -> dict:
    try:
        c = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def salvar_app(c: dict):
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARQUIVO.with_name(ARQUIVO.name + ".tmp")
    tmp.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, ARQUIVO)


def app_pronto(c: dict | None = None) -> bool:
    c = ler_app() if c is None else c
    return bool(c.get("app_id") and c.get("app_secret") and c.get("config_id"))


def mascara(v: str) -> str:
    return ("•" * 6 + v[-4:]) if v else ""


# ---------------- conversa com a Meta ----------------
class ErroMeta(Exception):
    def __init__(self, mensagem: str, codigo=None, sub=None):
        super().__init__(mensagem)
        self.codigo, self.sub = codigo, sub


def chamar(metodo: str, caminho: str, token: str | None = None, corpo: dict | None = None, params: dict | None = None) -> dict:
    url = f"{graph()}/{ler_app().get('versao') or VERSAO}/{caminho.lstrip('/')}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    dados = json.dumps(corpo).encode() if corpo is not None else None
    cab = {"Content-Type": "application/json"}
    if token:
        cab["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=dados, headers=cab, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read()).get("error", {})
        except Exception:
            err = {}
        raise ErroMeta(err.get("error_user_msg") or err.get("message") or f"HTTP {e.code}", err.get("code"), err.get("error_subcode"))
    except Exception as e:
        raise ErroMeta(f"sem resposta da Meta ({e})")


def trocar_codigo(code: str) -> str:
    """O código que a janela da Meta devolve vale poucos minutos: vira um token do negócio do cliente."""
    c = ler_app()
    r = chamar("GET", "oauth/access_token", params={"client_id": c["app_id"], "client_secret": c["app_secret"], "code": code})
    if not r.get("access_token"):
        raise ErroMeta("a Meta não devolveu o token")
    return r["access_token"]


# Modelos de mensagem enviados para aprovação. As variáveis seguem o que servico.py manda em cada caso.
def modelos_para(ramo: str) -> dict:
    lembrete_txt = ("Olá, {{1}}! Passando para lembrar da sua consulta: {{2}} {{3}}. Você confirma?" if ramo == "consultorio"
                    else "Olá, {{1}}! Passando para lembrar do seu horário: {{2}} {{3}}. Você confirma?")
    m = {
        "modelo_lembrete": {"name": "er_lembrete_v1", "category": "UTILITY", "texto": lembrete_txt,
                            "exemplo": ["Ana", "Limpeza", "amanhã às 14:00"], "botoes": ["Confirmo", "Preciso remarcar", "Cancelar"]},
        "modelo_vaga": {"name": "er_vaga_v1", "category": "UTILITY",
                        "texto": "Olá, {{1}}! Abriu um horário para {{2}} {{3}}, como você pediu na lista de espera. Quer ficar com ele?",
                        "exemplo": ["Ana", "Corte", "amanhã às 10:00"], "botoes": ["Quero esse horário", "Não, obrigado"]},
        "modelo_retorno": {"name": "er_retorno_v1", "category": "MARKETING",
                           "texto": "Oi, {{1}}! Faz um tempinho do seu último atendimento ({{2}}). Quer que eu veja um horário para você esta semana?",
                           "exemplo": ["Ana", "Corte"], "botoes": []},
    }
    if ramo == "loja":
        m = {"modelo_cobranca": {"name": "er_orcamento_v1", "category": "UTILITY",
                                 "texto": "Oi, {{1}}! Ficou alguma dúvida no orçamento nº {{2}} ({{3}})? Responda esta mensagem que eu te ajudo.",
                                 "exemplo": ["Carlos", "1042", "R$ 1.250,00"], "botoes": []}}
    return m


def criar_modelos(waba_id: str, token: str, ramo: str) -> dict:
    """Manda cada modelo para a Meta aprovar. Já existir não é erro. Devolve {chave: nome} e os problemas."""
    nomes, problemas = {}, []
    for chave, m in modelos_para(ramo).items():
        comp = [{"type": "BODY", "text": m["texto"], "example": {"body_text": [m["exemplo"]]}}]
        if m["botoes"]:
            comp.append({"type": "BUTTONS", "buttons": [{"type": "QUICK_REPLY", "text": b} for b in m["botoes"]]})
        try:
            chamar("POST", f"{waba_id}/message_templates", token,
                   {"name": m["name"], "language": "pt_BR", "category": m["category"], "components": comp})
            nomes[chave] = m["name"]
        except ErroMeta as e:
            if "already exists" in str(e).lower() or "já existe" in str(e).lower() or e.sub == 2388024:
                nomes[chave] = m["name"]
            else:
                problemas.append(f"{m['name']}: {e}")
    return {"nomes": nomes, "problemas": problemas}


def situacao_modelos(waba_id: str, token: str) -> dict:
    r = chamar("GET", f"{waba_id}/message_templates", token, params={"fields": "name,status,rejected_reason", "limit": 100})
    return {t.get("name"): {"status": t.get("status", ""), "motivo": t.get("rejected_reason", "")} for t in r.get("data", [])}


TRADUZ_STATUS = {"APPROVED": "aprovado", "PENDING": "em análise", "REJECTED": "recusado", "PAUSED": "pausado",
                 "DISABLED": "desativado", "IN_APPEAL": "em recurso", "": "não enviado"}


# ---------------- rotas ----------------
def registrar_rotas(app: FastAPI):
    import servico as _sv

    def achar(slug):
        s = _sv.REG.get(slug)
        return s if s and not s.demo else None

    def ler_wa(s) -> dict:
        try:
            return json.load(open(s.base / "whatsapp.json", encoding="utf-8"))
        except Exception:
            return {}

    def salvar_wa(s, c: dict):
        arq = s.base / "whatsapp.json"
        if arq.exists():
            os.replace(arq, arq.with_name("whatsapp.json.anterior"))
            os.chmod(arq.with_name("whatsapp.json.anterior"), 0o600)
        tmp = arq.with_name("whatsapp.json.tmp")
        tmp.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, arq)
        s.wa = s._config_whatsapp()

    def eh_admin(request: Request) -> bool:
        return bool(getattr(request.state, "admin", False))

    def base_publica(request: Request) -> str:
        return (os.environ.get("ESCRITORIO_URL") or str(request.base_url)).rstrip("/")

    async def avisar(s):
        try:
            await s.transmitir()
        except Exception:
            pass

    # ----- administrador: o app da Meta da plataforma -----
    @app.get("/api/admin/meta")
    async def ver_app(request: Request):
        if not eh_admin(request):
            return JSONResponse({"erro": "só o administrador"}, status_code=403)
        c = ler_app()
        if not c.get("verify_token"):
            c["verify_token"] = "robos-" + secrets.token_urlsafe(12)
            salvar_app(c)
        base = base_publica(request)
        return {"pronto": app_pronto(c), "app_id": c.get("app_id", ""), "config_id": c.get("config_id", ""),
                "app_secret": mascara(c.get("app_secret", "")), "versao": c.get("versao") or VERSAO,
                "webhook_url": base + "/webhook/meta", "verify_token": c["verify_token"], "publico": base.startswith("https://"),
                "dominio": urllib.parse.urlparse(base).hostname or ""}

    @app.post("/api/admin/meta")
    async def salvar_app_rota(request: Request):
        if not eh_admin(request) or request.headers.get("x-painel") != "1":
            return JSONResponse({"erro": "só o administrador"}, status_code=403)
        d = await request.json()
        c = ler_app()
        if d.get("desligar"):
            for k in ("app_id", "app_secret", "config_id"):
                c.pop(k, None)
            salvar_app(c)
            return {"ok": True, "mensagem": "Botão desligado. Os números já conectados continuam funcionando."}
        for k, padrao in (("app_id", r"\D"), ("config_id", r"\D")):
            v = re.sub(padrao, "", str(d.get(k, "")))
            if v:
                c[k] = v[:30]
        seg = re.sub(r"\s+", "", str(d.get("app_secret", "")))
        if seg:
            if not re.fullmatch(r"[0-9a-f]{32}", seg):
                return JSONResponse({"erro": "A chave secreta do app tem 32 letras e números (Configurações do app › Básico › Chave secreta do app)."}, status_code=400)
            c["app_secret"] = seg
        v = str(d.get("versao", "")).strip()
        if re.fullmatch(r"v\d{2}\.0", v):
            c["versao"] = v
        if not c.get("verify_token"):
            c["verify_token"] = "robos-" + secrets.token_urlsafe(12)
        salvar_app(c)
        if not app_pronto(c):
            return {"ok": False, "mensagem": "Salvo. Falta preencher: " + ", ".join(
                n for k, n in (("app_id", "ID do app"), ("app_secret", "chave secreta"), ("config_id", "ID da configuração")) if not c.get(k)) + "."}

        def conferir():            # o app_id e a chave batem? (token do próprio app: id|segredo)
            return chamar("GET", c["app_id"], f"{c['app_id']}|{c['app_secret']}", params={"fields": "name"})
        try:
            r = await asyncio.to_thread(conferir)
            return {"ok": True, "mensagem": f"Pronto! App \"{r.get('name', c['app_id'])}\" conferido com a Meta. "
                                            "O botão \"Conectar WhatsApp\" já aparece no painel dos clientes."}
        except ErroMeta as e:
            return {"ok": False, "mensagem": f"Salvo, mas a Meta recusou o ID do app ou a chave secreta: {e}"}

    # ----- cliente: o botão -----
    def resumo_numero(s) -> dict:
        w = ler_wa(s)
        return {"ligado": bool(s.wa), "pelo_botao": w.get("origem") == "conectar", "numero": w.get("numero", ""),
                "nome_verificado": w.get("nome_verificado", ""), "modelos": w.get("modelos_situacao", {}),
                "coexistencia": bool(w.get("coexistencia"))}

    @app.get("/api/painel/{slug}/whatsapp/conectar")
    async def ver_botao(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return JSONResponse({"erro": "negócio não encontrado"}, status_code=404)
        c = ler_app()
        return {"disponivel": app_pronto(c), "app_id": c.get("app_id", ""), "config_id": c.get("config_id", ""),
                "versao": c.get("versao") or VERSAO, "admin": eh_admin(request), **resumo_numero(s)}

    @app.post("/api/painel/{slug}/whatsapp/conectar")
    async def conectar(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return JSONResponse({"erro": "negócio não encontrado"}, status_code=404)
        if request.headers.get("x-painel") != "1":
            return JSONResponse({"erro": "pedido recusado (abra pelo Painel do Dono)"}, status_code=403)
        if not app_pronto():
            return JSONResponse({"erro": "O botão ainda não foi liberado pela plataforma."}, status_code=400)
        d = await request.json()
        code = str(d.get("code", "")).strip()
        waba = re.sub(r"\D", "", str(d.get("waba_id", "")))
        pnid = re.sub(r"\D", "", str(d.get("phone_number_id", "")))
        coex = bool(d.get("coexistencia"))
        if not code or not waba or not pnid:
            return JSONResponse({"erro": "A janela da Meta não terminou o cadastro (faltou o número ou a autorização). Tente de novo."}, status_code=400)
        for outro in _sv.REG.values():                 # o mesmo número não pode atender dois negócios
            if outro is not s and not outro.demo and (outro.wa or {}).get("phone_number_id") == pnid:
                return JSONResponse({"erro": "Esse número já está conectado em outro negócio da plataforma."}, status_code=409)

        def fazer():
            passos = []
            token = trocar_codigo(code)
            chamar("POST", f"{waba}/subscribed_apps", token, {})
            passos.append("avisos ligados")
            pin = ler_wa(s).get("pin") or f"{secrets.randbelow(10 ** 6):06d}"
            if not coex:                                # número novo: registra na API. (No modo coexistência o app do celular continua dono do número.)
                try:
                    chamar("POST", f"{pnid}/register", token, {"messaging_product": "whatsapp", "pin": pin})
                    passos.append("número registrado")
                except ErroMeta as e:
                    if "already registered" not in str(e).lower():
                        raise
            info = {}
            try:
                info = chamar("GET", pnid, token, params={"fields": "display_phone_number,verified_name"})
            except ErroMeta:
                pass
            mod = criar_modelos(waba, token, s.neg.get("ramo", ""))
            return token, pin, info, mod, passos

        try:
            token, pin, info, mod, passos = await asyncio.to_thread(fazer)
        except ErroMeta as e:
            return JSONResponse({"erro": f"A Meta não aceitou: {e}. Tente conectar de novo; se repetir, fale com o suporte."}, status_code=502)
        w = ler_wa(s)
        w.update({"token": token, "phone_number_id": pnid, "waba_id": waba, "pin": pin, "origem": "conectar",
                  "versao": ler_app().get("versao") or VERSAO, "numero": info.get("display_phone_number", ""),
                  "nome_verificado": info.get("verified_name", ""), "coexistencia": coex})
        w.pop("app_secret", None)                      # quem confere a assinatura agora é o /webhook/meta, com a chave da plataforma
        w.setdefault("verify_token", "robos-" + secrets.token_urlsafe(9))
        w.update(mod["nomes"])
        w["modelos_situacao"] = {n: "PENDING" for n in mod["nomes"].values()}
        salvar_wa(s, w)
        s.ag.evento("recepcao", "ferramenta", None, None, f"WhatsApp conectado: {w['numero'] or pnid}")
        await avisar(s)
        msg = (f"WhatsApp conectado{': ' + w['numero'] if w['numero'] else ''}! Os robôs já respondem por ele. "
               f"Mandamos {len(mod['nomes'])} modelos de mensagem para a Meta aprovar (costuma levar de minutos a 1 dia).")
        if mod["problemas"]:
            msg += " Alguns modelos não foram aceitos: " + "; ".join(mod["problemas"])[:300]
        return {"ok": True, "mensagem": msg, **resumo_numero(s)}

    @app.post("/api/painel/{slug}/whatsapp/modelos")
    async def conferir_modelos(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return JSONResponse({"erro": "negócio não encontrado"}, status_code=404)
        if request.headers.get("x-painel") != "1":
            return JSONResponse({"erro": "pedido recusado (abra pelo Painel do Dono)"}, status_code=403)
        w = ler_wa(s)
        if not w.get("waba_id") or not w.get("token"):
            return JSONResponse({"erro": "Conecte o WhatsApp pelo botão primeiro."}, status_code=400)

        def fazer():
            sit = situacao_modelos(w["waba_id"], w["token"])
            faltam = [m["name"] for m in modelos_para(s.neg.get("ramo", "")).values() if m["name"] not in sit]
            mod = criar_modelos(w["waba_id"], w["token"], s.neg.get("ramo", "")) if faltam else {"nomes": {}, "problemas": []}
            if faltam:
                sit = situacao_modelos(w["waba_id"], w["token"])
            return sit, mod
        try:
            sit, mod = await asyncio.to_thread(fazer)
        except ErroMeta as e:
            return JSONResponse({"erro": f"Não consegui conferir na Meta: {e}"}, status_code=502)
        w.update(mod["nomes"])
        nossos = {m["name"] for m in modelos_para(s.neg.get("ramo", "")).values()}
        w["modelos_situacao"] = {n: v["status"] for n, v in sit.items() if n in nossos}
        salvar_wa(s, w)
        apelido = {"er_lembrete_v1": "lembrete", "er_vaga_v1": "aviso de vaga", "er_retorno_v1": "convite para voltar", "er_orcamento_v1": "acompanhamento do orçamento"}
        recusados = [apelido.get(n, n) for n, v in sit.items() if n in nossos and v["status"] == "REJECTED"]
        return {"ok": True, "mensagem": "Situação atualizada." + (f" A Meta recusou: {', '.join(recusados)}. Os robôs continuam respondendo normalmente; "
                                                                  "só essa mensagem automática fica sem enviar depois de 24 h. Fale com o suporte para ajustarmos o texto." if recusados else ""),
                **resumo_numero(s)}

    # ----- avisos da Meta de todos os números conectados pelo botão -----
    @app.get("/webhook/meta")
    async def meta_verificar(request: Request):
        q, c = request.query_params, ler_app()
        if c.get("verify_token") and q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == c["verify_token"]:
            return PlainTextResponse(q.get("hub.challenge", ""))
        return PlainTextResponse("recusado", status_code=403)

    @app.post("/webhook/meta")
    async def meta_receber(request: Request):
        corpo = await request.body()
        segredo = ler_app().get("app_secret", "")
        esperado = "sha256=" + hmac.new(segredo.encode(), corpo, hashlib.sha256).hexdigest()
        if not segredo or not hmac.compare_digest(esperado, request.headers.get("x-hub-signature-256", "")):
            return PlainTextResponse("recusado", status_code=403)
        dados = json.loads(corpo or b"{}")
        por_numero = {(s.wa or {}).get("phone_number_id"): s for s in _sv.REG.values() if not s.demo and s.wa}
        for entrada in dados.get("entry", []):
            for mudanca in entrada.get("changes", []):
                v = mudanca.get("value", {})
                if mudanca.get("field") == "message_template_status_update":
                    for s in por_numero.values():
                        w = ler_wa(s)
                        if w.get("waba_id") == str(entrada.get("id")) and v.get("message_template_name") in (w.get("modelos_situacao") or {}):
                            w["modelos_situacao"][v["message_template_name"]] = v.get("event", "")
                            salvar_wa(s, w)
                    continue
                s = por_numero.get((v.get("metadata") or {}).get("phone_number_id"))
                if s:
                    _sv.processar_mensagens(s, v)
        return {"ok": True}
