"""
Execução das ordens.

  Papel    preço real da Binance, ordens simuladas (não precisa de conta)
  Testnet  ordens de verdade na Binance de TESTE (dinheiro fictício)
           chaves em https://testnet.binance.vision  →  variáveis de ambiente
           BINANCE_TESTNET_KEY e BINANCE_TESTNET_SECRET

Não existe modo de dinheiro real aqui de propósito: valide antes em papel e na testnet.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

import mercado


@dataclass
class Execucao:
    qtd: float          # quantidade da moeda (já descontada a taxa, se paga na própria moeda)
    preco: float        # preço médio executado
    usdt: float         # USDT gasto (compra) ou recebido (venda), já com taxas
    taxa_usdt: float


class Papel:
    nome = "Papel"
    base_dados = mercado.DADOS_REAIS
    taxa = 0.001
    deslize = 0.0002

    def comprar(self, simbolo: str, valor_usdt: float, preco: float) -> Execucao:
        p = preco * (1 + self.deslize)
        qtd = valor_usdt * (1 - self.taxa) / p
        return Execucao(qtd, p, valor_usdt, valor_usdt * self.taxa)

    def vender(self, simbolo: str, qtd: float, preco: float) -> Execucao:
        p = preco * (1 - self.deslize)
        bruto = qtd * p
        return Execucao(qtd, p, bruto * (1 - self.taxa), bruto * self.taxa)

    def saldo_usdt(self):
        return None  # no papel o saldo de cada robô vem do histórico


class ErroCorretora(Exception):
    pass


class TestnetBinance:
    nome = "Testnet"
    base = mercado.DADOS_TESTNET
    base_dados = mercado.DADOS_TESTNET
    taxa = 0.001

    def __init__(self):
        self.chave = os.environ.get("BINANCE_TESTNET_KEY", "")
        self.segredo = os.environ.get("BINANCE_TESTNET_SECRET", "")
        if not self.chave or not self.segredo:
            raise SystemExit(
                "Faltam as chaves da testnet. Crie em https://testnet.binance.vision e rode:\n"
                "  export BINANCE_TESTNET_KEY=...  BINANCE_TESTNET_SECRET=..."
            )
        self.filtros: dict[str, dict] = {}

    # ---- HTTP assinado ----
    def assinar(self, params: dict) -> str:
        consulta = urllib.parse.urlencode(params)
        assinatura = hmac.new(self.segredo.encode(), consulta.encode(), hashlib.sha256).hexdigest()
        return f"{consulta}&signature={assinatura}"

    def _req(self, metodo: str, caminho: str, params: dict, assinado: bool = True):
        params = dict(params)
        if assinado:
            params.update(timestamp=int(time.time() * 1000), recvWindow=5000)
            corpo = self.assinar(params)
        else:
            corpo = urllib.parse.urlencode(params)
        url = f"{self.base}{caminho}"
        dados = None
        if metodo == "GET":
            url += f"?{corpo}"
        else:
            dados = corpo.encode()
        req = urllib.request.Request(url, data=dados, method=metodo, headers={"X-MBX-APIKEY": self.chave})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise ErroCorretora(f"Binance {e.code}: {e.read().decode(errors='ignore')[:300]}") from None

    def _filtros(self, simbolo: str) -> dict:
        if simbolo not in self.filtros:
            info = self._req("GET", "/api/v3/exchangeInfo", {"symbol": simbolo}, assinado=False)
            sim = info["symbols"][0]
            f = {x["filterType"]: x for x in sim["filters"]}
            self.filtros[simbolo] = {
                "passo": float(f["LOT_SIZE"]["stepSize"]),
                "minimo": float(f["LOT_SIZE"]["minQty"]),
                "base": sim["baseAsset"],
                "cotacao": sim["quoteAsset"],
            }
        return self.filtros[simbolo]

    @staticmethod
    def arredondar(qtd: float, passo: float) -> float:
        casas = max(0, round(-math.log10(passo)))
        return math.floor(qtd / passo + 1e-9) * passo if casas == 0 else round(math.floor(qtd / passo + 1e-9) * passo, casas)

    def _execucao(self, r: dict, simbolo: str, compra: bool) -> Execucao:
        f = self._filtros(simbolo)
        qtd = float(r["executedQty"])
        usdt = float(r["cummulativeQuoteQty"])
        preco = usdt / qtd if qtd else 0.0
        taxa = 0.0
        for fill in r.get("fills", []):
            c = float(fill["commission"])
            if fill["commissionAsset"] == f["base"]:
                taxa += c * preco
                if compra:
                    qtd -= c          # taxa paga na moeda comprada reduz o que temos
            elif fill["commissionAsset"] == f["cotacao"]:
                taxa += c
                if not compra:
                    usdt -= c
        return Execucao(qtd, preco, usdt, taxa)

    def comprar(self, simbolo: str, valor_usdt: float, preco: float) -> Execucao:
        r = self._req("POST", "/api/v3/order", {"symbol": simbolo, "side": "BUY", "type": "MARKET",
                                                "quoteOrderQty": f"{valor_usdt:.2f}", "newOrderRespType": "FULL"})
        return self._execucao(r, simbolo, compra=True)

    def vender(self, simbolo: str, qtd: float, preco: float) -> Execucao:
        f = self._filtros(simbolo)
        q = self.arredondar(qtd, f["passo"])
        if q < f["minimo"]:
            raise ErroCorretora(f"quantidade {q} abaixo do mínimo de {simbolo}")
        r = self._req("POST", "/api/v3/order", {"symbol": simbolo, "side": "SELL", "type": "MARKET",
                                                "quantity": f"{q:.8f}".rstrip("0").rstrip("."), "newOrderRespType": "FULL"})
        return self._execucao(r, simbolo, compra=False)

    def saldo_usdt(self) -> float:
        conta = self._req("GET", "/api/v3/account", {})
        for b in conta["balances"]:
            if b["asset"] == "USDT":
                return float(b["free"]) + float(b["locked"])
        return 0.0
