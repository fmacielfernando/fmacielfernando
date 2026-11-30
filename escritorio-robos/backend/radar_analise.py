"""
Radar Cripto: análise descritiva das maiores criptomoedas (sem recomendação de compra ou venda).

Para cada moeda e tempo gráfico (diário, semanal, mensal):
  - níveis de suporte e resistência: topos e fundos "pivô" agrupados em zonas; força = número de toques;
  - linhas de tendência: a linha que liga os dois últimos fundos subindo (ou topos caindo) e que o preço respeitou;
  - padrões: triângulos, topo/fundo duplo, canais, lateralização, rompimentos e testes de nível;
  - médias móveis exponenciais (20, 50 e 200) e variações.
Tudo é descrito como fato ("o preço está testando o suporte"), nunca como indicação.

Uso direto:  python backend/radar_analise.py BTCUSDT 1d
"""
from __future__ import annotations

import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mercado
from estrategias import Vela, ema

MOEDAS_PADRAO = ["BTC", "ETH", "XRP", "BNB", "SOL", "DOGE", "TRX", "ADA", "LINK", "AVAX",
                 "SUI", "XLM", "TON", "BCH", "HBAR", "LTC", "DOT", "SHIB", "UNI", "NEAR"]
TEMPOS = {
    "1d": {"nome": "Diário", "k": 3, "velas": 400, "mostrar": 140, "validade": 15 * 60, "janela": 60, "lateral": 20},
    "1w": {"nome": "Semanal", "k": 2, "velas": 300, "mostrar": 110, "validade": 2 * 3600, "janela": 40, "lateral": 12},
    "1M": {"nome": "Mensal", "k": 2, "velas": 120, "mostrar": 72, "validade": 6 * 3600, "janela": 24, "lateral": 8},
}


# ---------------- contas ----------------
def atr(velas: list[Vela], n: int = 14) -> float:
    trs = [max(v.h - v.l, abs(v.h - velas[i - 1].c), abs(v.l - velas[i - 1].c)) for i, v in enumerate(velas) if i > 0]
    ult = trs[-n:] or [velas[-1].h - velas[-1].l]
    return sum(ult) / len(ult)


def pivos(velas: list[Vela], k: int) -> list[dict]:
    out = []
    for j in range(k, len(velas) - k):
        h, l = velas[j].h, velas[j].l
        if all(h > velas[j - x].h for x in range(1, k + 1)) and all(h >= velas[j + x].h for x in range(1, k + 1)):
            out.append({"i": j, "preco": h, "tipo": "topo"})
        if all(l < velas[j - x].l for x in range(1, k + 1)) and all(l <= velas[j + x].l for x in range(1, k + 1)):
            out.append({"i": j, "preco": l, "tipo": "fundo"})
    return out


def zonas(pvs: list[dict], tol: float, total: int) -> list[dict]:
    """Agrupa topos e fundos próximos (até `tol` de distância) em zonas. Só fica quem foi tocado 2 vezes ou mais."""
    grupos: list[dict] = []
    for p in sorted(pvs, key=lambda p: p["preco"]):
        g = grupos[-1] if grupos else None
        if g and p["preco"] - g["min"] <= tol:            # a zona nunca fica mais larga que `tol`
            g["precos"].append(p["preco"]); g["max"] = p["preco"]; g["ultimo"] = max(g["ultimo"], p["i"])
        else:
            grupos.append({"precos": [p["preco"]], "min": p["preco"], "max": p["preco"], "ultimo": p["i"]})
    out = []
    for g in grupos:
        if len(g["precos"]) < 2:
            continue
        centro = sum(g["precos"]) / len(g["precos"])
        out.append({"preco": centro, "de": g["min"], "ate": g["max"], "toques": len(g["precos"]),
                    "recente": g["ultimo"] >= total * .75})
    return out


def _linha(a: dict, b: dict) -> tuple[float, float]:
    inc = (b["preco"] - a["preco"]) / (b["i"] - a["i"])
    return inc, a["preco"] - inc * a["i"]


