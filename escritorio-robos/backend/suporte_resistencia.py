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


@dataclass
class Acao:
    tipo: str                      # "compra" ou "venda"
    preco: float
    fracao: float = 1.0            # compra: fração do dinheiro livre a usar (0.5 = metade da banca)
    caminho: str = ""              # venda: como o ciclo terminou
    ref: Optional[float] = None    # venda: suporte rompido (para medir stop falso)


class MaquinaSR:
    """As regras do ciclo, vela a vela. É a MESMA peça no backtest e no robô ao vivo."""

    def __init__(self, stop: Optional[float] = None, stop_tf: str = "4h", filtro: bool = False, estado: Optional[dict] = None):
        self.stop, self.stop_tf, self.filtro = stop, stop_tf, filtro
        self.fase = "livre"          # livre → meia → (quebrou → cheia)
        self.s1 = self.s2 = self.r1 = None
        if estado:
            self.fase, self.s1, self.s2, self.r1 = estado["fase"], estado["s1"], estado["s2"], estado["r1"]

    def estado(self) -> dict:
        return {"fase": self.fase, "s1": self.s1, "s2": self.s2, "r1": self.r1}

    def _venda(self, preco, caminho):
        a = Acao("venda", preco, caminho=caminho, ref=self.s1)
        self.fase, self.s1, self.s2, self.r1 = "livre", None, None, None
        return a

    def vela(self, x: Vela, nv: list, tendencia_alta: bool) -> list[Acao]:
        acoes: list[Acao] = []
        if self.fase == "livre":
            pode = not self.filtro or tendencia_alta
            self.s1 = suporte_abaixo(nv, x.o * (1 - TOL / 2)) if pode else None
            if self.s1 and x.l <= self.s1:
                self.r1 = resistencia_acima(nv, self.s1 * (1 + 3 * TOL)) or self.s1 * 1.08
                acoes.append(Acao("compra", min(x.o, self.s1), 0.5))
                self.fase = "meia"
        if self.fase == "meia":
            if x.c < self.s1 * (1 - TOL):                     # suporte rompido
                self.fase = "quebrou"
                self.s2 = suporte_abaixo(nv, self.s1 * (1 - 2 * TOL)) or self.s1 * 0.92
            elif x.h >= self.r1:
                acoes.append(self._venda(max(x.o, self.r1), "segurou"))
        elif self.fase == "quebrou":
            if x.l <= self.s2:
                acoes.append(Acao("compra", min(x.o, self.s2), 1.0))
                self.fase = "cheia"
            elif x.h >= self.s1:
                acoes.append(self._venda(max(x.o, self.s1), "rompeu→voltou"))
        if self.fase == "cheia":
            if x.h >= self.s1 and x.o < self.s1 * 1.5:
                acoes.append(self._venda(max(x.o, self.s1), "2ª compra→vendeu"))
            elif self.stop is not None and fecha_periodo(x.t + MS["4h"], self.stop_tf) and x.c < self.s2 * (1 - self.stop):
                acoes.append(self._venda(x.c, "stop"))
        return acoes


