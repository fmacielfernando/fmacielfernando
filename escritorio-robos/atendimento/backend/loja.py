"""
Ramo "loja": catálogo, estoque, frete e orçamentos, lidos de planilhas (CSV do Excel, separado por ";").

  loja/catalogo.csv  sku;nome;categoria;unidade;preco;estoque;peso_kg;rendimento_m2;sinonimos
                     (rendimento_m2 = quantos m² uma unidade cobre: caixa de piso 1,44; saco de argamassa 4; tijolo 0,04)
  loja/frete.csv     bairro;taxa_ate_500kg;taxa_acima_500kg;prazo_dias
  loja/negocio.json  nome, regras (desconto máximo, frete grátis acima de, validade do orçamento...)

As planilhas são relidas sozinhas quando o arquivo muda: dá para atualizar preço e estoque com o servidor ligado.
"""
from __future__ import annotations

import csv
import difflib
import json
import math
import os
import re
import secrets
from datetime import timedelta

from agenda import Agenda, ErroAgenda
from atendente import Atendente, _esquema, moeda, normal


def numero(txt) -> float:
    """'1.234,56' ou '1234.56' -> 1234.56 (planilhas brasileiras usam vírgula)."""
    t = str(txt or "").strip().replace("R$", "").replace(" ", "")
    if not t:
        return 0.0
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return 0.0


