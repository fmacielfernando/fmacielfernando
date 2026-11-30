"""
Asaas (https://docs.asaas.com): cobrança recorrente das assinaturas por Pix, boleto ou cartão.

- Autenticação: cabeçalho "access_token" com a chave da conta (a de teste começa com $aact_hmlg, a de produção com $aact_prod).
- Ambientes: produção https://api.asaas.com/v3 · teste (sandbox) https://api-sandbox.asaas.com/v3
  (para testes locais dá para trocar com a variável ASAAS_URL).
- Webhook: o Asaas manda os eventos (PAYMENT_CREATED, PAYMENT_RECEIVED, PAYMENT_CONFIRMED, PAYMENT_OVERDUE,
  PAYMENT_REFUNDED, PAYMENT_DELETED...) para https://SEU-ENDERECO/webhook/asaas com o cabeçalho
  "asaas-access-token" igual ao token escolhido na configuração do webhook.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request

URLS = {"producao": "https://api.asaas.com/v3", "sandbox": "https://api-sandbox.asaas.com/v3"}
FORMAS = {"UNDEFINED": "o cliente escolhe (Pix, boleto ou cartão)", "PIX": "Pix", "BOLETO": "boleto", "CREDIT_CARD": "cartão de crédito"}
EVENTOS = ["PAYMENT_CREATED", "PAYMENT_UPDATED", "PAYMENT_CONFIRMED", "PAYMENT_RECEIVED", "PAYMENT_OVERDUE", "PAYMENT_DELETED",
           "PAYMENT_REFUNDED", "PAYMENT_RECEIVED_IN_CASH_UNDONE", "PAYMENT_CHARGEBACK_REQUESTED", "PAYMENT_RESTORED"]
# situação do pagamento no Asaas -> situação da fatura no sistema
SITUACAO = {"PENDING": "pendente", "AWAITING_RISK_ANALYSIS": "pendente", "OVERDUE": "vencido",
            "RECEIVED": "pago", "CONFIRMED": "pago", "RECEIVED_IN_CASH": "pago",
            "REFUNDED": "estornado", "REFUND_REQUESTED": "estornado", "REFUND_IN_PROGRESS": "estornado",
            "CHARGEBACK_REQUESTED": "estornado", "CHARGEBACK_DISPUTE": "estornado", "AWAITING_CHARGEBACK_REVERSAL": "estornado",
            "DUNNING_REQUESTED": "vencido", "DUNNING_RECEIVED": "pago"}


class ErroAsaas(Exception):
    pass


class Asaas:
    def __init__(self, chave: str, ambiente: str = "sandbox"):
        self.chave = chave.strip()
        self.ambiente = ambiente if ambiente in URLS else "sandbox"
        self.url = (os.environ.get("ASAAS_URL") or URLS[self.ambiente]).rstrip("/")

    def _req(self, metodo: str, caminho: str, corpo: dict | None = None, consulta: dict | None = None) -> dict:
        url = self.url + caminho + ("?" + urllib.parse.urlencode(consulta) if consulta else "")
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(url, data=dados, method=metodo, headers={
            "access_token": self.chave, "Content-Type": "application/json", "User-Agent": "escritorio-robos"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                texto = r.read().decode() or "{}"
                return json.loads(texto)
        except urllib.error.HTTPError as e:
            try:
                det = json.loads(e.read().decode())
                msg = "; ".join(x.get("description", "") for x in det.get("errors", [])) or str(det)[:200]
            except Exception:
                msg = f"HTTP {e.code}"
            if e.code == 401:
                msg = "chave recusada (confira se é do ambiente certo: teste ou produção)"
            raise ErroAsaas(msg) from None
        except urllib.error.URLError as e:
            raise ErroAsaas(f"não consegui falar com o Asaas ({e.reason})") from None

    # ---------- conta ----------
    def testar(self) -> str:
        self._req("GET", "/customers", consulta={"limit": 1})
        return f"chave aceita no ambiente de {'teste' if self.ambiente == 'sandbox' else 'produção'}"

    def registrar_webhook(self, url: str, token: str, email: str = "") -> dict:
        return self._req("POST", "/webhooks", {"name": "Escritório dos Robôs", "url": url, "email": email or None, "enabled": True,
                                                "interrupted": False, "authToken": token, "sendType": "SEQUENTIALLY",
                                                "events": EVENTOS})

    # ---------- clientes e assinaturas ----------
    def criar_cliente(self, c: dict) -> str:
        r = self._req("POST", "/customers", {"name": c.get("dono") or c["negocio"], "company": c["negocio"], "email": c["email"],
                                             "cpfCnpj": "".join(ch for ch in (c.get("documento") or "") if ch.isdigit()) or None,
                                             "mobilePhone": "".join(ch for ch in (c.get("telefone") or "") if ch.isdigit()) or None,
                                             "externalReference": f"cliente-{c['id']}", "notificationDisabled": False})
        return r["id"]

    def criar_assinatura(self, cliente_asaas: str, valor: float, vencimento: str, descricao: str, ref: str, forma: str = "UNDEFINED") -> dict:
        return self._req("POST", "/subscriptions", {"customer": cliente_asaas, "billingType": forma if forma in FORMAS else "UNDEFINED",
                                                    "value": round(valor, 2), "nextDueDate": vencimento, "cycle": "MONTHLY",
                                                    "description": descricao[:500], "externalReference": ref})

    def mudar_valor(self, assinatura: str, valor: float) -> dict:
        return self._req("POST", f"/subscriptions/{assinatura}", {"value": round(valor, 2), "updatePendingPayments": True})

    def cancelar_assinatura(self, assinatura: str) -> dict:
        return self._req("DELETE", f"/subscriptions/{assinatura}")

    def pagamentos(self, assinatura: str) -> list[dict]:
        return self._req("GET", f"/subscriptions/{assinatura}/payments", consulta={"limit": 20}).get("data", [])

    def cancelar_pagamento(self, pagamento: str) -> dict:
        return self._req("DELETE", f"/payments/{pagamento}")

    def recebido_em_dinheiro(self, pagamento: str, data: str, valor: float) -> dict:
        return self._req("POST", f"/payments/{pagamento}/receiveInCash", {"paymentDate": data, "value": round(valor, 2),
                                                                          "notifyCustomer": False})
