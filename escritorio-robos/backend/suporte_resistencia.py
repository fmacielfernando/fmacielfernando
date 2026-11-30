"""
Estratégia de suporte e resistência com preço médio (ideia do Fernando), e o backtest dela.

Regras (mercado à vista, só compra, banca inteira dividida em duas metades):
  1. Encontra o suporte forte mais próximo abaixo do preço (níveis dos gráficos de 4h, diário e semanal).
  2. Quando o preço chega nele, compra METADE da banca.
  3. Se o suporte segura e o preço sobe até a próxima resistência forte, vende tudo (lucro).
  4. Se o suporte é rompido (fechamento de 4h abaixo dele), espera o próximo suporte mais abaixo
     e compra a OUTRA METADE lá.
  5. Quando o preço volta ao suporte rompido (que virou resistência), vende tudo.
     Se voltar antes de comprar a segunda metade, também vende tudo ali (empata, menos as taxas).
  6. Depois procura uma nova oportunidade.

Variantes testadas:
  A  exatamente as regras acima (sem stop: se o segundo suporte também romper, segura até voltar)
  B  igual, mas vende tudo se o segundo suporte também for rompido
  C  igual à B, e só começa um ciclo com o preço diário acima da média de 200 dias (tendência de alta)

Como os níveis são achados (sem olhar o futuro):
  - topos e fundos "pivô" em cada tempo gráfico (máxima/mínima maior/menor que as k velas de cada lado);
    um pivô só passa a existir depois que as k velas seguintes fecharam;
  - pivôs a menos de 1% uns dos outros são agrupados num nível; a força do nível soma os toques,
    com peso 1 (4h), 2 (diário) e 4 (semanal); nível forte = força >= 6.

Uso:  python backend/suporte_resistencia.py             (6 moedas, desde 2017)
      python backend/suporte_resistencia.py --moedas BTCUSDT --dias 1500
"""
from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, field
from typing import List, Optional

from estrategias import Vela, ema

TAXA, DESLIZE = 0.001, 0.0002
TOL = 0.01            # 1%: largura de um nível e margem para considerar "rompido"
FORCA_MIN = 6
PESOS = {"4h": (1, 5), "1d": (2, 3), "1w": (4, 2)}   # tempo gráfico: (peso do toque, k velas de cada lado)
JANELA_DIAS = {"4h": 365, "1d": 3 * 365, "1w": 20 * 365}  # até quando um pivô antigo conta
MS = {"4h": 14_400_000, "1d": 86_400_000, "1w": 604_800_000}


@dataclass
class Pivo:
    preco: float
    t: int            # quando ficou confirmado (ms)
    peso: float
    itv: str


def pivos(velas: list[Vela], itv: str) -> list[Pivo]:
    peso, k = PESOS[itv]
    out = []
    for j in range(k, len(velas) - k):
        h, l = velas[j].h, velas[j].l
        conf = velas[j + k].t + MS[itv]          # fechamento da k-ésima vela seguinte
        if all(h > velas[j - x].h for x in range(1, k + 1)) and all(h >= velas[j + x].h for x in range(1, k + 1)):
            out.append(Pivo(h, conf, peso, itv))
        if all(l < velas[j - x].l for x in range(1, k + 1)) and all(l <= velas[j + x].l for x in range(1, k + 1)):
            out.append(Pivo(l, conf, peso, itv))
    return out


def niveis(pvs: list[Pivo], t: int) -> list[tuple[float, float]]:
    """Níveis (preço, força) conhecidos no instante t, ordenados por preço."""
    vivos = sorted((p.preco, p.peso) for p in pvs if p.t <= t and t - p.t <= JANELA_DIAS[p.itv] * 86_400_000)
    grupos: list[list[float]] = []
    for preco, peso in vivos:
        if grupos and preco <= grupos[-1][0] * (1 + TOL):
            g = grupos[-1]
            g[0] = (g[0] * g[1] + preco * peso) / (g[1] + peso)
            g[1] += peso
        else:
            grupos.append([preco, peso])
    return [(g[0], g[1]) for g in grupos]


def suporte_abaixo(nv, preco, forca=FORCA_MIN):
    abaixo = [p for p, f in nv if p < preco and f >= forca]
    return abaixo[-1] if abaixo else None


def resistencia_acima(nv, preco, forca=FORCA_MIN):
    acima = [p for p, f in nv if p > preco and f >= forca]
    return acima[0] if acima else None


@dataclass
class Ciclo:
    inicio: int
    fim: int = 0
    retorno: float = 0.0
    caminho: str = ""      # "segurou", "rompeu→voltou", "2ª compra→vendeu", "stop", "aberto"
    falso: bool = False    # stop seguido de volta ao suporte rompido em até 30 dias (o stop "errou")


