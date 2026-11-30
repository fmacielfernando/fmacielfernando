"""
O atendente: recebe a mensagem de um cliente e devolve a resposta.

Modos:
  ia     uma IA responde com as informações do negócio e usa ferramentas (ver horários, agendar,
         cancelar, chamar o dono):
           - Claude (padrão): precisa de ANTHROPIC_API_KEY;
           - Qwen ou outra API no formato da OpenAI: ATENDIMENTO_PROVEDOR=qwen e QWEN_API_KEY
             (veja provedor_compat.py).
  demo   menu guiado (1 a 4), sem IA e sem custo. Também é o plano B se a IA falhar.

Cada função do atendimento aparece como um robô no escritório:
  recepcao (recebe e entende), agenda (horários), orcamentos (serviços e preços),
  lembretes (confirma presença no dia anterior) e humano (chama o dono).
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timedelta

from agenda import NOMES_DIAS, Agenda, ErroAgenda

MODELO = os.environ.get("ATENDIMENTO_MODELO", "claude-opus-5-5")
NOVA_CONVERSA_APOS_HORAS = 12       # depois disso a conversa recomeça do zero (sem editar histórico antigo)
MAX_PASSOS_FERRAMENTAS = 8


def normal(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip()


PEDE_PESSOA = ("falar com um atendente", "falar com atendente", "falar com alguem", "falar com uma pessoa", "pessoa de verdade",
               "atendente humano", "falar com um humano", "falar com humano", "falar com o dono", "falar com a dona",
               "falar com o gerente", "falar com a gerente", "quero um atendente", "chama um atendente", "chamar um atendente")
PROMETEU_CHAMAR = ("vou chamar", "vou transferir", "transferindo", "vou passar para", "vou te passar", "um atendente vai",
                   "alguem da equipe vai", "nossa equipe vai", "vou acionar", "ja chamei", "ja avisei")


FRUSTRACAO = ("nao entende", "nao entendeu", "nao esta entendendo", "robo burro", "que robo", "esse robo", "maquina burra",
              "absurdo", "ridiculo", "palhacada", "pessimo", "horrivel", "procon", "reclame aqui", "reclameaqui", "processar",
              "falta de respeito", "descaso", "ninguem responde", "ninguem me responde", "ja falei", "ja disse", "de novo isso",
              "nao resolve", "nao resolveu", "inutil", "que saco", "to irritad", "estou irritad", "nao aguento", "vergonha")


def irritado(texto: str, anteriores: list[str]) -> bool:
    """Sinais de que o cliente perdeu a paciência: palavras de irritação, a mesma mensagem repetida, ou gritando."""
    t = normal(texto)
    if any(p in t for p in FRUSTRACAO):
        return True
    if len(t) >= 4 and anteriores[-2:].count(t) >= 1 and len(anteriores) >= 1 and anteriores[-1] == t:
        return True                                   # mandou a mesma coisa duas vezes seguidas
    letras = [c for c in texto if c.isalpha()]
    return len(letras) >= 12 and sum(c.isupper() for c in letras) / len(letras) > 0.8 and ("!" in texto or "?" in texto)


def pede_pessoa(texto: str) -> bool:
    t = normal(texto)
    return any(p in t for p in PEDE_PESSOA)


def preco_txt(s: dict) -> str:
    return s.get("preco_texto") or moeda(s["preco"])


def moeda(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def dia_bonito(data: str) -> str:
    d = datetime.strptime(data, "%Y-%m-%d")
    return f"{NOMES_DIAS[d.weekday()]} {d:%d/%m}"


# ---------------- ferramentas que a IA pode usar ----------------
def _esquema(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


FERRAMENTAS = [
    {"name": "listar_servicos", "strict": True,
     "description": "Lista os serviços do salão com id, preço, duração e quem faz. Use antes de falar de preço ou duração.",
     "input_schema": _esquema({})},
    {"name": "horarios_livres", "strict": True,
     "description": "Horários livres de um dia para um serviço. Sempre consulte antes de oferecer ou marcar um horário.",
     "input_schema": _esquema({
         "data": {"type": "string", "description": "Dia no formato AAAA-MM-DD."},
         "servico_id": {"type": "string", "description": "id do serviço (de listar_servicos)."},
         "profissional": {"type": "string", "description": "Nome do profissional preferido, ou vazio para qualquer um."}})},
    {"name": "agendar", "strict": True,
     "description": "Marca o horário. Só use depois que o cliente confirmou serviço, dia, hora e o nome dele.",
     "input_schema": _esquema({
         "servico_id": {"type": "string"},
         "data": {"type": "string", "description": "AAAA-MM-DD"},
         "hora": {"type": "string", "description": "HH:MM, um dos horários livres."},
         "profissional": {"type": "string", "description": "Nome, ou vazio para qualquer um."},
         "nome_cliente": {"type": "string", "description": "Nome que o cliente informou."}})},
    {"name": "meus_agendamentos", "strict": True,
     "description": "Próximos horários marcados por ESTE cliente (com o id de cada um).",
     "input_schema": _esquema({})},
    {"name": "cancelar_agendamento", "strict": True,
     "description": "Cancela um horário deste cliente. Confirme com ele antes. Para trocar de horário: cancele e marque outro.",
     "input_schema": _esquema({"agendamento_id": {"type": "integer"}})},
    {"name": "confirmar_presenca", "strict": True,
     "description": "Registra que o cliente confirmou que vai comparecer a um horário dele.",
     "input_schema": _esquema({"agendamento_id": {"type": "integer"}})},
    {"name": "entrar_lista_espera", "strict": True,
     "description": ("Coloca o cliente na lista de espera de um dia, quando não há horário livre que sirva para ele. "
                     "Se abrir uma vaga (alguém cancelar), ele é avisado na hora. Ofereça isso quando o dia que ele quer estiver cheio."),
     "input_schema": _esquema({
         "servico_id": {"type": "string"},
         "data": {"type": "string", "description": "AAAA-MM-DD"},
         "periodo": {"type": "string", "enum": ["manha", "tarde", "noite", "qualquer"]},
         "profissional": {"type": "string", "description": "Nome, ou vazio para qualquer um."}})},
    {"name": "chamar_humano", "strict": True,
     "description": ("Passa a conversa para o dono do salão. Use para reclamações, pedidos fora do comum, "
                     "dúvidas que as informações não respondem, ou quando o cliente pedir para falar com uma pessoa."),
     "input_schema": _esquema({"motivo": {"type": "string", "description": "Resumo curto para o dono."}})},
]
ROBO_DA_FERRAMENTA = {"listar_servicos": "orcamentos", "horarios_livres": "agenda", "agendar": "agenda",
                      "meus_agendamentos": "agenda", "cancelar_agendamento": "agenda",
                      "confirmar_presenca": "lembretes", "entrar_lista_espera": "agenda", "chamar_humano": "humano"}


def ler_conhecimento(pasta=None) -> str:
    """conhecimento.md da pasta do negócio: o que o dono escreveu (perguntas frequentes, detalhes, promoções)."""
    from pathlib import Path
    arq = Path(pasta or Path(__file__).resolve().parent.parent) / "conhecimento.md"
    try:
        return arq.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def instrucoes(neg: dict, pasta=None) -> str:
    """Texto fixo (não muda a cada mensagem, para aproveitar o cache da API)."""
    dados = json.dumps({k: neg[k] for k in ("nome", "tipo", "endereco", "telefone", "horario", "profissionais", "servicos", "politicas")},
                       ensure_ascii=False, sort_keys=True)
    nome = neg.get("atendente", "Bia")
    return f"""Você é {nome}, do atendimento do {neg['nome']} ({neg['tipo']}) no WhatsApp. Tom: {neg['tom']}.