def linha_tendencia(velas: list[Vela], pvs: list[dict], tipo: str, tol: float) -> dict | None:
    """Linha de suporte subindo (fundos) ou de resistência caindo (topos), respeitada pelo preço desde o 1º ponto."""
    pts = [p for p in pvs if p["tipo"] == tipo][-6:]
    n = len(velas)
    for b_i in range(len(pts) - 1, 0, -1):
        for a_i in range(b_i - 1, -1, -1):
            a, b = pts[a_i], pts[b_i]
            if (tipo == "fundo" and b["preco"] <= a["preco"]) or (tipo == "topo" and b["preco"] >= a["preco"]):
                continue
            inc, c0 = _linha(a, b)
            violou = sum(1 for j in range(a["i"], n) if (velas[j].c < inc * j + c0 - tol if tipo == "fundo" else velas[j].c > inc * j + c0 + tol))
            if violou <= 1 and b["i"] - a["i"] >= 3:
                return {"de": [a["i"], a["preco"]], "ate": [n - 1, inc * (n - 1) + c0], "hoje": inc * (n - 1) + c0,
                        "tipo": "alta" if tipo == "fundo" else "baixa"}
    return None


def padroes(velas: list[Vela], pvs: list[dict], zs: list[dict], a: float, janela: int, n_lateral: int = 20) -> list[dict]:
    """Descrições do que o gráfico mostra agora. Cada item: {id, nome, texto}."""
    n, preco, out = len(velas), velas[-1].c, []
    rec = [p for p in pvs if p["i"] >= n - janela]
    topos, fundos = [p for p in rec if p["tipo"] == "topo"][-2:], [p for p in rec if p["tipo"] == "fundo"][-2:]
    plano = lambda x, y: abs(x - y) <= min(.6 * a, preco * .025)          # "mesma altura": diferença pequena
    fmt = formatar
    if len(topos) == 2 and len(fundos) == 2:
        t1, t2, f1, f2 = topos[0]["preco"], topos[1]["preco"], fundos[0]["preco"], fundos[1]["preco"]
        # triângulo de verdade: a faixa entre topos e fundos encolheu bem, é recente e o preço ainda está dentro dela
        comprime = ((t2 - f2) < .75 * (t1 - f1) and f2 - .3 * a <= preco <= t2 + .3 * a
                    and min(topos[1]["i"], fundos[1]["i"]) >= n - janela * .6)
        if comprime and plano(t1, t2) and f2 > f1 + .4 * a:
            out.append({"id": "triangulo_asc", "nome": "Triângulo ascendente",
                        "texto": f"topos na mesma altura (perto de {fmt(max(t1, t2))}) e fundos subindo"})
        elif comprime and plano(f1, f2) and t2 < t1 - .4 * a:
            out.append({"id": "triangulo_desc", "nome": "Triângulo descendente",
                        "texto": f"fundos na mesma altura (perto de {fmt(min(f1, f2))}) e topos caindo"})
        elif comprime and t2 < t1 - .4 * a and f2 > f1 + .4 * a:
            out.append({"id": "triangulo_sim", "nome": "Triângulo simétrico", "texto": "topos caindo e fundos subindo: o preço está se comprimindo"})
        elif t2 > t1 + .4 * a and f2 > f1 + .4 * a:
            out.append({"id": "canal_alta", "nome": "Topos e fundos subindo", "texto": "os dois últimos topos e fundos foram mais altos que os anteriores"})
        elif t2 < t1 - .4 * a and f2 < f1 - .4 * a:
            out.append({"id": "canal_baixa", "nome": "Topos e fundos caindo", "texto": "os dois últimos topos e fundos foram mais baixos que os anteriores"})
    ids = {p["id"] for p in out}
    if len(topos) == 2 and plano(topos[0]["preco"], topos[1]["preco"]) and not ids & {"triangulo_asc"}:
        vale = min(v.l for v in velas[topos[0]["i"]:topos[1]["i"] + 1])
        if max(topos[0]["preco"], topos[1]["preco"]) - vale > 2 * a and preco < topos[1]["preco"]:
            out.append({"id": "topo_duplo", "nome": "Topo duplo", "texto": f"dois topos parecidos perto de {fmt(topos[1]['preco'])}, com um vale em {fmt(vale)}"})
    if len(fundos) == 2 and plano(fundos[0]["preco"], fundos[1]["preco"]) and not ids & {"triangulo_desc"}:
        pico = max(v.h for v in velas[fundos[0]["i"]:fundos[1]["i"] + 1])
        if pico - min(fundos[0]["preco"], fundos[1]["preco"]) > 2 * a and preco > fundos[1]["preco"]:
            out.append({"id": "fundo_duplo", "nome": "Fundo duplo", "texto": f"dois fundos parecidos perto de {fmt(fundos[1]['preco'])}, com um pico em {fmt(pico)}"})
    ult = velas[-n_lateral:]
    faixa = max(v.h for v in ult) - min(v.l for v in ult)
    if faixa < 3.2 * a and faixa / preco < .25:
        out.append({"id": "lateral", "nome": "Lateralização", "texto": f"as últimas {n_lateral} velas ficaram entre {fmt(min(v.l for v in ult))} e {fmt(max(v.h for v in ult))}"})
    # rompimentos: a última vela fechou do outro lado de uma zona em que a anterior estava
    ant = velas[-2].c
    for z in zs:
        if ant <= z["ate"] and preco > z["ate"] + .15 * a:
            out.append({"id": "rompeu_res", "nome": "Rompimento", "texto": f"fechou acima da zona de {fmt(z['preco'])} ({z['toques']} toques)"})
        elif ant >= z["de"] and preco < z["de"] - .15 * a:
            out.append({"id": "perdeu_sup", "nome": "Perda de nível", "texto": f"fechou abaixo da zona de {fmt(z['preco'])} ({z['toques']} toques)"})
    return out


