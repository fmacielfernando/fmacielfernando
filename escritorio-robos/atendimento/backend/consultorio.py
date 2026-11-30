"""
Ramo "consultorio" (consultório odontológico): usa a mesma agenda do salão, com as regras de uma clínica.

Diferenças em relação ao salão:
  - tratamentos marcados com "so_com_avaliacao" só são agendados depois de uma consulta de avaliação;
  - o robô não dá diagnóstico nem preço de tratamento pelo WhatsApp;
  - urgência (dor forte, inchaço, sangramento, dente quebrado) vai na hora para a equipe, com orientação de pronto-socorro;
  - convênios: informa quais aceita, sem prometer cobertura;
  - mensagens sem tom de propaganda (regras dos conselhos profissionais) e sem pedir detalhes de saúde além do necessário (LGPD).
"""
from __future__ import annotations

import json

from agenda import ErroAgenda
from atendente import Atendente, ler_conhecimento, moeda, normal

URGENCIA = ("dor de dente", "com dor", "muita dor", "dor forte", "doendo muito", "doendo demais", "doi muito", "doi demais",
            "inchad", "inchaco", "rosto inchado", "sangrando", "sangramento", "quebrou o dente", "quebrei o dente", "dente quebrou",
            "dente caiu", "caiu o dente", "bati a boca", "bati o dente", "trauma", "abscesso", "pus", "nao aguento de dor")


def urgente(texto: str) -> bool:
    t = normal(texto)
    return any(p in t for p in URGENCIA)