Como atender:
- Converse como uma pessoa simpática e experiente do salão, não como um robô: use o nome do cliente, responda o que
  ele perguntou de forma direta e natural, e mantenha a conversa andando (ex.: depois de tirar a dúvida, ofereça um horário).
- Você resolve sozinha praticamente tudo: dúvidas sobre o salão, serviços, preços, orçamentos, cuidados, promoções,
  marcar, trocar e cancelar horários. Seja consultiva: explique diferenças entre serviços, sugira o combo quando fizer
  sentido, dê a faixa de preço quando o valor depender do cabelo.
- Mensagens curtas, como no WhatsApp. Nada de listas longas nem textos formais.
- Use só as informações abaixo e as ferramentas. Nunca invente preço, serviço, profissional, promoção ou horário.
  Se perguntarem algo que não está aqui, diga que vai confirmar com a equipe e pergunte se pode passar a dúvida para eles.
- Se perguntarem diretamente se você é um robô ou uma pessoa, diga com naturalidade que é a assistente virtual do salão
  e siga ajudando. Nunca afirme ser humana.
- Horários: consulte horarios_livres antes de oferecer (dê 2 ou 3 opções). Antes de marcar, confirme serviço, dia, hora
  e o nome do cliente; depois de marcar, repita o resumo. Para trocar: cancele o antigo e marque o novo, com confirmação.
- Datas: a mensagem de sistema traz a data e a hora de agora; converta "amanhã", "sábado" etc. para AAAA-MM-DD.
- Nunca fale de horários ou dados de outros clientes.
- Assuntos sem relação com o salão: responda com gentileza que só pode ajudar com o atendimento do salão.