class LojaDados(Agenda):
    """Usa a mesma base da agenda (conversas, eventos) e acrescenta catálogo, frete e orçamentos."""

    def __init__(self, caminho: str, negocio: dict, pasta: str, agora=None):
        super().__init__(caminho, negocio, **({"agora": agora} if agora else {}))
        self.pasta = pasta
        self._cache = {}
        with self.trava:
            self.con.executescript(
                """
                CREATE TABLE IF NOT EXISTS orcamentos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT UNIQUE NOT NULL,
                    telefone TEXT NOT NULL, nome TEXT NOT NULL, itens TEXT NOT NULL,
                    subtotal REAL NOT NULL, desconto REAL NOT NULL, frete REAL NOT NULL, total REAL NOT NULL,
                    bairro TEXT, prazo_dias INTEGER, peso_kg REAL, validade TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'aberto', criado_em TEXT NOT NULL
                );
                """
            )
            colunas = {r[1] for r in self.con.execute("PRAGMA table_info(orcamentos)")}
            for col in ("cobrado_em", "cobrado2_em", "motivo"):     # bancos antigos: colunas novas
                if col not in colunas:
                    self.con.execute(f"ALTER TABLE orcamentos ADD COLUMN {col} TEXT")
            self.con.commit()

    # ---------- planilhas ----------
    def _planilha(self, nome: str) -> list[dict]:
        arq = os.path.join(self.pasta, nome)
        try:
            mtime = os.path.getmtime(arq)
        except OSError:
            return []
        if self._cache.get(nome, (None,))[0] != mtime:
            with open(arq, encoding="utf-8-sig", newline="") as f:
                amostra = f.read(2048)
                f.seek(0)
                sep = ";" if amostra.count(";") >= amostra.count(",") else ","
                linhas = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f, delimiter=sep)]
            self._cache[nome] = (mtime, linhas)
        return self._cache[nome][1]

    def produtos(self) -> list[dict]:
        out = []
        for r in self._planilha("catalogo.csv"):
            if not r.get("sku"):
                continue
            out.append({"sku": r["sku"], "nome": r.get("nome", ""), "categoria": r.get("categoria", ""),
                        "unidade": r.get("unidade", "unidade"), "preco": numero(r.get("preco")),
                        "estoque": numero(r.get("estoque")), "peso_kg": numero(r.get("peso_kg")),
                        "rendimento_m2": numero(r.get("rendimento_m2")), "sinonimos": r.get("sinonimos", "")})
        return out

    def produto(self, sku: str) -> dict:
        for p in self.produtos():
            if p["sku"].lower() == str(sku).strip().lower():
                return p
        raise ErroAgenda(f"Não achei o produto de código '{sku}'. Use buscar_produtos para achar o código certo.")

    def buscar(self, termo: str, categoria: str = "", n: int = 8) -> list[dict]:
        toks = [w for w in re.findall(r"[a-z0-9]+", normal(termo)) if len(w) > 1]
        res = []
        for p in self.produtos():
            if categoria and normal(categoria) not in normal(p["categoria"]):
                continue
            alvo = normal(f"{p['nome']} {p['sinonimos']} {p['categoria']}")
            palavras = alvo.replace(",", " ").split()
            pts = 0.0
            for t in toks:
                if t in palavras:
                    pts += 2
                elif t in alvo:
                    pts += 1
                elif difflib.get_close_matches(t, palavras, n=1, cutoff=0.8):      # erro de digitação
                    pts += 0.8
            if pts > 0:
                res.append((pts, p["estoque"] > 0, p))
        res.sort(key=lambda x: (-x[0], not x[1], x[2]["preco"]))
        return [{k: v for k, v in p.items() if k != "sinonimos"} for _, _, p in res[:n]]

    def fretes(self) -> list[dict]:
        return [{"bairro": r.get("bairro", ""), "ate_500": numero(r.get("taxa_ate_500kg")),
                 "acima_500": numero(r.get("taxa_acima_500kg")), "prazo": int(numero(r.get("prazo_dias")) or 1)}
                for r in self._planilha("frete.csv") if r.get("bairro")]

    def frete(self, bairro: str, peso_kg: float, valor_compra: float = 0) -> dict:
        b = normal(bairro)
        if b in ("", "retirada", "retirar", "retirar na loja", "retira"):
            return {"bairro": "Retirada na loja", "valor": 0.0, "prazo_dias": 0, "observacao": "sem custo"}
        tabela = self.fretes()
        nomes = {normal(f["bairro"]): f for f in tabela}
        achado = nomes.get(b) or next((f for k, f in nomes.items() if b in k or k in b), None)
        if not achado:
            perto = difflib.get_close_matches(b, list(nomes), n=1, cutoff=0.7)
            achado = nomes[perto[0]] if perto else None
        if not achado:
            raise ErroAgenda("Não entregamos nesse bairro ou não achei o nome. Bairros atendidos: "
                             + ", ".join(f["bairro"] for f in tabela) + ".")
        valor = achado["ate_500"] if peso_kg <= 500 else achado["acima_500"]
        gratis = self.neg.get("frete_gratis_acima") or 0
        obs = ""
        if gratis and valor_compra >= gratis:
            obs, valor = f"frete grátis (compra acima de {moeda(gratis)})", 0.0
        return {"bairro": achado["bairro"], "valor": valor, "prazo_dias": achado["prazo"],
                "veiculo": "carro pequeno" if peso_kg <= 500 else "caminhão", "observacao": obs}

    # ---------- cálculo e orçamento ----------
    def quantidade(self, sku: str, area_m2: float, perda_percentual: float | None = None, demaos: int = 1) -> dict:
        p = self.produto(sku)
        if not p["rendimento_m2"]:
            raise ErroAgenda(f"{p['nome']} não tem rendimento por m² cadastrado: calcule pela necessidade do cliente.")
        perda = self.neg.get("perda_padrao_percentual", 10) if perda_percentual is None else perda_percentual
        total_m2 = area_m2 * max(1, int(demaos or 1)) * (1 + perda / 100)
        qtd = math.ceil(total_m2 / p["rendimento_m2"] - 1e-9)
        return {"sku": p["sku"], "produto": p["nome"], "area_m2": area_m2, "demaos": max(1, int(demaos or 1)),
                "perda_percentual": perda, "m2_com_perda": round(total_m2, 2), "rendimento_por_unidade_m2": p["rendimento_m2"],
                "quantidade": qtd, "unidade": p["unidade"], "preco_unitario": p["preco"], "subtotal": round(qtd * p["preco"], 2),
                "estoque": p["estoque"], "tem_estoque": p["estoque"] >= qtd}

    def orcar(self, telefone: str, nome: str, itens: list, bairro: str, desconto_percentual: float = 0) -> dict:
        if not itens:
            raise ErroAgenda("O orçamento precisa de pelo menos um item.")
        limite = self.neg.get("desconto_maximo_percentual", 0)
        if desconto_percentual > limite:
            raise ErroAgenda(f"Desconto acima de {limite}% precisa de aprovação do vendedor: monte sem desconto extra e use chamar_humano.")
        linhas, faltas, peso = [], [], 0.0
        for it in itens:
            p = self.produto(it.get("sku", ""))
            q = float(it.get("quantidade", 0))
            if q <= 0:
                raise ErroAgenda(f"Quantidade inválida para {p['nome']}.")
            if q > p["estoque"]:
                faltas.append(f"{p['nome']}: pediu {q:g}, temos {p['estoque']:g}")
            linhas.append({"sku": p["sku"], "produto": p["nome"], "unidade": p["unidade"], "quantidade": q,
                           "preco_unitario": p["preco"], "total": round(q * p["preco"], 2)})
            peso += q * p["peso_kg"]
        if faltas:
            raise ErroAgenda("Estoque insuficiente: " + "; ".join(faltas) + ". Ofereça a quantidade disponível ou um similar.")
        subtotal = round(sum(l["total"] for l in linhas), 2)
        desconto = round(subtotal * desconto_percentual / 100, 2)
        fr = self.frete(bairro, peso, subtotal - desconto)
        total = round(subtotal - desconto + fr["valor"], 2)
        agora = self.agora()
        validade = (agora + timedelta(days=self.neg.get("validade_orcamento_dias", 5))).strftime("%Y-%m-%d")
        token = secrets.token_urlsafe(9)
        with self.trava:
            cur = self.con.execute(
                "INSERT INTO orcamentos (token, telefone, nome, itens, subtotal, desconto, frete, total, bairro, prazo_dias, peso_kg, validade, criado_em)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (token, telefone, nome or "Cliente", json.dumps(linhas, ensure_ascii=False), subtotal, desconto, fr["valor"], total,
                 fr["bairro"], fr["prazo_dias"], round(peso, 1), validade, agora.strftime("%Y-%m-%d %H:%M")))
            self.con.commit()
            numero_orc = 1000 + cur.lastrowid
        base = (self.neg.get("url_publica") or os.environ.get("ESCRITORIO_URL") or "").rstrip("/")
        return {"numero": numero_orc, "itens": linhas, "subtotal": subtotal, "desconto": desconto, "frete": fr,
                "total": total, "peso_kg": round(peso, 1), "validade": validade[8:10] + "/" + validade[5:7],
                "link": f"{base}/orcamento/{token}"}

    def orcamento_por_token(self, token: str) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM orcamentos WHERE token = ?", (token,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["itens"] = json.loads(d["itens"])
        d["numero"] = 1000 + d["id"]
        return d

    def do_cliente(self, telefone: str) -> list[dict]:          # (na loja: orçamentos do cliente)
        with self.trava:
            rows = self.con.execute("SELECT id, total, validade, status, criado_em, token FROM orcamentos WHERE telefone = ?"
                                    " ORDER BY id DESC LIMIT 5", (telefone,)).fetchall()
        return [{"numero": 1000 + r["id"], "total": r["total"], "validade": r["validade"], "status": r["status"],
                 "criado_em": r["criado_em"], "link": f"/orcamento/{r['token']}"} for r in rows]

    # ---------- acompanhamento de orçamentos ----------
    def para_cobrar(self, horas: float) -> list[dict]:
        """Orçamentos abertos, ainda válidos, sem acompanhamento, feitos há pelo menos N horas e sem mensagem
        do cliente depois deles (se o cliente voltou a falar, a conversa já está andando)."""
        if not horas or horas <= 0:
            return []
        agora = self.agora()
        limite = (agora - timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M")
        with self.trava:
            rows = self.con.execute(
                "SELECT * FROM orcamentos WHERE status = 'aberto' AND cobrado_em IS NULL AND criado_em <= ? AND validade >= ?",
                (limite, agora.strftime("%Y-%m-%d"))).fetchall()
        out = []
        for r in rows:
            ultima = self.ultima_do_cliente(r["telefone"])
            if ultima and ultima.strftime("%Y-%m-%d %H:%M") > r["criado_em"]:
                continue
            if any(o["id"] > r["id"] for o in out if o["telefone"] == r["telefone"]):
                continue
            out = [o for o in out if o["telefone"] != r["telefone"]]       # só o orçamento mais novo de cada cliente
            out.append({**dict(r), "numero": 1000 + r["id"]})
        return out

    def para_cobrar_de_novo(self, dias: float) -> list[dict]:
        """Segundo lembrete: já recebeu o primeiro há N dias, continua aberto e válido, e o cliente não respondeu."""
        if not dias or dias <= 0:
            return []
        agora = self.agora()
        limite = (agora - timedelta(days=dias)).strftime("%Y-%m-%d %H:%M")
        with self.trava:
            rows = self.con.execute(
                "SELECT * FROM orcamentos WHERE status = 'aberto' AND cobrado_em IS NOT NULL AND cobrado_em NOT LIKE '%sem envio%' "
                "AND cobrado2_em IS NULL AND cobrado_em <= ? AND validade >= ?", (limite, agora.strftime("%Y-%m-%d"))).fetchall()
        out = []
        for r in rows:
            ultima = self.ultima_do_cliente(r["telefone"])
            if ultima and ultima.strftime("%Y-%m-%d %H:%M") > r["cobrado_em"][:16]:
                continue
            out.append({**dict(r), "numero": 1000 + r["id"]})
        return out

    def marcar_cobrado2(self, oid: int, como: str = ""):
        with self.trava:
            self.con.execute("UPDATE orcamentos SET cobrado2_em = ? WHERE id = ?", (self.agora().strftime("%Y-%m-%d %H:%M") + como, oid))
            self.con.commit()

    def motivos_perda(self, ini, fim) -> dict:
        with self.trava:
            rows = self.con.execute("SELECT COALESCE(motivo, 'sem motivo') m, COUNT(*) n FROM orcamentos WHERE status = 'perdido' "
                                    "AND criado_em >= ? AND criado_em < ? GROUP BY m ORDER BY n DESC",
                                    (ini.strftime("%Y-%m-%d %H:%M"), fim.strftime("%Y-%m-%d %H:%M:%S"))).fetchall()
        return {r["m"]: r["n"] for r in rows}

    def marcar_cobrado(self, oid: int, como: str = ""):
        with self.trava:
            self.con.execute("UPDATE orcamentos SET cobrado_em = ? WHERE id = ?", (self.agora().strftime("%Y-%m-%d %H:%M") + como, oid))
            self.con.commit()

    def mudar_status(self, numero: int, status: str, motivo: str = "") -> dict:
        """O dono marca no painel: vendido (fechado), não fechou (perdido) ou de volta para aberto."""
        if status not in ("aberto", "fechado", "perdido"):
            raise ErroAgenda("status inválido")
        with self.trava:
            cur = self.con.execute("UPDATE orcamentos SET status = ?, motivo = ? WHERE id = ?",
                                   (status, (motivo or "")[:60] if status == "perdido" else None, int(numero) - 1000))
            self.con.commit()
        if not cur.rowcount:
            raise ErroAgenda("Orçamento não encontrado.")
        return {"numero": int(numero), "status": status}

    def relatorio(self, ini, fim) -> dict:
        r = super().relatorio(ini, fim)
        a, b = ini.strftime("%Y-%m-%d %H:%M"), fim.strftime("%Y-%m-%d %H:%M:%S")
        with self.trava:
            q = lambda sql, *args: self.con.execute(sql, args).fetchone()
            orc = q("SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orcamentos WHERE criado_em >= ? AND criado_em < ?", a, b)
            ven = q("SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orcamentos WHERE status = 'fechado' AND criado_em >= ? AND criado_em < ?", a, b)
            cob = q("SELECT COUNT(*) FROM orcamentos WHERE cobrado_em >= ? AND cobrado_em < ? AND cobrado_em NOT LIKE '%sem envio%'", a, b)[0]
            rec = q("SELECT COUNT(*), COALESCE(SUM(total), 0) FROM orcamentos WHERE status = 'fechado' AND cobrado_em IS NOT NULL "
                    "AND cobrado_em NOT LIKE '%sem envio%' AND criado_em >= ? AND criado_em < ?", a, b)
        r.update({"orcamentos": orc[0], "valor_orcado": round(orc[1], 2), "vendidos": ven[0], "valor_vendido": round(ven[1], 2),
                  "acompanhamentos": cob, "recuperados": rec[0], "valor_recuperado": round(rec[1], 2)})
        r["garantido"] = round(rec[1], 2)
        r["motivos_perda"] = self.motivos_perda(ini, fim)
        return r

    def orcamentos_do_telefone(self, telefone: str) -> list[dict]:
        with self.trava:
            rows = self.con.execute("SELECT id, total, validade, status, criado_em, token, cobrado_em, cobrado2_em, motivo FROM orcamentos "
                                    "WHERE telefone = ? ORDER BY id DESC LIMIT 20", (telefone,)).fetchall()
        return [{"numero": 1000 + r["id"], "total": r["total"], "validade": r["validade"], "status": r["status"],
                 "criado_em": r["criado_em"], "cobrado_em": r["cobrado_em"], "cobrado2_em": r["cobrado2_em"], "motivo": r["motivo"],
                 "link": f"/orcamento/{r['token']}"} for r in rows]

    def precisam_lembrete(self) -> list[dict]:
        return []

    def aguardando_confirmacao(self, telefone: str):
        return None

    def painel(self, pendencias: int) -> dict:
        hoje = self.agora().strftime("%Y-%m-%d")
        with self.trava:
            orcs = self.con.execute("SELECT id, nome, total, bairro, status FROM orcamentos WHERE criado_em LIKE ? ORDER BY id DESC",
                                    (f"{hoje}%",)).fetchall()
            clientes = self.con.execute("SELECT COUNT(DISTINCT telefone) FROM eventos WHERE tipo='recebida' AND ts LIKE ?", (f"{hoje}%",)).fetchone()[0]
            msgs = self.con.execute("SELECT COUNT(*) FROM eventos WHERE tipo='recebida' AND ts LIKE ?", (f"{hoje}%",)).fetchone()[0]
        total = sum(o["total"] for o in orcs)
        prods = self.produtos()
        falta = sum(1 for p in prods if p["estoque"] <= 0)
        medio = total / len(orcs) if orcs else 0
        return {
            "hud": [
                {"rotulo": "Clientes hoje", "valor": str(clientes), "sub": f"{msgs} mensagens recebidas"},
                {"rotulo": "Orçado hoje", "valor": moeda(total), "sub": f"{len(orcs)} orçamentos · ticket médio {moeda(medio)}", "cor": "up"},
                {"rotulo": "Catálogo", "valor": f"{len(prods)} produtos", "sub": f"{falta} em falta · {pendencias} esperando o vendedor", "pequeno": True},
            ],
            "tv": {"titulo": "ORÇAMENTOS DE HOJE", "vazio": "Nenhum orçamento ainda hoje.",
                   "linhas": [{"a": f"nº {1000 + o['id']}", "b": f"{o['nome'].split()[0]} · {o['bairro'] or 'retirada'}",
                               "c": moeda(o["total"]), "ok": o["status"] == "fechado"} for o in orcs],
                   "rodape": f"{len(orcs)} orçamentos · {moeda(total)} orçados hoje"},
            "painel": {"titulo": "LOJA · orçado hoje pelos robôs", "grande": moeda(total),
                       "sub": f"{len(orcs)} orçamentos · {clientes} clientes atendidos · {pendencias} esperando o vendedor"},
        }


def _objeto(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


FERRAMENTAS_LOJA = [
    {"name": "buscar_produtos", "strict": True,
     "description": "Procura produtos no catálogo (entende sinônimos e erros de digitação). Devolve código (sku), preço, unidade, estoque e peso. Use sempre antes de falar de preço ou estoque.",
     "input_schema": _esquema({"termo": {"type": "string", "description": "O que o cliente pediu, ex.: 'argamassa porcelanato'."},
                               "categoria": {"type": "string", "description": "Opcional (ex.: Tintas, Hidráulica). Vazio para todas."}})},
    {"name": "calcular_quantidade", "strict": True,
     "description": "Converte área em quantidade de um produto (piso, revestimento, argamassa, rejunte, tinta, tijolo, telha...), com perda e demãos.",
     "input_schema": _esquema({"sku": {"type": "string"},
                               "area_m2": {"type": "number", "description": "Área em m² (ex.: sala 4x5 = 20)."},
                               "perda_percentual": {"type": "number", "description": "Perda em %. Use 10 para piso reto, 15 para diagonal; 0 para tinta."},
                               "demaos": {"type": "integer", "description": "Demãos (tinta: normalmente 2). Use 1 para os outros produtos."}})},
    {"name": "calcular_frete", "strict": True,
     "description": "Valor e prazo da entrega para um bairro, pelo peso total. Use 'retirada' se o cliente for buscar na loja.",
     "input_schema": _esquema({"bairro": {"type": "string"}, "peso_kg": {"type": "number"},
                               "valor_compra": {"type": "number", "description": "Valor dos produtos (para checar frete grátis)."}})},
    {"name": "montar_orcamento", "strict": True,
     "description": "Gera o orçamento oficial (número, validade e link para imprimir/PDF). Use depois que o cliente confirmou os itens e o bairro (ou retirada).",
     "input_schema": _esquema({
         "itens": {"type": "array", "items": _objeto({"sku": {"type": "string"}, "quantidade": {"type": "number"}})},
         "bairro": {"type": "string", "description": "Bairro de entrega ou 'retirada'."},
         "desconto_percentual": {"type": "number", "description": "Desconto em %. Só dentro do limite da loja; 0 se não houver."},
         "nome_cliente": {"type": "string"}})},
    {"name": "meus_orcamentos", "strict": True,
     "description": "Orçamentos já feitos para ESTE cliente (número, total, validade, link).",
     "input_schema": _esquema({})},
    {"name": "chamar_humano", "strict": True,
     "description": ("Passa a conversa para o vendedor. Use quando o cliente insistir em falar com uma pessoa, pedir desconto acima do limite, "
                     "for um pedido muito grande ou de empresa, houver reclamação séria, ou você não tiver a informação."),
     "input_schema": _esquema({"motivo": {"type": "string", "description": "Resumo curto para o vendedor."}})},
]


class AtendenteLoja(Atendente):
    FERRAMENTAS = FERRAMENTAS_LOJA
    ROBO_DA_FERRAMENTA = {"buscar_produtos": "catalogo", "calcular_quantidade": "orcamentos", "calcular_frete": "entregas",
                          "montar_orcamento": "orcamentos", "meus_orcamentos": "orcamentos", "chamar_humano": "humano"}
    ROBOS_FUNCOES = {"recepcao": "Atendimento", "catalogo": "Estoque", "orcamentos": "Orçamentos",
                     "entregas": "Entregas", "humano": "Vendedor"}

    def instrucoes(self, neg: dict) -> str:
        from atendente import ler_conhecimento
        dados = json.dumps({k: neg.get(k) for k in ("nome", "tipo", "endereco", "telefone", "horario", "politicas",
                                                    "desconto_maximo_percentual", "frete_gratis_acima", "validade_orcamento_dias")},
                           ensure_ascii=False, sort_keys=True)
        nome = neg.get("atendente", "Beto")
        return f"""Você é {nome}, vendedor do {neg['nome']} ({neg['tipo']}) no WhatsApp. Tom: {neg['tom']}.

Como atender:
- Converse como um vendedor experiente e simpático: entenda a obra do cliente, faça as perguntas que faltam (medidas,
  ambiente interno ou externo, bairro de entrega) e recomende o produto certo e os complementares (ex.: porcelanato pede
  argamassa AC-III, rejunte e nivelador). Mensagens curtas, como no WhatsApp.
- Preço, estoque e frete vêm SEMPRE das ferramentas (buscar_produtos, calcular_frete). Nunca invente preço, produto,
  estoque, prazo ou desconto. Se um produto não existir, ofereça o similar que a busca encontrar.
- Quantidades: use calcular_quantidade a partir da área (multiplique largura x comprimento) e explique a conta em uma linha.
- Orçamento: quando o cliente quiser, confirme os itens, as quantidades e o bairro (ou retirada) e use montar_orcamento.
  Depois mande o resumo (itens principais, frete, total, validade) e o link do orçamento.
- Desconto: só dentro do limite da loja (veja abaixo). Acima disso, diga que vai consultar o vendedor e use chamar_humano.
- Se perguntarem se você é um robô, diga com naturalidade que é o assistente virtual da loja e continue ajudando.
- Nunca fale de pedidos ou dados de outros clientes. Assuntos fora da loja: responda com gentileza que só pode ajudar com a loja.
- Chame o vendedor (chamar_humano) na hora se o cliente pedir para falar com uma pessoa; e também se:
  pedir desconto acima do limite; for pedido muito grande ou de empresa; reclamação séria; ou você não tiver a informação.
  Nunca diga que chamou alguém sem usar a ferramenta.

Informações da loja (JSON):
{dados}

Base de conhecimento escrita pelo dono:
{ler_conhecimento(self.pasta) or "(vazia)"}"""

    def _executar(self, telefone, nome, ferramenta, entrada):
        if ferramenta == "chamar_humano":
            return super()._executar(telefone, nome, ferramenta, entrada)
        ag: LojaDados = self.ag
        try:
            if ferramenta == "buscar_produtos":
                out = ag.buscar(entrada.get("termo", ""), entrada.get("categoria", ""))
                if not out:
                    out = {"resultado": "nenhum produto encontrado", "categorias": sorted({p["categoria"] for p in ag.produtos()})}
            elif ferramenta == "calcular_quantidade":
                out = ag.quantidade(entrada["sku"], float(entrada["area_m2"]), entrada.get("perda_percentual"), entrada.get("demaos") or 1)
            elif ferramenta == "calcular_frete":
                out = ag.frete(entrada.get("bairro", ""), float(entrada.get("peso_kg") or 0), float(entrada.get("valor_compra") or 0))
            elif ferramenta == "montar_orcamento":
                out = ag.orcar(telefone, entrada.get("nome_cliente") or nome, entrada.get("itens") or [], entrada.get("bairro", ""),
                               float(entrada.get("desconto_percentual") or 0))
                self.aviso("orcamentos", "orcamento", telefone, nome, f"Orçamento nº {out['numero']}: {moeda(out['total'])} ({len(out['itens'])} itens)")
            elif ferramenta == "meus_orcamentos":
                out = ag.do_cliente(telefone)
            else:
                return f"Ferramenta desconhecida: {ferramenta}", True
            return json.dumps(out, ensure_ascii=False), False
        except ErroAgenda as e:
            return str(e), True
        except (KeyError, ValueError, TypeError) as e:
            return f"Entrada inválida: {e}", True

    # ---- sem IA: menu simples (procurar produto, frete, orçamentos, vendedor) ----
    def _responder_demo(self, telefone, nome, texto) -> str:
        ag: LojaDados = self.ag
        t = normal(texto)
        st = self.estado_demo.get(telefone, {"passo": "menu"})
        robo, resp = "recepcao", None
        if t in ("menu", "voltar", "0", "oi", "ola", "bom dia", "boa tarde", "boa noite"):
            st = {"passo": "menu"}
        if st["passo"] == "menu" and t == "1":
            st, resp = {"passo": "busca"}, "O que você procura? (ex.: cimento, porcelanato, tinta branca)"
        elif st["passo"] == "busca" and len(t) >= 2:
            robo = "catalogo"
            achados = ag.buscar(texto, n=6)
            resp = ("Encontrei:\n" + "\n".join(f"• {p['nome']}: {moeda(p['preco'])}/{p['unidade']} ({p['estoque']:g} em estoque)" for p in achados)
                    + "\n\nPara um orçamento completo, responda 4 que um vendedor monta para você.") if achados else "Não achei. Tente outro nome."
            st = {"passo": "menu"}
        elif st["passo"] == "menu" and t == "2":
            st, resp = {"passo": "frete"}, "Qual o seu bairro?"
        elif st["passo"] == "frete" and len(t) >= 2:
            robo = "entregas"
            try:
                f = ag.frete(texto, 100)
                resp = f"Entrega em {f['bairro']}: {moeda(f['valor'])} até 500 kg, em {f['prazo_dias']} dia(s) útil(eis). Acima de {moeda(ag.neg.get('frete_gratis_acima', 0))} o frete é grátis."
            except ErroAgenda as e:
                resp = str(e)
            st = {"passo": "menu"}
        elif st["passo"] == "menu" and t == "3":
            robo = "orcamentos"
            meus = ag.do_cliente(telefone)
            resp = ("Seus orçamentos:\n" + "\n".join(f"• nº {o['numero']}: {moeda(o['total'])}, válido até {o['validade'][8:10]}/{o['validade'][5:7]}" for o in meus)) if meus else "Você ainda não tem orçamentos."
        elif st["passo"] == "menu" and t == "4":
            self.estado_demo[telefone] = {"passo": "menu"}
            return self.chamar_dono(telefone, nome, "Cliente quer falar com um vendedor.")
        if resp is None:
            resp, st = (f"Oi{', ' + nome.split()[0] if nome else ''}! Aqui é o {self.neg['nome']} 👷\nResponda com o número:\n"
                        "1 - Procurar produto e preço\n2 - Valor da entrega\n3 - Meus orçamentos\n4 - Falar com um vendedor"), {"passo": "menu"}
        self.estado_demo[telefone] = st
        self.aviso(robo, "resposta", telefone, nome, resp)
        return resp
