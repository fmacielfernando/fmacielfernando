"""
Estratégias dos robôs (só compra: no mercado à vista não dá para vender a descoberto).

Cada estratégia olha apenas velas FECHADAS e responde duas perguntas:
  entrar(ind, i) -> compra agora?          (quando está sem posição)
  sair(ind, i)   -> vende agora?           (quando está posicionado)
Além do sinal de saída, toda posição tem stop, alvo e tempo máximo.

Para criar a sua: copie uma classe, mude as regras e coloque o robô em robos.py.
Teste sempre antes no backtest:  python backend/backtest.py --dias 90
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Vela:
    t: int        # abertura, em ms
    o: float
    h: float
    l: float
    c: float
    v: float


Serie = List[Optional[float]]


# ---------------- indicadores ----------------
def sma(v: list[float], n: int) -> Serie:
    out: Serie = [None] * len(v)
    soma = 0.0
    for i, x in enumerate(v):
        soma += x
        if i >= n:
            soma -= v[i - n]
        if i >= n - 1:
            out[i] = soma / n
    return out


def ema(v: list[Optional[float]], n: int) -> Serie:
    """Média móvel exponencial; ignora o começo com None (útil para encadear, como no MACD)."""
    out: Serie = [None] * len(v)
    k = 2 / (n + 1)
    janela: list[float] = []
    atual = None
    for i, x in enumerate(v):
        if x is None:
            continue
        if atual is None:
            janela.append(x)
            if len(janela) == n:
                atual = sum(janela) / n
                out[i] = atual
            continue
        atual = x * k + atual * (1 - k)
        out[i] = atual
    return out


def desvio(v: list[float], n: int) -> Serie:
    out: Serie = [None] * len(v)
    for i in range(n - 1, len(v)):
        jan = v[i - n + 1 : i + 1]
        m = sum(jan) / n
        out[i] = math.sqrt(sum((x - m) ** 2 for x in jan) / n)
    return out


def rsi(c: list[float], n: int = 14) -> Serie:
    """RSI de Wilder."""
    out: Serie = [None] * len(c)
    if len(c) <= n:
        return out
    ganhos = perdas = 0.0
    for i in range(1, n + 1):
        d = c[i] - c[i - 1]
        ganhos += max(d, 0)
        perdas += max(-d, 0)
    mg, mp = ganhos / n, perdas / n
    out[n] = 100.0 if mp == 0 else 100 - 100 / (1 + mg / mp)
    for i in range(n + 1, len(c)):
        d = c[i] - c[i - 1]
        mg = (mg * (n - 1) + max(d, 0)) / n
        mp = (mp * (n - 1) + max(-d, 0)) / n
        out[i] = 100.0 if mp == 0 else 100 - 100 / (1 + mg / mp)
    return out


def macd(c: list[float], rapida: int = 12, lenta: int = 26, sinal: int = 9):
    er, el = ema(c, rapida), ema(c, lenta)
    linha: Serie = [a - b if a is not None and b is not None else None for a, b in zip(er, el)]
    sig = ema(linha, sinal)
    hist: Serie = [a - b if a is not None and b is not None else None for a, b in zip(linha, sig)]
    return linha, sig, hist


def maxima_anterior(h: list[float], n: int) -> Serie:
    """Maior máxima das n velas ANTERIORES (não inclui a atual)."""
    return [max(h[i - n : i]) if i >= n else None for i in range(len(h))]


def minima_anterior(l: list[float], n: int) -> Serie:
    return [min(l[i - n : i]) if i >= n else None for i in range(len(l))]


def cruzou_acima(a: Serie, b: Serie, i: int) -> bool:
    return None not in (a[i], b[i], a[i - 1], b[i - 1]) and a[i - 1] <= b[i - 1] and a[i] > b[i]


def cruzou_abaixo(a: Serie, b: Serie, i: int) -> bool:
    return None not in (a[i], b[i], a[i - 1], b[i - 1]) and a[i - 1] >= b[i - 1] and a[i] < b[i]


# ---------------- estratégias ----------------
class Estrategia:
    nome = "base"
    descricao = ""
    aquecimento = 50          # velas necessárias antes do primeiro sinal

    def __init__(self, simbolo: str, intervalo: str, stop: float, alvo: float, max_velas: int,
                 filtro_tendencia: Optional[int] = 200):
        self.simbolo, self.intervalo = simbolo, intervalo
        self.stop, self.alvo, self.max_velas = stop, alvo, max_velas   # stop/alvo em fração (0.015 = 1,5%)
        # só compra com o preço acima da média exponencial deste período (None desliga o filtro)
        self.filtro_tendencia = filtro_tendencia

    def indicadores(self, velas: list[Vela]) -> dict:
        """Indicadores da estratégia + o filtro de tendência. É isto que o backtest e o robô ao vivo usam."""
        ind = self.preparar(velas)
        ind["_c"] = [x.c for x in velas]
        ind["_tend"] = ema(ind["_c"], self.filtro_tendencia) if self.filtro_tendencia else None
        return ind

    def pode_entrar(self, ind: dict, i: int) -> bool:
        t = ind["_tend"]
        if t is not None and (t[i] is None or ind["_c"][i] <= t[i]):
            return False
        return self.entrar(ind, i)

    @property
    def aquecimento_total(self) -> int:
        return max(self.aquecimento, (self.filtro_tendencia or 0) + 5)

    def preparar(self, velas: list[Vela]) -> dict:
        raise NotImplementedError

    def entrar(self, ind: dict, i: int) -> bool:
        raise NotImplementedError

    def sair(self, ind: dict, i: int) -> bool:
        return False

    def resumo(self) -> str:
        return f"{self.nome} · {self.simbolo} {self.intervalo}"

    def situacao(self, ind: dict, i: int, posicionado: bool) -> str:
        return ""

    def regras(self) -> str:
        p = lambda x: f"{x * 100:.1f}%".replace(".", ",")
        filtro = f" Só compra com o preço acima da média de {self.filtro_tendencia} velas." if self.filtro_tendencia else ""
        return f"{self.descricao}{filtro} Stop {p(self.stop)}, alvo {p(self.alvo)}, no máximo {self.max_velas} velas posicionado."


class CruzamentoMedias(Estrategia):
    nome = "Cruzamento de médias"
    descricao = "Compra quando a média rápida cruza acima da lenta; vende quando cruza abaixo."

    def __init__(self, *a, rapida=9, lenta=21, **k):
        super().__init__(*a, **k)
        self.rapida, self.lenta = rapida, lenta
        self.aquecimento = lenta + 5

    def preparar(self, velas):
        c = [x.c for x in velas]
        return {"r": ema(c, self.rapida), "l": ema(c, self.lenta)}

    def entrar(self, ind, i):
        return cruzou_acima(ind["r"], ind["l"], i)

    def sair(self, ind, i):
        return cruzou_abaixo(ind["r"], ind["l"], i)


class ReversaoRSI(Estrategia):
    nome = "Reversão por RSI"
    descricao = "Compra quando o RSI volta para cima de 30 (sobrevenda); vende quando passa de 55."

    def __init__(self, *a, periodo=14, entrada=30, saida=55, **k):
        super().__init__(*a, **k)
        self.periodo, self.nivel_entrada, self.nivel_saida = periodo, entrada, saida
        self.aquecimento = periodo * 4

    def preparar(self, velas):
        return {"rsi": rsi([x.c for x in velas], self.periodo)}

    def entrar(self, ind, i):
        r = ind["rsi"]
        return r[i - 1] is not None and r[i] is not None and r[i - 1] < self.nivel_entrada <= r[i]

    def sair(self, ind, i):
        return ind["rsi"][i] is not None and ind["rsi"][i] >= self.nivel_saida


class RompimentoCanal(Estrategia):
    nome = "Rompimento de canal"
    descricao = "Compra quando o preço fecha acima da máxima das últimas 20 velas; vende abaixo da mínima de 10."

    def __init__(self, *a, entrada=20, saida=10, **k):
        super().__init__(*a, **k)
        self.n_entrada, self.n_saida = entrada, saida
        self.aquecimento = entrada + 2

    def preparar(self, velas):
        h, l, c = [x.h for x in velas], [x.l for x in velas], [x.c for x in velas]
        return {"c": c, "max": maxima_anterior(h, self.n_entrada), "min": minima_anterior(l, self.n_saida)}

    def entrar(self, ind, i):
        return ind["max"][i] is not None and ind["c"][i] > ind["max"][i]

    def sair(self, ind, i):
        return ind["min"][i] is not None and ind["c"][i] < ind["min"][i]


class BandasBollinger(Estrategia):
    nome = "Bandas de Bollinger"
    descricao = "Compra quando o preço fecha abaixo da banda inferior; vende quando volta à média."

    def __init__(self, *a, periodo=20, desvios=2.0, **k):
        super().__init__(*a, **k)
        self.periodo, self.desvios = periodo, desvios
        self.aquecimento = periodo + 2

    def preparar(self, velas):
        c = [x.c for x in velas]
        m, d = sma(c, self.periodo), desvio(c, self.periodo)
        inf = [a - self.desvios * b if a is not None else None for a, b in zip(m, d)]
        return {"c": c, "media": m, "inf": inf}

    def entrar(self, ind, i):
        return ind["inf"][i] is not None and ind["c"][i] < ind["inf"][i]

    def sair(self, ind, i):
        return ind["media"][i] is not None and ind["c"][i] >= ind["media"][i]


class MomentoMACD(Estrategia):
    nome = "Momento MACD"
    descricao = "Compra quando o MACD cruza acima da linha de sinal; vende no cruzamento contrário."
    aquecimento = 45

    def preparar(self, velas):
        linha, sig, _ = macd([x.c for x in velas])
        return {"macd": linha, "sinal": sig}

    def entrar(self, ind, i):
        return cruzou_acima(ind["macd"], ind["sinal"], i)

    def sair(self, ind, i):
        return cruzou_abaixo(ind["macd"], ind["sinal"], i)


# ---------------- tendência no diário (com filtro da bolsa americana) ----------------
_BOLSA: dict = {}


def filtro_bolsa_atual(indice: str):
    """Filtro 'índice acima da média de 200 dias' (Yahoo Finance), guardado por 6 horas."""
    import time as _t
    import mercado
    from tendencia import filtro_bolsa
    quando, f = _BOLSA.get(indice, (0.0, None))
    if f is None or _t.time() - quando > 6 * 3600:
        try:
            f = filtro_bolsa(mercado.bolsa_diaria(indice))
            _BOLSA[indice] = (_t.time(), f)
        except Exception:
            if f is None:
                raise
    return f


def _data(t_ms: int) -> str:
    from datetime import datetime, timezone
    return datetime.fromtimestamp(t_ms / 1000, timezone.utc).strftime("%Y-%m-%d")


class TendenciaDiaria(Estrategia):
    nome = "Tendência no diário"

    def __init__(self, simbolo: str, media: int = 200, bolsa: Optional[str] = None):
        super().__init__(simbolo, "1d", stop=None, alvo=None, max_velas=None, filtro_tendencia=None)
        self.media, self.bolsa = media, bolsa
        self.aquecimento = media + 2

    def preparar(self, velas):
        from tendencia import bolsa_ok_em
        c = [x.c for x in velas]
        ind = {"c": c, "mm": sma(c, self.media), "bolsa": None}
        if self.bolsa:
            f = filtro_bolsa_atual(self.bolsa)
            ind["bolsa"] = [bolsa_ok_em(f, _data(x.t)) for x in velas]
        return ind

    def _ok(self, ind, i):
        mm = ind["mm"][i]
        return mm is not None and ind["c"][i] > mm and (ind["bolsa"] is None or ind["bolsa"][i])

    def entrar(self, ind, i):
        return self._ok(ind, i)

    def sair(self, ind, i):
        return not self._ok(ind, i)

    def situacao(self, ind, i, posicionado):
        from suporte_resistencia import fmt
        c, mm = ind["c"][i], ind["mm"][i]
        if mm is None:
            return ""
        txt = f"Fechou em {fmt(c)}, {'acima' if c > mm else 'abaixo'} da média de {self.media} ({fmt(mm)})"
        if ind["bolsa"] is not None:
            txt += f"; {'Nasdaq' if self.bolsa == 'nasdaq' else 'S&P 500'} {'a favor' if ind['bolsa'][i] else 'contra'}"
        return txt + (". Comprado." if posicionado else ". Fora do mercado.")

    def resumo(self):
        extra = f" + {'Nasdaq' if self.bolsa == 'nasdaq' else 'S&P 500'}" if self.bolsa else ""
        return f"{self.nome} (média {self.media}){extra} · {self.simbolo}"

    def regras(self):
        b = {"nasdaq": "a Nasdaq", "sp500": "o S&P 500"}.get(self.bolsa)
        filtro = f" e {b} também acima da própria média de 200 dias" if b else ""
        return (f"Fica comprado com a banca toda enquanto o fechamento diário estiver acima da média de {self.media} dias{filtro}; "
                f"vende quando a condição deixa de valer. Sem stop fixo: a própria média faz o papel de saída.")


class Consenso(Estrategia):
    """O robô que 'segue todas': cada sinal de tendência é um voto; compra com 3 de 4, vende com menos de 3."""
    nome = "Consenso"

    def __init__(self, simbolo: str):
        super().__init__(simbolo, "1d", stop=None, alvo=None, max_velas=None, filtro_tendencia=None)
        self.aquecimento = 202

    def preparar(self, velas):
        from tendencia import bolsa_ok_em
        c = [x.c for x in velas]
        f = filtro_bolsa_atual("nasdaq")
        return {"c": c, "m50": sma(c, 50), "m100": sma(c, 100), "m200": sma(c, 200),
                "bolsa": [bolsa_ok_em(f, _data(x.t)) for x in velas]}

    def votos(self, ind, i) -> int:
        c = ind["c"][i]
        v = sum(1 for k in ("m50", "m100", "m200") if ind[k][i] is not None and c > ind[k][i])
        return v + (1 if ind["bolsa"][i] else 0)

    def entrar(self, ind, i):
        return self.votos(ind, i) >= 3

    def sair(self, ind, i):
        return self.votos(ind, i) < 3

    def situacao(self, ind, i, posicionado):
        return f"{self.votos(ind, i)} de 4 sinais a favor." + (" Comprado." if posicionado else " Fora do mercado.")

    def resumo(self):
        return f"{self.nome} de 4 sinais · {self.simbolo}"

    def regras(self):
        return ("Quatro votos: preço acima da média de 50, de 100 e de 200 dias, e Nasdaq acima da média de 200. "
                "Compra com a banca toda quando 3 ou mais concordam; vende quando caem para menos de 3.")


# ---------------- estratégias de 4h (primeira versão dos robôs) ----------------
# Mantidas como exemplos para o backtest. Os robôs agora são definidos em robos.py.
# Nos testes de 2 anos elas não mostraram lucro consistente (veja o README).
ESTRATEGIAS_4H = {
    "medias": dict(estrategia=CruzamentoMedias("BTCUSDT", "4h", stop=0.03, alvo=0.06, max_velas=60), valor=100),
    "bollinger": dict(estrategia=BandasBollinger("ETHUSDT", "4h", stop=0.03, alvo=0.05, max_velas=60), valor=100),
    "canal": dict(estrategia=RompimentoCanal("BTCUSDT", "4h", stop=0.04, alvo=0.08, max_velas=60), valor=100),
    "rsi": dict(estrategia=ReversaoRSI("ETHUSDT", "4h", stop=0.03, alvo=0.05, max_velas=60), valor=100),
    "macd": dict(estrategia=MomentoMACD("ETHUSDT", "4h", stop=0.03, alvo=0.06, max_velas=60), valor=100),
}
