"""
Laboratório do Radar Cripto: a pessoa monta as PRÓPRIAS regras e vê como elas teriam se saído no passado.

Mesmas regras honestas do backtest do terraço (backtest.simular): o sinal sai no fechamento da vela e a ordem
entra na abertura da seguinte; stop e alvo pela máxima/mínima (se os dois cabem na mesma vela, conta o stop);
0,1% de taxa em cada lado + 0,02% de deslize. Só compra (mercado à vista), banca inteira em cada operação.

Uma regra (JSON):
  {"moeda": "BTC", "tf": "1d", "anos": 0 (0 = desde o início),
   "entrada": [condição, ...]   todas precisam valer (E),
   "saida":   [condição, ...]   basta uma valer (OU),
   "stop": 8, "alvo": 0, "max_velas": 0}            em %, 0 = desligado

Condições: veja CATALOGO (cada uma tem "tipo" e os parâmetros).
"""
from __future__ import annotations

import json
import math
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import mercado
from backtest import simular
from estrategias import Estrategia, Vela, cruzou_abaixo, cruzou_acima, desvio, ema, macd, maxima_anterior, minima_anterior, rsi, sma

TEMPOS_LAB = {"4h": ("4 horas", 4 / 24), "1d": ("Diário", 1), "1w": ("Semanal", 7)}
DESDE_2017 = 3400

CATALOGO = {
    "preco_media": {"nome": "Preço acima/abaixo de uma média", "padrao": {"lado": "acima", "media": "ema", "n": 200}},
    "cruz_medias": {"nome": "Média curta cruza a longa", "padrao": {"lado": "acima", "media": "ema", "curta": 20, "longa": 50}},
    "rsi": {"nome": "RSI acima/abaixo de um valor", "padrao": {"lado": "abaixo", "n": 14, "valor": 30}},
    "rsi_cruza": {"nome": "RSI cruza um valor", "padrao": {"lado": "acima", "n": 14, "valor": 30}},
    "rompe_max": {"nome": "Fecha acima da máxima das últimas N velas", "padrao": {"n": 20}},
    "perde_min": {"nome": "Fecha abaixo da mínima das últimas N velas", "padrao": {"n": 20}},
    "variacao": {"nome": "Caiu ou subiu X% em N velas", "padrao": {"lado": "caiu", "pct": 10, "n": 5}},
    "macd_cruza": {"nome": "MACD cruza a linha de sinal", "padrao": {"lado": "acima"}},
    "bollinger": {"nome": "Fecha fora da banda de Bollinger (20, 2)", "padrao": {"lado": "abaixo"}},
    "velas_seguidas": {"nome": "N velas seguidas da mesma cor", "padrao": {"cor": "vermelha", "n": 3}},
}


def _int(v, lo, hi, padrao):
    try:
        return max(lo, min(hi, int(float(v))))
    except (TypeError, ValueError):
        return padrao


def _num(v, lo, hi, padrao):
    try:
        x = float(v)
        return max(lo, min(hi, x)) if math.isfinite(x) else padrao
    except (TypeError, ValueError):
        return padrao


def limpar_condicao(c: dict) -> dict | None:
    t = c.get("tipo")
    if t not in CATALOGO:
        return None
    p = {**CATALOGO[t]["padrao"], **{k: v for k, v in c.items() if k != "tipo"}}
    out = {"tipo": t}
    if "lado" in p:
        out["lado"] = p["lado"] if p["lado"] in ("acima", "abaixo", "caiu", "subiu") else CATALOGO[t]["padrao"]["lado"]
    if "media" in p:
        out["media"] = "sma" if p["media"] == "sma" else "ema"
    for k, lo, hi in (("n", 2, 400), ("curta", 2, 300), ("longa", 3, 400)):
        if k in p:
            out[k] = _int(p[k], lo, hi, CATALOGO[t]["padrao"][k])
    if "valor" in p:
        out["valor"] = _num(p["valor"], 1, 99, 30)
    if "pct" in p:
        out["pct"] = _num(p["pct"], .5, 90, 10)
    if "cor" in p:
        out["cor"] = "verde" if p["cor"] == "verde" else "vermelha"
    if t == "cruz_medias" and out["curta"] >= out["longa"]:
        out["curta"], out["longa"] = min(out["curta"], out["longa"] - 1), max(out["longa"], out["curta"] + 1)
    if t == "velas_seguidas":
        out["n"] = min(out["n"], 10)
    return out


