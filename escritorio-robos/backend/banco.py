"""
Histórico em SQLite (vem com o Python, não precisa instalar nada).

Tabelas:
  operacoes  uma linha por operação fechada (chave única evita duplicar)
  curva      total realizado do dia, gravado a cada poucos segundos (para o gráfico)
"""
import functools
import json
import sqlite3
import threading
import time
from datetime import datetime
from typing import Optional


def inicio_do_dia(ts: Optional[float] = None) -> float:
    d = datetime.fromtimestamp(ts if ts is not None else time.time())
    return d.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def travado(f):
    """O robô ao vivo grava de outra thread: uma trava evita acessos simultâneos à conexão."""
    @functools.wraps(f)
    def g(self, *a, **k):
        with self.trava:
            return f(self, *a, **k)
    return g


class Banco:
    def __init__(self, caminho: str):
        self.caminho = caminho
        self.trava = threading.RLock()
        self.con = sqlite3.connect(caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS operacoes (
                chave      TEXT PRIMARY KEY,   -- ex.: "mt5-123456" ou "sim-<uuid>"
                robo       TEXT NOT NULL,
                fechada_em REAL NOT NULL,      -- timestamp (segundos)
                lado       TEXT,
                pnl        REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_operacoes_robo_data ON operacoes (robo, fechada_em);
            CREATE TABLE IF NOT EXISTS curva (
                ts    REAL PRIMARY KEY,
                total REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS posicoes (   -- posição aberta de cada robô (sobrevive a reiniciar)
                robo  TEXT PRIMARY KEY,
                dados TEXT NOT NULL
            );
            """
        )

    # ---------- escrita ----------
    @travado
    def registrar_operacao(self, chave: str, robo: str, fechada_em: float, lado: str, pnl: float) -> bool:
        """Grava uma operação fechada. Devolve False se ela já estava no banco."""
        cur = self.con.execute(
            "INSERT OR IGNORE INTO operacoes (chave, robo, fechada_em, lado, pnl) VALUES (?, ?, ?, ?, ?)",
            (chave, robo, fechada_em, lado, round(pnl, 2)),
        )
        self.con.commit()
        return cur.rowcount == 1

    @travado
    def registrar_curva(self, total: float, ts: Optional[float] = None) -> None:
        self.con.execute("INSERT OR REPLACE INTO curva (ts, total) VALUES (?, ?)", (ts or time.time(), round(total, 2)))
        self.con.commit()

    # ---------- leitura ----------
    @travado
    def operacoes(self, robo: Optional[str] = None, desde: float = 0, limite: int = 100) -> list[dict]:
        sql = "SELECT robo, fechada_em, lado, pnl FROM operacoes WHERE fechada_em >= ?"
        args: list = [desde]
        if robo:
            sql += " AND robo = ?"
            args.append(robo)
        sql += " ORDER BY fechada_em DESC LIMIT ?"
        args.append(limite)
        return [
            {
                "robo": r["robo"],
                "hora": datetime.fromtimestamp(r["fechada_em"]).strftime("%H:%M"),
                "data": datetime.fromtimestamp(r["fechada_em"]).strftime("%Y-%m-%d"),
                "lado": r["lado"],
                "pnl": r["pnl"],
            }
            for r in self.con.execute(sql, args)
        ]

    @travado
    def resumo_hoje(self, robo: str) -> tuple[float, int]:
        r = self.con.execute(
            "SELECT COALESCE(SUM(pnl), 0), COUNT(*) FROM operacoes WHERE robo = ? AND fechada_em >= ?",
            (robo, inicio_do_dia()),
        ).fetchone()
        return round(r[0], 2), r[1]

    @travado
    def total_geral(self, robo: str) -> float:
        return round(self.con.execute("SELECT COALESCE(SUM(pnl), 0) FROM operacoes WHERE robo = ?", (robo,)).fetchone()[0], 2)

    @travado
    def dias(self, robo: Optional[str] = None, n: int = 7, incluir_hoje: bool = False) -> list[dict]:
        """Resultado por dia (mais recente primeiro)."""
        ate = time.time() + 1 if incluir_hoje else inicio_do_dia()
        sql = (
            "SELECT date(fechada_em, 'unixepoch', 'localtime') AS data, robo, ROUND(SUM(pnl), 2) AS pnl, COUNT(*) AS ops "
            "FROM operacoes WHERE fechada_em < ?"
        )
        args: list = [ate]
        if robo:
            sql += " AND robo = ?"
            args.append(robo)
        sql += " GROUP BY data, robo ORDER BY data DESC"
        linhas = [dict(r) for r in self.con.execute(sql, args)]
        if robo:
            return linhas[:n]
        datas = sorted({l["data"] for l in linhas}, reverse=True)[:n]
        return [l for l in linhas if l["data"] in datas]

    @travado
    def curva_hoje(self, max_pontos: int = 400) -> list[float]:
        pts = [r[0] for r in self.con.execute("SELECT total FROM curva WHERE ts >= ? ORDER BY ts", (inicio_do_dia(),))]
        if len(pts) <= max_pontos:
            return pts
        passo = len(pts) / max_pontos
        return [pts[int(i * passo)] for i in range(max_pontos - 1)] + [pts[-1]]

    @travado
    def salvar_posicao(self, robo: str, dados: Optional[dict]) -> None:
        if dados is None:
            self.con.execute("DELETE FROM posicoes WHERE robo = ?", (robo,))
        else:
            self.con.execute("INSERT OR REPLACE INTO posicoes (robo, dados) VALUES (?, ?)", (robo, json.dumps(dados)))
        self.con.commit()

    @travado
    def posicoes(self) -> dict:
        return {r[0]: json.loads(r[1]) for r in self.con.execute("SELECT robo, dados FROM posicoes")}

    @travado
    def resumo_geral(self, robo: str) -> dict:
        """Placar ao vivo do robô desde a primeira operação gravada."""
        pnls = [r[0] for r in self.con.execute("SELECT pnl FROM operacoes WHERE robo = ? ORDER BY fechada_em", (robo,))]
        primeira = self.con.execute("SELECT MIN(fechada_em) FROM operacoes WHERE robo = ?", (robo,)).fetchone()[0]
        return {"ops": len(pnls), "acertos": sum(p > 0 for p in pnls), "erros": sum(p <= 0 for p in pnls),
                "total": round(sum(pnls), 2), "desde": datetime.fromtimestamp(primeira).strftime("%d/%m/%Y") if primeira else None}