@dataclass
class Relatorio:
    ciclos: List[Ciclo] = field(default_factory=list)
    curva: List[float] = field(default_factory=list)
    velas_posicionado: int = 0
    segurar: float = 0.0

    @property
    def fechados(self): return [c for c in self.ciclos if c.caminho != "aberto"]
    @property
    def acerto(self):
        f = self.fechados
        return sum(c.retorno > 0 for c in f) / len(f) if f else 0.0
    @property
    def total(self): return self.curva[-1] - 1 if self.curva else 0.0
    @property
    def pior_ciclo(self): return min((c.retorno for c in self.ciclos), default=0.0)
    @property
    def maior_duracao_dias(self):
        return max(((c.fim - c.inicio) / 86_400_000 for c in self.ciclos), default=0.0)

    @property
    def pior_queda(self):
        topo, pior = 1.0, 0.0
        for v in self.curva:
            topo = max(topo, v)
            pior = min(pior, v / topo - 1)
        return pior


def fecha_periodo(t_fim: int, itv: str) -> bool:
    """A vela de 4h que termina em t_fim fecha também um dia/semana? (Binance: dia às 00:00 UTC, semana na segunda)"""
    if itv == "4h":
        return True
    if itv == "1d":
        return t_fim % MS["1d"] == 0
    return (t_fim - 4 * MS["1d"]) % MS["1w"] == 0      # 01/01/1970 foi quinta; +4 dias = segunda


def simular(v4: list[Vela], v1d: list[Vela], v1w: list[Vela], variante: str = "A",
            stop: Optional[float] = None, stop_tf: str = "4h", filtro: Optional[bool] = None,
            cache: Optional[dict] = None) -> Relatorio:
    """variante A/B/C, ou parâmetros livres: stop = distância abaixo do 2º suporte (0.05 = 5%),
    confirmado no fechamento de stop_tf (4h, 1d ou 1w); filtro = só começa ciclo com tendência diária de alta."""
    if stop is None and variante in ("B", "C"):
        stop = TOL
    if filtro is None:
        filtro = variante == "C"
    pvs = pivos(v4, "4h") + pivos(v1d, "1d") + pivos(v1w, "1w")
    # média de 200 dias conhecida em cada momento (só dias já fechados)
    mm200 = ema([x.c for x in v1d], 200)
    fech_d = [(x.t + MS["1d"], x.c, m) for x, m in zip(v1d, mm200)]
    rel = Relatorio()
    inicio = next(i for i, x in enumerate(v4) if x.t >= v4[0].t + 200 * 86_400_000)  # aquecimento de ~200 dias
    rel.segurar = v4[-1].c / v4[inicio].o - 1

    caixa, qtd = 1.0, 0.0
    fase = "livre"          # livre → meia → (quebrou → cheia)
    s1 = s2 = r1 = None
    metade = 0.0
    ciclo: Optional[Ciclo] = None
    nv: list = []
    jd = 0

    def comprar(preco, valor):
        nonlocal caixa, qtd
        qtd += valor * (1 - TAXA) / (preco * (1 + DESLIZE))
        caixa -= valor

    def vender_tudo(preco, caminho, t):
        nonlocal caixa, qtd, fase, s1, s2, r1, ciclo
        caixa += qtd * preco * (1 - DESLIZE) * (1 - TAXA)
        qtd = 0.0
        ciclo.fim, ciclo.caminho = t, caminho
        ciclo.retorno = caixa / ciclo_base - 1
        rel.ciclos.append(ciclo)
        fase, s1, s2, r1, ciclo = "livre", None, None, None, None

    ciclo_base = 1.0
    for i in range(inicio, len(v4)):
        x = v4[i]
        if (i - inicio) % 6 == 0 or fase == "livre" and not nv:   # níveis atualizados 1x por dia
            if cache is not None and x.t in cache:
                nv = cache[x.t]
            else:
                nv = niveis(pvs, x.t)
                if cache is not None:
                    cache[x.t] = nv
        while jd + 1 < len(fech_d) and fech_d[jd + 1][0] <= x.t:
            jd += 1
        tendencia_alta = fech_d[jd][2] is not None and fech_d[jd][1] > fech_d[jd][2]

        if fase == "livre":
            pode = not filtro or tendencia_alta
            s1 = suporte_abaixo(nv, x.o * (1 - TOL / 2)) if pode else None
            if s1 and x.l <= s1:
                r1 = resistencia_acima(nv, s1 * (1 + 3 * TOL)) or s1 * 1.08
                ciclo_base, metade = caixa, caixa / 2
                ciclo = Ciclo(inicio=x.t)
                comprar(min(x.o, s1), metade)
                fase = "meia"
        if fase == "meia":
            if x.c < s1 * (1 - TOL):                    # suporte rompido
                fase = "quebrou"
                s2 = suporte_abaixo(nv, s1 * (1 - 2 * TOL)) or s1 * 0.92
            elif x.h >= r1:
                vender_tudo(max(x.o, r1), "segurou", x.t)
        elif fase == "quebrou":
            if x.l <= s2:
                comprar(min(x.o, s2), caixa)
                fase = "cheia"
            elif x.h >= s1:
                vender_tudo(max(x.o, s1), "rompeu→voltou", x.t)
        if fase == "cheia":
            if x.h >= s1 and x.o < s1 * 1.5:
                vender_tudo(max(x.o, s1), "2ª compra→vendeu", x.t)
            elif stop is not None and fecha_periodo(x.t + MS["4h"], stop_tf) and x.c < s2 * (1 - stop):
                alvo_volta = s1
                vender_tudo(x.c, "stop", x.t)
                fut = v4[i + 1 : i + 1 + 180]                 # 30 dias de velas de 4h
                rel.ciclos[-1].falso = any(y.h >= alvo_volta for y in fut)

        if qtd:
            rel.velas_posicionado += 1
        rel.curva.append(caixa + qtd * x.c * (1 - TAXA))

    if ciclo is not None:   # ciclo ainda aberto no fim: avaliado pelo último preço
        ciclo.fim, ciclo.caminho = v4[-1].t, "aberto"
        ciclo.retorno = rel.curva[-1] / ciclo_base - 1
        rel.ciclos.append(ciclo)
    return rel


