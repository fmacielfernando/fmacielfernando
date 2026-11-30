"""Agenda do negócio em SQLite: horários livres, agendar, cancelar, confirmar e os números do dia."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta

DIAS = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]
NOMES_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
FMT = "%Y-%m-%d %H:%M"


class ErroAgenda(Exception):
    """Pedido impossível (horário ocupado, fechado, serviço inexistente...). A mensagem vai para o cliente."""


class Agenda:
    def __init__(self, caminho: str, negocio: dict, agora=datetime.now):
        self.neg = negocio
        self.agora = agora                      # trocável nos testes
        self.trava = threading.RLock()
        self.con = sqlite3.connect(caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS agendamentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telefone TEXT NOT NULL, nome TEXT NOT NULL,
                servico TEXT NOT NULL, profissional TEXT NOT NULL,
                inicio TEXT NOT NULL, fim TEXT NOT NULL,
                preco REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'marcado',      -- marcado | confirmado | cancelado
                lembrete INTEGER NOT NULL DEFAULT 0,
                criado_em TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_ag_inicio ON agendamentos (inicio);
            CREATE TABLE IF NOT EXISTS conversas (
                telefone TEXT PRIMARY KEY, nome TEXT, mensagens TEXT NOT NULL,
                atualizado_em TEXT NOT NULL, pausada INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
                robo TEXT NOT NULL, tipo TEXT NOT NULL, telefone TEXT, nome TEXT, texto TEXT
            );
            CREATE TABLE IF NOT EXISTS mensagens (               -- histórico completo, para o dono ler no painel
                id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, telefone TEXT NOT NULL,
                nome TEXT, de TEXT NOT NULL, texto TEXT NOT NULL      -- de: cliente | robo | dono | sistema
            );
            CREATE INDEX IF NOT EXISTS ix_msg_tel ON mensagens (telefone, id);
            CREATE TABLE IF NOT EXISTS retornos (                  -- convites "faz tempo que você não vem"
                id INTEGER PRIMARY KEY AUTOINCREMENT, telefone TEXT NOT NULL, enviado_em TEXT NOT NULL, como TEXT
            );
            CREATE TABLE IF NOT EXISTS ajustes (chave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE IF NOT EXISTS lista_espera (               -- "me avisa se abrir um horário"
                id INTEGER PRIMARY KEY AUTOINCREMENT, telefone TEXT NOT NULL, nome TEXT, servico TEXT NOT NULL,
                data TEXT NOT NULL, periodo TEXT NOT NULL DEFAULT 'qualquer', profissional TEXT,
                criado_em TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'esperando',   -- esperando | avisado | marcou | expirou
                avisado_em TEXT, oferta TEXT
            );
            """
        )
        colunas = {r[1] for r in self.con.execute("PRAGMA table_info(agendamentos)")}
        for col, tipo in (("sinal", "REAL NOT NULL DEFAULT 0"), ("sinal_pago", "INTEGER NOT NULL DEFAULT 0"), ("origem", "TEXT"),
                          ("lembrete2", "INTEGER NOT NULL DEFAULT 0")):
            if col not in colunas:                  # bancos antigos: colunas novas
                self.con.execute(f"ALTER TABLE agendamentos ADD COLUMN {col} {tipo}")
        self.con.commit()

    # ---------- catálogo ----------
    def servico(self, sid: str) -> dict:
        for s in self.neg["servicos"]:
            if s["id"] == sid:
                return s
        raise ErroAgenda(f"Não conheço o serviço '{sid}'.")

    def profissionais_para(self, sid: str) -> list[str]:
        return [p["nome"] for p in self.neg["profissionais"] if sid in p["servicos"]]

    def expediente(self, dia: datetime):
        h = self.neg["horario"].get(DIAS[dia.weekday()])
        if not h:
            return None
        a, b = (datetime.strptime(f"{dia:%Y-%m-%d} {x}", FMT) for x in h)
        return a, b

    def proximos_dias_abertos(self, sid: str, n: int = 6) -> list[str]:
        """Próximos dias (até 30) com pelo menos um horário livre para o serviço."""
        out, d = [], self.agora()
        for _ in range(30):
            data = d.strftime("%Y-%m-%d")
            if self.expediente(d) and self.horarios_livres(data, sid):
                out.append(data)
                if len(out) == n:
                    break
            d += timedelta(days=1)
        return out

    # ---------- disponibilidade ----------
    def _ocupados(self, data: str, prof: str) -> list[tuple[datetime, datetime]]:
        with self.trava:
            rows = self.con.execute(
                "SELECT inicio, fim FROM agendamentos WHERE profissional = ? AND status != 'cancelado' AND inicio LIKE ?",
                (prof, f"{data}%")).fetchall()
        return [(datetime.strptime(r["inicio"], FMT), datetime.strptime(r["fim"], FMT)) for r in rows]

    def horarios_livres(self, data: str, sid: str, profissional: str = "") -> list[dict]:
        """[{hora, profissionais}] em que o serviço cabe. data = AAAA-MM-DD."""
        try:
            dia = datetime.strptime(data, "%Y-%m-%d")
        except ValueError:
            raise ErroAgenda("Data inválida, use AAAA-MM-DD.")
        s = self.servico(sid)
        exp = self.expediente(dia)
        if not exp:
            return []
        profs = self.profissionais_para(sid)
        if profissional:
            profs = [p for p in profs if p.lower() == profissional.lower()]
            if not profs:
                raise ErroAgenda(f"{profissional} não faz {s['nome'].lower()}.")
        passo = timedelta(minutes=self.neg.get("intervalo_minutos", 30))
        dur = timedelta(minutes=s["duracao"])
        limite = self.agora() + timedelta(minutes=self.neg.get("antecedencia_minima_minutos", 60))
        ocup = {p: self._ocupados(data, p) for p in profs}
        out, t = [], exp[0]
        while t + dur <= exp[1]:
            if t >= limite:
                livres = [p for p in profs if all(t + dur <= a or t >= b for a, b in ocup[p])]
                if livres:
                    out.append({"hora": t.strftime("%H:%M"), "profissionais": livres})
            t += passo
        return out

    # ---------- ações ----------
    def sinal_para(self, preco: float) -> float:
        """Sinal por Pix (negocio.json: pix_chave, sinal_percentual, sinal_a_partir_de). 0 = sem sinal."""
        pct = float(self.neg.get("sinal_percentual") or 0)
        if not (self.neg.get("pix_chave") or "").strip() or pct <= 0 or preco < float(self.neg.get("sinal_a_partir_de") or 0):
            return 0.0
        return round(preco * pct / 100, 2)

    def agendar(self, telefone: str, nome: str, sid: str, data: str, hora: str, profissional: str = "", origem: str = "") -> dict:
        s = self.servico(sid)
        livres = {x["hora"]: x["profissionais"] for x in self.horarios_livres(data, sid, profissional)}
        if hora not in livres:
            raise ErroAgenda("Esse horário não está livre. Consulte os horários livres de novo.")
        prof = livres[hora][0]
        ini = datetime.strptime(f"{data} {hora}", FMT)
        fim = ini + timedelta(minutes=s["duracao"])
        with self.trava:
            cur = self.con.execute(
                "INSERT INTO agendamentos (telefone, nome, servico, profissional, inicio, fim, preco, criado_em, sinal, origem)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (telefone, nome.strip() or "Cliente", sid, prof, ini.strftime(FMT), fim.strftime(FMT), s["preco"], self.agora().strftime(FMT),
                 self.sinal_para(s["preco"]), origem or None))
            self.con.commit()
            return self.por_id(cur.lastrowid)

    def por_id(self, aid: int) -> dict | None:
        with self.trava:
            r = self.con.execute("SELECT * FROM agendamentos WHERE id = ?", (aid,)).fetchone()
        return self._fmt(r) if r else None

    def _fmt(self, r) -> dict:
        d = dict(r)
        ini = datetime.strptime(d["inicio"], FMT)
        d["servico_nome"] = self.servico(d["servico"])["nome"]
        d["quando"] = f"{NOMES_DIAS[ini.weekday()]}, {ini:%d/%m} às {ini:%H:%M}"
        return d

    def do_cliente(self, telefone: str) -> list[dict]:
        with self.trava:
            rows = self.con.execute(
                "SELECT * FROM agendamentos WHERE telefone = ? AND status != 'cancelado' AND inicio >= ? ORDER BY inicio",
                (telefone, self.agora().strftime(FMT))).fetchall()
        return [self._fmt(r) for r in rows]

    def _do_cliente_por_id(self, telefone: str, aid: int) -> dict:
        a = self.por_id(aid)
        if not a or a["telefone"] != telefone or a["status"] == "cancelado":
            raise ErroAgenda("Não achei esse agendamento entre os seus horários.")
        return a

    def cancelar(self, telefone: str, aid: int) -> dict:
        a = self._do_cliente_por_id(telefone, aid)
        with self.trava:
            self.con.execute("UPDATE agendamentos SET status = 'cancelado' WHERE id = ?", (aid,))
            self.con.commit()
        a["status"] = "cancelado"
        return a

    def confirmar(self, telefone: str, aid: int) -> dict:
        self._do_cliente_por_id(telefone, aid)
        with self.trava:
            self.con.execute("UPDATE agendamentos SET status = 'confirmado' WHERE id = ?", (aid,))
            self.con.commit()
        return self.por_id(aid)

    # ---------- lembretes ----------
    def precisam_lembrete(self) -> list[dict]:
        """Horários nas próximas N horas (padrão 24) que ainda não receberam lembrete e foram marcados com folga."""
        agora = self.agora()
        ate = agora + timedelta(hours=self.neg.get("lembrete_horas_antes", 24))
        with self.trava:
            rows = self.con.execute(
                "SELECT * FROM agendamentos WHERE status = 'marcado' AND lembrete = 0 AND inicio > ? AND inicio <= ?",
                (agora.strftime(FMT), ate.strftime(FMT))).fetchall()
        # quem marcou há menos de 3 horas não precisa de lembrete (acabou de falar com a gente)
        return [self._fmt(r) for r in rows
                if datetime.strptime(r["criado_em"], FMT) <= agora - timedelta(hours=3)]

    def precisam_confirmacao_dia(self, horas: int = 4) -> list[dict]:
        """No dia: horários que receberam o lembrete da véspera e ainda não foram confirmados, nas próximas N horas."""
        agora = self.agora()
        with self.trava:
            rows = self.con.execute(
                "SELECT * FROM agendamentos WHERE status = 'marcado' AND lembrete = 1 AND lembrete2 = 0 AND inicio > ? AND inicio <= ?",
                ((agora + timedelta(minutes=60)).strftime(FMT), (agora + timedelta(hours=horas)).strftime(FMT))).fetchall()
        return [self._fmt(r) for r in rows]

    def marcar_lembrete2(self, aid: int):
        with self.trava:
            self.con.execute("UPDATE agendamentos SET lembrete2 = 1 WHERE id = ?", (aid,))
            self.con.commit()

    def marcar_lembrete(self, aid: int):
        with self.trava:
            self.con.execute("UPDATE agendamentos SET lembrete = 1 WHERE id = ?", (aid,))
            self.con.commit()

    def aguardando_confirmacao(self, telefone: str) -> dict | None:
        """Próximo horário do cliente que recebeu lembrete e ainda não foi confirmado."""
        for a in self.do_cliente(telefone):
            if a["lembrete"] and a["status"] == "marcado":
                return a
        return None

    # ---------- painel ----------
    def do_dia(self, data: str | None = None) -> list[dict]:
        data = data or self.agora().strftime("%Y-%m-%d")
        with self.trava:
            rows = self.con.execute(
                "SELECT * FROM agendamentos WHERE status != 'cancelado' AND inicio LIKE ? ORDER BY inicio", (f"{data}%",)).fetchall()
        return [self._fmt(r) for r in rows]

    def numeros_do_dia(self) -> dict:
        hoje = self.agora().strftime("%Y-%m-%d")
        with self.trava:
            criados = self.con.execute(
                "SELECT COUNT(*), COALESCE(SUM(preco), 0) FROM agendamentos WHERE criado_em LIKE ? AND status != 'cancelado'",
                (f"{hoje}%",)).fetchone()
            canc = self.con.execute(
                "SELECT COUNT(*) FROM agendamentos WHERE status = 'cancelado' AND criado_em LIKE ?", (f"{hoje}%",)).fetchone()[0]
            conf = self.con.execute(
                "SELECT COUNT(*) FROM agendamentos WHERE status = 'confirmado' AND inicio >= ?", (hoje,)).fetchone()[0]
            atend = self.con.execute(
                "SELECT COUNT(DISTINCT telefone) FROM eventos WHERE tipo = 'recebida' AND ts LIKE ?", (f"{hoje}%",)).fetchone()[0]
            msgs = self.con.execute(
                "SELECT COUNT(*) FROM eventos WHERE tipo = 'recebida' AND ts LIKE ?", (f"{hoje}%",)).fetchone()[0]
        dia = self.do_dia()
        return {"agendados_hoje": criados[0], "receita_agendada": round(criados[1], 2), "cancelados_hoje": canc,
                "confirmados": conf, "clientes_hoje": atend, "mensagens_hoje": msgs,
                "horarios_hoje": len(dia), "receita_do_dia": round(sum(a["preco"] for a in dia), 2)}

    # ---------- conversas e eventos ----------
    def conversa(self, telefone: str) -> dict:
        with self.trava:
            r = self.con.execute("SELECT * FROM conversas WHERE telefone = ?", (telefone,)).fetchone()
        if not r:
            return {"telefone": telefone, "nome": None, "mensagens": [], "atualizado_em": None, "pausada": 0}
        d = dict(r)
        d["mensagens"] = json.loads(d["mensagens"])
        return d

    def salvar_conversa(self, telefone: str, nome: str | None, mensagens: list, pausada: int | None = None):
        atual = self.conversa(telefone)
        p = atual["pausada"] if pausada is None else pausada
        with self.trava:
            self.con.execute(
                "INSERT OR REPLACE INTO conversas (telefone, nome, mensagens, atualizado_em, pausada) VALUES (?,?,?,?,?)",
                (telefone, nome or atual["nome"], json.dumps(mensagens, ensure_ascii=False), self.agora().strftime(FMT), p))
            self.con.commit()

    def pausar(self, telefone: str, pausada: bool):
        c = self.conversa(telefone)
        self.salvar_conversa(telefone, c["nome"], c["mensagens"], 1 if pausada else 0)

    def evento(self, robo: str, tipo: str, telefone: str | None, nome: str | None, texto: str):
        with self.trava:
            self.con.execute("INSERT INTO eventos (ts, robo, tipo, telefone, nome, texto) VALUES (?,?,?,?,?,?)",
                             (self.agora().strftime("%Y-%m-%d %H:%M:%S"), robo, tipo, telefone, nome, texto[:500]))
            self.con.commit()

    # ---------- histórico de conversas ----------
    def registrar_mensagem(self, telefone: str, nome: str | None, de: str, texto: str):
        with self.trava:
            self.con.execute("INSERT INTO mensagens (ts, telefone, nome, de, texto) VALUES (?,?,?,?,?)",
                             (self.agora().strftime("%Y-%m-%d %H:%M:%S"), telefone, nome, de, texto[:4000]))
            self.con.commit()

    def lista_conversas(self, busca: str = "", limite: int = 60) -> list[dict]:
        """Uma linha por cliente, a mais recente primeiro (busca por nome, telefone ou texto)."""
        filtro, args = "", []
        if busca:
            filtro = "WHERE telefone IN (SELECT telefone FROM mensagens WHERE texto LIKE ? OR nome LIKE ? OR telefone LIKE ?)"
            args = [f"%{busca}%"] * 3
        with self.trava:
            rows = self.con.execute(
                f"SELECT telefone, MAX(id) AS ultimo, COUNT(*) AS n, MIN(ts) AS inicio FROM mensagens {filtro} "
                "GROUP BY telefone ORDER BY ultimo DESC LIMIT ?", (*args, limite)).fetchall()
            out = []
            for r in rows:
                u = self.con.execute("SELECT ts, de, texto FROM mensagens WHERE id = ?", (r["ultimo"],)).fetchone()
                nome = self.con.execute("SELECT nome FROM mensagens WHERE telefone = ? AND nome IS NOT NULL AND nome != '' "
                                        "ORDER BY id DESC LIMIT 1", (r["telefone"],)).fetchone()
                pausada = self.con.execute("SELECT pausada FROM conversas WHERE telefone = ?", (r["telefone"],)).fetchone()
                out.append({"telefone": r["telefone"], "nome": nome[0] if nome else "", "mensagens": r["n"], "inicio": r["inicio"],
                            "ultima_hora": u["ts"], "ultima_de": u["de"], "ultima": u["texto"][:140],
                            "esperando_voce": bool(pausada and pausada[0])})
        return out

    def mensagens_de(self, telefone: str, limite: int = 400) -> list[dict]:
        with self.trava:
            rows = self.con.execute("SELECT id, ts, de, nome, texto FROM mensagens WHERE telefone = ? ORDER BY id DESC LIMIT ?",
                                    (telefone, limite)).fetchall()
        return [dict(r) for r in reversed(rows)]

    def ultima_do_cliente(self, telefone: str) -> datetime | None:
        with self.trava:
            r = self.con.execute("SELECT ts FROM mensagens WHERE telefone = ? AND de = 'cliente' ORDER BY id DESC LIMIT 1",
                                 (telefone,)).fetchone()
        return datetime.strptime(r[0], "%Y-%m-%d %H:%M:%S") if r else None

    # ---------- ajustes simples (ex.: semana do último relatório enviado) ----------
    def ajuste(self, chave: str, valor: str | None = None) -> str | None:
        with self.trava:
            if valor is not None:
                self.con.execute("INSERT OR REPLACE INTO ajustes (chave, valor) VALUES (?, ?)", (chave, valor))
                self.con.commit()
                return valor
            r = self.con.execute("SELECT valor FROM ajustes WHERE chave = ?", (chave,)).fetchone()
        return r[0] if r else None

    # ---------- trazer cliente de volta (salão) ----------
    def para_retorno(self, dias: int, por_dia: int = 10) -> list[dict]:
        """Clientes cujo último atendimento foi há pelo menos N dias, sem horário futuro, que não receberam convite
        nos últimos N dias e não conversaram na última semana. No máximo `por_dia` convites por dia."""
        ciclos = [int(s["retorno_dias"]) for s in self.neg.get("servicos", []) if s.get("retorno_dias")]
        if (not dias or dias <= 0) and not ciclos:
            return []
        menor = min([d for d in [dias] + ciclos if d and d > 0])
        agora = self.agora()
        corte = (agora - timedelta(days=menor)).strftime(FMT)
        hoje = agora.strftime("%Y-%m-%d")
        with self.trava:
            ja_hoje = self.con.execute("SELECT COUNT(*) FROM retornos WHERE enviado_em LIKE ?", (f"{hoje}%",)).fetchone()[0]
            vagas = max(0, por_dia - ja_hoje)
            if not vagas:
                return []
            rows = self.con.execute(
                """SELECT a.* FROM agendamentos a
                   JOIN (SELECT telefone, MAX(inicio) AS ultimo FROM agendamentos
                         WHERE status != 'cancelado' AND inicio < ? GROUP BY telefone) u
                     ON a.telefone = u.telefone AND a.inicio = u.ultimo AND a.status != 'cancelado'
                   WHERE u.ultimo <= ?
                     AND NOT EXISTS (SELECT 1 FROM agendamentos f WHERE f.telefone = a.telefone AND f.status != 'cancelado' AND f.inicio >= ?)
                     AND NOT EXISTS (SELECT 1 FROM retornos r WHERE r.telefone = a.telefone AND r.enviado_em >= ?)
                   ORDER BY u.ultimo""", (agora.strftime(FMT), corte, agora.strftime(FMT), corte)).fetchall()
        out = []
        for r in rows:
            ultima = self.ultima_do_cliente(r["telefone"])
            if ultima and agora - ultima < timedelta(days=7):
                continue
            d = dict(r)
            try:
                s = self.servico(d["servico"])
                d["servico_nome"] = s["nome"]
                ciclo = int(s.get("retorno_dias") or dias or 0)       # limpeza a cada 180 dias, aparelho a cada 30...
            except ErroAgenda:
                d["servico_nome"], ciclo = "", int(dias or 0)
            d["dias"] = (agora - datetime.strptime(d["inicio"], FMT)).days
            if not ciclo or d["dias"] < ciclo:
                continue
            with self.trava:
                recente = self.con.execute("SELECT 1 FROM retornos WHERE telefone = ? AND enviado_em >= ?",
                                           (d["telefone"], (agora - timedelta(days=ciclo)).strftime(FMT))).fetchone()
            if recente:
                continue
            out.append(d)
            if len(out) >= vagas:
                break
        return out

    def marcar_retorno(self, telefone: str, como: str = ""):
        with self.trava:
            self.con.execute("INSERT INTO retornos (telefone, enviado_em, como) VALUES (?,?,?)",
                             (telefone, self.agora().strftime(FMT), como))
            self.con.commit()

    # ---------- relatório da semana ----------
    def relatorio(self, ini: datetime, fim: datetime) -> dict:
        """Números de um período (comuns a todos os ramos + os do salão). A loja acrescenta os dela."""
        a, b = ini.strftime("%Y-%m-%d %H:%M:%S"), fim.strftime("%Y-%m-%d %H:%M:%S")
        a2, b2 = ini.strftime(FMT), fim.strftime("%Y-%m-%d %H:%M:%S")   # criado_em tem só minutos
        with self.trava:
            q = lambda sql, *args: self.con.execute(sql, args).fetchone()
            clientes = q("SELECT COUNT(DISTINCT telefone) FROM mensagens WHERE de = 'cliente' AND ts >= ? AND ts < ?", a, b)[0]
            recebidas = q("SELECT COUNT(*) FROM mensagens WHERE de = 'cliente' AND ts >= ? AND ts < ?", a, b)[0]
            respostas = q("SELECT COUNT(*) FROM mensagens WHERE de = 'robo' AND ts >= ? AND ts < ?", a, b)[0]
            audios = q("SELECT COUNT(*) FROM mensagens WHERE de = 'cliente' AND texto LIKE '🎤%' AND ts >= ? AND ts < ?", a, b)[0]
            chamou = q("SELECT COUNT(*) FROM eventos WHERE tipo = 'chamou_humano' AND ts >= ? AND ts < ?", a, b)[0]
            horas_msgs = [r[0] for r in self.con.execute(
                "SELECT ts FROM mensagens WHERE de = 'cliente' AND ts >= ? AND ts < ?", (a, b))]
            marc = q("SELECT COUNT(*), COALESCE(SUM(preco), 0) FROM agendamentos WHERE status != 'cancelado' AND criado_em >= ? AND criado_em < ?", a2, b2)
            canc = q("SELECT COUNT(*) FROM agendamentos WHERE status = 'cancelado' AND criado_em >= ? AND criado_em < ?", a2, b2)[0]
            convites = q("SELECT COUNT(*) FROM retornos WHERE enviado_em >= ? AND enviado_em < ? AND (como IS NULL OR como = '')", a2, b2)[0]
            voltaram = q("""SELECT COUNT(DISTINCT r.telefone) FROM retornos r JOIN agendamentos g ON g.telefone = r.telefone
                            AND g.criado_em > r.enviado_em AND g.status != 'cancelado'
                            WHERE r.enviado_em >= ? AND r.enviado_em < ?""", a2, b2)[0]
            confirmados = q("SELECT COUNT(*), COALESCE(SUM(preco), 0) FROM agendamentos WHERE status = 'confirmado' AND lembrete = 1 "
                            "AND inicio >= ? AND inicio < ?", a2, b2)
            val_voltaram = q("""SELECT COALESCE(SUM(g.preco), 0) FROM agendamentos g WHERE g.status != 'cancelado'
                                AND g.criado_em >= ? AND g.criado_em < ? AND EXISTS (SELECT 1 FROM retornos r WHERE r.telefone = g.telefone
                                AND r.enviado_em < g.criado_em AND (r.como IS NULL OR r.como = '') AND r.enviado_em >= ?)""",
                             a2, b2, (ini - timedelta(days=30)).strftime(FMT))[0]
            vagas = q("SELECT COUNT(*), COALESCE(SUM(preco), 0) FROM agendamentos WHERE origem = 'lista_espera' AND status != 'cancelado' "
                      "AND criado_em >= ? AND criado_em < ?", a2, b2)
            seq = self.con.execute("SELECT telefone, ts, de FROM mensagens WHERE de != 'sistema' AND ts >= ? AND ts < ? ORDER BY telefone, id",
                                   (a, b)).fetchall()
        # taxa de resposta: mensagem do cliente seguida de resposta (robô ou você) na mesma conversa
        pendente, respondidas, tempos = {}, 0, []
        total_cli = 0
        for tel, ts, de in seq:
            if de == "cliente":
                total_cli += 1
                pendente.setdefault(tel, ts)
            elif tel in pendente:
                respondidas += 1
                t0 = datetime.strptime(pendente.pop(tel), "%Y-%m-%d %H:%M:%S")
                tempos.append((datetime.strptime(ts, "%Y-%m-%d %H:%M:%S") - t0).total_seconds())
        grupos = respondidas + len(pendente)
        fora = 0
        for ts in horas_msgs:
            dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
            e = self.expediente(dt)
            if not e or not (e[0] <= dt <= e[1]):
                fora += 1
        return {"clientes": clientes, "mensagens": recebidas, "respostas": respostas, "audios": audios,
                "chamou_voce": chamou, "fora_do_horario": fora, "minutos_economizados": respostas * 2,
                "horarios": marc[0], "receita": round(marc[1], 2), "cancelados": canc,
                "convites_retorno": convites, "voltaram": voltaram,
                "taxa_resposta": round(100 * respondidas / grupos) if grupos else None, "sem_resposta": len(pendente),
                "tempo_resposta_s": round(sorted(tempos)[len(tempos) // 2]) if tempos else None,
                "confirmados": confirmados[0], "valor_confirmados": round(confirmados[1], 2),
                "valor_voltaram": round(val_voltaram, 2), "vagas_preenchidas": vagas[0], "valor_vagas": round(vagas[1], 2),
                "garantido": round(confirmados[1] + val_voltaram + vagas[1], 2)}

    def proxima_abertura(self) -> datetime | None:
        agora = self.agora()
        for i in range(8):
            e = self.expediente(agora + timedelta(days=i))
            if e and e[0] > agora:
                return e[0]
        return None

    def prazo_do_dono(self) -> str:
        """O que dizer ao cliente sobre quando a equipe responde."""
        if self.aberto_agora():
            return f"em até {self.neg.get('espera_dono_minutos', 10)} minutos"
        p = self.proxima_abertura()
        if not p:
            return "assim que possível"
        dia = "hoje" if p.date() == self.agora().date() else ("amanhã" if p.date() == (self.agora() + timedelta(days=1)).date()
                                                            else NOMES_DIAS[p.weekday()])
        return f"assim que abrirmos ({dia} às {p:%H:%M})"

    # ---------- conversas sem resposta ----------
    def conversas_paradas(self, minutos: int = 5) -> list[dict]:
        """Clientes cuja última mensagem ficou sem resposta há mais de N minutos (nas últimas 24 h)."""
        agora = self.agora()
        limite = (agora - timedelta(minutes=minutos)).strftime("%Y-%m-%d %H:%M:%S")
        desde = (agora - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        with self.trava:
            rows = self.con.execute(
                """SELECT m.telefone, m.ts, m.texto, m.nome FROM mensagens m
                   JOIN (SELECT telefone, MAX(id) AS ultimo FROM mensagens WHERE de != 'sistema' AND ts >= ? GROUP BY telefone) u
                     ON m.id = u.ultimo
                   WHERE m.de = 'cliente' AND m.ts <= ? ORDER BY m.ts""", (desde, limite)).fetchall()
            out = []
            for r in rows:
                nome = r["nome"] or (self.con.execute("SELECT nome FROM mensagens WHERE telefone = ? AND nome IS NOT NULL AND nome != '' "
                                                      "ORDER BY id DESC LIMIT 1", (r["telefone"],)).fetchone() or [""])[0]
                pausada = self.con.execute("SELECT pausada FROM conversas WHERE telefone = ?", (r["telefone"],)).fetchone()
                minutos_parado = int((agora - datetime.strptime(r["ts"], "%Y-%m-%d %H:%M:%S")).total_seconds() // 60)
                out.append({"telefone": r["telefone"], "nome": nome or "", "desde": r["ts"][11:16], "minutos": minutos_parado,
                            "ultima": r["texto"][:120], "com_voce": bool(pausada and pausada[0])})
        return out

    # ---------- lista de espera ----------
    def entrar_lista_espera(self, telefone: str, nome: str, sid: str, data: str, periodo: str = "qualquer", profissional: str = "") -> dict:
        self.servico(sid)
        if data < self.agora().strftime("%Y-%m-%d"):
            raise ErroAgenda("Essa data já passou.")
        periodo = periodo if periodo in ("manha", "tarde", "noite", "qualquer") else "qualquer"
        with self.trava:
            ja = self.con.execute("SELECT id FROM lista_espera WHERE telefone = ? AND servico = ? AND data = ? AND status = 'esperando'",
                                  (telefone, sid, data)).fetchone()
            if ja:
                return {"id": ja[0], "ja_estava": True}
            cur = self.con.execute("INSERT INTO lista_espera (telefone, nome, servico, data, periodo, profissional, criado_em) VALUES (?,?,?,?,?,?,?)",
                                   (telefone, nome or "", sid, data, periodo, profissional or "", self.agora().strftime(FMT)))
            self.con.commit()
            return {"id": cur.lastrowid, "data": data, "periodo": periodo, "servico": self.servico(sid)["nome"]}

    def vagas_para_lista(self) -> list[dict]:
        """Quem está na lista de espera e agora tem um horário livre no período que pediu (uma oferta por pessoa)."""
        hoje = self.agora().strftime("%Y-%m-%d")
        faixas = {"manha": ("00:00", "11:59"), "tarde": ("12:00", "17:59"), "noite": ("18:00", "23:59"), "qualquer": ("00:00", "23:59")}
        with self.trava:
            self.con.execute("UPDATE lista_espera SET status = 'expirou' WHERE status IN ('esperando', 'avisado') AND data < ?", (hoje,))
            self.con.commit()
            fila = self.con.execute("SELECT * FROM lista_espera WHERE status = 'esperando' ORDER BY id").fetchall()
        out, ofertados = [], set()
        for e in fila:
            try:
                livres = self.horarios_livres(e["data"], e["servico"], e["profissional"] or "")
            except ErroAgenda:
                continue
            a, b = faixas.get(e["periodo"], faixas["qualquer"])
            for h in livres:
                chave = (e["data"], h["hora"])
                if a <= h["hora"] <= b and chave not in ofertados:
                    ofertados.add(chave)
                    out.append({**dict(e), "hora": h["hora"], "servico_nome": self.servico(e["servico"])["nome"],
                                "profissional_livre": h["profissionais"][0]})
                    break
        return out

    def marcar_lista(self, eid: int, status: str, oferta: str = ""):
        with self.trava:
            self.con.execute("UPDATE lista_espera SET status = ?, avisado_em = COALESCE(avisado_em, ?), oferta = COALESCE(NULLIF(?, ''), oferta) "
                             "WHERE id = ?", (status, self.agora().strftime(FMT), oferta, eid))
            self.con.commit()

    def lista_espera_ativa(self) -> list[dict]:
        with self.trava:
            rows = self.con.execute("SELECT * FROM lista_espera WHERE status IN ('esperando', 'avisado') ORDER BY data, id").fetchall()
        return [dict(r) for r in rows]

    # ---------- sinal por Pix ----------
    def sinais_pendentes(self) -> list[dict]:
        with self.trava:
            rows = self.con.execute("SELECT * FROM agendamentos WHERE sinal > 0 AND sinal_pago = 0 AND status != 'cancelado' AND inicio >= ? "
                                    "ORDER BY inicio", (self.agora().strftime(FMT),)).fetchall()
        return [self._fmt(r) for r in rows]

    def marcar_sinal(self, aid: int, pago: bool = True) -> dict:
        with self.trava:
            cur = self.con.execute("UPDATE agendamentos SET sinal_pago = ? WHERE id = ?", (1 if pago else 0, int(aid)))
            self.con.commit()
        if not cur.rowcount:
            raise ErroAgenda("Horário não encontrado.")
        return self.por_id(int(aid))

    # ---------- privacidade (LGPD) ----------
    def apagar_cliente(self, telefone: str) -> dict:
        """Apaga tudo o que o sistema guarda deste cliente (pedido do titular dos dados)."""
        n = {}
        with self.trava:
            tabelas = [r[0] for r in self.con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
            for tab in ("mensagens", "conversas", "eventos", "lista_espera", "retornos", "agendamentos", "orcamentos"):
                if tab in tabelas:
                    n[tab] = self.con.execute(f"DELETE FROM {tab} WHERE telefone = ?", (telefone,)).rowcount
            self.con.commit()
        return n

    def apagar_antigas(self, dias: int) -> int:
        """Conversas mais antigas que N dias (os horários e orçamentos ficam: são registros do negócio)."""
        if not dias or dias <= 0:
            return 0
        corte = self.agora() - timedelta(days=dias)
        with self.trava:
            n = self.con.execute("DELETE FROM mensagens WHERE ts < ?", (corte.strftime("%Y-%m-%d %H:%M:%S"),)).rowcount
            self.con.execute("DELETE FROM eventos WHERE ts < ?", (corte.strftime("%Y-%m-%d %H:%M:%S"),))
            self.con.execute("DELETE FROM conversas WHERE atualizado_em < ?", (corte.strftime(FMT),))
            self.con.commit()
        return n

    def aberto_agora(self) -> bool:
        agora = self.agora()
        e = self.expediente(agora)
        return bool(e and e[0] <= agora <= e[1])

    def eventos_recentes(self, n: int = 40) -> list[dict]:
        with self.trava:
            return [dict(r) for r in self.con.execute("SELECT * FROM eventos ORDER BY id DESC LIMIT ?", (n,))]

    def contagem_por_robo_hoje(self) -> dict:
        hoje = self.agora().strftime("%Y-%m-%d")
        with self.trava:
            return {r[0]: r[1] for r in self.con.execute(
                "SELECT robo, COUNT(*) FROM eventos WHERE tipo = 'resposta' AND ts LIKE ? GROUP BY robo", (f"{hoje}%",))}

    # ---------- o que a página mostra (formato comum a todos os ramos) ----------
    def painel(self, pendencias: int) -> dict:
        n = self.numeros_do_dia()
        brl = lambda v: f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        dia = self.do_dia()
        if self.neg.get("ramo") == "consultorio":
            return {
                "hud": [
                    {"rotulo": "Pacientes hoje", "valor": str(n["clientes_hoje"]), "sub": f"{n['mensagens_hoje']} mensagens recebidas"},
                    {"rotulo": "Consultas marcadas hoje", "valor": brl(n["receita_agendada"]), "sub": f"{n['agendados_hoje']} consultas marcadas pelos robôs", "cor": "up"},
                    {"rotulo": "Agenda de hoje", "valor": f"{n['horarios_hoje']} consultas", "sub": f"{n['confirmados']} confirmadas · {pendencias} esperando você", "pequeno": True},
                ],
                "tv": {"titulo": "CONSULTAS DE HOJE", "vazio": "Nenhuma consulta marcada ainda hoje.",
                       "linhas": [{"a": a["inicio"][11:], "b": f"{a['nome'].split()[0]} · {a['servico_nome']}", "c": a["profissional"],
                                   "ok": a["status"] == "confirmado"} for a in dia],
                       "rodape": f"{n['horarios_hoje']} consultas hoje · {n['confirmados']} confirmadas"},
                "painel": {"titulo": "CONSULTÓRIO · marcado hoje pelos robôs", "grande": brl(n["receita_agendada"]),
                           "sub": f"{n['agendados_hoje']} consultas marcadas · {n['clientes_hoje']} pacientes atendidos · {pendencias} esperando você"},
            }
        return {
            "hud": [
                {"rotulo": "Clientes hoje", "valor": str(n["clientes_hoje"]), "sub": f"{n['mensagens_hoje']} mensagens recebidas"},
                {"rotulo": "Receita agendada hoje", "valor": brl(n["receita_agendada"]), "sub": f"{n['agendados_hoje']} horários marcados hoje", "cor": "up"},
                {"rotulo": "Agenda de hoje", "valor": f"{n['horarios_hoje']} horários · {brl(n['receita_do_dia'])}",
                 "sub": f"{n['confirmados']} confirmados · {pendencias} esperando você", "pequeno": True},
            ],
            "tv": {"titulo": "AGENDA DE HOJE", "vazio": "Nenhum horário marcado ainda hoje.",
                   "linhas": [{"a": a["inicio"][11:], "b": f"{a['nome'].split()[0]} · {a['servico_nome']}",
                               "c": a["profissional"], "ok": a["status"] == "confirmado"} for a in dia],
                   "rodape": f"{n['horarios_hoje']} horários hoje · {brl(n['receita_do_dia'])} · {n['confirmados']} confirmados"},
            "painel": {"titulo": "ATENDIMENTO · marcado hoje pelos robôs", "grande": brl(n["receita_agendada"]),
                       "sub": f"{n['agendados_hoje']} horários marcados · {n['clientes_hoje']} clientes atendidos · {pendencias} esperando o dono"},
        }
