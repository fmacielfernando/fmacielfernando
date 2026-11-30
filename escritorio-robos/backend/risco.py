"""
Como diminuir as quedas da estratégia de tendência? Testa, com dados diários desde 2017:

  base        tendência: comprado com o preço acima da média de 200 dias (banca toda)
  vol         igual, mas o tamanho da posição cai quando o mercado fica agitado:
              fração = mínimo(1, 50% ÷ volatilidade anual dos últimos 30 dias)
  rapida      só fica comprado acima da média de 50 E da de 200 (sai mais cedo nas quedas)
  vol+rapida  as duas coisas juntas
  (cada uma também com o filtro da Nasdaq)

E uma CARTEIRA: a banca dividida igualmente entre 5 moedas, cada uma com a sua regra (a mesma
função ajustes() que o robô ao vivo usa), comparada às mesmas moedas só compradas e seguradas.

A simulação guarda dinheiro e moeda separados (a fração muda com o preço) e só negocia ao entrar, ao sair
ou quando o valor se afasta do alvo mais de 10% da parte da moeda, pagando taxa de 0,1% + deslize de 0,02% sobre o valor negociado.

Uso:  python backend/risco.py
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timezone

from estrategias import Vela, sma
from tendencia import bolsa_ok_em, filtro_bolsa

TAXA, DESLIZE, BANDA, ALVO_VOL = 0.001, 0.0002, 0.10, 0.50


def data(t_ms: int) -> str:
    return datetime.fromtimestamp(t_ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def volatilidade(c: list[float], n: int = 30) -> list:
    r = [0.0] + [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
    out = [None] * len(c)
    for i in range(n, len(c)):
        out[i] = statistics.pstdev(r[i - n + 1 : i + 1]) * math.sqrt(365)
    return out


def pesos(velas: list[Vela], metodo: str, filtro=None) -> list[float]:
    """Fração da banca desejada na moeda, decidida no fechamento de cada dia."""
    c = [x.c for x in velas]
    m200, m50, vol = sma(c, 200), sma(c, 50), volatilidade(c)
    w = []
    for i, x in enumerate(velas):
        ok = m200[i] is not None and c[i] > m200[i]
        if "rapida" in metodo:
            ok = ok and m50[i] is not None and c[i] > m50[i]
        if filtro is not None:
            ok = ok and bolsa_ok_em(filtro, data(x.t))
        alvo = 1.0 if ok else 0.0
        if alvo and "vol" in metodo and vol[i]:
            alvo = min(1.0, ALVO_VOL / vol[i])
        w.append(alvo)
    return w


@dataclass
class Res:
    cagr: float
    queda: float
    exposicao: float
    operacoes: list = None        # retorno de cada venda sobre o custo do que foi vendido
    marcacao: list = None         # (horário, valor da banca) a cada dia

    @property
    def razao(self):
        return self.cagr / abs(self.queda) if self.queda else 0.0


def ajustes(valores: dict, caixa: float, w: dict) -> dict:
    """A REGRA ÚNICA (backtest e robô ao vivo): quanto comprar (+) ou vender (−) de cada moeda, em USDT.
    Cada moeda tem uma parte igual da banca; o alvo é parte × fração desejada. Só negocia ao entrar, ao sair,
    ou quando o valor atual se afasta do alvo mais de 10% da parte (evita pagar taxa à toa)."""
    total = caixa + sum(valores.values())
    parte = total / len(w)
    out = {}
    for s, ws in w.items():
        atual, alvo = valores.get(s, 0.0), parte * ws
        if (alvo == 0 and atual > 0) or (alvo > 0 and atual == 0) or abs(alvo - atual) > BANDA * parte:
            out[s] = alvo - atual
    return out


def simular_alocacao(series: dict, metodo: str, filtro=None, desde: str = "", ate: str | None = None) -> Res:
    """Uma moeda ou uma carteira. Decide no fechamento do dia e negocia ao preço desse fechamento."""
    por_data = {m: {data(x.t): i for i, x in enumerate(v)} for m, v in series.items()}
    ws = {m: (pesos(v, metodo, filtro) if metodo != "segurar" else [1.0] * len(v)) for m, v in series.items()}
    inicio = max(data(v[200].t) for v in series.values())
    datas = sorted(set.intersection(*(set(d) for d in por_data.values())))
    datas = [d for d in datas if d >= max(desde, inicio) and (ate is None or d < ate)]
    qtd = {m: 0.0 for m in series}
    custo = {m: 0.0 for m in series}
    caixa, topo, queda, expo = 1.0, 1.0, 0.0, 0.0
    ops, marc = [], []
    tot = 1.0
    for k in range(len(datas) - 1):
        d, d2 = datas[k], datas[k + 1]
        px = {m: series[m][por_data[m][d]].c for m in series}
        valores = {m: qtd[m] * px[m] for m in series}
        aj = ajustes(valores, caixa, {m: ws[m][por_data[m][d]] for m in series})
        for m, delta in sorted(aj.items(), key=lambda kv: kv[1]):          # vende antes de comprar
            if delta < 0:
                frac = min(1.0, -delta / valores[m])
                recebido = qtd[m] * frac * px[m] * (1 - DESLIZE) * (1 - TAXA)
                base = custo[m] * frac
                ops.append(recebido / base - 1 if base else 0.0)
                qtd[m] -= qtd[m] * frac
                custo[m] -= base
                caixa += recebido
            else:
                gasto = min(delta, caixa)
                qtd[m] += gasto * (1 - TAXA) / (px[m] * (1 + DESLIZE))
                custo[m] += gasto
                caixa -= gasto
        tot = caixa + sum(qtd[m] * px[m] for m in series)
        expo += (tot - caixa) / tot
        px2 = {m: series[m][por_data[m][d2]].c for m in series}
        tot = caixa + sum(qtd[m] * px2[m] for m in series)
        primeira = next(iter(series))
        marc.append((series[primeira][por_data[primeira][d2]].t, tot))
        topo = max(topo, tot)
        queda = min(queda, tot / topo - 1)
    anos = (len(datas) - 1) / 365
    return Res(tot ** (1 / anos) - 1, queda, expo / max(1, len(datas) - 1), ops, marc)


def simular(velas: list[Vela], w: list[float], inicio: int, fim: int | None = None) -> Res:
    """Uma moeda com pesos já calculados (mesma regra ajustes(); usado para comparar metades)."""
    fim = fim or len(velas)
    caixa, qtd = 1.0, 0.0
    topo, queda, expo, tot = 1.0, 0.0, 0.0, 1.0
    for i in range(inicio, fim - 1):
        px = velas[i].c
        aj = ajustes({"x": qtd * px}, caixa, {"x": w[i]}).get("x")
        if aj:
            if aj < 0:
                frac = min(1.0, -aj / (qtd * px))
                caixa += qtd * frac * px * (1 - DESLIZE) * (1 - TAXA)
                qtd -= qtd * frac
            else:
                g = min(aj, caixa)
                qtd += g * (1 - TAXA) / (px * (1 + DESLIZE))
                caixa -= g
        tot = caixa + qtd * px
        expo += qtd * px / tot
        tot = caixa + qtd * velas[i + 1].c
        topo = max(topo, tot)
        queda = min(queda, tot / topo - 1)
    anos = (fim - 1 - inicio) / 365
    return Res(tot ** (1 / anos) - 1, queda, expo / max(1, fim - 1 - inicio))


METODOS = ["base", "vol", "rapida", "vol+rapida"]


def pct(x):
    return f"{x * 100:+.0f}%"


def main():
    import mercado

    moedas = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "SOLUSDT"]
    series = {m: mercado.historico(m, "1d", 3400) for m in moedas}
    nasdaq = filtro_bolsa(mercado.bolsa_diaria("nasdaq"))

    print("\nCOMO DIMINUIR AS QUEDAS · mediana das 6 moedas (cada uma sozinha, banca toda nela)\n")
    print(f"{'Método':<24} {'Ao ano':>7} {'Pior queda':>11} {'Ano/queda':>10} {'Exposição':>10}   1ª metade (ano/queda)   2ª metade (ano/queda)")
    for usar_filtro in (False, True):
        for met in ["segurar"] + METODOS:
            if met == "segurar" and usar_filtro:
                continue
            rs, h1, h2 = [], [], []
            for v in series.values():
                w = [1.0] * len(v) if met == "segurar" else pesos(v, met, nasdaq if usar_filtro else None)
                meio = 200 + (len(v) - 200) // 2
                rs.append(simular(v, w, 200)); h1.append(simular(v, w, 200, meio)); h2.append(simular(v, w, meio))
            med = lambda lst, f: statistics.median(f(r) for r in lst)
            nome = ("comprar e segurar" if met == "segurar" else met) + (" + Nasdaq" if usar_filtro else "")
            print(f"{nome:<24} {pct(med(rs, lambda r: r.cagr)):>7} {pct(med(rs, lambda r: r.queda)):>11} {med(rs, lambda r: r.razao):>10.2f} "
                  f"{med(rs, lambda r: r.exposicao):>10.0%}   {pct(med(h1, lambda r: r.cagr)):>6} / {pct(med(h1, lambda r: r.queda)):>5}"
                  f"        {pct(med(h2, lambda r: r.cagr)):>6} / {pct(med(h2, lambda r: r.queda)):>5}")
        print()

    cesta = {m: series[m] for m in moedas if m != "SOLUSDT"}         # SOL só existe desde 2020
    desde = max(data(v[200].t) for v in cesta.values())
    meio = data((datetime.strptime(desde, "%Y-%m-%d").timestamp() * 1000 + series["BTCUSDT"][-1].t) / 2)
    print(f"CARTEIRA DE 5 MOEDAS (BTC, ETH, BNB, XRP, ADA), partes iguais · desde {desde}\n")
    print(f"{'Método':<24} {'Ao ano':>7} {'Pior queda':>11} {'Ano/queda':>10} {'Exposição':>10}   1ª metade (ano/queda)   2ª metade (ano/queda)")
    for met, filtro in [("segurar", None)] + [(m, None) for m in METODOS] + [(m, nasdaq) for m in METODOS]:
        r = simular_alocacao(cesta, met, filtro, desde)
        a = simular_alocacao(cesta, met, filtro, desde, meio)
        b = simular_alocacao(cesta, met, filtro, meio)
        nome = ("comprar e segurar" if met == "segurar" else met) + (" + Nasdaq" if filtro else "")
        print(f"{nome:<24} {pct(r.cagr):>7} {pct(r.queda):>11} {r.razao:>10.2f} {r.exposicao:>10.0%}   "
              f"{pct(a.cagr):>6} / {pct(a.queda):>5}        {pct(b.cagr):>6} / {pct(b.queda):>5}")
    print("\nAno/queda: retorno anual ÷ pior queda (maior é melhor). Exposição: parte média da banca aplicada em moeda.\n")


if __name__ == "__main__":
    main()


class Alocacao:
    """Estratégia para o robô ao vivo: uma moeda ou uma carteira, com a regra ajustes() deste arquivo."""
    alocacao = True
    intervalo = "1d"
    aquecimento_total = 0
    stop = alvo = max_velas = None

    def __init__(self, simbolos, metodo: str = "vol+rapida", bolsa: str | None = None):
        self.simbolos = list(simbolos)
        self.metodo, self.bolsa = metodo, bolsa
        self.simbolo = self.simbolos[0] if len(self.simbolos) == 1 else f"{len(self.simbolos)} moedas"

    @property
    def nome(self):
        base = "Carteira" if len(self.simbolos) > 1 else "Tendência com controle de risco"
        partes = {"base": "média 200", "vol": "média 200 + volatilidade", "rapida": "saída rápida",
                  "vol+rapida": "saída rápida + volatilidade"}[self.metodo]
        return f"{base} ({partes}{' + Nasdaq' if self.bolsa else ''})"

    def resumo(self) -> str:
        return f"{self.nome} · {', '.join(s.replace('USDT', '') for s in self.simbolos)}"

    def regras(self) -> str:
        t = ("Fica comprado só com o preço acima da média de 50 e da de 200 dias (sai mais cedo nas quedas). "
             if "rapida" in self.metodo else "Fica comprado com o preço acima da média de 200 dias. ")
        if "vol" in self.metodo:
            t += "O tamanho da posição diminui quando o mercado fica agitado (alvo de 50% de volatilidade ao ano). "
        if len(self.simbolos) > 1:
            t += f"A banca é dividida em partes iguais entre {len(self.simbolos)} moedas, cada uma com a sua regra. "
        if self.bolsa:
            t += "Só compra com a Nasdaq acima da média de 200 dias. "
        return t + "Decide no fechamento do dia e só ajusta quando a diferença passa de 10% da parte, para não pagar taxa à toa."

    def alvos(self, series: dict) -> dict:
        filtro = None
        if self.bolsa:
            from estrategias import filtro_bolsa_atual
            filtro = filtro_bolsa_atual(self.bolsa)
        return {s: pesos(series[s], self.metodo, filtro)[-1] for s in self.simbolos}

    def situacao(self, w: dict, aplicado: dict) -> str:
        if not any(w.values()):
            return "Tendência de baixa em todas: fora do mercado." if len(self.simbolos) > 1 else "Tendência de baixa: fora do mercado."
        partes = [f"{s.replace('USDT', '')} {aplicado.get(s, 0):.0%} (alvo {w[s]:.0%})" for s in self.simbolos]
        return "Parte aplicada de cada moeda: " + " · ".join(partes) + "."