def limpar_regra(r: dict) -> dict:
    ent = [x for x in (limpar_condicao(c) for c in (r.get("entrada") or [])[:4]) if x]
    sai = [x for x in (limpar_condicao(c) for c in (r.get("saida") or [])[:3]) if x]
    return {"moeda": "".join(ch for ch in str(r.get("moeda", "BTC")).upper() if ch.isalnum())[:12] or "BTC",
            "tf": r.get("tf") if r.get("tf") in TEMPOS_LAB else "1d", "anos": _int(r.get("anos"), 0, 10, 0),
            "entrada": ent, "saida": sai, "stop": _num(r.get("stop"), 0, 90, 0), "alvo": _num(r.get("alvo"), 0, 500, 0),
            "max_velas": _int(r.get("max_velas"), 0, 1000, 0), "nome": str(r.get("nome", ""))[:60]}


def descrever_condicao(c: dict) -> str:
    t = c["tipo"]
    m = lambda: "média exponencial" if c.get("media") == "ema" else "média simples"
    return {
        "preco_media": lambda: f"preço {c['lado']} da {m()} de {c['n']}",
        "cruz_medias": lambda: f"{m()} de {c['curta']} cruza para {c['lado']} da de {c['longa']}",
        "rsi": lambda: f"RSI({c['n']}) {c['lado']} de {c['valor']:g}",
        "rsi_cruza": lambda: f"RSI({c['n']}) cruza para {c['lado']} de {c['valor']:g}",
        "rompe_max": lambda: f"fecha acima da máxima das últimas {c['n']} velas",
        "perde_min": lambda: f"fecha abaixo da mínima das últimas {c['n']} velas",
        "variacao": lambda: f"{c['lado']} {c['pct']:g}% ou mais em {c['n']} velas",
        "macd_cruza": lambda: f"MACD cruza para {c['lado']} da linha de sinal",
        "bollinger": lambda: f"fecha {c['lado']} da banda de Bollinger",
        "velas_seguidas": lambda: f"{c['n']} velas {c['cor']}s seguidas",
    }[t]()


def descrever_regra(r: dict) -> str:
    e = " E ".join(descrever_condicao(c) for c in r["entrada"]) or "(sem condição de entrada)"
    partes = [descrever_condicao(c) for c in r["saida"]]
    if r["stop"]:
        partes.append(f"stop de {r['stop']:g}%")
    if r["alvo"]:
        partes.append(f"alvo de {r['alvo']:g}%")
    if r["max_velas"]:
        partes.append(f"no máximo {r['max_velas']} velas")
    return f"Compra quando {e}. Vende quando " + (" OU ".join(partes) if partes else "o período acabar") + "."