def formatar(v: float) -> str:
    casas = 2 if v >= 100 else 3 if v >= 1 else 4 if v >= .01 else 8
    s = f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if casas >= 3:
        s = s.rstrip("0").rstrip(",") if "," in s else s
    return s


def analisar(velas: list[Vela], tf: str, preco_agora: float | None = None) -> dict:
    cfg = TEMPOS[tf]
    if len(velas) < 30:
        return {"erro": "histórico curto demais"}
    a = atr(velas)
    pvs = pivos(velas, cfg["k"])
    zs = zonas(pvs, .55 * a, len(velas))
    preco = preco_agora or velas[-1].c
    sup = sorted([z for z in zs if z["ate"] < preco or (z["de"] <= preco <= z["ate"] and z["preco"] <= preco)], key=lambda z: -z["preco"])[:3]
    res = sorted([z for z in zs if z not in sup and z["preco"] > preco], key=lambda z: z["preco"])[:3]
    fech = [v.c for v in velas]
    medias = {}
    for nm in (20, 50, 200):
        if len(fech) >= nm:
            medias[str(nm)] = ema(fech, nm)
    lt = [x for x in (linha_tendencia(velas, pvs, "fundo", .3 * a), linha_tendencia(velas, pvs, "topo", .3 * a)) if x]
    pads = padroes(velas, pvs, zs, a, cfg["janela"], cfg["lateral"])
    perto = None
    for z, lado in [(sup[0], "suporte") if sup else (None, ""), (res[0], "resistência") if res else (None, "")]:
        m = min(.35 * a, preco * .015)
        if z and (z["de"] - m <= preco <= z["ate"] + m):
            perto = {"lado": lado, "preco": z["preco"], "toques": z["toques"]}
            pads.insert(0, {"id": "testando_" + ("sup" if lado == "suporte" else "res"), "nome": f"Testando {lado}",
                            "texto": f"o preço está na zona de {formatar(z['preco'])} ({z['toques']} toques)"})
            break
    dist = lambda z: round((z["preco"] / preco - 1) * 100, 2)
    acima = {k: preco > v[-1] for k, v in medias.items() if v[-1]}
    return {
        "tf": tf, "nome_tf": cfg["nome"], "preco": preco, "atr": a,
        "suportes": [{**z, "dist": dist(z)} for z in sup], "resistencias": [{**z, "dist": dist(z)} for z in res],
        "linhas": lt, "padroes": pads, "perto": perto,
        "medias": {k: v[-1] for k, v in medias.items()}, "acima_media": acima,
    }


def pct(v: float) -> str:
    return f"{v:+.1f}%".replace(".", ",")


def descrever(sim: str, an: dict) -> list[str]:
    """Frases neutras sobre o que o gráfico mostra."""
    fr = [f"{p['nome']}: {p['texto']}." for p in an.get("padroes", [])]
    if an.get("suportes"):
        s = an["suportes"][0]; fr.append(f"Suporte mais próximo: {formatar(s['preco'])} ({s['toques']} toques, {pct(s['dist'])} do preço).")
    if an.get("resistencias"):
        r = an["resistencias"][0]; fr.append(f"Resistência mais próxima: {formatar(r['preco'])} ({r['toques']} toques, {pct(r['dist'])} do preço).")
    for l in an.get("linhas", []):
        fr.append(f"Linha de tendência de {l['tipo']} passando por {formatar(l['hoje'])} hoje.")
    if "200" in an.get("acima_media", {}):
        fr.append(f"Preço {'acima' if an['acima_media']['200'] else 'abaixo'} da média exponencial de 200 velas ({formatar(an['medias']['200'])}).")
    return fr


