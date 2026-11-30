"""
Plataforma: os clientes que assinam o sistema (cada um com o seu negócio, login e robôs), os planos e as faturas.

Etapa 1 (esta): pagamentos registrados à mão pelo administrador (ex.: recebeu o Pix, marca "pago").
Etapa 2: o Asaas cria as cobranças e avisa o sistema sozinho (campos gateway_* já existem nas tabelas).

Situações de um cliente:
  teste      dentro dos dias de teste grátis
  ativo      em dia
  atrasado   fatura vencida, ainda dentro da tolerância (robôs funcionando)
  suspenso   passou da tolerância: robôs pausados (as mensagens vão para o dono responder pelo painel)
  cancelado  cancelou (vale até o fim do período pago) ou foi cancelado pelo administrador

Rotas (só o administrador):
  GET  /admin                              página do administrador
  GET  /api/admin/resumo                   números do mês
  GET  /api/admin/clientes                 lista (?status=, ?busca=)
  POST /api/admin/clientes                 cria cliente + negócio (devolve a senha inicial)
  GET  /api/admin/clientes/{id}            detalhe com faturas e eventos
  POST /api/admin/clientes/{id}            ações: plano, teste, pausar, reativar, cancelar, senha, dados, excluir
  POST /api/admin/clientes/{id}/fatura     gera a fatura do próximo período
  POST /api/admin/faturas/{id}             marca paga / cancela / estorna
  GET  /api/admin/faturas                  todas (?status=, ?mes=AAAA-MM)
  GET/POST /api/admin/planos               planos e preços
  GET/POST /api/admin/config               nome, Pix, tolerância, dias de teste, suporte
Rotas do cliente (o assinante logado):
  GET  /api/conta                          plano, situação, faturas, como pagar
  POST /api/conta/cancelar                 cancela no fim do período pago (motivo)
  POST /api/conta/senha                    troca a senha
"""
from __future__ import annotations

import asyncio
import base64
import calendar
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

RAMOS = {"salao": "Salão / barbearia / estética", "loja": "Loja de material de construção", "consultorio": "Consultório odontológico"}
RESERVADOS = {"admin", "painel", "api", "ws", "demo", "entrar", "sair", "orcamento", "webhook", "privacidade", "conta",
              "atendimento", "loja", "consultorio", "modelos"}
MOTIVOS_CANCELAMENTO = ["Preço", "Não usei o suficiente", "O robô não atendeu bem", "Fechei ou vendi o negócio",
                        "Fui para outro sistema", "Outro"]
CONFIG_PADRAO = {"nome": "Escritório dos Robôs", "pix_chave": "", "pix_nome": "", "tolerancia_dias": 5, "teste_dias": 7,
                 "suporte": "", "gerar_fatura_dias_antes": 5}
PLANOS_EXEMPLO = [
    ("Essencial", 197.0, "1 negócio · atendimento com IA · agenda ou orçamento · lembretes (preço de exemplo: edite)"),
    ("Completo", 297.0, "Tudo do Essencial + relatório semanal, lista de espera, acompanhamento de orçamentos (preço de exemplo)"),
    ("Premium", 497.0, "Tudo do Completo + áudio, leitura de fotos e suporte prioritário (preço de exemplo)"),
]


def _agora() -> datetime:
    return datetime.now()


def _hoje() -> date:
    return _agora().date()


def mais_um_mes(d: date) -> date:
    m = d.month % 12 + 1
    a = d.year + (1 if d.month == 12 else 0)
    return date(a, m, min(d.day, calendar.monthrange(a, m)[1]))


def slug_de(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:30] or "negocio"


def hash_senha(senha: str, sal: str | None = None) -> str:
    sal = sal or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal.encode(), 200_000).hex()
    return f"{sal}${h}"


def senha_confere(senha: str, guardado: str) -> bool:
    try:
        sal, _ = guardado.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_senha(senha, sal), guardado)