def tendencia_diaria_em(v1d: list[Vela], t: int) -> bool:
    """Preço diário acima da média (exponencial) de 200 dias, olhando só dias fechados antes de t."""
    fechados = [x for x in v1d if x.t + MS["1d"] <= t]
    if len(fechados) < 200:
        return False
    m = ema([x.c for x in fechados], 200)[-1]
    return fechados[-1].c > m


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
    mm200 = ema([x.c for x in v1d], 200)        # média de 200 dias conhecida em cada momento (só dias fechados)
    fech_d = [(x.t + MS["1d"], x.c, m) for x, m in zip(v1d, mm200)]
    rel = Relatorio()
    inicio = next(i for i, x in enumerate(v4) if x.t >= v4[0].t + 200 * 86_400_000)  # aquecimento de ~200 dias
    rel.segurar = v4[-1].c / v4[inicio].o - 1

    maq = MaquinaSR(stop, stop_tf, filtro)
    caixa, qtd, ciclo_base = 1.0, 0.0, 1.0
    ciclo: Optional[Ciclo] = None
    nv: list = []
    jd = 0
    for i in range(inicio, len(v4)):
        x = v4[i]
        if (i - inicio) % 6 == 0 or maq.fase == "livre" and not nv:   # níveis atualizados 1x por dia
            if cache is not None and x.t in cache:
                nv = cache[x.t]
            else:
                nv = niveis(pvs, x.t)
                if cache is not None:
                    cache[x.t] = nv
        while jd + 1 < len(fech_d) and fech_d[jd + 1][0] <= x.t:
            jd += 1
        tendencia_alta = fech_d[jd][2] is not None and fech_d[jd][1] > fech_d[jd][2]

        for a in maq.vela(x, nv, tendencia_alta):
            if a.tipo == "compra":
                if ciclo is None:
                    ciclo_base, ciclo = caixa, Ciclo(inicio=x.t)
                valor = caixa * a.fracao
                qtd += valor * (1 - TAXA) / (a.preco * (1 + DESLIZE))
                caixa -= valor
            else:
                caixa += qtd * a.preco * (1 - DESLIZE) * (1 - TAXA)
                qtd = 0.0
                ciclo.fim, ciclo.caminho, ciclo.retorno = x.t, a.caminho, caixa / ciclo_base - 1
                if a.caminho == "stop":
                    ciclo.falso = any(y.h >= a.ref for y in v4[i + 1 : i + 1 + 180])   # voltou em 30 dias?
                rel.ciclos.append(ciclo)
                ciclo = None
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


def fmt(v: float) -> str:
    casas = 0 if v >= 100 else 2 if v >= 1 else 4
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


class EstrategiaSR:
    """Embrulha a MaquinaSR para o robô ao vivo (servidor.FonteBinance)."""
    nome = "Suporte e resistência com preço médio"
    multi_vela = True          # usa velas de 4h, diárias e semanais ao mesmo tempo
    intervalo = "4h"
    aquecimento_total = 0

    def __init__(self, simbolo: str, stop: Optional[float] = 0.03, stop_tf: str = "1d", filtro: bool = True):
        self.simbolo, self.stop, self.stop_tf, self.filtro = simbolo, stop, stop_tf, filtro

    def maquina(self, estado: Optional[dict] = None) -> MaquinaSR:
        return MaquinaSR(self.stop, self.stop_tf, self.filtro, estado)

    def resumo(self) -> str:
        return f"{self.nome} · {self.simbolo}"

    def regras(self) -> str:
        quando = {"4h": "4 horas", "1d": "do dia", "1w": "da semana"}[self.stop_tf]
        stop = (f" Se o 2º suporte também romper (fechamento {quando} {fmt(self.stop * 100)}% abaixo dele), vende tudo."
                if self.stop is not None else " Sem stop.")
        filtro = " Só começa um ciclo com o preço diário acima da média de 200 dias." if self.filtro else ""
        return ("Compra metade da banca num suporte forte (4h, diário e semanal). Se o suporte segura, vende na próxima resistência. "
                "Se romper, compra a outra metade no suporte de baixo e vende tudo quando o preço voltar ao suporte rompido." + stop + filtro)

    def situacao(self, maq: MaquinaSR, tendencia_alta: bool) -> str:
        if maq.fase == "livre":
            if self.filtro and not tendencia_alta:
                return "Tendência diária de baixa: sem novos ciclos por enquanto."
            return f"Esperando o preço descer até o suporte de {fmt(maq.s1)}." if maq.s1 else "Nenhum suporte forte abaixo do preço agora."
        if maq.fase == "meia":
            return f"Comprou metade em {fmt(maq.s1)}. Vende tudo em {fmt(maq.r1)}; se o suporte romper, espera o próximo."
        if maq.fase == "quebrou":
            return f"Suporte de {fmt(maq.s1)} rompido: compra a outra metade em {fmt(maq.s2)}, ou vende se voltar a {fmt(maq.s1)}."
        stop = f"; stop se fechar abaixo de {fmt(maq.s2 * (1 - self.stop))}" if self.stop is not None else ""
        return f"Banca toda comprada (preço médio entre {fmt(maq.s2)} e {fmt(maq.s1)}). Vende tudo em {fmt(maq.s1)}{stop}."
