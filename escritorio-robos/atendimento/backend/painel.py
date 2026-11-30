"""
Painel do Dono (/painel): o dono do negócio configura tudo pelo celular, sem mexer em arquivos.

  GET  /api/painel/negocios              lista dos andares (salão, loja...) com o que já está configurado
  GET  /api/painel/{slug}/cerebro        o que o atendente sabe: dados, regras, serviços e o texto livre
  POST /api/painel/{slug}/cerebro        salva (negocio.json + conhecimento.md) e o atendente já usa
  GET  /api/painel/{slug}/planilha/{t}   baixa a planilha atual (t = catalogo ou frete), só na loja
  POST /api/painel/{slug}/planilha/{t}   {conteudo, salvar}: confere a planilha e, se pedir, troca a atual
  GET  /api/painel/{slug}/whatsapp       situação do WhatsApp (sem mostrar o token) e o endereço do webhook
  POST /api/painel/{slug}/whatsapp       salva whatsapp.json (campo vazio = mantém o que já estava)
  POST /api/painel/{slug}/whatsapp/testar pergunta à Meta qual número é esse (confere token e ID)
  GET  /api/painel/{slug}/conversas      lista de conversas (?busca=)
  GET  /api/painel/{slug}/conversa       ?telefone= : todas as mensagens + orçamentos/horários do cliente
  POST /api/painel/{slug}/ensinar        {pergunta, resposta}: acrescenta ao conhecimento.md (o robô aprende)
  POST /api/painel/{slug}/orcamento      {numero, status}: vendido (fechado), não fechou (perdido) ou aberto
  GET  /api/painel/{slug}/relatorio      números da semana (?dias=7) comparados com a semana anterior
  POST /api/painel/{slug}/relatorio      manda o relatório agora no Telegram
  GET  /api/painel/audio                 como os áudios dos clientes estão sendo transcritos
  GET  /api/painel/ia                    qual IA está ligada (sem mostrar a chave)
  POST /api/painel/ia                    {provedor, chave, modelo}: testa, salva no ia.json e religa a IA

Toda escrita exige o cabeçalho X-Painel: 1. Um site estranho aberto no mesmo computador não consegue mandar
esse cabeçalho para o servidor local (o navegador bloqueia), então ninguém troca a sua chave por trás.
As rotas /api/ já pedem a senha do escritório quando o servidor roda com --senha.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import re
import secrets
import shutil
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse

import provedor_compat as pc

COLUNAS = {
    "catalogo": {"obrigatorias": ["sku", "nome", "preco"],
                 "todas": ["sku", "nome", "categoria", "unidade", "preco", "estoque", "peso_kg", "rendimento_m2", "sinonimos"],
                 "numeros": ["preco", "estoque", "peso_kg", "rendimento_m2"]},
    "frete": {"obrigatorias": ["bairro", "taxa_ate_500kg"],
              "todas": ["bairro", "taxa_ate_500kg", "taxa_acima_500kg", "prazo_dias"],
              "numeros": ["taxa_ate_500kg", "taxa_acima_500kg", "prazo_dias"]},
}
# nomes de coluna que as pessoas costumam usar no Excel -> nome que o robô entende
APELIDOS = {
    "codigo": "sku", "cod": "sku", "referencia": "sku", "ref": "sku", "produto": "nome", "descricao": "nome",
    "preco_unitario": "preco", "valor": "preco", "preco_r": "preco", "quantidade": "estoque", "qtd": "estoque",
    "saldo": "estoque", "peso": "peso_kg", "rendimento": "rendimento_m2", "outros_nomes": "sinonimos",
    "taxa": "taxa_ate_500kg", "frete": "taxa_ate_500kg", "taxa_caminhao": "taxa_acima_500kg", "prazo": "prazo_dias",
}
LIMITE_PLANILHA = 2_000_000          # 2 MB: dá para milhares de produtos


def _sem_acento(t: str) -> str:
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


def _coluna(nome: str) -> str:
    n = re.sub(r"[^a-z0-9]+", "_", _sem_acento(nome.strip().lower())).strip("_")
    return APELIDOS.get(n, n)


def _numero_ok(v: str) -> bool:
    v = v.strip().replace("R$", "").replace(" ", "")
    if not v:
        return True
    if "," in v:
        v = v.replace(".", "").replace(",", ".")
    try:
        float(v)
        return True
    except ValueError:
        return False


def conferir_planilha(tipo: str, texto: str) -> dict:
    """Lê o CSV do dono e diz, em português simples, o que está certo e o que precisa arrumar."""
    regra = COLUNAS[tipo]
    texto = texto.lstrip("﻿")
    primeira = texto.split("\n", 1)[0]
    sep = max([";", ",", "\t"], key=primeira.count)
    linhas = list(csv.reader(io.StringIO(texto), delimiter=sep))
    linhas = [l for l in linhas if any(c.strip() for c in l)]
    if not linhas:
        return {"ok": False, "problemas": ["A planilha está vazia."], "linhas": 0}
    cab = [_coluna(c) for c in linhas[0]]
    faltam = [c for c in regra["obrigatorias"] if c not in cab]
    if faltam:
        return {"ok": False, "linhas": 0, "colunas": cab,
                "problemas": [f"Faltou a coluna \"{c}\" na primeira linha." for c in faltam]
                + [f"A primeira linha precisa ter os nomes das colunas: {'; '.join(regra['todas'])}."]}
    problemas, avisos, dados, chaves = [], [], [], set()
    chave = regra["obrigatorias"][0]
    for n, l in enumerate(linhas[1:], start=2):
        r = {cab[i]: (l[i].strip() if i < len(l) else "") for i in range(len(cab)) if cab[i]}
        if not r.get(chave):
            problemas.append(f"Linha {n}: está sem \"{chave}\".")
            continue
        if r[chave].lower() in chaves:
            problemas.append(f"Linha {n}: \"{r[chave]}\" aparece repetido.")
        chaves.add(r[chave].lower())
        for c in regra["numeros"]:
            if c in r and not _numero_ok(r[c]):
                problemas.append(f"Linha {n}: \"{c}\" deveria ser um número e está \"{r[c]}\".")
        dados.append(r)
        if len(problemas) >= 12:
            problemas.append("... (parei de conferir aqui; arrume essas primeiro)")
            break
    extras = [c for c in cab if c and c not in regra["todas"]]
    if extras:
        avisos.append(f"Colunas que o robô não usa (podem ficar): {', '.join(extras)}.")
    opcionais = [c for c in regra["todas"] if c not in cab]
    if opcionais:
        avisos.append(f"Colunas que não vieram (o robô funciona sem elas): {', '.join(opcionais)}.")
    if tipo == "catalogo" and dados:
        sem_estoque = sum(1 for r in dados if r.get("estoque", "1").strip() in ("0", "0,0", "0.0"))
        if sem_estoque:
            avisos.append(f"{sem_estoque} produto(s) com estoque zero: o robô avisa o cliente que está em falta.")
    if not dados:
        problemas.append("Não achei nenhuma linha de dados abaixo dos nomes das colunas.")
    # já devolve no formato que o robô lê (separado por ; e com os nomes de coluna certos)
    saida = io.StringIO()
    w = csv.writer(saida, delimiter=";", lineterminator="\n")
    usadas = [c for c in regra["todas"] if c in cab]
    w.writerow(usadas)
    for r in dados:
        w.writerow([r.get(c, "") for c in usadas])
    return {"ok": not problemas, "problemas": problemas, "avisos": avisos, "linhas": len(dados),
            "colunas": usadas, "amostra": dados[:5], "csv": saida.getvalue()}


def _salvar_texto(arq: Path, texto: str):
    """Guarda uma cópia da versão anterior (.anterior) e grava a nova de uma vez (sem arquivo pela metade)."""
    if arq.exists():
        shutil.copy2(arq, arq.with_name(arq.name + ".anterior"))
    tmp = arq.with_name(arq.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, arq)


def _salvar_json(arq: Path, dados: dict, privado=False):
    _salvar_texto(arq, json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
    if privado:
        try:
            os.chmod(arq, 0o600)
            os.chmod(arq.with_name(arq.name + ".anterior"), 0o600)
        except OSError:
            pass


def _mascara(v: str) -> str:
    return f"…{v[-4:]}" if v and len(v) > 8 else ("configurado" if v else "")


def _texto(v, limite=400) -> str:
    return str(v if v is not None else "").strip()[:limite]


def _num(v, padrao=0.0, minimo=0.0, maximo=1e9) -> float:
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        return padrao
    return max(minimo, min(maximo, x))


def _id_servico(nome: str, usados: set) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", _sem_acento(nome.lower())).strip("_")[:24] or "servico"
    sid, k = base, 2
    while sid in usados:
        sid, k = f"{base}_{k}", k + 1
    return sid


PAGINA_PRIVACIDADE = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Privacidade do atendimento</title><style>body{font:16px/1.6 system-ui,sans-serif;color:#1d2731;max-width:720px;margin:0 auto;padding:24px 16px}
h1{font-size:24px}h2{font-size:18px;margin-top:28px}li{margin:6px 0}.nota{color:#5b6875;font-size:14px}</style></head><body>
<h1>Como cuidamos dos seus dados no atendimento pelo WhatsApp</h1>
<p>O atendimento é feito por uma assistente virtual (inteligência artificial) e, quando você pede ou quando é preciso, por uma pessoa da equipe.</p>
<ul>
<li><b>O que guardamos:</b> seu nome e telefone do WhatsApp, as mensagens da conversa (áudios viram texto), horários marcados e orçamentos.</li>
<li><b>Para quê:</b> responder suas dúvidas, marcar e lembrar horários, fazer e acompanhar orçamentos.</li>
<li><b>Com quem:</b> o texto das mensagens é processado por um serviço de inteligência artificial contratado pelo negócio, só para gerar as respostas. Não vendemos seus dados.</li>
<li><b>Seus direitos (LGPD):</b> pedir uma cópia, correção ou a exclusão dos seus dados. É só mandar <b>"apagar meus dados"</b> no WhatsApp.</li>
<li><b>Mensagens automáticas:</b> lembretes e avisos sobre seus horários e orçamentos. Se não quiser receber, é só responder pedindo.</li>
</ul>
{blocos}
<p class="nota">Atendimento automático por Escritório dos Robôs.</p></body></html>"""