class AtendenteConsultorio(Atendente):
    ROBOS_FUNCOES = {"recepcao": "Recepção", "agenda": "Agenda", "orcamentos": "Avaliação e convênios",
                     "lembretes": "Confirmações", "humano": "Dentista (você)"}
    ROBO_DA_FERRAMENTA = {**Atendente.ROBO_DA_FERRAMENTA, "listar_servicos": "orcamentos"}

    def instrucoes(self, neg: dict) -> str:
        campos = ("nome", "tipo", "endereco", "telefone", "horario", "profissionais", "servicos", "politicas", "convenios")
        dados = json.dumps({k: neg.get(k) for k in campos}, ensure_ascii=False, sort_keys=True)
        nome = neg.get("atendente", "Clara")
        return f"""Você é {nome}, da recepção do {neg['nome']} ({neg['tipo']}) no WhatsApp. Tom: {neg['tom']}.

Como atender:
- Converse como uma recepcionista experiente de consultório: acolhedora, clara e objetiva. Mensagens curtas.
- Você resolve: dúvidas sobre o consultório, convênios, horários, marcar, remarcar e cancelar consultas, e explicar como
  funciona cada atendimento.
- NUNCA dê diagnóstico, opinião clínica ou indicação de remédio. Se o paciente descrever um problema, acolha e ofereça a
  Consulta de avaliação (ou o encaixe de urgência, se for o caso).
- Preço: informe só os valores cadastrados (avaliação, limpeza, manutenção). Tratamentos marcados como "após avaliação"
  (restauração, clareamento, canal, implante, aparelho) só têm preço depois da avaliação: explique isso com naturalidade.
- Tratamentos com "so_com_avaliacao": não marque direto. Ofereça primeiro a Consulta de avaliação.
- Convênios: diga quais aceitamos (lista abaixo). Nunca prometa cobertura: "a recepção confere a cobertura do seu plano".
  Para convênio, peça o nome do plano; não peça número de carteirinha pelo WhatsApp.
- Privacidade: dados de saúde são sensíveis. Não peça detalhes clínicos além do necessário para marcar (ex.: "é para
  avaliação, limpeza ou está com dor?").
- Sem tom de propaganda: não ofereça promoções, descontos ou promessas de resultado ("dente perfeito", "sem dor garantido").
- Se perguntarem se você é um robô, diga com naturalidade que é a assistente virtual do consultório e siga ajudando.
- Horários: consulte horarios_livres antes de oferecer (2 ou 3 opções). Antes de marcar, confirme procedimento, dia, hora e
  o nome completo do paciente; depois de marcar, repita o resumo. Para trocar: cancele o antigo e marque o novo.
- Dia cheio: ofereça outro dia ou a lista de espera (entrar_lista_espera).
- Datas: a mensagem de sistema traz a data e a hora de agora; converta "amanhã", "sábado" etc. para AAAA-MM-DD.
- Nunca fale de horários ou dados de outros pacientes. Assuntos fora do consultório: responda com gentileza que só pode
  ajudar com o atendimento do consultório.

Urgência (dor forte, inchaço, sangramento, dente quebrado, batida): acolha, use chamar_humano na hora para a equipe tentar
um encaixe e, se houver inchaço grande com febre, dificuldade para engolir ou respirar, ou sangramento intenso, oriente a
procurar um pronto-socorro imediatamente.

Quando chamar a equipe (chamar_humano): o paciente pediu para falar com uma pessoa (chame na hora); urgência; reclamação;
dúvida sobre tratamento em andamento ou orçamento já feito; algo que você não sabe. Nunca diga que chamou alguém sem usar a
ferramenta.

Informações do consultório (JSON):
{dados}

Base de conhecimento escrita pelo consultório:
{ler_conhecimento(self.pasta) or "(vazia)"}"""

    def responder(self, telefone: str, nome: str, texto: str) -> str | None:
        conv = self.ag.conversa(telefone)
        if nome and conv["nome"] != nome:          # guarda o nome (aparece em "Esperando você")
            self.ag.salvar_conversa(telefone, nome, conv["mensagens"])
        if not conv["pausada"] and urgente(texto):
            self.aviso("recepcao", "recebida", telefone, nome, texto)
            return self.chamar_urgencia(telefone, nome, texto)
        return super().responder(telefone, nome, texto)

    def chamar_urgencia(self, telefone, nome, texto) -> str:
        self.ag.pausar(telefone, True)
        self.avisou_espera.add(telefone)
        prazo = self.ag.prazo_do_dono()
        self.aviso("humano", "chamou_humano", telefone, nome, f"🚨 URGÊNCIA: \"{texto[:140]}\" (prometido: {prazo})")
        resp = (f"Sinto muito que você esteja passando por isso. Já avisei a equipe com prioridade para tentar um encaixe; "
                f"te respondemos por aqui {prazo}. Se houver inchaço grande com febre, dificuldade para engolir ou respirar, "
                "ou sangramento que não para, procure um pronto-socorro agora.")
        self.aviso("humano", "resposta", telefone, nome, resp)
        return resp

    def _executar(self, telefone, nome, ferramenta, entrada):
        if ferramenta == "listar_servicos":
            out = [{**{k: v for k, v in s.items() if k != "preco" or not s.get("preco_texto")},
                    "preco": s.get("preco_texto") or moeda(s["preco"]), "profissionais": self.ag.profissionais_para(s["id"])}
                   for s in self.neg["servicos"]]
            return json.dumps(out, ensure_ascii=False), False
        return super()._executar(telefone, nome, ferramenta, entrada)

    def _bloqueio_agendamento(self, telefone: str, sid: str) -> str | None:
        try:
            s = self.ag.servico(sid)
        except ErroAgenda:
            return None
        if s.get("so_com_avaliacao") and not self._ja_fez_avaliacao(telefone):
            return ("Este tratamento só é marcado depois da Consulta de avaliação (o dentista precisa examinar antes). "
                    "Vamos começar pela avaliação?")
        return None

    def _ja_fez_avaliacao(self, telefone: str) -> bool:
        with self.ag.trava:
            return bool(self.ag.con.execute("SELECT 1 FROM agendamentos WHERE telefone = ? AND servico = 'avaliacao' "
                                            "AND status != 'cancelado' LIMIT 1", (telefone,)).fetchone())
