"""
Histórico de acertos e erros de cada estratégia, no teste com dados reais desde 2017, explicado em palavras.
O servidor calcula uma vez por dia e guarda em historico_estrategias.json (ao lado do banco).
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone

import backtest
import mercado
import suporte_resistencia as sr

DIAS = 3400   # desde 2017 (início dos dados da Binance)


def _ano(t_ms: int) -> int:
    return datetime.fromtimestamp(t_ms / 1000, timezone.utc).year


def por_ano(marcacao: list, precos: list) -> list[dict]:
    """Resultado da estratégia e de 'segurar' em cada ano do calendário."""
    anos: dict = {}
    for (t, valor), (_, preco) in zip(marcacao, precos):
        a = anos.setdefault(_ano(t), {"v0": None, "p0": None})
        a["v1"], a["p1"] = valor, preco
    out, v_ant, p_ant = [], marcacao[0][1], precos[0][1]
    for ano in sorted(anos):
        a = anos[ano]
        out.append({"ano": ano, "estrategia": round(a["v1"] / v_ant - 1, 4), "segurar": round(a["p1"] / p_ant - 1, 4)})
        v_ant, p_ant = a["v1"], a["p1"]
    return out


def pior_queda(valores: list[float]) -> float:
    topo, pior = valores[0], 0.0
    for v in valores:
        topo = max(topo, v)
        pior = min(pior, v / topo - 1)
    return pior


def pct(x: float, casas: int = 0) -> str:
    return f"{x * 100:+.{casas}f}%".replace(".", ",")


def texto(d: dict) -> str:
    t = (f"Teste com dados reais desde {d['desde']} ({d['anos']:.0f} anos): {d['ops']} {'vendas (contando os ajustes parciais)' if d.get('vendas') else 'operações'}, "
         f"{d['acertos']} acertos e {d['erros']} erros ({d['taxa_acerto']:.0%} de acerto). ")
    if d["ops"]:
        t += (f"Quando acertou, ganhou em média {pct(d['ganho_medio'], 1)}; quando errou, perdeu em média {pct(d['perda_media'], 1)}. "
              f"Maior ganho {pct(d['maior_ganho'])}, maior perda {pct(d['maior_perda'])}. ")
    t += f"Resultado {pct(d['resultado'])} contra {pct(d['segurar'])} de comprar e segurar; pior queda {pct(d['pior_queda'])}. "
    if d["ops"] and d["taxa_acerto"] < 0.5 and d["resultado"] > 0:
        t += "Erra mais do que acerta, mas os acertos são bem maiores que os erros: é assim que estratégias de tendência ganham. "
    elif d["ops"] and d["taxa_acerto"] >= 0.5 and d["resultado"] < 0:
        t += "Acerta mais do que erra, mas poucos erros grandes apagaram os acertos. "
    anos = [a for a in d["por_ano"] if a["ano"] < datetime.now().year]
    if anos:
        melhor = max(anos, key=lambda a: a["estrategia"])
        pior = min(anos, key=lambda a: a["estrategia"])
        venceu = sum(a["estrategia"] > a["segurar"] for a in anos)
        t += (f"Melhor ano: {melhor['ano']} ({pct(melhor['estrategia'])}; segurar {pct(melhor['segurar'])}). "
              f"Pior ano: {pior['ano']} ({pct(pior['estrategia'])}; segurar {pct(pior['segurar'])}). "
              f"Ganhou de segurar em {venceu} de {len(anos)} anos completos.")
        dif = max(anos, key=lambda a: a["estrategia"] - a["segurar"])
        if dif["estrategia"] > dif["segurar"]:
            t += (f" A maior vantagem foi em {dif['ano']}: {pct(dif['estrategia'])} contra {pct(dif['segurar'])}"
                  + (" (ficar fora na queda é de onde vem a maior parte do ganho)." if dif["segurar"] < 0 else "."))
    return t.strip()


def calcular(est) -> dict:
    vendas = False
    if getattr(est, "alocacao", False):
        import risco
        from estrategias import filtro_bolsa_atual
        series = {s: mercado.historico(s, "1d", DIAS) for s in est.simbolos}
        filtro = filtro_bolsa_atual(est.bolsa) if est.bolsa else None
        r = risco.simular_alocacao(series, est.metodo, filtro)
        seg = risco.simular_alocacao(series, "segurar")
        retornos, marcacao, precos = r.operacoes, r.marcacao, seg.marcacao
        resultado, segurar = marcacao[-1][1] - 1, precos[-1][1] - 1
        vendas = True
    elif getattr(est, "multi_vela", False):
        v4, v1d, v1w = (mercado.historico(est.simbolo, itv, DIAS) for itv in ("4h", "1d", "1w"))
        rel = sr.simular(v4, v1d, v1w, stop=est.stop, stop_tf=est.stop_tf, filtro=est.filtro)
        inicio = len(v4) - len(rel.curva)
        retornos = [c.retorno for c in rel.fechados]
        marcacao = list(zip((x.t for x in v4[inicio:]), rel.curva))
        precos = [(x.t, x.c) for x in v4[inicio:]]
        resultado, segurar = rel.total, rel.segurar
    else:
        velas = mercado.historico(est.simbolo, est.intervalo, DIAS)
        r = backtest.simular(est, velas)
        inicio = len(velas) - len(r.marcacao)
        retornos, marcacao = r.operacoes, r.marcacao
        precos = [(x.t, x.c) for x in velas[inicio:]]
        resultado, segurar = r.acumulado, r.comprar_e_segurar
    ganhos = [x for x in retornos if x > 0]
    perdas = [x for x in retornos if x <= 0]
    d = {
        "desde": datetime.fromtimestamp(marcacao[0][0] / 1000, timezone.utc).strftime("%m/%Y"),
        "anos": (marcacao[-1][0] - marcacao[0][0]) / 86_400_000 / 365,
        "ops": len(retornos), "acertos": len(ganhos), "erros": len(perdas),
        "taxa_acerto": len(ganhos) / len(retornos) if retornos else 0.0,
        "ganho_medio": sum(ganhos) / len(ganhos) if ganhos else 0.0,
        "perda_media": sum(perdas) / len(perdas) if perdas else 0.0,
        "maior_ganho": max(retornos, default=0.0), "maior_perda": min(retornos, default=0.0),
        "resultado": resultado, "segurar": segurar,
        "pior_queda": pior_queda([v for _, v in marcacao]),
        "por_ano": por_ano(marcacao, precos),
    }
    d["vendas"] = vendas
    d["texto"] = texto(d)
    return d


def carregar_ou_calcular(robos: dict, pasta: str, aviso=print) -> dict:
    """{robô: histórico}. Usa o arquivo guardado se tiver menos de 24 h e a mesma estratégia."""
    arq = os.path.join(pasta, "historico_estrategias.json")
    try:
        guardado = json.load(open(arq, encoding="utf-8"))
    except Exception:
        guardado = {}
    saida, mudou = {}, False
    for rid, cfg in robos.items():
        est = cfg["estrategia"]
        g = guardado.get(rid)
        if g and g.get("estrategia") == est.resumo() + est.regras() and time.time() - g.get("calculado_em", 0) < 86400:
            saida[rid] = g["dados"]
            continue
        try:
            aviso(f"Calculando o histórico de {rid} ({est.resumo()})...")
            saida[rid] = calcular(est)
            guardado[rid] = {"estrategia": est.resumo() + est.regras(), "calculado_em": time.time(), "dados": saida[rid]}
            mudou = True
        except Exception as erro:
            aviso(f"Não consegui calcular o histórico de {rid}: {erro}")
    if mudou:
        with open(arq, "w", encoding="utf-8") as f:
            json.dump(guardado, f, ensure_ascii=False)
    return saida