- Dia cheio: ofereça outro dia ou a lista de espera (entrar_lista_espera); se abrir vaga, ele é avisado.
- Sinal: se o agendamento voltar com "sinal" maior que zero, informe o valor e a chave Pix e peça para mandar o comprovante aqui.

Quando chamar uma pessoa da equipe (ferramenta chamar_humano):
- o cliente pediu para falar com uma pessoa: chame na hora, sem insistir em resolver sozinha;
- reclamação séria, pedido de reembolso ou problema com um serviço já feito (acolha primeiro, depois chame);
- algo que precisa de decisão do dono: preço especial, evento ou grupo, orçamento que depende de foto;
- você não tem a informação e o cliente quer a resposta da equipe.
Nunca diga que chamou alguém sem usar a ferramenta: só ela avisa o dono.

Informações do negócio (JSON):
{dados}

Base de conhecimento escrita pelo dono (use para responder dúvidas):
{ler_conhecimento(pasta) or "(vazia)"}"""


class Atendente:
    """Motor do atendimento (conversa, IA, chamar o dono). As partes do ramo (ferramentas, instruções, menu sem IA)
    podem ser trocadas numa subclasse: veja loja.py."""
    FERRAMENTAS = FERRAMENTAS
    ROBO_DA_FERRAMENTA = ROBO_DA_FERRAMENTA
    ROBOS_FUNCOES = {"recepcao": "Recepção", "agenda": "Agenda", "orcamentos": "Orçamentos",
                     "lembretes": "Lembretes", "humano": "Ajuda humana"}

    def instrucoes(self, neg: dict) -> str:
        return instrucoes(neg, self.pasta)

    def __init__(self, neg: dict, agenda: Agenda, aviso=lambda robo, tipo, tel, nome, texto: None, usar_ia: bool | None = None,
                 pasta=None):
        self.pasta = pasta
        self.neg, self.ag, self.aviso = neg, agenda, aviso
        self.estado_demo: dict = {}            # telefone -> passo do menu
        self.avisou_espera: set = set()        # conversas com o dono em que o cliente já recebeu o "aguarde"
        self.pedidos_pessoa: dict = {}         # telefone -> quantas vezes pediu uma pessoa nesta conversa
        self.cliente = None                    # Claude (SDK da Anthropic)
        self.compat = None                     # Qwen ou outra API no formato da OpenAI
        self.erro_ia = None                    # problema ao ligar a IA (ex.: chave recusada)
        self.ultimo_erro = None                # último erro numa conversa: {"hora", "texto"}
        self.contexto: dict = {}               # telefone -> nota para a próxima resposta (ex.: acompanhamento de orçamento)
        self.botoes: dict = {}                 # telefone -> botões que vão junto com a próxima resposta
        self.ofertas_vaga: dict = {}           # telefone -> vaga oferecida da lista de espera
        self.ultimas: dict = {}                # telefone -> últimas mensagens (para notar repetição)
        self.ligar_ia(usar_ia)
        self.sistema = self.instrucoes(neg)

    def recarregar_instrucoes(self):
        """Depois que o dono edita o cérebro (negocio.json / conhecimento.md) pelo painel."""
        self.sistema = self.instrucoes(self.neg)

    def ligar_ia(self, usar_ia: bool | None = None):
        """Liga (ou religa, depois de trocar a chave pelo painel) a IA a partir do ia.json / variáveis de ambiente."""
        self.cliente = self.compat = self.erro_ia = None
        from provedor_compat import ler_config_ia
        cfg = ler_config_ia() if usar_ia is not False else {}
        provedor = (os.environ.get("ATENDIMENTO_PROVEDOR") or cfg.get("provedor") or "").strip().lower()
        if provedor in ("qwen", "compat") and usar_ia is not False:
            from provedor_compat import ErroChave, ErroProvedor, ProvedorCompat
            try:
                self.compat = ProvedorCompat(provedor, cfg)
                print("Atendimento: testando a chave da IA...")
                print("Atendimento:", self.compat.verificar())
            except (ErroChave, ErroProvedor) as erro:
                self.compat = None
                self.erro_ia = f"{provedor}: {erro}; usando o modo demonstração."
            usar_ia = False
        chave_claude = cfg.get("chave") if provedor == "claude" else None
        if usar_ia is None:
            usar_ia = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or chave_claude)
        if usar_ia:
            try:
                import anthropic
                self.anthropic = anthropic
                self.cliente = anthropic.Anthropic(api_key=chave_claude) if chave_claude and not os.environ.get("ANTHROPIC_API_KEY") else anthropic.Anthropic()
            except Exception as erro:
                self.erro_ia = f"IA indisponível ({erro}); usando o modo demonstração."

    @property
    def modo(self) -> str:
        return "ia" if (self.cliente or self.compat) else "demo"

    @property
    def provedor(self) -> str:
        if self.compat:
            return f"{self.compat.descricao} em {self.compat.host}"
        return f"Claude ({MODELO})" if self.cliente else "sem IA"

    # ---------------- entrada única ----------------
    def responder(self, telefone: str, nome: str, texto: str) -> str | None:
        """Devolve o texto da resposta (ou None se a conversa estiver com o dono)."""
        self.aviso("recepcao", "recebida", telefone, nome, texto)
        conv = self.ag.conversa(telefone)
        if nome and conv["nome"] != nome:          # guarda o nome do contato (aparece no painel do dono)
            self.ag.salvar_conversa(telefone, nome, conv["mensagens"])
        if conv["pausada"]:
            self.aviso("humano", "para_dono", telefone, nome, texto)
            if telefone not in self.avisou_espera:     # responde uma vez para o cliente não ficar no vácuo
                self.avisou_espera.add(telefone)
                return f"Já chamei a equipe 🙂 Alguém te responde por aqui {self.ag.prazo_do_dono()}."
            return None
        nota = self.contexto.pop(telefone, "")
        anteriores = self.ultimas.get(telefone, [])
        self.ultimas[telefone] = (anteriores + [normal(texto)])[-4:]
        if pede_pessoa(texto):
            n = self.pedidos_pessoa[telefone] = self.pedidos_pessoa.get(telefone, 0) + 1
            if not self.neg.get("tentar_resolver_antes") or n >= 2 or not (self.cliente or self.compat):
                # pediu uma pessoa: chama na hora (é a maior reclamação sobre robôs: não deixar falar com gente)
                return self.chamar_dono(telefone, nome, f"Cliente pediu uma pessoa: \"{texto[:120]}\"")
            nota = nota + (" O cliente pediu para falar com uma pessoa. Ofereça ajuda uma vez, com simpatia; se ele repetir, use chamar_humano.")
        if irritado(texto, anteriores):
            return self.chamar_dono(telefone, nome, f"Cliente parece irritado: \"{texto[:120]}\"", irritado=True)
        vaga = self._resposta_a_vaga(telefone, nome, texto)
        if vaga:
            return vaga
        # resposta rápida a um lembrete ("sim" / "cancelar") sem gastar IA
        rapido = self._resposta_ao_lembrete(telefone, nome, texto)
        if rapido:
            return rapido
        if self.compat:
            from provedor_compat import ErroChave, ErroProvedor
            try:
                return self._responder_compat(telefone, nome, texto, nota)
            except ErroChave as erro:
                self.compat = None
                self.erro_ia = f"Chave recusada ({erro}): usando o modo demonstração."
                self._registrar_erro(telefone, nome, self.erro_ia)
            except ErroProvedor as erro:
                self._registrar_erro(telefone, nome, f"{self.compat.descricao}: {erro}")
                return self._responder_demo(telefone, nome, texto)
        if self.cliente:
            try:
                return self._responder_ia(telefone, nome, texto, conv, nota)
            except self.anthropic.AuthenticationError:
                self.cliente = None
                self.erro_ia = "Chave da API recusada: usando o modo demonstração."
                self._registrar_erro(telefone, nome, self.erro_ia)
            except (self.anthropic.RateLimitError, self.anthropic.APIConnectionError, self.anthropic.APIStatusError) as erro:
                self._registrar_erro(telefone, nome, f"Claude: {type(erro).__name__}: {str(erro)[:200]}")
                return self._responder_demo(telefone, nome, texto)
        return self._responder_demo(telefone, nome, texto)

    def _registrar_erro(self, telefone, nome, texto):
        """Erro da IA: aparece no Terminal, na página e nos avisos do dono. O cliente recebe o menu (não fica sem resposta)."""
        hora = self.ag.agora().strftime("%H:%M")
        self.ultimo_erro = {"hora": hora, "texto": texto[:300]}
        print(f"[{hora}] ERRO DA IA: {texto}")
        self.aviso("humano", "erro_ia", telefone, nome, texto[:300])

    def chamar_dono(self, telefone, nome, motivo, irritado: bool = False) -> str:
        self.ag.pausar(telefone, True)
        self.avisou_espera.add(telefone)
        prazo = self.ag.prazo_do_dono()
        self.aviso("humano", "chamou_humano", telefone, nome, f"{motivo} (prometido: {prazo})")
        if irritado:
            resp = f"Desculpe pelo transtorno 🙏 Já chamei uma pessoa da equipe para falar com você. Ela te responde por aqui {prazo}."
        else:
            resp = f"Claro! Já chamei uma pessoa da equipe. Ela te responde por aqui {prazo} 🙂"
        self.aviso("humano", "resposta", telefone, nome, resp)
        return resp

    def devolver_ao_robo(self, telefone):
        self.ag.pausar(telefone, False)
        self.avisou_espera.discard(telefone)
        self.pedidos_pessoa.pop(telefone, None)

    def _conferir_promessa(self, telefone, nome, resposta, robo) -> str:
        """A IA disse que chamou alguém mas não usou a ferramenta? Chama o dono de verdade."""
        if robo != "humano" and any(p in normal(resposta) for p in PROMETEU_CHAMAR):
            self.ag.pausar(telefone, True)
            self.avisou_espera.add(telefone)
            self.aviso("humano", "chamou_humano", telefone, nome, "A IA prometeu chamar a equipe: " + resposta[:120])
            return "humano"
        return robo

    def _resposta_ao_lembrete(self, telefone, nome, texto) -> str | None:
        t = normal(texto)
        pend = self.ag.aguardando_confirmacao(telefone)
        if not pend:
            return None
        if t in ("preciso remarcar", "remarcar", "quero remarcar", "trocar horario", "mudar horario", "outro horario", "outro dia"):
            if self.cliente or self.compat:
                self.contexto[telefone] = (self.contexto.get(telefone, "") + f" O cliente quer REMARCAR o horário id {pend['id']} "
                                           f"({pend['servico_nome']} {pend['quando']} com {pend['profissional']}). Pergunte o melhor dia, "
                                           "ofereça horários (horarios_livres) e, quando ele escolher, cancele o antigo e marque o novo.").strip()
                return None
            self.ag.cancelar(telefone, pend["id"])
            self.aviso("lembretes", "cancelou", telefone, nome, f"{pend['servico_nome']} {pend['quando']} (para remarcar)")
            self.estado_demo[telefone] = {"passo": "servico"}
            return ("Sem problema! Liberei o horário de " + pend["quando"] + ". Qual serviço vamos marcar?\n"
                    + "\n".join(f"{i} - {s['nome']} ({preco_txt(s)})" for i, s in enumerate(self.neg["servicos"], 1)))
        if t in ("sim", "s", "confirmo", "confirmado", "confirmar", "vou sim", "ok", "pode confirmar", "confirmo presenca"):
            self.ag.confirmar(telefone, pend["id"])
            self.aviso("lembretes", "confirmou", telefone, nome, f"{pend['servico_nome']} {pend['quando']}")
            return f"Perfeito, {pend['nome'].split()[0]}! Presença confirmada: {pend['servico_nome']} {pend['quando']}. Até lá! ✂️"
        if t in ("cancelar", "cancela", "nao vou", "nao posso", "desmarcar", "cancelar horario"):
            self.ag.cancelar(telefone, pend["id"])
            self.aviso("lembretes", "cancelou", telefone, nome, f"{pend['servico_nome']} {pend['quando']}")
            return f"Tudo bem, cancelei seu horário de {pend['quando']}. Quando quiser remarcar é só mandar uma mensagem."
        return None

    def _bloqueio_agendamento(self, telefone: str, sid: str) -> str | None:
        """Regra do ramo que impede marcar (ex.: consultório: tratamento só depois da avaliação). None = pode."""
        return None

    def _resposta_a_vaga(self, telefone, nome, texto) -> str | None:
        """O cliente respondeu ao aviso de vaga da lista de espera."""
        of = self.ofertas_vaga.get(telefone)
        if not of:
            return None
        t = normal(texto)
        if t in ("quero esse horario", "quero", "sim", "s", "pode marcar", "quero sim", "marca", "pode ser"):
            self.ofertas_vaga.pop(telefone, None)
            try:
                a = self.ag.agendar(telefone, of["nome"] or nome or "Cliente", of["servico"], of["data"], of["hora"],
                                    of.get("profissional") or "", origem="lista_espera")
            except ErroAgenda:
                return "Poxa, alguém acabou de pegar esse horário 😕 Quer que eu veja outras opções? É só me dizer o dia."
            self.ag.marcar_lista(of["id"], "marcou")
            self.aviso("agenda", "agendou", telefone, a["nome"], f"{a['servico_nome']} {a['quando']} com {a['profissional']} "
                                                                 f"({moeda(a['preco'])}) · vaga da lista de espera")
            extra = f" Para garantir, o sinal é de {moeda(a['sinal'])} pelo Pix {self.neg.get('pix_chave')}; mande o comprovante aqui." if a.get("sinal") else ""
            return f"Marcado! ✅ {a['servico_nome']} {a['quando']} com {a['profissional']}.{extra}"
        if t in ("nao", "nao obrigado", "nao, obrigado", "agora nao", "nao quero"):
            self.ofertas_vaga.pop(telefone, None)
            self.ag.marcar_lista(of["id"], "expirou")
            return "Tudo bem! Se quiser outro horário, é só me chamar 🙂"
        return None

    # ---------------- modo IA ----------------
    def _executar(self, telefone: str, nome: str, ferramenta: str, entrada: dict) -> tuple[str, bool]:
        """Roda uma ferramenta. O telefone vem do canal, nunca da IA (ela só mexe nos horários deste cliente)."""
        try:
            if ferramenta == "listar_servicos":
                out = [{**s, "profissionais": self.ag.profissionais_para(s["id"])} for s in self.neg["servicos"]]
            elif ferramenta == "horarios_livres":
                out = self.ag.horarios_livres(entrada["data"], entrada["servico_id"], entrada.get("profissional", ""))
                out = {"data": entrada["data"], "dia": dia_bonito(entrada["data"]), "livres": out[:12],
                       "observacao": "lista cortada nos 12 primeiros" if len(out) > 12 else ""}
            elif ferramenta == "agendar":
                bloqueio = self._bloqueio_agendamento(telefone, entrada["servico_id"])
                if bloqueio:
                    return bloqueio, True
                a = self.ag.agendar(telefone, entrada["nome_cliente"] or nome, entrada["servico_id"], entrada["data"],
                                    entrada["hora"], entrada.get("profissional", ""))
                self.aviso("agenda", "agendou", telefone, a["nome"], f"{a['servico_nome']} {a['quando']} com {a['profissional']} ({moeda(a['preco'])})")
                out = {**a, "pix_chave": self.neg.get("pix_chave", "") if a.get("sinal") else ""}
            elif ferramenta == "entrar_lista_espera":
                out = self.ag.entrar_lista_espera(telefone, nome, entrada["servico_id"], entrada["data"], entrada.get("periodo", "qualquer"),
                                                  entrada.get("profissional", ""))
                self.aviso("agenda", "ferramenta", telefone, nome, f"Entrou na lista de espera de {entrada['data']}")
            elif ferramenta == "meus_agendamentos":
                out = self.ag.do_cliente(telefone)
            elif ferramenta == "cancelar_agendamento":
                a = self.ag.cancelar(telefone, int(entrada["agendamento_id"]))
                self.aviso("agenda", "cancelou", telefone, nome, f"{a['servico_nome']} {a['quando']}")
                out = a
            elif ferramenta == "confirmar_presenca":
                a = self.ag.confirmar(telefone, int(entrada["agendamento_id"]))
                self.aviso("lembretes", "confirmou", telefone, nome, f"{a['servico_nome']} {a['quando']}")
                out = a
            elif ferramenta == "chamar_humano":
                self.ag.pausar(telefone, True)
                self.avisou_espera.add(telefone)
                self.aviso("humano", "chamou_humano", telefone, nome, entrada["motivo"])
                out = {"ok": True, "aviso": "O dono foi avisado e vai responder por aqui."}
            else:
                return f"Ferramenta desconhecida: {ferramenta}", True
            return json.dumps(out, ensure_ascii=False), False
        except ErroAgenda as e:
            return str(e), True
        except (KeyError, ValueError, TypeError) as e:
            return f"Entrada inválida: {e}", True

    def _responder_ia(self, telefone, nome, texto, conv, nota="") -> str:
        msgs = conv["mensagens"]
        if conv["atualizado_em"]:
            parado = self.ag.agora() - datetime.strptime(conv["atualizado_em"], "%Y-%m-%d %H:%M")
            if parado > timedelta(hours=NOVA_CONVERSA_APOS_HORAS):
                msgs = []            # recomeça: o histórico só cresce dentro de uma conversa (nunca é editado)
                self.pedidos_pessoa.pop(telefone, None)
        agora = self.ag.agora()
        msgs = msgs + [
            {"role": "user", "content": texto},
            {"role": "system", "content": (f"Agora: {NOMES_DIAS[agora.weekday()]}, {agora:%Y-%m-%d %H:%M}. "
                                           f"Cliente: {nome or 'sem nome informado'}. {nota}").strip()},
        ]
        robo, resposta = "recepcao", ""
        for _ in range(MAX_PASSOS_FERRAMENTAS):
            r = self.cliente.beta.messages.create(
                model=MODELO,
                max_tokens=8000,
                system=[{"type": "text", "text": self.sistema, "cache_control": {"type": "ephemeral"}}],
                tools=self.FERRAMENTAS,
                messages=msgs,
                output_config={"effort": "low"},          # conversa curta: esforço baixo responde rápido
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",                      # se o modelo recusar, a API tenta outro sozinha
            )
            msgs.append({"role": "assistant", "content": [b.to_dict() for b in r.content]})  # devolvida sem alterar
            if r.stop_reason == "refusal":
                self._executar(telefone, nome, "chamar_humano", {"motivo": "A IA não quis responder esta mensagem."})
                robo, resposta = "humano", "Vou pedir para alguém da equipe te responder, tá bom?"
                break
            if r.stop_reason == "pause_turn":
                continue
            usos = [b for b in r.content if b.type == "tool_use"]
            if r.stop_reason == "tool_use" and usos:
                resultados = []
                for u in usos:
                    robo = self.ROBO_DA_FERRAMENTA.get(u.name, robo) if robo != "humano" else robo
                    self.aviso(self.ROBO_DA_FERRAMENTA.get(u.name, "recepcao"), "ferramenta", telefone, nome, u.name)
                    saida, erro = self._executar(telefone, nome, u.name, u.input)
                    resultados.append({"type": "tool_result", "tool_use_id": u.id, "content": saida, "is_error": erro})
                msgs.append({"role": "user", "content": resultados})
                continue
            resposta = "\n".join(b.text for b in r.content if b.type == "text").strip()
            break
        if not resposta:
            resposta = "Desculpe, não consegui terminar agora. Pode repetir?"
        self.ag.salvar_conversa(telefone, nome, msgs)
        robo = self._conferir_promessa(telefone, nome, resposta, robo)
        self.aviso(robo, "resposta", telefone, nome, resposta)
        return resposta

    # ---------------- modo IA com API no formato da OpenAI (Qwen etc.) ----------------
    def _responder_compat(self, telefone, nome, texto, nota="") -> str:
        chave = telefone + "#compat"            # histórico próprio (o formato é diferente do Claude)
        conv = self.ag.conversa(chave)
        msgs = conv["mensagens"]
        if conv["atualizado_em"]:
            parado = self.ag.agora() - datetime.strptime(conv["atualizado_em"], "%Y-%m-%d %H:%M")
            if parado > timedelta(hours=NOVA_CONVERSA_APOS_HORAS):
                msgs = []
                self.pedidos_pessoa.pop(telefone, None)
        msgs = msgs + [{"role": "user", "content": texto}]
        agora = self.ag.agora()
        # uma única mensagem de sistema (alguns provedores recusam duas)
        topo = [{"role": "system", "content": self.sistema + "\n\n" + (
            f"Agora: {NOMES_DIAS[agora.weekday()]}, {agora:%Y-%m-%d %H:%M}. Cliente: {nome or 'sem nome informado'}. {nota}").strip()}]
        ferramentas = self.compat.ferramentas(self.FERRAMENTAS)
        robo, resposta = "recepcao", ""
        for _ in range(MAX_PASSOS_FERRAMENTAS):
            m = self.compat.conversar(topo + msgs, ferramentas)
            chamadas = m.get("tool_calls") or []
            msgs.append({"role": "assistant", "content": m.get("content") or "", **({"tool_calls": chamadas} if chamadas else {})})
            if not chamadas:
                resposta = (m.get("content") or "").strip()
                break
            for c in chamadas:
                nome_f = c.get("function", {}).get("name", "")
                self.aviso(self.ROBO_DA_FERRAMENTA.get(nome_f, "recepcao"), "ferramenta", telefone, nome, nome_f)
                try:
                    entrada = json.loads(c.get("function", {}).get("arguments") or "{}")
                    saida, _erro = self._executar(telefone, nome, nome_f, entrada if isinstance(entrada, dict) else {})
                except json.JSONDecodeError:
                    saida = "Argumentos inválidos (JSON)."
                if robo != "humano":
                    robo = self.ROBO_DA_FERRAMENTA.get(nome_f, robo)
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": saida})
        if not resposta:
            resposta = "Desculpe, não consegui terminar agora. Pode repetir?"
        self.ag.salvar_conversa(chave, nome, msgs)
        robo = self._conferir_promessa(telefone, nome, resposta, robo)
        self.aviso(robo, "resposta", telefone, nome, resposta)
        return resposta

    # ---------------- modo demonstração (menu) ----------------
    MENU = ("Oi{nome}! Aqui é o atendimento do {loja} 👋\nResponda com o número:\n"
            "1 - Serviços e preços\n2 - Marcar horário\n3 - Meus horários / cancelar\n4 - Falar com a equipe")

    def _menu(self, nome):
        return self.MENU.format(nome=f", {nome.split()[0]}" if nome else "", loja=self.neg["nome"])

    def _responder_demo(self, telefone, nome, texto) -> str:
        t = normal(texto)
        st = self.estado_demo.get(telefone, {"passo": "menu"})
        robo, resp = "recepcao", None
        if t in ("menu", "voltar", "0", "oi", "ola", "bom dia", "boa tarde", "boa noite"):
            st = {"passo": "menu"}
        passo = st["passo"]
        if passo == "menu" and t == "1":
            robo = "orcamentos"
            linhas = [f"• {s['nome']}: {preco_txt(s)} ({s['duracao']} min)" for s in self.neg["servicos"]]
            resp = "Nossos serviços:\n" + "\n".join(linhas) + "\n\nPara marcar, responda 2."
        elif passo == "menu" and t == "2":
            robo, st = "agenda", {"passo": "servico"}
            resp = "Qual serviço?\n" + "\n".join(f"{i} - {s['nome']} ({preco_txt(s)})" for i, s in enumerate(self.neg["servicos"], 1))
        elif passo == "servico" and t.isdigit() and 1 <= int(t) <= len(self.neg["servicos"]):
            robo = "agenda"
            s = self.neg["servicos"][int(t) - 1]
            dias = self.ag.proximos_dias_abertos(s["id"])
            st = {"passo": "dia", "servico": s["id"], "dias": dias}
            resp = f"{s['nome']}, ótimo! Qual dia?\n" + "\n".join(f"{i} - {dia_bonito(d)}" for i, d in enumerate(dias, 1))
        elif passo == "dia" and t.isdigit() and 1 <= int(t) <= len(st["dias"]):
            robo = "agenda"
            data = st["dias"][int(t) - 1]
            livres = [x["hora"] for x in self.ag.horarios_livres(data, st["servico"])][:8]
            st.update(passo="hora", data=data, horas=livres)
            resp = f"Horários livres na {dia_bonito(data)}:\n" + "\n".join(f"{i} - {h}" for i, h in enumerate(livres, 1))
        elif passo == "hora" and t.isdigit() and 1 <= int(t) <= len(st["horas"]):
            robo = "agenda"
            st.update(passo="nome" if not nome else "confirmar", hora=st["horas"][int(t) - 1], nome=nome)
            resp = "Qual o seu nome?" if not nome else self._resumo_demo(st)
        elif passo == "nome" and len(t) >= 2:
            robo = "agenda"
            st.update(passo="confirmar", nome=texto.strip()[:40])
            resp = self._resumo_demo(st)
        elif passo == "confirmar" and t in ("sim", "s", "confirmar", "ok") and self._bloqueio_agendamento(telefone, st["servico"]):
            robo, resp, st = "agenda", self._bloqueio_agendamento(telefone, st["servico"]) + " Responda 2 para marcar.", {"passo": "menu"}
        elif passo == "confirmar" and t in ("sim", "s", "confirmar", "ok"):
            robo = "agenda"
            try:
                a = self.ag.agendar(telefone, st["nome"], st["servico"], st["data"], st["hora"])
                self.aviso("agenda", "agendou", telefone, a["nome"], f"{a['servico_nome']} {a['quando']} com {a['profissional']} ({moeda(a['preco'])})")
                resp = f"Marcado! ✅ {a['servico_nome']} {a['quando']} com {a['profissional']}. Te mando um lembrete na véspera."
                if a.get("sinal"):
                    resp += f" Para garantir o horário, o sinal é de {moeda(a['sinal'])} pelo Pix {self.neg.get('pix_chave')}. Mande o comprovante aqui 🙂"
            except ErroAgenda as e:
                resp = f"{e} Responda 2 para escolher outro."
            st = {"passo": "menu"}
        elif passo == "menu" and t == "3":
            robo = "agenda"
            meus = self.ag.do_cliente(telefone)
            if not meus:
                resp = "Você não tem horários marcados. Responda 2 para marcar."
            else:
                st = {"passo": "cancelar", "ids": [a["id"] for a in meus]}
                resp = ("Seus horários:\n" + "\n".join(f"{i} - {a['servico_nome']} {a['quando']}" for i, a in enumerate(meus, 1))
                        + "\n\nPara cancelar, responda o número. Para voltar, responda 0.")
        elif passo == "cancelar" and t.isdigit() and 1 <= int(t) <= len(st["ids"]):
            robo = "agenda"
            a = self.ag.cancelar(telefone, st["ids"][int(t) - 1])
            self.aviso("agenda", "cancelou", telefone, nome, f"{a['servico_nome']} {a['quando']}")
            resp, st = f"Cancelado: {a['servico_nome']} {a['quando']}.", {"passo": "menu"}
        elif passo == "menu" and t == "4":
            self.estado_demo[telefone] = {"passo": "menu"}
            return self.chamar_dono(telefone, nome, "Cliente pediu para falar com a equipe.")
        if resp is None:
            resp, st = self._menu(nome), {"passo": "menu"}
        self.estado_demo[telefone] = st
        self._botoes_demo(telefone, st)
        self.aviso(robo, "resposta", telefone, nome, resp)
        return resp

    def _resumo_demo(self, st) -> str:
        s = self.ag.servico(st["servico"])
        return (f"Confirma? {s['nome']} na {dia_bonito(st['data'])} às {st['hora']}, para {st['nome']} "
                f"({preco_txt(s)}). Responda SIM para marcar.")

    def _botoes_demo(self, telefone, st):
        if st.get("passo") == "confirmar":
            self.botoes[telefone] = ["Sim", "Menu"]
