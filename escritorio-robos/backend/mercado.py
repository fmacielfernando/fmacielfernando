"""Preços da Binance pela API pública (não precisa de conta nem de chave)."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from estrategias import Vela

DADOS_REAIS = "https://data-api.binance.vision"   # dados de mercado públicos da Binance
DADOS_TESTNET = "https://testnet.binance.vision"  # a testnet tem livro e preços próprios

MS = {"1m": 60_000, "3m": 180_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000,
      "1h": 3_600_000, "2h": 7_200_000, "4h": 14_400_000, "1d": 86_400_000, "1w": 604_800_000}


def _get(base: str, caminho: str, params: dict) -> object:
    url = f"{base}{caminho}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "escritorio-robos"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _vela(k: list) -> Vela:
    return Vela(int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]))


def velas_recentes(simbolo: str, intervalo: str, quantidade: int = 300, base: str = DADOS_REAIS) -> list[Vela]:
    """Últimas velas FECHADAS (a vela em formação é descartada)."""
    ks = _get(base, "/api/v3/klines", {"symbol": simbolo, "interval": intervalo, "limit": min(quantidade + 1, 1000)})
    agora = time.time() * 1000
    return [_vela(k) for k in ks if int(k[6]) < agora]


def historico(simbolo: str, intervalo: str, dias: int, base: str = DADOS_REAIS) -> list[Vela]:
    """Velas fechadas dos últimos `dias` dias (paginando de 1000 em 1000)."""
    fim = int(time.time() * 1000)
    inicio = fim - dias * 86_400_000
    velas: list[Vela] = []
    while inicio < fim:
        ks = _get(base, "/api/v3/klines", {"symbol": simbolo, "interval": intervalo, "startTime": inicio, "limit": 1000})
        if not ks:
            break
        velas += [_vela(k) for k in ks if int(k[6]) < fim]
        inicio = int(ks[-1][0]) + MS[intervalo]
    return velas


def precos(simbolos: list[str], base: str = DADOS_REAIS) -> dict[str, float]:
    dados = _get(base, "/api/v3/ticker/price", {"symbols": json.dumps(sorted(set(simbolos)), separators=(",", ":"))})
    return {d["symbol"]: float(d["price"]) for d in dados}


BOLSA = {"sp500": "^GSPC", "nasdaq": "^IXIC"}


def bolsa_diaria(indice: str, anos: int = 12) -> list[tuple[str, float]]:
    """Fechamentos diários de um índice de ações (Yahoo Finance): [(AAAA-MM-DD, fechamento), ...]."""
    from datetime import datetime, timezone
    sim = urllib.parse.quote(BOLSA.get(indice, indice))
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sim}?range={anos}y&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        dados = json.loads(r.read())["chart"]["result"][0]
    ts, fech = dados["timestamp"], dados["indicators"]["quote"][0]["close"]
    return [(datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d"), c) for t, c in zip(ts, fech) if c is not None]
