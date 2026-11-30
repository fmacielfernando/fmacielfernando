"""
Backtest: como cada estratégia teria se saído no passado, já descontando taxas.

  python backend/backtest.py               # 1200 dias, todos os robôs
  python backend/backtest.py --dias 30 --robo orion

Regras da simulação (pensadas para NÃO enganar a favor):
  - o sinal é calculado no fechamento de uma vela e a ordem entra na ABERTURA da seguinte;
  - stop e alvo são checados pela máxima/mínima de cada vela; se os dois cabem na mesma vela,
    conta o stop (o pior caso);
  - taxa de 0,1% na compra e na venda (taxa padrão da Binance) + 0,02% de deslize em cada ordem.

Resultado passado não garante resultado futuro. Use isto para descartar ideias ruins,
não para "provar" que uma estratégia vai dar dinheiro.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field

from estrategias import ESTRATEGIAS_4H, Estrategia, Vela

TAXA = 0.001
DESLIZE = 0.0002


@dataclass
class Resultado:
    operacoes: list[float] = field(default_factory=list)   # retorno líquido de cada operação (fração)
    motivos: dict = field(default_factory=dict)
    curva: list[float] = field(default_factory=list)       # capital ao fim de cada operação (começa em 1)
    velas_posicionado: int = 0
    total_velas: int = 0
    comprar_e_segurar: float = 0.0
    marcacao: list = field(default_factory=list)          # (horário, valor da banca no fechamento de cada vela)

    @property
    def n(self): return len(self.operacoes)
    @property
    def acerto(self): return sum(r > 0 for r in self.operacoes) / self.n if self.n else 0.0
    @property
    def acumulado(self): return (self.curva[-1] - 1) if self.curva else 0.0
    @property
    def media(self): return sum(self.operacoes) / self.n if self.n else 0.0

    @property
    def pior_queda(self):
        topo, pior = 1.0, 0.0
        for v in [1.0] + self.curva:
            topo = max(topo, v)
            pior = min(pior, v / topo - 1)
        return pior

    @property
    def fator_lucro(self):
        g = sum(r for r in self.operacoes if r > 0)
        p = -sum(r for r in self.operacoes if r < 0)
        return g / p if p else float("inf") if g else 0.0


def simular(est: Estrategia, velas: list[Vela], taxa: float = TAXA, deslize: float = DESLIZE) -> Resultado:
    ind = est.indicadores(velas)
    res = Resultado(total_velas=len(velas))
    inicio = est.aquecimento_total
    if len(velas) <= inicio + 1:
        return res
    res.comprar_e_segurar = velas[-1].c / velas[inicio].o - 1
    capital = 1.0
    entrada = None      # preço de entrada
    entrou_em = 0
    pendente = None     # "entrar" / "sair" decidido no fechamento, executado na próxima abertura

    def fechar(preco_saida: float, motivo: str):
        nonlocal capital, entrada
        r = (preco_saida * (1 - deslize) * (1 - taxa)) / (entrada * (1 + deslize) / (1 - taxa)) - 1
        res.operacoes.append(r)
        res.motivos[motivo] = res.motivos.get(motivo, 0) + 1
        capital *= 1 + r
        res.curva.append(capital)
        entrada = None

    for i in range(inicio, len(velas)):
        v = velas[i]
        if pendente == "entrar" and entrada is None:
            entrada, entrou_em = v.o, i
        elif pendente == "sair" and entrada is not None:
            fechar(v.o, "sinal")
        pendente = None

        if entrada is not None:
            res.velas_posicionado += 1
            stop = entrada * (1 - est.stop) if est.stop else None      # estratégias de tendência não têm stop/alvo fixos
            alvo = entrada * (1 + est.alvo) if est.alvo else None
            if stop is not None and v.l <= stop:
                fechar(min(stop, v.o), "stop")          # abriu abaixo do stop: sai na abertura
            elif alvo is not None and v.h >= alvo:
                fechar(max(alvo, v.o), "alvo")
            elif est.max_velas and i - entrou_em >= est.max_velas:
                fechar(v.c, "tempo")
            elif est.sair(ind, i):
                pendente = "sair"
        elif est.pode_entrar(ind, i) and i + 1 < len(velas):
            pendente = "entrar"
        valor = capital
        if entrada is not None:
            valor = capital * (v.c * (1 - deslize) * (1 - taxa)) / (entrada * (1 + deslize) / (1 - taxa))
        res.marcacao.append((v.t, valor))

    if entrada is not None:  # posição aberta no fim do período: fecha no último preço
        fechar(velas[-1].c, "fim")
    return res


def pct(x: float) -> str:
    return f"{x * 100:+.2f}%".replace(".", ",")


def main():
    import mercado

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dias", type=int, default=1200)
    ap.add_argument("--robo", help="só um robô (ex.: orion)")
    ap.add_argument("--antigas", action="store_true", help="testa as estratégias de 4h da primeira versão")
    args = ap.parse_args()

    print(f"\nBacktest dos últimos {args.dias} dias · taxa de 0,1% por ordem + 0,02% de deslize\n")
    cab = f"{'Robô':<8} {'Estratégia':<50} {'Ops':>4} {'Acerto':>7} {'Média/op':>9} {'Acumulado':>10} {'Sem taxas':>10} {'Pior queda':>11} {'Segurar':>9}"
    print(cab)
    print("-" * len(cab))
    cache: dict = {}
    from robos import ROBOS_ESTRATEGIA
    lista = ESTRATEGIAS_4H if args.antigas else ROBOS_ESTRATEGIA
    for rid, cfg in lista.items():
        if args.robo and rid != args.robo:
            continue
        est: Estrategia = cfg["estrategia"]
        if getattr(est, "multi_vela", False):
            print(f"{rid:<8} {est.resumo()[:50]:<50}  → teste com: python backend/suporte_resistencia.py")
            continue
        chave = (est.simbolo, est.intervalo)
        if chave not in cache:
            cache[chave] = mercado.historico(est.simbolo, est.intervalo, args.dias)
        r = simular(est, cache[chave])
        bruto = simular(est, cache[chave], taxa=0, deslize=0)
        print(f"{rid:<8} {est.resumo()[:50]:<50} {r.n:>4} {r.acerto:>7.0%} {pct(r.media):>9} {pct(r.acumulado):>10} {pct(bruto.acumulado):>10} {pct(r.pior_queda):>11} {pct(r.comprar_e_segurar):>9}")
    print("\nAcumulado: aplicando todo o capital do robô em cada operação, em sequência.")
    print("Sem taxas: o mesmo, se não houvesse taxa nem deslize (mostra quanto as taxas custam).")
    print("Segurar: quanto teria rendido só comprar no início e vender no fim do período.")
    print("Resultado passado não garante resultado futuro.\n")


if __name__ == "__main__":
    main()