def pct(x):
    return f"{x * 100:+.1f}%".replace(".", ",")


def main():
    import mercado

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--moedas", default="BTCUSDT,ETHUSDT,BNBUSDT,XRPUSDT,ADAUSDT,SOLUSDT")
    ap.add_argument("--dias", type=int, default=3400)
    args = ap.parse_args()
    print(f"\nSuporte e resistência com preço médio · até {args.dias} dias · taxa 0,1% + deslize 0,02% por ordem\n")
    cab = (f"{'Moeda':<8} {'Var':<3} {'Ciclos':>6} {'Acerto':>7} {'Total':>9} {'Pior ciclo':>11} "
           f"{'Pior queda':>11} {'Ciclo + longo':>13} {'Posicionado':>11} {'Segurar':>9}")
    print(cab)
    print("-" * len(cab))
    for moeda in args.moedas.split(","):
        v4 = mercado.historico(moeda, "4h", args.dias)
        v1d = mercado.historico(moeda, "1d", args.dias)
        v1w = mercado.historico(moeda, "1w", args.dias)
        anos = (v4[-1].t - v4[0].t) / 86_400_000 / 365
        for var in "ABC":
            r = simular(v4, v1d, v1w, var)
            aberto = " (1 aberto)" if r.ciclos and r.ciclos[-1].caminho == "aberto" else ""
            print(f"{moeda[:-4]:<8} {var:<3} {len(r.fechados):>6} {r.acerto:>7.0%} {pct(r.total):>9} {pct(r.pior_ciclo):>11} "
                  f"{pct(r.pior_queda):>11} {r.maior_duracao_dias:>9.0f} dias {r.velas_posicionado / max(1, len(r.curva)):>11.0%} "
                  f"{pct(r.segurar):>9}{aberto}")
        print(f"{'':<8} ({anos:.1f} anos de dados)")
    print("\nTotal: resultado da banca no período. Pior queda: maior perda do topo até o fundo, contando posições abertas.")
    print("Ciclo + longo: quanto tempo o dinheiro ficou preso no ciclo mais demorado. Segurar: comprar no início e esperar.\n")


if __name__ == "__main__":
    main()


def estudo_respeito(v4, v1d, v1w, alvo=0.03, horizonte=60, semente=7):
    """Cada vez que o preço desce e toca um nível, ele sobe `alvo` antes de cair `alvo`?
    Compara níveis fortes, fracos e momentos aleatórios (controle). Devolve {grupo: (sucessos, total)}."""
    import random
    rnd = random.Random(semente)
    pvs = pivos(v4, "4h") + pivos(v1d, "1d") + pivos(v1w, "1w")
    inicio = next(i for i, x in enumerate(v4) if x.t >= v4[0].t + 200 * 86_400_000)
    grupos = {"forte (>=6)": [0, 0], "muito forte (>=12)": [0, 0], "fraco (<6)": [0, 0], "aleatório": [0, 0]}

    def desfecho(i, entrada):
        for j in range(i + 1, min(i + 1 + horizonte, len(v4))):
            if v4[j].l <= entrada * (1 - alvo):
                return False
            if v4[j].h >= entrada * (1 + alvo):
                return True
        return None

    nv = []
    for i in range(inicio, len(v4) - 1):
        x, ant = v4[i], v4[i - 1]
        if (i - inicio) % 6 == 0:
            nv = niveis(pvs, x.t)
        for preco, forca in nv:
            if ant.l > preco * 1.002 and x.l <= preco < x.h:     # tocou o nível vindo de cima
                r = desfecho(i, preco)
                if r is None:
                    continue
                for g, ok in (("forte (>=6)", forca >= 6), ("muito forte (>=12)", forca >= 12), ("fraco (<6)", forca < 6)):
                    if ok:
                        grupos[g][0] += r
                        grupos[g][1] += 1
        if rnd.random() < 0.15:                                   # controle: um preço qualquer da vela
            r = desfecho(i, rnd.uniform(x.l, x.h))
            if r is not None:
                grupos["aleatório"][0] += r
                grupos["aleatório"][1] += 1
    return grupos