class Plataforma:
    def __init__(self, pasta: str | Path, origem_exemplos: Path):
        self.pasta = Path(pasta)
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.dir_clientes = self.pasta / "clientes"
        self.dir_clientes.mkdir(exist_ok=True)
        self.origem = origem_exemplos                       # pasta escritorio-robos (exemplos de cada ramo)
        self.trava = threading.RLock()
        self.con = sqlite3.connect(str(self.pasta / "plataforma.db"), check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS planos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, preco REAL NOT NULL, descricao TEXT,
                ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT UNIQUE NOT NULL, negocio TEXT NOT NULL, ramo TEXT NOT NULL,
                dono TEXT, email TEXT UNIQUE NOT NULL, telefone TEXT, documento TEXT, senha TEXT NOT NULL,
                plano_id INTEGER, preco REAL NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'teste',
                criado_em TEXT NOT NULL, teste_ate TEXT, proxima_cobranca TEXT, cancelar_em TEXT, cancelado_em TEXT,
                motivo_cancelamento TEXT, pausado_manual INTEGER NOT NULL DEFAULT 0, observacoes TEXT,
                gateway_cliente TEXT, gateway_assinatura TEXT, excluido INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS faturas (
                id INTEGER PRIMARY KEY AUTOINCREMENT, cliente_id INTEGER NOT NULL, valor REAL NOT NULL, vencimento TEXT NOT NULL,
                periodo_ate TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pendente',   -- pendente | pago | vencido | cancelado | estornado
                pago_em TEXT, metodo TEXT, obs TEXT, criado_em TEXT NOT NULL, gateway_id TEXT, link TEXT
            );
            CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, cliente_id INTEGER, tipo TEXT NOT NULL, texto TEXT
            );
            CREATE TABLE IF NOT EXISTS ajustes (chave TEXT PRIMARY KEY, valor TEXT);
            """
        )
        if "gateway_ativa" not in {r[1] for r in self.con.execute("PRAGMA table_info(clientes)")}:
            self.con.execute("ALTER TABLE clientes ADD COLUMN gateway_ativa INTEGER NOT NULL DEFAULT 0")
        if not self.con.execute("SELECT COUNT(*) FROM planos").fetchone()[0]:
            for nome, preco, desc in PLANOS_EXEMPLO:
                self.con.execute("INSERT INTO planos (nome, preco, descricao, criado_em) VALUES (?,?,?,?)", (nome, preco, desc, self._ts()))
        self.con.commit()
        self.segredo = self._ajuste("segredo") or self._ajuste("segredo", secrets.token_hex(32))

    # ---------- utilidades ----------
    @staticmethod
    def _ts() -> str:
        return _agora().strftime("%Y-%m-%d %H:%M:%S")

    def _ajuste(self, chave, valor=None):
        with self.trava:
            if valor is not None:
                self.con.execute("INSERT OR REPLACE INTO ajustes (chave, valor) VALUES (?,?)", (chave, valor))
                self.con.commit()
                return valor
            r = self.con.execute("SELECT valor FROM ajustes WHERE chave = ?", (chave,)).fetchone()
        return r[0] if r else None

    def config(self) -> dict:
        try:
            return {**CONFIG_PADRAO, **json.loads(self._ajuste("config") or "{}")}
        except ValueError:
            return dict(CONFIG_PADRAO)

    def salvar_config(self, d: dict) -> dict:
        c = self.config()
        for k in ("nome", "pix_chave", "pix_nome", "suporte"):
            if k in d:
                c[k] = str(d[k]).strip()[:120]
        for k, lo, hi in (("tolerancia_dias", 0, 60), ("teste_dias", 0, 90), ("gerar_fatura_dias_antes", 0, 30)):
            if k in d:
                try:
                    c[k] = max(lo, min(hi, int(float(d[k]))))
                except ValueError:
                    pass
        self._ajuste("config", json.dumps(c, ensure_ascii=False))
        return c

    # ---------- Asaas ----------
    def asaas_config(self, publico: bool = True) -> dict:
        try:
            c = json.loads(self._ajuste("asaas") or "{}")
        except ValueError:
            c = {}
        c.setdefault("ambiente", "sandbox")
        c.setdefault("forma", "UNDEFINED")
        if not c.get("webhook_token"):
            c["webhook_token"] = secrets.token_urlsafe(32)
            self._ajuste("asaas", json.dumps(c))
        if publico:
            ch = c.get("chave", "")
            c = {**c, "chave": (ch[:10] + "…" + ch[-4:]) if len(ch) > 16 else ("configurada" if ch else ""), "ligado": bool(ch)}
        return c

    def salvar_asaas(self, d: dict) -> dict:
        import asaas
        c = self.asaas_config(publico=False)
        if d.get("desligar"):
            c["chave"] = ""
            self._ajuste("asaas", json.dumps(c))
            return {"ok": True, "mensagem": "Asaas desligado: os pagamentos voltam a ser registrados à mão."}
        if d.get("ambiente") in asaas.URLS:
            c["ambiente"] = d["ambiente"]
        if d.get("forma") in asaas.FORMAS:
            c["forma"] = d["forma"]
        chave = re.sub(r"\s+", "", str(d.get("chave", "")))
        if chave:
            c["chave"] = chave
        if not c.get("chave"):
            raise HTTPException(400, "Cole a chave de API do Asaas.")
        try:
            msg = asaas.Asaas(c["chave"], c["ambiente"]).testar()
        except asaas.ErroAsaas as e:
            return {"ok": False, "mensagem": f"A chave não funcionou: {e}"}
        self._ajuste("asaas", json.dumps(c))
        return {"ok": True, "mensagem": "Asaas conectado: " + msg + "."}

    def asaas(self):
        import asaas
        c = self.asaas_config(publico=False)
        return asaas.Asaas(c["chave"], c["ambiente"]) if c.get("chave") else None

    def ativar_cobranca(self, cid: int) -> dict:
        """Cria (ou recria) a assinatura mensal no Asaas. A primeira cobrança vence no fim do teste / do período já pago."""
        import asaas as asa
        api = self.asaas()
        if not api:
            raise HTTPException(400, "Conecte o Asaas em Configurações primeiro.")
        c = self.cliente(cid)
        if not c["preco"]:
            raise HTTPException(400, "Escolha um plano com preço para o cliente.")
        if len("".join(ch for ch in (c["documento"] or "") if ch.isdigit())) not in (11, 14):
            raise HTTPException(400, "Para cobrar pelo Asaas, preencha o CPF ou CNPJ do cliente (em Dados).")
        if c["gateway_ativa"] and c["gateway_assinatura"]:
            return {"ok": True, "mensagem": "Este cliente já é cobrado pelo Asaas."}
        hoje = _hoje()
        venc = max(date.fromisoformat(c["teste_ate"] if c["status"] == "teste" and c["teste_ate"] else (c["proxima_cobranca"] or hoje.isoformat())), hoje)
        try:
            cli = c["gateway_cliente"] or api.criar_cliente(c)
            plano = self.plano(c["plano_id"]) if c["plano_id"] else None
            sub = api.criar_assinatura(cli, c["preco"], venc.isoformat(), f"{self.config()['nome']} · plano {plano['nome'] if plano else ''} · {c['negocio']}",
                                       f"cliente-{cid}", self.asaas_config(publico=False)["forma"])
        except asa.ErroAsaas as e:
            raise HTTPException(400, f"O Asaas recusou: {e}")
        with self.trava:
            self.con.execute("UPDATE clientes SET gateway_cliente = ?, gateway_assinatura = ?, gateway_ativa = 1 WHERE id = ?", (cli, sub["id"], cid))
            # faturas manuais em aberto saem: daqui em diante quem cobra é o Asaas
            self.con.execute("UPDATE faturas SET status = 'cancelado', obs = 'substituída pela cobrança do Asaas' "
                             "WHERE cliente_id = ? AND status IN ('pendente', 'vencido') AND gateway_id IS NULL", (cid,))
            self.con.commit()
        self.evento(cid, "asaas", f"Assinatura criada no Asaas · R$ {c['preco']:.2f}/mês · 1ª cobrança {venc:%d/%m}")
        self.sincronizar(cid)
        return {"ok": True, "mensagem": f"Cobrança automática ligada. A primeira vence em {venc:%d/%m/%Y}."}

    def _parar_cobranca(self, c: dict, a_partir_de: str):
        """Cancelamento: a assinatura do Asaas para; cobranças em aberto a partir da data saem."""
        api = self.asaas()
        if not (api and c.get("gateway_ativa") and c.get("gateway_assinatura")):
            return
        import asaas as asa
        try:
            for p in api.pagamentos(c["gateway_assinatura"]):
                if p.get("status") in ("PENDING", "OVERDUE") and p.get("dueDate", "") >= a_partir_de:
                    api.cancelar_pagamento(p["id"])
            api.cancelar_assinatura(c["gateway_assinatura"])
            self.evento(c["id"], "asaas", "Assinatura cancelada no Asaas")
        except asa.ErroAsaas as e:
            self.evento(c["id"], "asaas_erro", f"Não consegui cancelar no Asaas: {e} (cancele lá pelo painel do Asaas)")
        self.con.execute("UPDATE clientes SET gateway_ativa = 0 WHERE id = ?", (c["id"],))

    def _marcar_pago(self, f: dict, valor: float, metodo: str, pago_em: str | None = None):
        self.con.execute("UPDATE faturas SET status = 'pago', pago_em = ?, metodo = ?, valor = ? WHERE id = ?",
                         (pago_em or self._ts(), metodo[:30], round(valor, 2), f["id"]))
        c = self.cliente(f["cliente_id"])
        atual = date.fromisoformat(c["proxima_cobranca"]) if c["proxima_cobranca"] else _hoje()
        nova = max(atual, date.fromisoformat(f["periodo_ate"]))
        self.con.execute("UPDATE clientes SET proxima_cobranca = ?, status = CASE WHEN status IN ('cancelado') THEN status ELSE 'ativo' END "
                         "WHERE id = ?", (nova.isoformat(), f["cliente_id"]))
        self.evento(f["cliente_id"], "pagamento", f"R$ {valor:.2f} via {metodo} · pago até {nova:%d/%m/%Y}")

    def registrar_pagamento_asaas(self, cid: int, p: dict) -> str:
        """Cria ou atualiza a fatura a partir de um pagamento do Asaas (do webhook ou da conferência periódica)."""
        import asaas as asa
        novo = asa.SITUACAO.get(p.get("status", ""), "pendente")
        if p.get("deleted"):
            novo = "cancelado"
        metodo = {"PIX": "Pix", "BOLETO": "boleto", "CREDIT_CARD": "cartão", "UNDEFINED": "Asaas"}.get(p.get("billingType", ""), "Asaas")
        with self.trava:
            f = self.con.execute("SELECT * FROM faturas WHERE gateway_id = ?", (p["id"],)).fetchone()
            if not f:
                venc = p.get("dueDate") or _hoje().isoformat()
                fid = self.con.execute("INSERT INTO faturas (cliente_id, valor, vencimento, periodo_ate, status, criado_em, gateway_id, link, obs) "
                                       "VALUES (?,?,?,?,?,?,?,?,?)",
                                       (cid, float(p.get("value") or 0), venc, mais_um_mes(date.fromisoformat(venc)).isoformat(),
                                        "pendente", self._ts(), p["id"], p.get("invoiceUrl"), "Asaas")).lastrowid
                f = self.con.execute("SELECT * FROM faturas WHERE id = ?", (fid,)).fetchone()
                self.evento(cid, "fatura", f"Cobrança do Asaas: R$ {float(p.get('value') or 0):.2f}, vence {venc[8:10]}/{venc[5:7]}")
            f = dict(f)
            self.con.execute("UPDATE faturas SET link = COALESCE(?, link), valor = CASE WHEN status = 'pago' THEN valor ELSE ? END, "
                             "vencimento = CASE WHEN status = 'pago' THEN vencimento ELSE ? END WHERE id = ?",
                             (p.get("invoiceUrl"), float(p.get("value") or f["valor"]), p.get("dueDate") or f["vencimento"], f["id"]))
            if novo == "pago" and f["status"] != "pago":
                quando = (p.get("clientPaymentDate") or p.get("paymentDate") or _hoje().isoformat()) + " 12:00:00"
                self._marcar_pago(f, float(p.get("value") or f["valor"]), metodo, quando)
            elif novo != "pago" and novo != f["status"]:
                if f["status"] == "pago" and novo in ("pendente", "vencido"):
                    novo = f["status"]                              # não "despaga" por atraso de evento
                if novo != f["status"]:
                    self.con.execute("UPDATE faturas SET status = ? WHERE id = ?", (novo, f["id"]))
                    self.evento(cid, novo if novo in ("estornado", "cancelado") else "fatura", f"Asaas: fatura de R$ {f['valor']:.2f} {novo}")
            self.con.commit()
        return novo

    def sincronizar(self, cid: int | None = None) -> int:
        """Confere no Asaas as cobranças das assinaturas (garante tudo certo mesmo se algum aviso do webhook se perder)."""
        api = self.asaas()
        if not api:
            return 0
        import asaas as asa
        with self.trava:
            rows = self.con.execute("SELECT id, gateway_assinatura FROM clientes WHERE excluido = 0 AND gateway_assinatura IS NOT NULL"
                                    + (" AND id = ?" if cid else ""), (cid,) if cid else ()).fetchall()
        n = 0
        for r in rows:
            try:
                for p in api.pagamentos(r["gateway_assinatura"]):
                    self.registrar_pagamento_asaas(r["id"], p)
                    n += 1
            except asa.ErroAsaas as e:
                self._ajuste("asaas_erro", f"{_agora():%d/%m %H:%M}: {e}")
        return n

    def evento_asaas(self, corpo: dict) -> str:
        """Webhook do Asaas."""
        p = corpo.get("payment") or {}
        if not p.get("id"):
            return "ignorado"
        with self.trava:
            r = self.con.execute("SELECT id FROM clientes WHERE (gateway_assinatura = ? AND ? != '') OR gateway_cliente = ? OR ? = 'cliente-' || id",
                                 (p.get("subscription") or "", p.get("subscription") or "", p.get("customer") or "",
                                  p.get("externalReference") or "")).fetchone()
        if not r:
            return "cliente não encontrado"
        if corpo.get("event") == "PAYMENT_DELETED":
            p = {**p, "deleted": True}
        resultado = self.registrar_pagamento_asaas(r["id"], p)
        self.atualizar_situacoes()
        return resultado

    def evento(self, cliente_id, tipo, texto=""):
        with self.trava:
            self.con.execute("INSERT INTO eventos (ts, cliente_id, tipo, texto) VALUES (?,?,?,?)", (self._ts(), cliente_id, tipo, texto[:300]))
            self.con.commit()

    # ---------- sessão do cliente (cookie assinado) ----------
    def criar_sessao(self, cliente_id: int, dias: int = 30) -> str:
        expira = int(time.time()) + dias * 86400
        corpo = f"{cliente_id}:{expira}"
        assin = hmac.new(self.segredo.encode(), corpo.encode(), hashlib.sha256).hexdigest()[:32]
        return base64.urlsafe_b64encode(f"{corpo}:{assin}".encode()).decode()

    def sessao(self, valor: str | None) -> dict | None:
        if not valor:
            return None
        try:
            cid, expira, assin = base64.urlsafe_b64decode(valor.encode()).decode().split(":")
        except Exception:
            return None
        certo = hmac.new(self.segredo.encode(), f"{cid}:{expira}".encode(), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(certo, assin) or int(expira) < time.time():
            return None
        c = self.cliente(int(cid))
        return c if c and not c["excluido"] else None

    def login(self, email: str, senha: str) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM clientes WHERE lower(email) = lower(?) AND excluido = 0", (email.strip(),)).fetchone()
        if r and senha_confere(senha, r["senha"]):
            self.evento(r["id"], "login", "")
            return dict(r)
        return None

    # ---------- planos ----------
    def planos(self, so_ativos=False) -> list[dict]:
        with self.trava:
            rows = self.con.execute("SELECT * FROM planos" + (" WHERE ativo = 1" if so_ativos else "") + " ORDER BY preco").fetchall()
        return [dict(r) for r in rows]

    def plano(self, pid) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM planos WHERE id = ?", (pid,)).fetchone()
        return dict(r) if r else None

    def salvar_plano(self, d: dict) -> dict:
        nome = str(d.get("nome", "")).strip()[:40]
        try:
            preco = round(max(0.0, float(str(d.get("preco", 0)).replace(",", "."))), 2)
        except ValueError:
            raise HTTPException(400, "Preço inválido.")
        if not nome:
            raise HTTPException(400, "Dê um nome ao plano.")
        desc, ativo = str(d.get("descricao", "")).strip()[:300], 1 if d.get("ativo", True) else 0
        with self.trava:
            if d.get("id"):
                self.con.execute("UPDATE planos SET nome = ?, preco = ?, descricao = ?, ativo = ? WHERE id = ?", (nome, preco, desc, ativo, int(d["id"])))
                pid = int(d["id"])
            else:
                pid = self.con.execute("INSERT INTO planos (nome, preco, descricao, ativo, criado_em) VALUES (?,?,?,?,?)",
                                       (nome, preco, desc, ativo, self._ts())).lastrowid
            self.con.commit()
        return self.plano(pid)

    # ---------- clientes ----------
    def cliente(self, cid: int) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM clientes WHERE id = ?", (cid,)).fetchone()
        return dict(r) if r else None

    def cliente_por_slug(self, slug: str) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM clientes WHERE slug = ? AND excluido = 0", (slug,)).fetchone()
        return dict(r) if r else None

    def clientes(self, status: str = "", busca: str = "") -> list[dict]:
        sql, args = "SELECT c.*, p.nome AS plano_nome FROM clientes c LEFT JOIN planos p ON p.id = c.plano_id WHERE c.excluido = 0", []
        if status:
            sql += " AND c.status = ?"
            args.append(status)
        if busca:
            sql += " AND (c.negocio LIKE ? OR c.dono LIKE ? OR c.email LIKE ? OR c.telefone LIKE ?)"
            args += [f"%{busca}%"] * 4
        with self.trava:
            rows = self.con.execute(sql + " ORDER BY c.id DESC", args).fetchall()
        hoje = _hoje().isoformat()
        out = []
        for r in rows:
            d = dict(r)
            d.pop("senha", None)
            with self.trava:
                pend = self.con.execute("SELECT COUNT(*), COALESCE(SUM(valor), 0), MIN(vencimento) FROM faturas WHERE cliente_id = ? "
                                        "AND status IN ('pendente', 'vencido')", (d["id"],)).fetchone()
            d["em_aberto"] = round(pend[1], 2)
            d["vencida"] = bool(pend[2] and pend[2] < hoje)
            out.append(d)
        return out

    def pasta_do_cliente(self, slug: str) -> Path:
        return self.dir_clientes / slug

    def criar_cliente(self, d: dict) -> tuple[dict, str]:
        negocio = str(d.get("negocio", "")).strip()[:80]
        email = str(d.get("email", "")).strip().lower()[:120]
        ramo = str(d.get("ramo", "salao"))
        if not negocio or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(400, "Preencha o nome do negócio e um e-mail válido.")
        if ramo not in RAMOS:
            raise HTTPException(400, "Ramo inválido.")
        plano = self.plano(int(d.get("plano_id") or 0)) if d.get("plano_id") else None
        cfg = self.config()
        teste = int(d.get("teste_dias", cfg["teste_dias"]) or 0)
        base, n, slug = slug_de(negocio), 2, slug_de(negocio)
        with self.trava:
            while slug in RESERVADOS or slug.startswith("demo-") or self.con.execute("SELECT 1 FROM clientes WHERE slug = ?", (slug,)).fetchone():
                slug, n = f"{base}-{n}", n + 1
            if self.con.execute("SELECT 1 FROM clientes WHERE lower(email) = ? AND excluido = 0", (email,)).fetchone():
                raise HTTPException(400, "Já existe um cliente com esse e-mail.")
        senha = str(d.get("senha") or "").strip() or secrets.token_urlsafe(6)
        hoje = _hoje()
        teste_ate = hoje + timedelta(days=teste)
        status = "teste" if teste > 0 else "ativo"
        preco = plano["preco"] if plano else 0.0
        self._preparar_pasta(slug, ramo, negocio, d)
        with self.trava:
            cid = self.con.execute(
                "INSERT INTO clientes (slug, negocio, ramo, dono, email, telefone, documento, senha, plano_id, preco, status, criado_em, teste_ate, proxima_cobranca)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (slug, negocio, ramo, str(d.get("dono", "")).strip()[:80], email, str(d.get("telefone", "")).strip()[:30],
                 str(d.get("documento", "")).strip()[:20], hash_senha(senha), plano["id"] if plano else None, preco, status,
                 self._ts(), teste_ate.isoformat(), teste_ate.isoformat())).lastrowid
            self.con.commit()
        self.evento(cid, "criado", f"Plano {plano['nome'] if plano else '—'} · {teste} dias de teste")
        return self.cliente(cid), senha

    def _preparar_pasta(self, slug, ramo, negocio, d):
        """Pasta do negócio do cliente, a partir do exemplo do ramo (o cliente ajusta depois pelo painel)."""
        origem = {"salao": self.origem / "atendimento", "loja": self.origem / "loja", "consultorio": self.origem / "consultorio"}[ramo]
        destino = self.pasta_do_cliente(slug)
        destino.mkdir(parents=True, exist_ok=True)
        for arq in ("negocio.json", "conhecimento.md", "catalogo.csv", "frete.csv"):
            if (origem / arq).exists() and not (destino / arq).exists():
                shutil.copy2(origem / arq, destino / arq)
        neg = json.load(open(destino / "negocio.json", encoding="utf-8"))
        neg["ramo"] = ramo
        neg["nome"] = negocio
        neg["endereco"] = str(d.get("endereco", "")).strip()[:160] or neg.get("endereco", "").replace(" (exemplo)", "")
        if d.get("telefone"):
            neg["telefone"] = str(d["telefone"]).strip()[:30]
        neg["url_publica"] = ""
        json.dump(neg, open(destino / "negocio.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    def acao(self, cid: int, d: dict) -> dict:
        c = self.cliente(cid)
        if not c or c["excluido"]:
            raise HTTPException(404, "Cliente não encontrado.")
        a = d.get("acao")
        hoje = _hoje()
        with self.trava:
            if a == "plano":
                p = self.plano(int(d.get("plano_id") or 0))
                if not p:
                    raise HTTPException(400, "Plano inválido.")
                preco = float(d["preco"]) if d.get("preco") not in (None, "") else p["preco"]
                self.con.execute("UPDATE clientes SET plano_id = ?, preco = ? WHERE id = ?", (p["id"], round(preco, 2), cid))
                self.evento(cid, "plano", f"{p['nome']} · R$ {preco:.2f}")
                if c["gateway_ativa"] and c["gateway_assinatura"] and self.asaas():
                    import asaas as asa
                    try:
                        self.asaas().mudar_valor(c["gateway_assinatura"], preco)
                        self.evento(cid, "asaas", f"Valor da assinatura no Asaas: R$ {preco:.2f}")
                    except asa.ErroAsaas as e:
                        raise HTTPException(400, f"Plano trocado aqui, mas o Asaas não aceitou o novo valor: {e}")
            elif a == "teste":
                dias = int(d.get("dias") or 7)
                novo = max(date.fromisoformat(c["teste_ate"] or hoje.isoformat()), hoje) + timedelta(days=dias)
                self.con.execute("UPDATE clientes SET teste_ate = ?, proxima_cobranca = ?, status = 'teste' WHERE id = ?",
                                 (novo.isoformat(), novo.isoformat(), cid))
                self.evento(cid, "teste", f"+{dias} dias de teste (até {novo:%d/%m})")
            elif a == "pausar":
                self.con.execute("UPDATE clientes SET pausado_manual = 1 WHERE id = ?", (cid,))
                self.evento(cid, "pausado", str(d.get("motivo", ""))[:120])
            elif a == "reativar":
                self.con.execute("UPDATE clientes SET pausado_manual = 0, cancelar_em = NULL, cancelado_em = NULL, "
                                 "status = CASE WHEN status = 'cancelado' THEN 'ativo' ELSE status END WHERE id = ?", (cid,))
                self.evento(cid, "reativado", "")
            elif a == "cancelar":
                quando = d.get("quando", "fim")
                motivo = str(d.get("motivo", "")).strip()[:120] or "Cancelado pelo administrador"
                if quando == "agora":
                    self.con.execute("UPDATE clientes SET status = 'cancelado', cancelado_em = ?, cancelar_em = ?, motivo_cancelamento = ? WHERE id = ?",
                                     (self._ts(), hoje.isoformat(), motivo, cid))
                    self.con.execute("UPDATE faturas SET status = 'cancelado' WHERE cliente_id = ? AND status IN ('pendente', 'vencido')", (cid,))
                    self._parar_cobranca(c, "0000-00-00")
                else:
                    self._agendar_cancelamento(c, motivo)
                self.evento(cid, "cancelamento", f"{motivo} ({'imediato' if quando == 'agora' else 'no fim do período'})")
            elif a == "senha":
                senha = str(d.get("senha") or "").strip() or secrets.token_urlsafe(6)
                self.con.execute("UPDATE clientes SET senha = ? WHERE id = ?", (hash_senha(senha), cid))
                self.con.commit()
                self.evento(cid, "senha", "Senha redefinida pelo administrador")
                return {"ok": True, "senha": senha}
            elif a == "dados":
                for k, lim in (("dono", 80), ("telefone", 30), ("documento", 20), ("observacoes", 500)):
                    if k in d:
                        self.con.execute(f"UPDATE clientes SET {k} = ? WHERE id = ?", (str(d[k]).strip()[:lim], cid))
                if d.get("email"):
                    self.con.execute("UPDATE clientes SET email = ? WHERE id = ?", (str(d["email"]).strip().lower()[:120], cid))
            elif a == "asaas":
                self.con.commit()
                return self.ativar_cobranca(cid)
            elif a == "excluir":
                self._parar_cobranca(c, "0000-00-00")
                self.con.execute("UPDATE clientes SET excluido = 1, status = 'cancelado', cancelado_em = COALESCE(cancelado_em, ?) WHERE id = ?",
                                 (self._ts(), cid))
                self.evento(cid, "excluido", "Cliente e dados do negócio apagados")
            else:
                raise HTTPException(400, "Ação desconhecida.")
            self.con.commit()
        if a == "excluir":
            shutil.rmtree(self.pasta_do_cliente(c["slug"]), ignore_errors=True)
        if a == "reativar" and self.asaas() and c["gateway_cliente"] and not c["gateway_ativa"]:
            try:                                              # voltou: cria a assinatura de novo no Asaas
                self.ativar_cobranca(cid)
            except HTTPException as e:
                self.evento(cid, "asaas_erro", f"Reativado, mas sem cobrança no Asaas: {e.detail}")
        self.atualizar_situacoes()
        return {"ok": True, "cliente": self.cliente(cid)}

    def _agendar_cancelamento(self, c: dict, motivo: str):
        """Cancela no fim do que já foi pago (no teste, na hora)."""
        hoje = _hoje()
        if c["status"] == "teste":
            fim = hoje
        else:
            fim = date.fromisoformat(c["proxima_cobranca"]) if c["proxima_cobranca"] else hoje
            fim = max(fim, hoje)
        self.con.execute("UPDATE clientes SET cancelar_em = ?, motivo_cancelamento = ? WHERE id = ?", (fim.isoformat(), motivo, c["id"]))
        self._parar_cobranca(c, fim.isoformat())
        self.con.execute("UPDATE faturas SET status = 'cancelado' WHERE cliente_id = ? AND status = 'pendente' AND vencimento >= ?",
                         (c["id"], fim.isoformat()))

    def cancelar_pelo_cliente(self, cid: int, motivo: str) -> dict:
        c = self.cliente(cid)
        motivo = motivo if motivo in MOTIVOS_CANCELAMENTO else ("Outro: " + motivo[:80] if motivo else "Outro")
        with self.trava:
            self._agendar_cancelamento(c, motivo)
            self.con.commit()
        self.evento(cid, "cancelamento", f"Pelo cliente: {motivo}")
        self.atualizar_situacoes()
        return self.cliente(cid)

    def trocar_senha(self, cid: int, atual: str, nova: str):
        c = self.cliente(cid)
        if not senha_confere(atual, c["senha"]):
            raise HTTPException(400, "A senha atual não confere.")
        if len(nova) < 8:
            raise HTTPException(400, "A nova senha precisa ter pelo menos 8 caracteres.")
        with self.trava:
            self.con.execute("UPDATE clientes SET senha = ? WHERE id = ?", (hash_senha(nova), cid))
            self.con.commit()
        self.evento(cid, "senha", "Senha trocada pelo cliente")

    # ---------- faturas ----------
    def faturas(self, cliente_id: int | None = None, status: str = "", mes: str = "") -> list[dict]:
        sql = "SELECT f.*, c.negocio, c.slug FROM faturas f JOIN clientes c ON c.id = f.cliente_id WHERE 1 = 1"
        args = []
        if cliente_id:
            sql += " AND f.cliente_id = ?"
            args.append(cliente_id)
        if status:
            sql += " AND f.status = ?"
            args.append(status)
        if mes:
            sql += " AND (f.vencimento LIKE ? OR f.pago_em LIKE ?)"
            args += [f"{mes}%", f"{mes}%"]
        with self.trava:
            return [dict(r) for r in self.con.execute(sql + " ORDER BY f.vencimento DESC, f.id DESC", args).fetchall()]

    def gerar_fatura(self, cid: int, obs: str = "") -> dict:
        c = self.cliente(cid)
        if not c or c["excluido"]:
            raise HTTPException(404, "Cliente não encontrado.")
        if not c["preco"]:
            raise HTTPException(400, "Escolha um plano (com preço) para o cliente antes.")
        with self.trava:
            ja = self.con.execute("SELECT * FROM faturas WHERE cliente_id = ? AND status IN ('pendente', 'vencido') ORDER BY vencimento LIMIT 1",
                                  (cid,)).fetchone()
            if ja:
                return dict(ja)
            venc = date.fromisoformat(c["proxima_cobranca"] or _hoje().isoformat())
            fid = self.con.execute("INSERT INTO faturas (cliente_id, valor, vencimento, periodo_ate, obs, criado_em) VALUES (?,?,?,?,?,?)",
                                   (cid, c["preco"], venc.isoformat(), mais_um_mes(venc).isoformat(), obs[:200], self._ts())).lastrowid
            self.con.commit()
        self.evento(cid, "fatura", f"Fatura de R$ {c['preco']:.2f} vence em {venc:%d/%m}")
        return self.fatura(fid)

    def fatura(self, fid: int) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM faturas WHERE id = ?", (fid,)).fetchone()
        return dict(r) if r else None

    def acao_fatura(self, fid: int, d: dict) -> dict:
        f = self.fatura(fid)
        if not f:
            raise HTTPException(404, "Fatura não encontrada.")
        a = d.get("acao")
        with self.trava:
            if a == "pagar":
                if f["status"] == "pago":
                    return f
                valor = float(str(d.get("valor") or f["valor"]).replace(",", "."))
                if f["gateway_id"] and self.asaas():                 # pago por fora (dinheiro, Pix direto): avisa o Asaas
                    import asaas as asa
                    try:
                        self.asaas().recebido_em_dinheiro(f["gateway_id"], _hoje().isoformat(), valor)
                    except asa.ErroAsaas as e:
                        raise HTTPException(400, f"O Asaas não aceitou marcar como recebida: {e}")
                self._marcar_pago(f, valor, str(d.get("metodo", "Pix")))
            elif a in ("cancelar", "estornar"):
                novo = "cancelado" if a == "cancelar" else "estornado"
                if a == "cancelar" and f["gateway_id"] and self.asaas():
                    import asaas as asa
                    try:
                        self.asaas().cancelar_pagamento(f["gateway_id"])
                    except asa.ErroAsaas as e:
                        raise HTTPException(400, f"O Asaas não deixou cancelar: {e}")
                self.con.execute("UPDATE faturas SET status = ?, obs = COALESCE(NULLIF(?, ''), obs) WHERE id = ?", (novo, str(d.get("obs", ""))[:200], fid))
                self.evento(f["cliente_id"], novo, f"Fatura de R$ {f['valor']:.2f}")
            else:
                raise HTTPException(400, "Ação desconhecida.")
            self.con.commit()
        self.atualizar_situacoes()
        return self.fatura(fid)

    # ---------- regras automáticas ----------
    def atualizar_situacoes(self) -> list[tuple[str, bool]]:
        """Recalcula a situação de todos. Devolve [(slug, robôs_pausados)] para o servidor ligar/desligar os robôs."""
        cfg = self.config()
        hoje = _hoje()
        out = []
        with self.trava:
            self.con.execute("UPDATE faturas SET status = 'vencido' WHERE status = 'pendente' AND vencimento < ?", (hoje.isoformat(),))
            for c in [dict(r) for r in self.con.execute("SELECT * FROM clientes WHERE excluido = 0").fetchall()]:
                status = c["status"]
                if c["cancelar_em"] and hoje.isoformat() >= c["cancelar_em"]:
                    if status != "cancelado":
                        self.con.execute("UPDATE clientes SET status = 'cancelado', cancelado_em = COALESCE(cancelado_em, ?) WHERE id = ?",
                                         (self._ts(), c["id"]))
                        self.evento(c["id"], "cancelado", c["motivo_cancelamento"] or "")
                    status = "cancelado"
                elif status != "cancelado":
                    if status == "teste" and c["teste_ate"] and hoje.isoformat() > c["teste_ate"]:
                        status = "ativo"                            # acabou o teste: passa a valer a cobrança
                    vencida = self.con.execute("SELECT MIN(vencimento) FROM faturas WHERE cliente_id = ? AND status = 'vencido'",
                                               (c["id"],)).fetchone()[0]
                    if status != "teste":
                        if vencida:
                            atraso = (hoje - date.fromisoformat(vencida)).days
                            status = "suspenso" if atraso > cfg["tolerancia_dias"] else "atrasado"
                        else:
                            status = "ativo"
                    # fatura do próximo período, alguns dias antes do vencimento
                    if status in ("ativo", "teste") and c["preco"] and c["proxima_cobranca"] and not c["cancelar_em"] and not c["gateway_ativa"]:
                        dias = (date.fromisoformat(c["proxima_cobranca"]) - hoje).days
                        aberta = self.con.execute("SELECT 1 FROM faturas WHERE cliente_id = ? AND status IN ('pendente', 'vencido')",
                                                  (c["id"],)).fetchone()
                        if dias <= cfg["gerar_fatura_dias_antes"] and not aberta:
                            venc = date.fromisoformat(c["proxima_cobranca"])
                            self.con.execute("INSERT INTO faturas (cliente_id, valor, vencimento, periodo_ate, criado_em) VALUES (?,?,?,?,?)",
                                             (c["id"], c["preco"], venc.isoformat(), mais_um_mes(venc).isoformat(), self._ts()))
                            self.evento(c["id"], "fatura", f"Fatura de R$ {c['preco']:.2f} gerada (vence em {venc:%d/%m})")
                    if status != c["status"]:
                        self.con.execute("UPDATE clientes SET status = ? WHERE id = ?", (status, c["id"]))
                        self.evento(c["id"], "situacao", f"{c['status']} → {status}")
                pausado = status in ("suspenso", "cancelado") or bool(c["pausado_manual"])
                out.append((c["slug"], pausado))
            self.con.commit()
        return out

    # ---------- números para o administrador ----------
    def resumo(self) -> dict:
        hoje = _hoje()
        mes = hoje.strftime("%Y-%m")
        ini_mes = hoje.replace(day=1).isoformat()
        with self.trava:
            q = lambda sql, *a: self.con.execute(sql, a).fetchone()
            cont = {r[0]: r[1] for r in self.con.execute("SELECT status, COUNT(*) FROM clientes WHERE excluido = 0 GROUP BY status")}
            mrr = q("SELECT COALESCE(SUM(preco), 0) FROM clientes WHERE excluido = 0 AND status IN ('ativo', 'atrasado') AND cancelar_em IS NULL")[0]
            em_risco = q("SELECT COALESCE(SUM(preco), 0) FROM clientes WHERE excluido = 0 AND (status IN ('atrasado', 'suspenso') OR cancelar_em IS NOT NULL) "
                         "AND status != 'cancelado'")[0]
            recebido = q("SELECT COALESCE(SUM(valor), 0), COUNT(*) FROM faturas WHERE status = 'pago' AND pago_em LIKE ?", f"{mes}%")
            a_receber = q("SELECT COALESCE(SUM(valor), 0), COUNT(*) FROM faturas WHERE status IN ('pendente', 'vencido')")
            vencido = q("SELECT COALESCE(SUM(valor), 0), COUNT(*) FROM faturas WHERE status = 'vencido'")
            novos = q("SELECT COUNT(*) FROM clientes WHERE criado_em >= ?", ini_mes)[0]
            cancel_mes = q("SELECT COUNT(*) FROM clientes WHERE cancelado_em >= ?", ini_mes)[0]
            base_inicio = q("SELECT COUNT(*) FROM clientes WHERE criado_em < ? AND (cancelado_em IS NULL OR cancelado_em >= ?) "
                            "AND status != 'teste'", ini_mes, ini_mes)[0]
            agendados = q("SELECT COUNT(*) FROM clientes WHERE excluido = 0 AND cancelar_em IS NOT NULL AND status != 'cancelado'")[0]
            testes_acabando = [dict(r) for r in self.con.execute(
                "SELECT id, negocio, teste_ate FROM clientes WHERE excluido = 0 AND status = 'teste' AND teste_ate <= ? ORDER BY teste_ate",
                ((hoje + timedelta(days=3)).isoformat(),))]
            motivos = {r[0]: r[1] for r in self.con.execute(
                "SELECT COALESCE(motivo_cancelamento, 'sem motivo'), COUNT(*) FROM clientes WHERE cancelado_em IS NOT NULL OR cancelar_em IS NOT NULL "
                "GROUP BY 1 ORDER BY 2 DESC")}
            ultimos = [dict(r) for r in self.con.execute(
                "SELECT e.ts, e.tipo, e.texto, c.negocio, c.id AS cliente_id FROM eventos e LEFT JOIN clientes c ON c.id = e.cliente_id "
                "WHERE e.tipo != 'login' ORDER BY e.id DESC LIMIT 15")]
            meses = []
            for i in range(5, -1, -1):
                m = (hoje.replace(day=1) - timedelta(days=i * 28)).strftime("%Y-%m")
                if meses and meses[-1]["mes"] == m:
                    continue
                v = q("SELECT COALESCE(SUM(valor), 0) FROM faturas WHERE status = 'pago' AND pago_em LIKE ?", f"{m}%")[0]
                meses.append({"mes": m, "recebido": round(v, 2)})
        ativos = cont.get("ativo", 0) + cont.get("atrasado", 0)
        return {"contagem": cont, "ativos": ativos, "mrr": round(mrr, 2), "em_risco": round(em_risco, 2),
                "ticket_medio": round(mrr / ativos, 2) if ativos else 0,
                "recebido_mes": round(recebido[0], 2), "pagamentos_mes": recebido[1],
                "a_receber": round(a_receber[0], 2), "faturas_abertas": a_receber[1], "vencido": round(vencido[0], 2), "faturas_vencidas": vencido[1],
                "novos_mes": novos, "cancelados_mes": cancel_mes, "cancelamentos_agendados": agendados,
                "churn_mes": round(100 * cancel_mes / base_inicio, 1) if base_inicio else 0.0,
                "testes_acabando": testes_acabando, "motivos": motivos, "eventos": ultimos, "meses": meses}

    def detalhe(self, cid: int) -> dict:
        c = self.cliente(cid)
        if not c or c["excluido"]:
            raise HTTPException(404, "Cliente não encontrado.")
        c.pop("senha", None)
        p = self.plano(c["plano_id"]) if c["plano_id"] else None
        with self.trava:
            ev = [dict(r) for r in self.con.execute("SELECT ts, tipo, texto FROM eventos WHERE cliente_id = ? ORDER BY id DESC LIMIT 40", (cid,))]
        return {"cliente": c, "plano": p, "faturas": self.faturas(cid), "eventos": ev}

    def conta(self, cid: int) -> dict:
        """O que o assinante vê sobre a própria assinatura."""
        d = self.detalhe(cid)
        cfg = self.config()
        return {**{k: d["cliente"][k] for k in ("negocio", "dono", "email", "status", "preco", "teste_ate", "proxima_cobranca",
                                                 "cancelar_em", "motivo_cancelamento")},
                "plano": d["plano"]["nome"] if d["plano"] else None,
                "faturas": [{k: f[k] for k in ("id", "valor", "vencimento", "status", "pago_em", "metodo", "link")} for f in d["faturas"]],
                "pagamento": {"pix_chave": "" if d["cliente"]["gateway_ativa"] else cfg["pix_chave"], "pix_nome": cfg["pix_nome"],
                              "suporte": cfg["suporte"], "asaas": bool(d["cliente"]["gateway_ativa"])},
                "plataforma": cfg["nome"], "motivos": MOTIVOS_CANCELAMENTO, "tolerancia_dias": cfg["tolerancia_dias"]}


def registrar_rotas(app: FastAPI, plat: Plataforma, eh_admin, usuario_da_requisicao, ao_criar, ao_mudar, ao_excluir):
    """eh_admin(request) -> bool; usuario_da_requisicao(request) -> cliente|None;
    ao_criar(cliente) liga o negócio; ao_mudar() aplica as situações (pausa/reativa robôs); ao_excluir(slug) desliga."""
    pagina = Path(__file__).resolve().parent.parent.parent / "admin.html"

    def so_admin(request: Request):
        if not eh_admin(request):
            raise HTTPException(403, "Só o administrador.")
        if request.method == "POST" and request.headers.get("x-painel") != "1":
            raise HTTPException(403, "Pedido recusado.")

    @app.get("/admin")
    async def admin_pagina(request: Request):
        if not eh_admin(request):
            return JSONResponse({"erro": "Só o administrador."}, status_code=403)
        return FileResponse(pagina, media_type="text/html")

    @app.get("/api/admin/resumo")
    async def resumo(request: Request):
        so_admin(request)
        ao_mudar()
        return {**plat.resumo(), "config": plat.config(), "planos": plat.planos(), "ramos": RAMOS, "lista_motivos": MOTIVOS_CANCELAMENTO,
                "asaas_ligado": bool(plat.asaas())}

    @app.get("/api/admin/clientes")
    async def clientes(request: Request, status: str = "", busca: str = ""):
        so_admin(request)
        return {"clientes": plat.clientes(status, busca.strip()[:60])}

    @app.post("/api/admin/clientes")
    async def criar(request: Request):
        so_admin(request)
        d = await request.json()
        c, senha = plat.criar_cliente(d)
        await ao_criar(c)
        aviso = ""
        if plat.asaas() and d.get("cobrar_asaas", True) and c["preco"]:
            try:
                aviso = (await asyncio.to_thread(plat.ativar_cobranca, c["id"]))["mensagem"]
            except HTTPException as e:
                aviso = f"Cobrança pelo Asaas não ligada: {e.detail}"
        ao_mudar()
        return {"ok": True, "cliente": {k: v for k, v in plat.cliente(c["id"]).items() if k != "senha"}, "senha": senha, "asaas": aviso}

    @app.get("/api/admin/clientes/{cid}")
    async def detalhe(request: Request, cid: int):
        so_admin(request)
        return plat.detalhe(cid)

    @app.post("/api/admin/clientes/{cid}")
    async def acao(request: Request, cid: int):
        so_admin(request)
        d = await request.json()
        slug = (plat.cliente(cid) or {}).get("slug")
        r = plat.acao(cid, d)
        if d.get("acao") == "excluir" and slug:
            ao_excluir(slug)
        ao_mudar()
        return r

    @app.post("/api/admin/clientes/{cid}/fatura")
    async def gerar_fatura(request: Request, cid: int):
        so_admin(request)
        d = await request.json()
        f = plat.gerar_fatura(cid, str(d.get("obs", "")))
        ao_mudar()
        return {"ok": True, "fatura": f}

    @app.post("/api/admin/faturas/{fid}")
    async def acao_fatura(request: Request, fid: int):
        so_admin(request)
        f = plat.acao_fatura(fid, await request.json())
        ao_mudar()
        return {"ok": True, "fatura": f}

    @app.get("/api/admin/faturas")
    async def faturas(request: Request, status: str = "", mes: str = ""):
        so_admin(request)
        return {"faturas": plat.faturas(None, status, mes)}

    @app.get("/api/admin/planos")
    async def planos(request: Request):
        so_admin(request)
        return {"planos": plat.planos()}

    @app.post("/api/admin/planos")
    async def salvar_plano(request: Request):
        so_admin(request)
        return {"ok": True, "plano": plat.salvar_plano(await request.json())}

    @app.get("/api/admin/config")
    async def ver_config(request: Request):
        so_admin(request)
        return plat.config()

    @app.post("/api/admin/config")
    async def salvar_config(request: Request):
        so_admin(request)
        c = plat.salvar_config(await request.json())
        ao_mudar()
        return {"ok": True, "config": c}

    # ---------- Asaas ----------
    @app.get("/api/admin/asaas")
    async def ver_asaas(request: Request):
        so_admin(request)
        base = (os.environ.get("ESCRITORIO_URL") or str(request.base_url)).rstrip("/")
        return {**plat.asaas_config(), "webhook_url": base + "/webhook/asaas", "erro": plat._ajuste("asaas_erro"),
                "publico": base.startswith("https://")}

    @app.post("/api/admin/asaas")
    async def salvar_asaas(request: Request):
        so_admin(request)
        d = await request.json()
        if d.get("acao") == "webhook":
            import asaas as asa
            api = plat.asaas()
            if not api:
                raise HTTPException(400, "Conecte o Asaas primeiro.")
            base = (os.environ.get("ESCRITORIO_URL") or str(request.base_url)).rstrip("/")
            if not base.startswith("https://"):
                return {"ok": False, "mensagem": "O webhook precisa de um endereço público com https (servidor na nuvem)."}
            try:
                await asyncio.to_thread(api.registrar_webhook, base + "/webhook/asaas", plat.asaas_config(publico=False)["webhook_token"])
            except asa.ErroAsaas as e:
                return {"ok": False, "mensagem": f"O Asaas não aceitou: {e}. Cadastre à mão (instruções abaixo)."}
            return {"ok": True, "mensagem": "Webhook cadastrado no Asaas."}
        if d.get("acao") == "sincronizar":
            n = await asyncio.to_thread(plat.sincronizar)
            ao_mudar()
            return {"ok": True, "mensagem": f"Conferido no Asaas: {n} cobranças."}
        r = await asyncio.to_thread(plat.salvar_asaas, d)
        return r

    @app.post("/webhook/asaas")
    async def webhook_asaas(request: Request):
        token = plat.asaas_config(publico=False).get("webhook_token", "")
        if not token or not hmac.compare_digest(request.headers.get("asaas-access-token", ""), token):
            return JSONResponse({"erro": "token inválido"}, status_code=401)
        try:
            corpo = await request.json()
        except Exception:
            return JSONResponse({"erro": "corpo inválido"}, status_code=400)
        r = await asyncio.to_thread(plat.evento_asaas, corpo)
        ao_mudar()
        return {"ok": True, "resultado": r}

    # ---------- o assinante ----------
    def cliente_logado(request: Request) -> dict:
        c = usuario_da_requisicao(request)
        if not c:
            raise HTTPException(403, "Entre com o seu e-mail e senha.")
        return c

    @app.get("/api/conta")
    async def conta(request: Request):
        return plat.conta(cliente_logado(request)["id"])

    @app.post("/api/conta/cancelar")
    async def cancelar(request: Request):
        c = cliente_logado(request)
        if request.headers.get("x-painel") != "1":
            raise HTTPException(403, "Pedido recusado.")
        d = await request.json()
        plat.cancelar_pelo_cliente(c["id"], str(d.get("motivo", "")).strip())
        ao_mudar()
        return {"ok": True, "conta": plat.conta(c["id"])}

    @app.post("/api/conta/senha")
    async def senha(request: Request):
        c = cliente_logado(request)
        if request.headers.get("x-painel") != "1":
            raise HTTPException(403, "Pedido recusado.")
        d = await request.json()
        plat.trocar_senha(c["id"], str(d.get("atual", "")), str(d.get("nova", "")))
        return {"ok": True}
