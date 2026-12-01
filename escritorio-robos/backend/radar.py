"""
Lista de espera do Radar Cripto (teste de interesse antes de construir o produto).

  GET  /radar                    página pública
  POST /api/radar/lista          {nome, email, whatsapp, nivel, interesses[], preco, origem, aceite}
  GET  /api/radar/contagem       {total} (a página mostra quantos já entraram)
  GET  /api/admin/radar          lista e resumo (só administrador)
  GET  /api/admin/radar.csv      planilha (só administrador)
"""
from __future__ import annotations

import csv
import io
import os
import re
import sqlite3
import threading
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

NIVEIS = {"comecando": "Estou começando", "intermediario": "Já opero há algum tempo", "avancado": "Opero todo dia"}
INTERESSES = {"niveis": "Suportes e resistências", "padroes": "Padrões e tendências", "alertas": "Alertas no WhatsApp", "laboratorio": "Testar minhas estratégias"}
PRECOS = {"0": "Só usaria a versão grátis", "29": "Até R$ 29/mês", "49": "Até R$ 49/mês", "79": "Até R$ 79/mês", "99": "R$ 99/mês ou mais"}


class Lista:
    def __init__(self, arquivo: Path):
        self.arq = str(arquivo)
        self.trava = threading.Lock()
        with self._con() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS radar_lista (id INTEGER PRIMARY KEY, criado TEXT, atualizado TEXT, nome TEXT,
                         email TEXT UNIQUE, whatsapp TEXT, nivel TEXT, interesses TEXT, preco TEXT, origem TEXT)""")

    def _con(self):
        c = sqlite3.connect(self.arq, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def guardar(self, d: dict) -> bool:
        agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self.trava, self._con() as c:
            ja = c.execute("SELECT id FROM radar_lista WHERE email=?", (d["email"],)).fetchone()
            if ja:
                c.execute("UPDATE radar_lista SET atualizado=?, nome=?, whatsapp=COALESCE(NULLIF(?, ''), whatsapp), nivel=COALESCE(NULLIF(?, ''), nivel), "
                          "interesses=COALESCE(NULLIF(?, ''), interesses), preco=COALESCE(NULLIF(?, ''), preco) WHERE id=?",
                          (agora, d["nome"], d["whatsapp"], d["nivel"], d["interesses"], d["preco"], ja["id"]))
                return False
            c.execute("INSERT INTO radar_lista (criado, atualizado, nome, email, whatsapp, nivel, interesses, preco, origem) VALUES (?,?,?,?,?,?,?,?,?)",
                      (agora, agora, d["nome"], d["email"], d["whatsapp"], d["nivel"], d["interesses"], d["preco"], d["origem"]))
            return True

    def total(self) -> int:
        with self._con() as c:
            return c.execute("SELECT COUNT(*) FROM radar_lista").fetchone()[0]

    def todos(self) -> list[dict]:
        with self._con() as c:
            return [dict(r) for r in c.execute("SELECT * FROM radar_lista ORDER BY id DESC")]


def registrar(app: FastAPI, pasta: Path, raiz: Path, eh_admin):
    lista = Lista(pasta / "radar_lista.db")
    tentativas: dict[str, list[float]] = defaultdict(list)

    @app.get("/radar")
    async def pagina():
        return FileResponse(raiz / "radar.html", media_type="text/html")

    # ---------- a versão do Radar para o dono (só administrador) ----------
    import asyncio
    import radar_analise
    motor = radar_analise.Radar(pasta / "radar_moedas.json")

    def negar(request):
        return None if eh_admin(request) else JSONResponse({"erro": "só o administrador"}, status_code=403)

    @app.get("/radar/app")
    async def app_pagina(request: Request):
        return negar(request) or FileResponse(raiz / "radar-app.html", media_type="text/html")

    @app.get("/api/radar/visao")
    async def visao(request: Request, tf: str = "1d"):
        if tf not in radar_analise.TEMPOS:
            tf = "1d"
        return negar(request) or await asyncio.to_thread(motor.visao_geral, tf)

    @app.get("/api/radar/moeda/{moeda}")
    async def moeda(request: Request, moeda: str, tf: str = "1d"):
        if negar(request):
            return negar(request)
        moeda = re.sub(r"[^A-Z0-9]", "", moeda.upper())[:12]
        if tf not in radar_analise.TEMPOS:
            tf = "1d"
        try:
            return await asyncio.to_thread(motor.detalhe, moeda, tf)
        except Exception as e:
            return JSONResponse({"erro": f"Não consegui os dados de {moeda} na Binance ({str(e)[:100]})."}, status_code=502)

    # ---------- laboratório: testar as próprias regras no passado ----------
    import radar_lab
    lab = radar_lab.Laboratorio(pasta)

    @app.get("/radar/lab")
    async def lab_pagina(request: Request):
        return negar(request) or FileResponse(raiz / "radar-lab.html", media_type="text/html")

    @app.get("/api/radar/lab")
    async def lab_info(request: Request):
        return negar(request) or {"catalogo": radar_lab.CATALOGO, "exemplos": radar_lab.EXEMPLOS, "moedas": motor.moedas(),
                                  "tempos": {k: v[0] for k, v in radar_lab.TEMPOS_LAB.items()}, "salvas": lab.salvas()}

    @app.post("/api/radar/lab/{acao}")
    async def lab_acao(request: Request, acao: str):
        if negar(request):
            return negar(request)
        d = await request.json()
        try:
            if acao == "testar":
                return await asyncio.to_thread(lab.testar, d.get("regra") or {})
            if acao == "comparar":
                from concurrent.futures import ThreadPoolExecutor
                regra = d.get("regra") or {}
                radar_lab.limpar_regra(regra)
                def todas():
                    with ThreadPoolExecutor(5) as ex:
                        return list(ex.map(lambda m: lab.comparar(regra, [m])[0], motor.moedas()))
                return {"linhas": await asyncio.to_thread(todas)}
            if acao == "salvar":
                return {"salvas": lab.salvar(d.get("regra") or {})}
            if acao == "apagar":
                return {"salvas": lab.apagar(str(d.get("id", "")))}
            if acao == "alerta":
                rid = str(d.get("id", ""))
                lista = lab.definir_alerta(rid, bool(d.get("ligado")), bool(d.get("todas")))
                r = next((x for x in lista if x.get("id") == rid), None)
                if not r:
                    return JSONResponse({"erro": "Regra não encontrada."}, status_code=404)
                sits = await asyncio.to_thread(alertas.ativar_regra, r) if r["alerta"]["ligado"] else []
                return {"salvas": lista, "situacao": sits, "telegram": bool(alertas.telegram())}
            if acao == "situacao":
                r = next((x for x in lab.salvas() if x.get("id") == str(d.get("id", ""))), None)
                if not r:
                    return JSONResponse({"erro": "Regra não encontrada."}, status_code=404)
                if not (r.get("alerta") or {}).get("ligado"):
                    r = {**r, "alerta": {"ligado": True, "todas": False}}
                return {"situacao": await asyncio.to_thread(alertas.situacoes, r)}
        except ValueError as e:
            return JSONResponse({"erro": str(e)}, status_code=400)
        except Exception as e:
            return JSONResponse({"erro": f"Não consegui testar: {str(e)[:150]}"}, status_code=502)
        return JSONResponse({"erro": "ação desconhecida"}, status_code=400)

    # ---------- alertas no Telegram ----------
    import radar_alertas
    alertas = radar_alertas.Alertas(pasta, motor)
    alertas.lab = lab
    if os.environ.get("RADAR_SEM_LACO") != "1":
        alertas.iniciar()

    def estado_alertas() -> dict:
        c = alertas.ler()
        tg = alertas.telegram()
        return {"telegram": bool(tg), "precos": c["precos"], "eventos": c["eventos"], "resumo": c["resumo"],
                "ultimo_resumo": c.get("ultimo_resumo", ""), "erro": alertas.erro}

    @app.get("/api/radar/alertas")
    async def ver_alertas(request: Request):
        return negar(request) or estado_alertas()

    @app.post("/api/radar/alertas")
    async def mexer_alertas(request: Request):
        if negar(request):
            return negar(request)
        d = await request.json()
        acao = d.get("acao")
        try:
            if acao == "novo":
                moeda = re.sub(r"[^A-Z0-9]", "", str(d.get("moeda", "")).upper())[:12]
                try:
                    preco = float(str(d.get("preco", "")).replace(".", "").replace(",", ".") if "," in str(d.get("preco", "")) else d.get("preco"))
                except (TypeError, ValueError):
                    return JSONResponse({"erro": "Preço inválido."}, status_code=400)
                if not moeda or preco <= 0:
                    return JSONResponse({"erro": "Escolha a moeda e o preço."}, status_code=400)
                try:
                    a = await asyncio.to_thread(alertas.novo_preco, moeda, preco, str(d.get("nota", "")), bool(d.get("repetir")))
                except Exception:
                    return JSONResponse({"erro": f"A Binance não tem {moeda} com USDT."}, status_code=400)
                msg = f"Alerta criado: aviso quando {moeda} {'subir até' if a['direcao'] == 'acima' else 'descer até'} US$ {radar_analise.formatar(preco)}."
                if not alertas.telegram():
                    msg += " Conecte o Telegram para receber."
                return {"ok": True, "mensagem": msg, **estado_alertas()}
            if acao == "apagar":
                alertas.apagar(str(d.get("id", "")))
                return {"ok": True, **estado_alertas()}
            if acao == "config":
                with alertas.trava:
                    c = alertas.ler()
                    ev, rs = d.get("eventos") or {}, d.get("resumo") or {}
                    tfs_ok = lambda l: [x for x in (l or []) if x in ("1d", "1w", "1M")] or ["1d"]
                    c["eventos"] = {"ligado": bool(ev.get("ligado")), "tfs": tfs_ok(ev.get("tfs")),
                                    "tipos": [x for x in (ev.get("tipos") or []) if x in ("testando", "rompimento", "padrao")]}
                    c["resumo"] = {"ligado": bool(rs.get("ligado")), "hora": max(0, min(23, int(rs.get("hora", 8)))), "tfs": tfs_ok(rs.get("tfs"))}
                    novos = [tf for tf in c["eventos"]["tfs"] if tf not in c["base"]]
                    alertas.salvar(c)
                if novos:                                   # tempo gráfico novo: marca o que já existe sem avisar
                    asyncio.get_running_loop().run_in_executor(None, alertas.checar_eventos)
                return {"ok": True, "mensagem": "Salvo!", **estado_alertas()}
            if acao == "testar":
                erro = await asyncio.to_thread(alertas.enviar, "📡 Radar Cripto: teste de alerta. Está funcionando!")
                return {"ok": not erro, "mensagem": erro or "Mandamos uma mensagem de teste para o seu Telegram."}
            if acao == "resumo_agora":
                erro = await asyncio.to_thread(alertas.mandar_resumo)
                return {"ok": not erro, "mensagem": erro or "Resumo enviado para o seu Telegram."}
            if acao == "eventos_agora":
                n = await asyncio.to_thread(alertas.checar_eventos)
                return {"ok": True, "mensagem": f"{n} aviso(s) novo(s) enviado(s)." if n else "Nada novo desde a última conferência."}
        except Exception as e:
            return JSONResponse({"erro": f"Não deu certo: {str(e)[:150]}"}, status_code=500)
        return JSONResponse({"erro": "ação desconhecida"}, status_code=400)

    # ---------- o andar do Laboratório no escritório 3D ----------
    cache_andar: dict = {"t": 0.0, "dados": None}
    CORES_MESA = [0x22d3ee, 0x34d399, 0xfbbf24, 0xf472b6, 0xa78bfa]

    def montar_andar() -> dict:
        regras = lab.salvas()
        vigiadas = [r for r in regras if (r.get("alerta") or {}).get("ligado")]
        resto = [r for r in regras if r not in vigiadas]
        mesas = (vigiadas + [r for r in resto if r.get("classica")] + resto)[:5]
        robos, defs, eventos = {}, [], []
        comprados = sinais = 0
        nomes = {"fora": "aguardando sinal", "comprado": "comprado", "sinal_compra": "sinal de compra", "sinal_venda": "sinal de venda",
                 "saiu": "saiu (stop/alvo/tempo)", "sem_dados": "sem histórico", "erro": "erro"}
        for k, r in enumerate(mesas):
            rid = f"r{k + 1}"
            al = r.get("alerta") or {}
            regra = {**r, "alerta": {"ligado": True, "todas": bool(al.get("todas"))}}
            sits = [x for x in alertas.situacoes(regra) if x.get("estado") not in ("erro", "sem_dados")]
            sinal = [x for x in sits if x["estado"] in ("sinal_compra", "sinal_venda", "saiu")]
            comp = [x for x in sits if x["estado"] == "comprado"]
            f = radar_analise.formatar
            if sinal:
                x = sinal[0]
                status, cliente = "mao", ", ".join(s["moeda"] for s in sinal)
                ultima = f"{nomes[x['estado']]} em {x['moeda']} (US$ {f(x.get('fechamento') or x.get('preco') or 0)})"
            elif comp:
                status, cliente = "atendendo", ", ".join(s["moeda"] for s in comp[:4]) + ("…" if len(comp) > 4 else "")
                ultima = "; ".join(f"{s['moeda']} desde {s['desde'][8:10]}/{s['desde'][5:7]} ({s['resultado'] * 100:+.1f}%)".replace(".", ",") for s in comp[:3])
            else:
                status, cliente, ultima = "livre", None, ""
            comprados += len(comp); sinais += len(sinal)
            robos[rid] = {"status": status, "cliente": cliente, "ultima": ultima, "hoje": len(comp)}
            nome_tf = radar_lab.TEMPOS_LAB[r["tf"]][0]
            curto = r.get("curto") or next((c["curto"] for c in radar_lab.CLASSICAS if c["id"] == r.get("id")), "") or r["nome"].replace("Clássica · ", "").split(" (")[0]
            if len(curto) > 22:
                curto = curto[:21].rstrip() + "…"
            defs.append({"id": rid, "regra_id": r["id"], "nome": curto, "funcao": f"{'20 moedas' if al.get('todas') else r['moeda']} · {nome_tf}",
                         "cor": CORES_MESA[k], "corNome": "clássica" if r.get("classica") else "sua regra",
                         "faz": radar_lab.descrever_regra(radar_lab.limpar_regra(r)) + (" Alerta no Telegram ligado." if al.get("ligado") else " (sem alerta no Telegram)")})
            for x in sits[:20]:
                eventos.append({"ts": x["data"][8:10] + "/" + x["data"][5:7], "robo": rid, "tipo": nomes.get(x["estado"], x["estado"]), "cliente": x["moeda"],
                                "texto": (f"desde {x['desde'][8:10]}/{x['desde'][5:7]}: {x['resultado'] * 100:+.1f}%".replace(".", ",") if x.get("desde") else
                                          f"fechamento US$ {radar_analise.formatar(x['fechamento'])}")})
        # a TV mostra o resumo do Radar
        try:
            visao = motor.visao_geral("1d")
            linhas = radar_alertas.linhas_resumo(visao["moedas"])
        except Exception:
            linhas = []
        curtos = {"Testando suporte": "SUP", "Testando resistência": "RES", "Fecharam acima de uma resistência": "ROMP", "Fecharam abaixo de um suporte": "PERD"}
        tv_linhas = []
        for t, b in linhas[:7]:
            qtd = len(b.split(", ")) if "de " not in b else ""
            txt = t + ": " + b
            tv_linhas.append({"a": curtos.get(t, t.split()[0][:5].upper()), "b": txt if len(txt) <= 44 else txt[:42].rsplit(" ", 1)[0] + "…",
                              "c": str(qtd) if qtd else "", "ok": t in curtos})
        return {
            "tipo": "atendimento", "modo": "lab", "negocio": {"nome": "Laboratório de regras"},
            "defs": defs, "robos": robos, "eventos": eventos, "pendencias": [],
            "hud": [{"rotulo": "Regras nas mesas", "valor": str(len(mesas)), "sub": f"{len(vigiadas)} com alerta no Telegram"},
                    {"rotulo": "Compradas agora (simulação)", "valor": str(comprados), "sub": "operações abertas pelas regras", "cor": "up"},
                    {"rotulo": "Sinais na última vela", "valor": str(sinais), "sub": "compra, venda, stop ou alvo", "pequeno": True}],
            "tv": {"titulo": "RADAR · RESUMO DO DIA", "linhas": tv_linhas, "rodape": "Conteúdo informativo · não é recomendação", "vazio": "Calculando o resumo…"},
            "painel": {"titulo": "LABORATÓRIO · suas regras ao vivo (simulação)", "grande": f"{comprados} comprada{'s' if comprados != 1 else ''}",
                       "sub": f"{sinais} sinal(is) na última vela · {len(vigiadas)} regra(s) com alerta"},
        }

    @app.get("/api/radar/andar")
    async def andar(request: Request):
        if negar(request):
            return negar(request)
        if not cache_andar["dados"] or time.time() - cache_andar["t"] > 60:
            cache_andar["dados"] = await asyncio.to_thread(montar_andar)
            cache_andar["t"] = time.time()
        return cache_andar["dados"]

    @app.post("/api/radar/telegram")
    async def conectar_tg(request: Request):
        if negar(request):
            return negar(request)
        token = re.sub(r"\s+", "", str((await request.json()).get("token", "")))
        if not re.fullmatch(r"\d{5,}:[\w-]{20,}", token):
            return JSONResponse({"erro": "Esse não parece o token do @BotFather (números, dois pontos e um código comprido)."}, status_code=400)
        return await asyncio.to_thread(alertas.conectar_telegram, token)

    @app.get("/api/radar/moedas")
    async def ver_moedas(request: Request):
        return negar(request) or {"moedas": motor.moedas(), "padrao": radar_analise.MOEDAS_PADRAO}

    @app.post("/api/radar/moedas")
    async def salvar_moedas(request: Request):
        if negar(request):
            return negar(request)
        d = await request.json()
        lista = [re.sub(r"[^A-Z0-9]", "", str(x).upper())[:12] for x in (d.get("moedas") or [])]
        lista = [x for i, x in enumerate(lista) if x and x not in lista[:i]][:30]
        if not lista:
            lista = radar_analise.MOEDAS_PADRAO
        def conferir():
            import mercado
            try:
                ok = mercado.precos([m + "USDT" for m in lista])
                return [m for m in lista if m + "USDT" not in ok]
            except Exception:                       # a Binance recusa a lista inteira se um código não existir: confere um por um
                faltam = []
                for m in lista:
                    try:
                        mercado.precos([m + "USDT"])
                    except Exception:
                        faltam.append(m)
                return faltam
        faltam = await asyncio.to_thread(conferir)
        if faltam:
            return JSONResponse({"erro": "A Binance não tem par com USDT para: " + ", ".join(faltam)}, status_code=400)
        motor.salvar_moedas(lista)
        return {"ok": True, "moedas": lista}

    @app.get("/api/radar/contagem")
    async def contagem():
        return {"total": lista.total()}

    @app.post("/api/radar/lista")
    async def entrar(request: Request):
        ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
        agora = time.time()
        tentativas[ip] = [t for t in tentativas[ip] if agora - t < 600]
        if len(tentativas[ip]) >= 6:
            return JSONResponse({"erro": "Muitas tentativas. Tente de novo em alguns minutos."}, status_code=429)
        tentativas[ip].append(agora)
        try:
            d = await request.json()
        except Exception:
            return JSONResponse({"erro": "Pedido inválido."}, status_code=400)
        if str(d.get("site", "")).strip():                 # campo escondido: robôs de spam preenchem, pessoas não
            return {"ok": True, "novo": True, "total": lista.total()}
        nome = re.sub(r"\s+", " ", str(d.get("nome", ""))).strip()[:80]
        email = str(d.get("email", "")).strip().lower()[:120]
        zap = re.sub(r"\D", "", str(d.get("whatsapp", "")))[:15]
        if not nome or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", email):
            return JSONResponse({"erro": "Preencha o seu nome e um e-mail válido."}, status_code=400)
        if zap and len(zap) < 10:
            return JSONResponse({"erro": "Confira o WhatsApp: DDD + número."}, status_code=400)
        if not d.get("aceite"):
            return JSONResponse({"erro": "Marque que concorda em receber o aviso do lançamento."}, status_code=400)
        nivel = str(d.get("nivel", "")) if str(d.get("nivel", "")) in NIVEIS else ""
        interesses = ",".join(i for i in (d.get("interesses") or []) if i in INTERESSES)
        preco = str(d.get("preco", "")) if str(d.get("preco", "")) in PRECOS else ""
        origem = re.sub(r"[^\w\-. ]", "", str(d.get("origem", "")))[:40]
        novo = lista.guardar({"nome": nome, "email": email, "whatsapp": zap, "nivel": nivel, "interesses": interesses, "preco": preco, "origem": origem})
        return {"ok": True, "novo": novo, "total": lista.total()}

    def resumo(pessoas: list[dict]) -> dict:
        conta = lambda chave, opcoes, multi=False: {rot: sum(1 for p in pessoas if (k in (p[chave] or "").split(",") if multi else p[chave] == k))
                                                    for k, rot in opcoes.items()}
        return {"total": len(pessoas), "niveis": conta("nivel", NIVEIS), "interesses": conta("interesses", INTERESSES, True),
                "precos": conta("preco", PRECOS),
                "pagariam": sum(1 for p in pessoas if p["preco"] in ("29", "49", "79", "99")),
                "ultimos7": sum(1 for p in pessoas if p["criado"] >= datetime.fromtimestamp(time.time() - 7 * 86400).strftime("%Y-%m-%d"))}

    @app.get("/api/admin/radar")
    async def admin_lista(request: Request):
        if not eh_admin(request):
            return JSONResponse({"erro": "só o administrador"}, status_code=403)
        pessoas = lista.todos()
        return {**resumo(pessoas), "pessoas": [{**p, "interesses": [INTERESSES.get(i, i) for i in (p["interesses"] or "").split(",") if i],
                                                "nivel": NIVEIS.get(p["nivel"], ""), "preco": PRECOS.get(p["preco"], "")} for p in pessoas[:200]]}

    @app.get("/api/admin/radar.csv")
    async def admin_csv(request: Request):
        if not eh_admin(request):
            return JSONResponse({"erro": "só o administrador"}, status_code=403)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["Entrou em", "Nome", "E-mail", "WhatsApp", "Experiência", "Interesses", "Pagaria", "Origem"])
        for p in lista.todos():
            w.writerow([p["criado"], p["nome"], p["email"], p["whatsapp"], NIVEIS.get(p["nivel"], ""),
                        " / ".join(INTERESSES.get(i, i) for i in (p["interesses"] or "").split(",") if i), PRECOS.get(p["preco"], ""), p["origem"]])
        return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=lista-radar-cripto.csv"})
