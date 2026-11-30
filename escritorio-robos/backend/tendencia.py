"""
Seguir tendência no gráfico diário, com filtro opcional da bolsa americana.

Regra: no fechamento de cada dia (00:00 UTC), se o preço fechou ACIMA da média de N dias, fica comprado
no dia seguinte; se fechou abaixo, fica em dinheiro (USDT). Filtros de bolsa: só fica comprado se,
além disso, o S&P 500 (ou a Nasdaq) também estiver acima da própria média de 200 dias.

Sem olhar o futuro: o fechamento da bolsa de um dia (21h UTC) já é conhecido quando o dia do cripto
fecha (00:00 UTC). Nos fins de semana e feriados vale o último fechamento da bolsa.
Taxa de 0,1% + 0,02% de deslize a cada troca.

Uso:  python backend/tendencia.py
"""
from __future__ import annotations

import argparse
import bisect
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone

from estrategias import Vela, sma

TAXA, DESLIZE = 0.001, 0.0002


@dataclass
class Resultado:
    total: float
    cagr: float
    queda: float
    posicionado: float
    trocas: int
    anos: float

    @property
    def retorno_por_risco(self):
        return self.cagr / abs(self.queda) if self.queda else 0.0


def filtro_bolsa(serie: list[tuple[str, float]], media: int = 200) -> tuple[list[str], list[bool]]:
    datas = [d for d, _ in serie]
    m = sma([c for _, c in serie], media)
    return datas, [mm is not None and c > mm for (_, c), mm in zip(serie, m)]


def bolsa_ok_em(filtro, data: str) -> bool:
    datas, ok = filtro
    i = bisect.bisect_right(datas, data) - 1
    return i >= 0 and ok[i]


def simular(velas: list[Vela], modo: str, media: int = 200, filtros: dict | None = None, inicio: int = 0, fim: int | None = None) -> Resultado:
    """modo: segurar | tendencia | tendencia+sp500 | tendencia+nasdaq | so_sp500"""
    fim = fim or len(velas)
    c = [x.c for x in velas]
    mm = sma(c, media)
    capital, dentro, trocas, dias_dentro = 1.0, False, 0, 0
    topo, queda = 1.0, 0.0
    for i in range(inicio, fim - 1):
        data = datetime.fromtimestamp(velas[i].t / 1000, timezone.utc).strftime("%Y-%m-%d")
        cripto_ok = mm[i] is not None and c[i] > mm[i]
        if modo == "segurar":
            quer = True
        elif modo == "tendencia":
            quer = cripto_ok
        elif modo == "so_sp500":
            quer = bolsa_ok_em(filtros["sp500"], data)
        else:
            quer = cripto_ok and bolsa_ok_em(filtros[modo.split("+")[1]], data)
        if quer != dentro:
            capital *= (1 - TAXA) * (1 - DESLIZE)
            dentro = quer
            trocas += 1
        if dentro:
            capital *= c[i + 1] / c[i]
            dias_dentro += 1
        topo = max(topo, capital)
        queda = min(queda, capital / topo - 1)
    if dentro and modo != "segurar":
        capital *= (1 - TAXA) * (1 - DESLIZE)
    anos = (fim - 1 - inicio) / 365
    return Resultado(capital - 1, capital ** (1 / anos) - 1 if anos > 0 and capital > 0 else -1.0,
                     queda, dias_dentro / max(1, fim - 1 - inicio), trocas, anos)


MODOS = ["segurar", "tendencia", "tendencia+sp500", "tendencia+nasdaq", "so_sp500"]
NOMES = {"segurar": "Comprar e segurar", "tendencia": "Tendência (cripto > média)", "tendencia+sp500": "Tendência + S&P 500",
         "tendencia+nasdaq": "Tendência + Nasdaq", "so_sp500": "Só o filtro do S&P 500"}


def pct(x):
    return f"{x * 100:+.0f}%"


def main():
    import mercado

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--moedas", default="BTCUSDT,ETHUSDT,BNBUSDT,XRPUSDT,ADAUSDT,SOLUSDT")
    ap.add_argument("--media", type=int, default=200)
    args = ap.parse_args()
    filtros = {k: filtro_bolsa(mercado.bolsa_diaria(k)) for k in ("sp500", "nasdaq")}
    print(f"\nTendência no diário (média de {args.media} dias) · taxa 0,1% + deslize 0,02% por troca\n")
    cab = f"{'Moeda':<5} {'Modo':<28} {'Total':>8} {'Ao ano':>7} {'Pior queda':>10} {'Ano/queda':>9} {'Comprado':>9} {'Trocas':>7}"
    print(cab + "\n" + "-" * len(cab))
    agreg = {m: [] for m in MODOS}
    for moeda in args.moedas.split(","):
        velas = mercado.historico(moeda, "1d", 3400)
        ini = args.media                     # mesmo começo para todos os modos (quando a média existe)
        for m in MODOS:
            r = simular(velas, m, args.media, filtros, inicio=ini)
            agreg[m].append(r)
            print(f"{moeda[:-4]:<5} {NOMES[m]:<28} {pct(r.total):>8} {pct(r.cagr):>7} {pct(r.queda):>10} {r.retorno_por_risco:>9.2f} {r.posicionado:>9.0%} {r.trocas:>7}")
        print(f"{'':<5} ({r.anos:.1f} anos)")
    print("\nMEDIANA DAS 6 MOEDAS")
    for m in MODOS:
        rs = agreg[m]
        med = lambda f: statistics.median(f(r) for r in rs)
        print(f"  {NOMES[m]:<28} ao ano {pct(med(lambda r: r.cagr)):>6} · pior queda {pct(med(lambda r: r.queda)):>5} · "
              f"ano/queda {med(lambda r: r.retorno_por_risco):.2f} · comprado {med(lambda r: r.posicionado):.0%}")
    print("\nAno/queda: retorno anual dividido pela pior queda (quanto maior, melhor o retorno para o susto que se passa).\n")


if __name__ == "__main__":
    main()