class RegraLivre(Estrategia):
    nome = "laboratório"

    def __init__(self, r: dict):
        super().__init__(r["moeda"] + "USDT", r["tf"], r["stop"] / 100, r["alvo"] / 100, r["max_velas"], filtro_tendencia=None)
        self.r = r
        maior = 30
        for c in r["entrada"] + r["saida"]:
            # mesmo aquecimento das estratégias do terraço (média simples: n + 2; o resto: n + 5), para os resultados baterem
            extra = 2 if c.get("media") == "sma" else 5
            maior = max(maior, c.get("n", 0) + extra, c.get("longa", 0) + extra, 40 if c["tipo"] == "macd_cruza" else 0)
        self.aquecimento = maior

    def preparar(self, velas: list[Vela]) -> dict:
        c = [v.c for v in velas]
        h = [v.h for v in velas]
        lo = [v.l for v in velas]
        o = [v.o for v in velas]
        ind: dict = {"c": c, "o": o}
        media = lambda tipo, n: (ema if tipo == "ema" else sma)(c, n)
        for k, cond in enumerate(self.r["entrada"] + self.r["saida"]):
            t, chave = cond["tipo"], f"x{k}"
            if t == "preco_media":
                ind[chave] = media(cond["media"], cond["n"])
            elif t == "cruz_medias":
                ind[chave] = (media(cond["media"], cond["curta"]), media(cond["media"], cond["longa"]))
            elif t in ("rsi", "rsi_cruza"):
                ind[chave] = rsi(c, cond["n"])
            elif t == "rompe_max":
                ind[chave] = maxima_anterior(h, cond["n"])
            elif t == "perde_min":
                ind[chave] = minima_anterior(lo, cond["n"])
            elif t == "macd_cruza":
                linha, sinal, _ = macd(c)
                ind[chave] = (linha, sinal)
            elif t == "bollinger":
                m, d = sma(c, 20), desvio(c, 20)
                ind[chave] = ([a + 2 * b if a is not None else None for a, b in zip(m, d)], [a - 2 * b if a is not None else None for a, b in zip(m, d)])
            cond["_k"] = chave
        return ind

    @staticmethod
    def vale(cond: dict, ind: dict, i: int) -> bool:
        t, c, x = cond["tipo"], ind["c"], ind.get(cond.get("_k"))
        if t == "preco_media":
            return x[i] is not None and (c[i] > x[i] if cond["lado"] == "acima" else c[i] < x[i])
        if t == "cruz_medias":
            return (cruzou_acima if cond["lado"] == "acima" else cruzou_abaixo)(x[0], x[1], i)
        if t == "rsi":
            return x[i] is not None and (x[i] > cond["valor"] if cond["lado"] == "acima" else x[i] < cond["valor"])
        if t == "rsi_cruza":
            linha = [cond["valor"]] * len(c)
            return (cruzou_acima if cond["lado"] == "acima" else cruzou_abaixo)(x, linha, i)
        if t == "rompe_max":
            return x[i] is not None and c[i] > x[i]
        if t == "perde_min":
            return x[i] is not None and c[i] < x[i]
        if t == "variacao":
            n = cond["n"]
            if i < n:
                return False
            v = c[i] / c[i - n] - 1
            return v <= -cond["pct"] / 100 if cond["lado"] == "caiu" else v >= cond["pct"] / 100
        if t == "macd_cruza":
            return (cruzou_acima if cond["lado"] == "acima" else cruzou_abaixo)(x[0], x[1], i)
        if t == "bollinger":
            sup, inf = x
            return sup[i] is not None and (c[i] > sup[i] if cond["lado"] == "acima" else c[i] < inf[i])
        if t == "velas_seguidas":
            n, o = cond["n"], ind["o"]
            if i < n - 1:
                return False
            return all((c[j] > o[j]) if cond["cor"] == "verde" else (c[j] < o[j]) for j in range(i - n + 1, i + 1))
        return False

    def entrar(self, ind, i):
        return bool(self.r["entrada"]) and all(self.vale(c, ind, i) for c in self.r["entrada"])

    def sair(self, ind, i):
        return any(self.vale(c, ind, i) for c in self.r["saida"])