def registrar_painel(app: FastAPI, servicos: list):
    import servico as _sv

    def todos():                                    # os negócios de verdade (sem a demonstração), inclusive assinantes novos
        return [s for s in _sv.REG.values() if not s.demo]

    def achar(slug):
        s = _sv.REG.get(slug)
        return s if s and not s.demo else None

    def visiveis(request: Request):
        c = getattr(request.state, "cliente", None)
        if c:
            s = achar(c["slug"])
            return [s] if s else []
        return todos()

    def escrita_ok(request: Request) -> bool:
        return request.headers.get("x-painel") == "1"

    def recusa():
        return JSONResponse({"erro": "pedido recusado (abra pelo Painel do Dono)"}, status_code=403)

    def nao_achei():
        return JSONResponse({"erro": "negócio não encontrado"}, status_code=404)

    async def avisar(s):
        try:
            await s.transmitir()
        except Exception:
            pass

    @app.get("/painel")
    async def painel_pagina():
        return RedirectResponse("/painel.html")

    @app.get("/api/painel/negocios")
    async def negocios(request: Request):
        out = []
        for s in visiveis(request):
            out.append({"slug": s.slug, "nome": s.neg["nome"], "ramo": s.neg.get("ramo", "salao"),
                        "atendente": s.neg.get("atendente", ""), "modo": s.at.modo, "provedor": s.at.provedor,
                        "whatsapp": bool(s.wa), "andar": {"loja": "#loja", "consultorio": "#consultorio"}.get(s.neg.get("ramo"), "#atendimento"),
                        "erro_ia": s.at.erro_ia, "suspenso": s.suspenso,
                        "exemplo": s.slug in ("atendimento", "loja", "consultorio")})
        c = getattr(request.state, "cliente", None)
        return {"negocios": out, "admin": bool(getattr(request.state, "admin", True)), "assinante": bool(c),
                "conta": {"negocio": c["negocio"], "status": c["status"]} if c else None}

    # ---------------- cérebro ----------------
    @app.get("/api/painel/{slug}/cerebro")
    async def cerebro(slug: str):
        s = achar(slug)
        if not s:
            return nao_achei()
        n = s.neg
        try:
            conhecimento = (s.base / "conhecimento.md").read_text(encoding="utf-8")
        except OSError:
            conhecimento = ""
        d = {"ramo": n.get("ramo", "salao"), "nome": n.get("nome", ""), "tipo": n.get("tipo", ""), "endereco": n.get("endereco", ""),
             "telefone": n.get("telefone", ""), "atendente": n.get("atendente", ""), "tom": n.get("tom", ""),
             "politicas": n.get("politicas", []), "horario": n.get("horario", {}), "conhecimento": conhecimento,
             "espera_dono_minutos": n.get("espera_dono_minutos", 10), "guardar_conversas_dias": n.get("guardar_conversas_dias", 180),
             "aviso_ia": n.get("aviso_ia", True)}
        if d["ramo"] == "loja":
            d.update({k: n.get(k, v) for k, v in (("desconto_maximo_percentual", 5), ("frete_gratis_acima", 0),
                                                   ("validade_orcamento_dias", 5), ("perda_padrao_percentual", 10),
                                                   ("cobrar_orcamento_horas", 20), ("cobrar_de_novo_dias", 3))})
        else:
            d["servicos"] = [{"id": x["id"], "nome": x["nome"], "preco": x["preco"], "duracao": x["duracao"]} for x in n.get("servicos", [])]
            d["retorno_dias"] = n.get("retorno_dias", 35)
            d["retorno_por_dia"] = n.get("retorno_por_dia", 10)
            d["convenios"] = n.get("convenios", [])
            d["pix_chave"] = n.get("pix_chave", "")
            d["sinal_percentual"] = n.get("sinal_percentual", 0)
            d["sinal_a_partir_de"] = n.get("sinal_a_partir_de", 150)
        return d

    @app.post("/api/painel/{slug}/cerebro")
    async def salvar_cerebro(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        d = await request.json()
        n = s.neg
        novo = dict(n)
        for k, lim in (("nome", 80), ("tipo", 80), ("endereco", 160), ("telefone", 40), ("atendente", 30), ("tom", 400)):
            if k in d:
                novo[k] = _texto(d[k], lim) or n.get(k, "")
        if "politicas" in d:
            novo["politicas"] = [_texto(p, 300) for p in d["politicas"] if _texto(p)][:30]
        if "espera_dono_minutos" in d:
            novo["espera_dono_minutos"] = int(_num(d["espera_dono_minutos"], 10, 1, 240))
        if "guardar_conversas_dias" in d:
            novo["guardar_conversas_dias"] = int(_num(d["guardar_conversas_dias"], 180, 0, 3650))
        if "aviso_ia" in d:
            novo["aviso_ia"] = bool(d["aviso_ia"])
        if isinstance(d.get("horario"), dict):
            h = {}
            for dia in ("seg", "ter", "qua", "qui", "sex", "sab", "dom"):
                v = d["horario"].get(dia)
                ok = isinstance(v, list) and len(v) == 2 and all(re.fullmatch(r"\d{2}:\d{2}", str(x)) for x in v) and v[0] < v[1]
                h[dia] = [str(v[0]), str(v[1])] if ok else None
            novo["horario"] = h
        if n.get("ramo") == "loja":
            for k, lo, hi in (("desconto_maximo_percentual", 0, 50), ("frete_gratis_acima", 0, 1e7),
                              ("validade_orcamento_dias", 1, 60), ("perda_padrao_percentual", 0, 50),
                              ("cobrar_orcamento_horas", 0, 24 * 30), ("cobrar_de_novo_dias", 0, 30)):
                if k in d:
                    v = _num(d[k], n.get(k, 0), lo, hi)
                    novo[k] = int(v) if float(v).is_integer() else v
        else:
            for k, lo, hi in (("retorno_dias", 0, 365), ("retorno_por_dia", 1, 200), ("sinal_percentual", 0, 100), ("sinal_a_partir_de", 0, 1e6)):
                if k in d:
                    novo[k] = int(_num(d[k], n.get(k, 0), lo, hi))
            if "pix_chave" in d:
                novo["pix_chave"] = _texto(d["pix_chave"], 120)
            if isinstance(d.get("convenios"), list) and n.get("ramo") == "consultorio":
                novo["convenios"] = [_texto(c, 60) for c in d["convenios"] if _texto(c)][:40]
        if n.get("ramo") != "loja" and isinstance(d.get("servicos"), list):
            antigos = {x["id"]: x for x in n.get("servicos", [])}
            lista, usados = [], set()
            for x in d["servicos"][:60]:
                nome = _texto(x.get("nome"), 60)
                if not nome:
                    continue
                sid = x.get("id") if x.get("id") in antigos and x.get("id") not in usados else _id_servico(nome, usados | set(antigos))
                usados.add(sid)
                lista.append({**antigos.get(sid, {}), "id": sid, "nome": nome, "preco": _num(x.get("preco"), 0, 0, 1e6),
                              "duracao": int(_num(x.get("duracao"), 30, 10, 600))})
            if not lista:
                return JSONResponse({"erro": "Deixe pelo menos um serviço."}, status_code=400)
            novos = [x["id"] for x in lista if x["id"] not in antigos]
            ids = {x["id"] for x in lista}
            profs = []
            for p in n.get("profissionais", []):           # serviço novo: todos fazem (dá para ajustar depois)
                profs.append({**p, "servicos": [sid for sid in p["servicos"] if sid in ids] + novos})
            novo["servicos"], novo["profissionais"] = lista, profs
        _salvar_json(s.base / "negocio.json", novo)
        if "conhecimento" in d:
            _salvar_texto(s.base / "conhecimento.md", str(d["conhecimento"])[:60000])
        n.clear()
        n.update(novo)                       # o mesmo dicionário que o atendente e a agenda usam
        s.at.recarregar_instrucoes()
        await avisar(s)
        return {"ok": True, "mensagem": f"Salvo! {n.get('atendente') or 'O atendente'} já responde com as informações novas."}

    # ---------------- planilhas (loja) ----------------
    @app.get("/api/painel/{slug}/planilha/{tipo}")
    async def baixar_planilha(slug: str, tipo: str):
        s = achar(slug)
        if not s or tipo not in COLUNAS or s.neg.get("ramo") != "loja":
            return nao_achei()
        arq = s.base / f"{tipo}.csv"
        texto = arq.read_text(encoding="utf-8-sig") if arq.exists() else ";".join(COLUNAS[tipo]["todas"]) + "\n"
        return PlainTextResponse("﻿" + texto, media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{tipo}.csv"'})

    @app.post("/api/painel/{slug}/planilha/{tipo}")
    async def enviar_planilha(slug: str, tipo: str, request: Request):
        s = achar(slug)
        if not s or tipo not in COLUNAS or s.neg.get("ramo") != "loja":
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        d = await request.json()
        texto = str(d.get("conteudo", ""))
        if len(texto) > LIMITE_PLANILHA:
            return JSONResponse({"ok": False, "problemas": ["A planilha passou de 2 MB. Mande só as colunas que o robô usa."]})
        res = conferir_planilha(tipo, texto)
        csv_novo = res.pop("csv", "")
        if d.get("salvar") and res["ok"]:
            _salvar_texto(s.base / f"{tipo}.csv", csv_novo)
            res["salvo"] = True
            res["mensagem"] = (f"Pronto! {res['linhas']} {'produtos' if tipo == 'catalogo' else 'bairros'} no ar. "
                               "Os vendedores já usam os valores novos na próxima mensagem.")
            await avisar(s)
        return res

    # ---------------- WhatsApp ----------------
    def rota_webhook(s) -> str:
        return "/webhook/whatsapp" if s.slug == "atendimento" else f"/webhook/whatsapp-{s.slug}"

    def ler_wa(s) -> dict:
        try:
            return json.load(open(s.base / "whatsapp.json", encoding="utf-8"))
        except Exception:
            return {}

    @app.get("/api/painel/{slug}/whatsapp")
    async def ver_whatsapp(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        c = ler_wa(s)
        base = s.neg.get("url_publica") or os.environ.get("ESCRITORIO_URL") or str(request.base_url).rstrip("/")
        return {"ligado": bool(s.wa), "phone_number_id": c.get("phone_number_id", ""), "token": _mascara(c.get("token", "")),
                "app_secret": _mascara(c.get("app_secret", "")), "verify_token": c.get("verify_token", ""),
                "versao": c.get("versao", "v21.0"), "modelo_cobranca": c.get("modelo_cobranca", ""), "modelo_retorno": c.get("modelo_retorno", ""),
                "modelo_lembrete": c.get("modelo_lembrete", ""), "modelo_vaga": c.get("modelo_vaga", ""), "webhook": base.rstrip("/") + rota_webhook(s),
                "publico": base.startswith("https://"), "url_publica": s.neg.get("url_publica", "")}

    @app.post("/api/painel/{slug}/whatsapp")
    async def salvar_whatsapp(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        d = await request.json()
        c = ler_wa(s)
        if d.get("desligar"):
            if (s.base / "whatsapp.json").exists():
                os.replace(s.base / "whatsapp.json", s.base / "whatsapp.json.anterior")
            s.wa = None
            await avisar(s)
            return {"ok": True, "mensagem": "WhatsApp desligado. Só o simulador responde agora."}
        for k in ("token", "phone_number_id", "app_secret"):
            v = re.sub(r"\s+", "", str(d.get(k, "")))
            if v:
                c[k] = v[:600]
        for k in ("modelo_cobranca", "modelo_retorno", "modelo_lembrete", "modelo_vaga"):
            if k in d:
                c[k] = re.sub(r"[^a-z0-9_]", "", str(d[k]).strip().lower())[:60]
        if not c.get("verify_token"):
            c["verify_token"] = "robos-" + secrets.token_urlsafe(9)
        c.setdefault("versao", "v21.0")
        if not c.get("token") or not c.get("phone_number_id"):
            return JSONResponse({"erro": "Preencha o token e o ID do número."}, status_code=400)
        _salvar_json(s.base / "whatsapp.json", c, privado=True)
        if "url_publica" in d:
            url = _texto(d["url_publica"], 200).rstrip("/")
            if url and not url.startswith("https://"):
                return JSONResponse({"erro": "O endereço público precisa começar com https://"}, status_code=400)
            novo = {**s.neg, "url_publica": url}
            _salvar_json(s.base / "negocio.json", novo)
            s.neg.update(novo)
        s.wa = s._config_whatsapp()
        await avisar(s)
        return {"ok": True, "mensagem": "Salvo! Agora toque em \"Testar\" para conferir com a Meta."}

    @app.post("/api/painel/{slug}/whatsapp/testar")
    async def testar_whatsapp(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        c = ler_wa(s)
        if not c.get("token") or not c.get("phone_number_id"):
            return {"ok": False, "mensagem": "Salve o token e o ID do número primeiro."}
        url = (f"{(os.environ.get('ESCRITORIO_GRAPH_URL') or 'https://graph.facebook.com').rstrip('/')}/{c.get('versao', 'v21.0')}/{c['phone_number_id']}"
               "?fields=display_phone_number,verified_name,quality_rating")

        def perguntar():
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {c['token']}"})
            try:
                with urllib.request.urlopen(req, timeout=15) as r:
                    return True, json.loads(r.read())
            except urllib.error.HTTPError as e:
                try:
                    return False, json.loads(e.read()).get("error", {})
                except Exception:
                    return False, {"message": f"HTTP {e.code}"}
            except Exception as e:
                return False, {"message": str(e)}

        ok, r = await asyncio.to_thread(perguntar)
        if ok:
            return {"ok": True, "mensagem": f"Funcionou! Número {r.get('display_phone_number', '?')} · "
                                            f"{r.get('verified_name', '')}. Falta só cadastrar o webhook na Meta (passo 4)."}
        msg = str(r.get("message", ""))
        if r.get("code") == 190 or "token" in msg.lower():
            dica = "O token está errado ou venceu. Gere um token permanente (usuário do sistema) e cole de novo."
        elif r.get("code") in (100, 803) or "does not exist" in msg:
            dica = "O ID do número está errado. Copie o \"Identificação do número de telefone\" (só números) na tela da API do WhatsApp."
        else:
            dica = "A Meta não respondeu como esperado."
        return {"ok": False, "mensagem": f"{dica} (Meta: {msg[:160]})"}

    # ---------------- conversas (histórico) ----------------
    @app.get("/api/painel/{slug}/conversas")
    async def conversas(slug: str, busca: str = ""):
        s = achar(slug)
        if not s:
            return nao_achei()
        return {"conversas": s.ag.lista_conversas(busca.strip()[:60])}

    @app.get("/api/painel/{slug}/conversa")
    async def conversa(slug: str, telefone: str):
        s = achar(slug)
        if not s:
            return nao_achei()
        out = {"telefone": telefone, "mensagens": s.ag.mensagens_de(telefone), "teste": telefone.startswith("sim-")}
        if hasattr(s.ag, "orcamentos_do_telefone"):
            out["orcamentos"] = s.ag.orcamentos_do_telefone(telefone)
        else:
            out["horarios"] = [{"id": a["id"], "quando": a.get("quando", a["inicio"]), "servico": a["servico_nome"],
                                "profissional": a["profissional"], "status": a["status"], "sinal": a.get("sinal", 0),
                                "sinal_pago": bool(a.get("sinal_pago"))} for a in s.ag.do_cliente(telefone)]
        return out

    @app.post("/api/painel/{slug}/ensinar")
    async def ensinar(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        d = await request.json()
        pergunta, resposta = _texto(d.get("pergunta"), 500), _texto(d.get("resposta"), 1500)
        if not resposta:
            return JSONResponse({"erro": "Escreva a resposta certa."}, status_code=400)
        arq = s.base / "conhecimento.md"
        atual = arq.read_text(encoding="utf-8") if arq.exists() else ""
        titulo = "## Respostas ensinadas pelo dono"
        if titulo not in atual:
            atual = atual.rstrip() + f"\n\n{titulo}\n(quando o cliente perguntar algo parecido, responda assim)\n"
        linha = (f"- Pergunta: \"{pergunta}\"\n  Resposta certa: {resposta}\n" if pergunta else f"- {resposta}\n")
        _salvar_texto(arq, atual.rstrip("\n") + "\n" + linha)
        s.at.recarregar_instrucoes()
        return {"ok": True, "mensagem": "Aprendido! Da próxima vez o robô responde assim. Está no fim de \"O que o atendente sabe\" (aba Cérebro)."}

    @app.post("/api/painel/{slug}/orcamento")
    async def status_orcamento(slug: str, request: Request):
        s = achar(slug)
        if not s or not hasattr(s.ag, "mudar_status"):
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        d = await request.json()
        try:
            r = s.ag.mudar_status(int(d.get("numero", 0)), str(d.get("status", "")), _texto(d.get("motivo"), 60))
        except Exception as erro:
            return JSONResponse({"erro": str(erro)}, status_code=400)
        await avisar(s)
        return {"ok": True, **r}

    @app.post("/api/painel/{slug}/apagar-cliente")
    async def apagar_cliente(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        tel = str((await request.json()).get("telefone", ""))
        if not tel:
            return JSONResponse({"erro": "faltou o telefone"}, status_code=400)
        n = s.ag.apagar_cliente(tel)
        s.chat_sim.pop(tel, None)
        for d in (s.at.contexto, s.at.ofertas_vaga, s.at.ultimas, s.at.pedidos_pessoa, s.at.estado_demo):
            d.pop(tel, None)
        await avisar(s)
        return {"ok": True, "mensagem": f"Apagado: {sum(n.values())} registros deste cliente.", "detalhes": n}

    @app.get("/privacidade")
    async def privacidade(n: str = ""):
        from html import escape as e
        from fastapi.responses import HTMLResponse
        blocos = "".join(
            f"<h2>{e(s.neg['nome'])}</h2><p>{e(s.neg.get('endereco', ''))} · {e(s.neg.get('telefone', ''))}</p>"
            f"<p>Conversas guardadas por <b>{int(s.neg.get('guardar_conversas_dias', 180)) or 'tempo indeterminado'}"
            f"{' dias' if int(s.neg.get('guardar_conversas_dias', 180)) else ''}</b>; horários e orçamentos ficam como registro do negócio.</p>"
            for s in ([achar(n)] if achar(n) else [x for x in todos() if x.slug in ("atendimento", "loja", "consultorio")]))
        return HTMLResponse(PAGINA_PRIVACIDADE.replace("{blocos}", blocos))

    @app.post("/api/painel/{slug}/sinal")
    async def sinal(slug: str, request: Request):
        s = achar(slug)
        if not s or not hasattr(s.ag, "marcar_sinal"):
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        d = await request.json()
        try:
            a = s.ag.marcar_sinal(int(d.get("id", 0)), bool(d.get("pago", True)))
        except Exception as erro:
            return JSONResponse({"erro": str(erro)}, status_code=400)
        s.ag.registrar_mensagem(a["telefone"], a["nome"], "sistema", ("✅ Sinal recebido: " if a["sinal_pago"] else "↩️ Sinal desmarcado: ")
                                + f"{a['servico_nome']} {a['quando']}")
        await avisar(s)
        return {"ok": True}

    # ---------------- relatório ----------------
    @app.get("/api/painel/{slug}/relatorio")
    async def relatorio(slug: str, dias: int = 7):
        s = achar(slug)
        if not s:
            return nao_achei()
        r = await asyncio.to_thread(s.relatorio, max(1, min(int(dias), 90)))
        r["telegram"] = bool(s.telegram and s.telegram.ativo)
        r["texto"] = s.texto_relatorio(r)
        return r

    @app.post("/api/painel/{slug}/relatorio")
    async def relatorio_telegram(slug: str, request: Request):
        s = achar(slug)
        if not s:
            return nao_achei()
        if not escrita_ok(request):
            return recusa()
        if not (s.telegram and s.telegram.ativo):
            return {"ok": False, "mensagem": "O Telegram não está configurado (veja \"Avisos no Telegram\" no README)."}
        await asyncio.to_thread(s.telegram.enviar, s.texto_relatorio(s.relatorio(7)))
        return {"ok": True, "mensagem": "Enviado para o seu Telegram."}

    @app.get("/api/painel/audio")
    async def audio_situacao():
        import audio
        return {"opcoes": audio.opcoes()}

    # ---------------- IA ----------------
    @app.get("/api/painel/ia")
    async def ver_ia():
        cfg = pc.ler_config_ia()
        lista = todos()
        s = lista[0] if lista else None
        return {"provedor": cfg.get("provedor", ""), "modelo": cfg.get("modelo", ""), "chave": _mascara(cfg.get("chave", "")),
                "endereco": cfg.get("base_url", ""), "modo": s.at.modo if s else "demo", "descricao": s.at.provedor if s else "",
                "erro": s.at.erro_ia if s else None,
                "variavel_ambiente": bool(os.environ.get("ATENDIMENTO_PROVEDOR") or os.environ.get("ANTHROPIC_API_KEY"))}

    @app.post("/api/painel/ia")
    async def salvar_ia(request: Request):
        if not escrita_ok(request) or not getattr(request.state, "admin", True):
            return recusa()
        d = await request.json()
        provedor = str(d.get("provedor", "")).lower()
        chave = re.sub(r"\s+", "", str(d.get("chave", ""))).strip("'\"")
        modelo = _texto(d.get("modelo"), 60)

        def religar():
            lista = todos()
            for s in lista:
                s.at.ligar_ia()
            return lista[0].at if lista else None

        if provedor == "nenhuma":
            if os.path.exists(pc.ARQUIVO_IA):
                os.replace(pc.ARQUIVO_IA, pc.ARQUIVO_IA + ".anterior")
            await asyncio.to_thread(religar)
            for s in todos():
                await avisar(s)
            return {"ok": True, "mensagem": "IA desligada: os atendentes usam o menu de demonstração (sem custo)."}
        if provedor not in ("qwen", "claude"):
            return JSONResponse({"erro": "Escolha Qwen ou Claude."}, status_code=400)
        if not chave and pc.ler_config_ia().get("provedor") == provedor:
            chave = pc.ler_config_ia().get("chave", "")            # só trocou o modelo: usa a chave salva
        if len(chave) < 10:
            return {"ok": False, "mensagem": "Cole a chave inteira (ela costuma começar com sk-)."}
        if provedor == "qwen":
            url, modelo_ok, relatorio = await asyncio.to_thread(pc.resolver_qwen, chave, modelo or "qwen-plus")
            if not url:
                pista = pc.pista_da_chave(chave)
                return {"ok": False, "mensagem": ("A chave não funcionou." + (f" Atenção: a chave {pista}." if pista else "")),
                        "detalhes": relatorio}
            cfg = {"provedor": "qwen", "chave": chave, "base_url": url, "modelo": modelo_ok}
        else:
            def conferir():
                import anthropic
                anthropic.Anthropic(api_key=chave).models.list()
            try:
                await asyncio.to_thread(conferir)
            except Exception as erro:
                return {"ok": False, "mensagem": f"A chave do Claude não funcionou ({type(erro).__name__})."}
            cfg = {"provedor": "claude", "chave": chave}
        with open(pc.ARQUIVO_IA, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        try:
            os.chmod(pc.ARQUIVO_IA, 0o600)
        except OSError:
            pass
        at = await asyncio.to_thread(religar)
        for s in todos():
            await avisar(s)
        if at and at.modo == "ia":
            return {"ok": True, "mensagem": f"IA ligada: {at.provedor}. Teste mandando uma mensagem na aba Robôs."}
        return {"ok": False, "mensagem": f"Salvei, mas a IA não ligou: {at.erro_ia if at else 'sem atendentes'}"}

    return achar