# ---------------- coleta com cache (para o servidor) ----------------
class Radar:
    def __init__(self, arq_config: Path):
        self.arq = arq_config
        self.trava = threading.Lock()
        self.cache: dict[tuple[str, str], tuple[float, list[Vela]]] = {}
        self.precos: tuple[float, dict] = (0, {})
        self.erro = ""

    def moedas(self) -> list[str]:
        try:
            m = json.loads(self.arq.read_text(encoding="utf-8")).get("moedas")
            if isinstance(m, list) and m:
                return [str(x).upper() for x in m][:30]
        except (OSError, ValueError):
            pass
        return MOEDAS_PADRAO

    def salvar_moedas(self, lista: list[str]):
        self.arq.write_text(json.dumps({"moedas": lista}, ensure_ascii=False), encoding="utf-8")

    def velas(self, moeda: str, tf: str) -> list[Vela]:
        chave = (moeda, tf)
        c = self.cache.get(chave)
        if c and time.time() - c[0] < TEMPOS[tf]["validade"]:
            return c[1]
        v = mercado.velas_recentes(moeda + "USDT", tf, TEMPOS[tf]["velas"])
        self.cache[chave] = (time.time(), v)
        return v

    def preco(self, moedas: list[str]) -> dict:
        if time.time() - self.precos[0] < 30:
            return self.precos[1]
        try:
            p = mercado.precos([m + "USDT" for m in moedas])
            self.precos = (time.time(), {k[:-4]: v for k, v in p.items()})
        except Exception as e:
            self.erro = f"preços: {e}"
        return self.precos[1]

    def visao_geral(self, tf: str) -> dict:
        moedas = self.moedas()
        precos = self.preco(moedas)

        def uma(m):
            try:
                v = self.velas(m, tf)
                d = self.velas(m, "1d") if tf != "1d" else v
                an = analisar(v, tf, precos.get(m))
                p = an.get("preco") or d[-1].c
                var = lambda dias: round((p / d[-1 - dias].c - 1) * 100, 2) if len(d) > dias else None
                return {"moeda": m, **{k: an.get(k) for k in ("preco", "suportes", "resistencias", "padroes", "perto", "acima_media", "linhas")},
                        "var24h": round((p / d[-1].c - 1) * 100, 2), "var7d": var(6), "var30d": var(29), "erro": an.get("erro")}
            except Exception as e:
                return {"moeda": m, "erro": str(e)[:120]}
        with ThreadPoolExecutor(8) as ex:
            lista = list(ex.map(uma, moedas))
        return {"tf": tf, "nome_tf": TEMPOS[tf]["nome"], "moedas": lista, "atualizado": time.strftime("%H:%M")}

    def detalhe(self, moeda: str, tf: str) -> dict:
        v = self.velas(moeda, tf)
        p = self.preco(self.moedas()).get(moeda)
        an = analisar(v, tf, p)
        mostrar = TEMPOS[tf]["mostrar"]
        ini = max(0, len(v) - mostrar)
        fech = [x.c for x in v]
        medias = {str(n): [round(x, 10) if x else None for x in ema(fech, n)[ini:]] for n in (20, 50, 200) if len(fech) >= n}
        for l in an.get("linhas", []):
            l["de"][0] -= ini; l["ate"][0] -= ini
        return {"moeda": moeda, **an, "velas": [[x.t, x.o, x.h, x.l, x.c] for x in v[ini:]], "medias_serie": medias,
                "frases": descrever(moeda, an)}


if __name__ == "__main__":
    m, tf = (sys.argv[1] if len(sys.argv) > 1 else "BTCUSDT"), (sys.argv[2] if len(sys.argv) > 2 else "1d")
    v = mercado.velas_recentes(m, tf, TEMPOS[tf]["velas"])
    an = analisar(v, tf)
    print(f"{m} {TEMPOS[tf]['nome']} · preço {formatar(an['preco'])}")
    for f in descrever(m, an):
        print(" -", f)