def _data(t: int) -> str:
    return datetime.fromtimestamp(t / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


# As estratégias clássicas que os robôs do terraço rodaram, escritas como regras do laboratório.
# (Vega, Atlas, Lyra e Sírius usam coisas que o laboratório não tem: tamanho pela volatilidade, compra em duas
#  metades nos suportes, carteira e votação. Eles continuam só no terraço.)
EMA200 = {"tipo": "preco_media", "lado": "acima", "media": "ema", "n": 200}
CLASSICAS = [
    {"id": "cl-orion", "curto": "Órion", "nome": "Clássica · Órion (tendência no diário)", "moeda": "BTC", "tf": "1d",
     "entrada": [{"tipo": "preco_media", "lado": "acima", "media": "sma", "n": 200}],
     "saida": [{"tipo": "preco_media", "lado": "abaixo", "media": "sma", "n": 200}], "stop": 0, "alvo": 0, "max_velas": 0},
    {"id": "cl-medias", "curto": "Médias 9 × 21", "nome": "Clássica · Cruzamento de médias 9 × 21", "moeda": "BTC", "tf": "4h",
     "entrada": [{"tipo": "cruz_medias", "lado": "acima", "media": "ema", "curta": 9, "longa": 21}, EMA200],
     "saida": [{"tipo": "cruz_medias", "lado": "abaixo", "media": "ema", "curta": 9, "longa": 21}], "stop": 3, "alvo": 6, "max_velas": 60},
    {"id": "cl-bollinger", "curto": "Bollinger", "nome": "Clássica · Bandas de Bollinger", "moeda": "ETH", "tf": "4h",
     "entrada": [{"tipo": "bollinger", "lado": "abaixo"}, EMA200],
     "saida": [{"tipo": "preco_media", "lado": "acima", "media": "sma", "n": 20}], "stop": 3, "alvo": 5, "max_velas": 60},
    {"id": "cl-canal", "curto": "Canal 20 / 10", "nome": "Clássica · Rompimento de canal", "moeda": "BTC", "tf": "4h",
     "entrada": [{"tipo": "rompe_max", "n": 20}, EMA200], "saida": [{"tipo": "perde_min", "n": 10}], "stop": 4, "alvo": 8, "max_velas": 60},
    {"id": "cl-rsi", "curto": "RSI 30 / 55", "nome": "Clássica · Reversão por RSI", "moeda": "ETH", "tf": "4h",
     "entrada": [{"tipo": "rsi_cruza", "lado": "acima", "n": 14, "valor": 30}, EMA200],
     "saida": [{"tipo": "rsi", "lado": "acima", "n": 14, "valor": 55}], "stop": 3, "alvo": 5, "max_velas": 60},
    {"id": "cl-macd", "curto": "MACD", "nome": "Clássica · Momento MACD", "moeda": "ETH", "tf": "4h",
     "entrada": [{"tipo": "macd_cruza", "lado": "acima"}, EMA200],
     "saida": [{"tipo": "macd_cruza", "lado": "abaixo"}], "stop": 3, "alvo": 6, "max_velas": 60},
]


class Laboratorio:
    def __init__(self, pasta: Path):
        self.arq = pasta / "radar_lab.json"
        self.cache: dict[tuple[str, str], tuple[float, list[Vela]]] = {}
        self.trava = threading.Lock()
        self.garantir_classicas()

    def garantir_classicas(self):
        """Na primeira vez, as clássicas entram nas regras salvas (depois a pessoa pode apagar; não voltam sozinhas)."""
        try:
            dados = json.loads(self.arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            dados = {"regras": []}
        if dados.get("classicas_ok"):
            return
        ids = {r.get("id") for r in dados.get("regras", [])}
        for c in CLASSICAS:
            if c["id"] not in ids:
                r = limpar_regra(c)
                r.update(id=c["id"], nome=c["nome"], classica=True, curto=c["curto"])
                dados.setdefault("regras", []).append(r)
        dados["classicas_ok"] = True
        try:
            self.arq.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def velas(self, moeda: str, tf: str) -> list[Vela]:
        c = self.cache.get((moeda, tf))
        if c and time.time() - c[0] < 3600:
            return c[1]
        v = mercado.historico(moeda + "USDT", tf, DESDE_2017)
        if len(v) < 60:
            raise ValueError(f"pouco histórico de {moeda} na Binance")
        self.cache[(moeda, tf)] = (time.time(), v)
        return v

    def testar(self, regra: dict, detalhes: bool = True) -> dict:
        r = limpar_regra(regra)
        if not r["entrada"]:
            raise ValueError("Escolha pelo menos uma condição de entrada.")
        if not (r["saida"] or r["stop"] or r["alvo"] or r["max_velas"]):
            raise ValueError("Escolha como sair: uma condição, stop, alvo ou um número máximo de velas.")
        todas = self.velas(r["moeda"], r["tf"])
        est = RegraLivre(r)
        if r["anos"]:
            por_ano = 365 / TEMPOS_LAB[r["tf"]][1]
            corte = max(0, len(todas) - int(r["anos"] * por_ano) - est.aquecimento_total)
            velas = todas[corte:]
        else:
            velas = todas
        res = simular(est, velas)
        ini = est.aquecimento_total
        anos = max((velas[-1].t - velas[ini].t) / (365.25 * 86_400_000), 1e-9)
        total = res.acumulado
        cagr = (1 + total) ** (1 / anos) - 1 if total > -1 else -1
        bh = res.comprar_e_segurar
        # queda máxima de comprar e segurar no mesmo período
        topo, pior_bh = 0.0, 0.0
        for v in velas[ini:]:
            topo = max(topo, v.c); pior_bh = min(pior_bh, v.c / topo - 1)
        saida = {
            "regra": r, "texto": descrever_regra(r), "de": _data(velas[ini].t), "ate": _data(velas[-1].t), "anos": round(anos, 1),
            "operacoes": res.n, "acerto": res.acerto, "total": total, "cagr": cagr, "media": res.media,
            "fator_lucro": None if res.fator_lucro == float("inf") else res.fator_lucro, "pior_queda": res.pior_queda,
            "posicionado": res.velas_posicionado / max(1, res.total_velas - ini), "motivos": res.motivos,
            "comprar_e_segurar": bh, "pior_queda_bh": pior_bh,
            "melhor": max(res.operacoes) if res.operacoes else 0, "pior": min(res.operacoes) if res.operacoes else 0,
        }
        if not detalhes:
            return saida
        # operações com datas (refaz a simulação marcando entradas e saídas pela curva de capital)
        marc = res.marcacao
        passo = max(1, len(marc) // 600)
        bh0 = velas[ini].o
        saida["curva"] = [[marc[k][0], round(marc[k][1], 5), round(velas[ini + k].c / bh0, 5)] for k in range(0, len(marc), passo)]
        if marc and saida["curva"][-1][0] != marc[-1][0]:
            saida["curva"].append([marc[-1][0], round(marc[-1][1], 5), round(velas[-1].c / bh0, 5)])
        saida["trades"] = self._trades(est, velas)
        anos_r: dict[str, list] = {}
        for t in saida["trades"]:
            anos_r.setdefault(t["saida"][:4], []).append(t["resultado"])
        saida["por_ano"] = [{"ano": a, "operacoes": len(l), "resultado": math.prod(1 + x for x in l) - 1,
                             "acerto": sum(x > 0 for x in l) / len(l)} for a, l in sorted(anos_r.items())]
        return saida

    @staticmethod
    def _trades(est: RegraLivre, velas: list[Vela]) -> list[dict]:
        """Lista das operações (mesma lógica do backtest.simular, só que guardando datas e preços)."""
        from backtest import DESLIZE, TAXA
        ind = est.indicadores(velas)
        out, entrada, entrou, pend = [], None, 0, None

        def fechar(i, preco, motivo):
            nonlocal entrada
            r = (preco * (1 - DESLIZE) * (1 - TAXA)) / (entrada * (1 + DESLIZE) / (1 - TAXA)) - 1
            out.append({"entrada": _data(velas[entrou].t), "saida": _data(velas[i].t), "preco_entrada": entrada, "preco_saida": preco,
                        "resultado": r, "motivo": motivo, "velas": i - entrou})
            entrada = None
        for i in range(est.aquecimento_total, len(velas)):
            v = velas[i]
            if pend == "entrar" and entrada is None:
                entrada, entrou = v.o, i
            elif pend == "sair" and entrada is not None:
                fechar(i, v.o, "sinal")
            pend = None
            if entrada is not None:
                stop = entrada * (1 - est.stop) if est.stop else None
                alvo = entrada * (1 + est.alvo) if est.alvo else None
                if stop is not None and v.l <= stop:
                    fechar(i, min(stop, v.o), "stop")
                elif alvo is not None and v.h >= alvo:
                    fechar(i, max(alvo, v.o), "alvo")
                elif est.max_velas and i - entrou >= est.max_velas:
                    fechar(i, v.c, "tempo")
                elif est.sair(ind, i):
                    pend = "sair"
            elif est.pode_entrar(ind, i) and i + 1 < len(velas):
                pend = "entrar"
        if entrada is not None:
            fechar(len(velas) - 1, velas[-1].c, "fim")
        return out

    def comparar(self, regra: dict, moedas: list[str]) -> list[dict]:
        out = []
        for m in moedas:
            try:
                r = self.testar({**regra, "moeda": m}, detalhes=False)
                out.append({k: r[k] for k in ("operacoes", "acerto", "total", "cagr", "pior_queda", "comprar_e_segurar", "pior_queda_bh", "de")} | {"moeda": m})
            except Exception as e:
                out.append({"moeda": m, "erro": str(e)[:80]})
        return out

    # ---------- regras salvas ----------
    def salvas(self) -> list[dict]:
        try:
            return json.loads(self.arq.read_text(encoding="utf-8")).get("regras", [])
        except (OSError, ValueError):
            return []

    def salvar(self, regra: dict) -> list[dict]:
        r = limpar_regra(regra)
        r["nome"] = r["nome"] or descrever_regra(r)[:60]
        with self.trava:
            antiga = next((x for x in self.salvas() if x.get("id") == regra.get("id")), None)
            if antiga and antiga.get("alerta"):
                r["alerta"] = antiga["alerta"]
            if antiga and antiga.get("classica"):
                r["classica"] = True
                r["curto"] = antiga.get("curto", "")
            lista = [x for x in self.salvas() if x.get("id") != regra.get("id")]
            r["id"] = regra.get("id") or uuid.uuid4().hex[:8]
            lista.insert(0, r)
            self.arq.write_text(json.dumps({"regras": lista[:50], "classicas_ok": True}, ensure_ascii=False, indent=1), encoding="utf-8")
        return lista

    def definir_alerta(self, rid: str, ligado: bool, todas: bool) -> list[dict]:
        with self.trava:
            lista = self.salvas()
            for x in lista:
                if x.get("id") == rid:
                    x["alerta"] = {"ligado": bool(ligado), "todas": bool(todas)}
            self.arq.write_text(json.dumps({"regras": lista, "classicas_ok": True}, ensure_ascii=False, indent=1), encoding="utf-8")
        return lista

    # ---------- a regra agora (para os alertas) ----------
    def velas_recentes(self, moeda: str, tf: str) -> list[Vela]:
        chave = ("rec", moeda, tf)
        c = self.cache.get(chave)
        if c and time.time() - c[0] < 240:
            return c[1]
        v = mercado.velas_recentes(moeda + "USDT", tf, 700)
        self.cache[chave] = (time.time(), v)
        return v

    def situacao(self, regra: dict, moeda: str) -> dict:
        """Como a regra está AGORA nesta moeda, usando só velas fechadas:
        'sinal_compra' (a última vela fechada deu sinal: a compra seria na abertura da próxima),
        'comprado' (está numa operação simulada), 'sinal_venda', 'saiu' (stop/alvo/tempo bateu na última vela) ou 'fora'."""
        r = limpar_regra({**regra, "moeda": moeda})
        est = RegraLivre(r)
        velas = self.velas_recentes(moeda, r["tf"])
        if len(velas) <= est.aquecimento_total + 2:
            return {"moeda": moeda, "estado": "sem_dados"}
        from backtest import DESLIZE, TAXA
        ind = est.indicadores(velas)
        entrada, entrou, pend, ultima_saida = None, 0, None, None
        n = len(velas)
        for i in range(est.aquecimento_total, n):
            v = velas[i]
            if pend == "entrar" and entrada is None:
                entrada, entrou = v.o, i
            elif pend == "sair" and entrada is not None:
                entrada = None
            pend = None
            if entrada is not None:
                stop = entrada * (1 - est.stop) if est.stop else None
                alvo = entrada * (1 + est.alvo) if est.alvo else None
                saiu = None
                if stop is not None and v.l <= stop:
                    saiu = (min(stop, v.o), "stop")
                elif alvo is not None and v.h >= alvo:
                    saiu = (max(alvo, v.o), "alvo")
                elif est.max_velas and i - entrou >= est.max_velas:
                    saiu = (v.c, "tempo")
                if saiu:
                    res = (saiu[0] * (1 - DESLIZE) * (1 - TAXA)) / (entrada * (1 + DESLIZE) / (1 - TAXA)) - 1
                    ultima_saida = {"i": i, "preco": saiu[0], "motivo": saiu[1], "resultado": res, "entrada": entrada, "desde": _data(velas[entrou].t)}
                    entrada = None
                elif est.sair(ind, i):
                    pend = "sair"
            elif est.pode_entrar(ind, i):
                pend = "entrar"
        ult = velas[-1]
        base = {"moeda": moeda, "vela": ult.t, "data": _data(ult.t), "fechamento": ult.c}
        if ultima_saida and ultima_saida["i"] == n - 1:
            return {**base, "estado": "saiu", **{k: v for k, v in ultima_saida.items() if k != "i"}}
        if pend == "entrar":
            return {**base, "estado": "sinal_compra"}
        if entrada is not None:
            res = (ult.c * (1 - DESLIZE) * (1 - TAXA)) / (entrada * (1 + DESLIZE) / (1 - TAXA)) - 1
            return {**base, "estado": "sinal_venda" if pend == "sair" else "comprado", "entrada": entrada, "desde": _data(velas[entrou].t), "resultado": res}
        return {**base, "estado": "fora"}

    def apagar(self, rid: str) -> list[dict]:
        with self.trava:
            lista = [x for x in self.salvas() if x.get("id") != rid]
            self.arq.write_text(json.dumps({"regras": lista, "classicas_ok": True}, ensure_ascii=False, indent=1), encoding="utf-8")
        return lista


EXEMPLOS = [
    {"nome": "Seguir a tendência (média de 200)", "tf": "1d", "entrada": [{"tipo": "preco_media", "lado": "acima", "media": "ema", "n": 200}],
     "saida": [{"tipo": "preco_media", "lado": "abaixo", "media": "ema", "n": 200}], "stop": 0, "alvo": 0, "max_velas": 0},
    {"nome": "Comprar o RSI baixo", "tf": "1d", "entrada": [{"tipo": "rsi_cruza", "lado": "acima", "n": 14, "valor": 30}],
     "saida": [{"tipo": "rsi", "lado": "acima", "n": 14, "valor": 70}], "stop": 12, "alvo": 0, "max_velas": 0},
    {"nome": "Rompimento de 20 velas", "tf": "1d", "entrada": [{"tipo": "rompe_max", "n": 20}],
     "saida": [{"tipo": "perde_min", "n": 10}], "stop": 0, "alvo": 0, "max_velas": 0},
    {"nome": "Cruzamento de médias 20 × 50", "tf": "1d", "entrada": [{"tipo": "cruz_medias", "lado": "acima", "media": "ema", "curta": 20, "longa": 50}],
     "saida": [{"tipo": "cruz_medias", "lado": "abaixo", "media": "ema", "curta": 20, "longa": 50}], "stop": 0, "alvo": 0, "max_velas": 0},
    {"nome": "Comprar depois de queda forte", "tf": "1d", "entrada": [{"tipo": "variacao", "lado": "caiu", "pct": 15, "n": 5}],
     "saida": [], "stop": 10, "alvo": 15, "max_velas": 20},
]


if __name__ == "__main__":
    lab = Laboratorio(Path("."))
    for ex in EXEMPLOS:
        r = lab.testar({**ex, "moeda": "BTC"}, detalhes=True)
        p = lambda x: f"{x * 100:+.1f}%".replace(".", ",")
        print(f"{ex['nome']:<40} {r['operacoes']:>4} op · acerto {r['acerto'] * 100:.0f}% · total {p(r['total'])} · "
              f"queda {p(r['pior_queda'])} · segurar {p(r['comprar_e_segurar'])} · {r['de']}→{r['ate']} · anos {len(r['por_ano'])}")
