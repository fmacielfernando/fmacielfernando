"""
Cópia de segurança automática (uma por dia, de madrugada) de tudo o que o sistema guarda:
clientes e faturas (plataforma.db), negócios de cada cliente (configurações, planilhas, conversas),
os seus negócios de exemplo, a chave da IA, o Telegram e o histórico dos robôs.

- Os bancos SQLite são copiados com a função de backup do próprio SQLite: a cópia sai certinha mesmo com o
  sistema funcionando.
- Fica em <dados>/backups/copia-AAAA-MM-DD-HHMM.zip; guarda as dos últimos N dias (padrão 7).
- Opcional: manda a cópia para o seu Telegram (fica guardada fora do servidor). O arquivo tem dados pessoais e
  chaves: só ligue se o Telegram configurado for seu.

Restaurar (no servidor):
  sudo systemctl stop escritorio-robos
  sudo unzip -o copia-....zip -d /var/lib/escritorio-robos
  sudo chown -R escritorio: /var/lib/escritorio-robos && sudo systemctl start escritorio-robos
"""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import time
import urllib.request
import uuid
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

IGNORAR_SUFIXOS = (".db-wal", ".db-shm", ".tmp", ".pyc")
LIMITE_TELEGRAM = 48 * 1024 * 1024        # bots do Telegram mandam arquivos de até 50 MB


class Backup:
    def __init__(self, pasta_backups: Path, fontes, config_arquivo: Path):
        """fontes: [(arquivo ou pasta, nome dentro do zip)] ou uma função que devolve essa lista."""
        self.pasta = Path(pasta_backups)
        self.pasta.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.pasta, 0o700)
        except OSError:
            pass
        self.fontes = fontes
        self.arq_config = Path(config_arquivo)

    # ---------- configuração ----------
    def config(self) -> dict:
        try:
            c = json.loads(self.arq_config.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            c = {}
        return {"ligado": c.get("ligado", True), "hora": int(c.get("hora", 3)), "manter_dias": int(c.get("manter_dias", 7)),
                "telegram": bool(c.get("telegram", False)), "ultimo": c.get("ultimo"), "ultimo_erro": c.get("ultimo_erro")}

    def salvar_config(self, d: dict) -> dict:
        c = self.config()
        if "ligado" in d:
            c["ligado"] = bool(d["ligado"])
        if "telegram" in d:
            c["telegram"] = bool(d["telegram"])
        for k, lo, hi in (("hora", 0, 23), ("manter_dias", 1, 60)):
            if k in d:
                try:
                    c[k] = max(lo, min(hi, int(float(d[k]))))
                except ValueError:
                    pass
        self.arq_config.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        return c

    def _marcar(self, **kw):
        c = self.config()
        c.update(kw)
        self.arq_config.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")

    # ---------- fazer a cópia ----------
    def _arquivos(self):
        for fonte, nome in (self.fontes() if callable(self.fontes) else self.fontes):
            fonte = Path(fonte)
            if not fonte.exists():
                continue
            if fonte.is_file():
                yield fonte, nome or fonte.name
                continue
            for arq in sorted(fonte.rglob("*")):
                if not arq.is_file() or arq.name.endswith(IGNORAR_SUFIXOS) or "__pycache__" in arq.parts:
                    continue
                if self.pasta in arq.parents or arq.parent == self.pasta:
                    continue                                     # não copia as próprias cópias
                rel = arq.relative_to(fonte).as_posix()
                yield arq, f"{nome}/{rel}" if nome else rel

    def fazer(self, motivo: str = "automática") -> dict:
        inicio = time.time()
        nome = f"copia-{datetime.now():%Y-%m-%d-%H%M}.zip"
        destino = self.pasta / nome
        tmp = destino.with_suffix(".parcial")
        n = 0
        try:
            with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as z, tempfile.TemporaryDirectory() as td:
                for arq, dentro in self._arquivos():
                    if arq.suffix == ".db":                          # cópia consistente do SQLite, mesmo com o sistema rodando
                        copia = Path(td) / f"{uuid.uuid4().hex}.db"
                        origem = sqlite3.connect(f"file:{arq}?mode=ro", uri=True)
                        alvo = sqlite3.connect(str(copia))
                        try:
                            origem.backup(alvo)
                        finally:
                            alvo.close()
                            origem.close()
                        z.write(copia, dentro)
                        copia.unlink()
                    else:
                        z.write(arq, dentro)
                    n += 1
                z.writestr("LEIA-ME.txt", (f"Cópia de segurança ({motivo}) feita em {datetime.now():%d/%m/%Y %H:%M}, {n} arquivos.\n"
                                           "Para restaurar no servidor: pare o serviço, descompacte em /var/lib/escritorio-robos,\n"
                                           "devolva as permissões (chown -R escritorio:) e ligue o serviço de novo."))
            os.replace(tmp, destino)
            try:
                os.chmod(destino, 0o600)
            except OSError:
                pass
        except Exception as erro:
            tmp.unlink(missing_ok=True)
            self._marcar(ultimo_erro=f"{datetime.now():%d/%m %H:%M}: {type(erro).__name__}: {str(erro)[:160]}")
            raise
        self._marcar(ultimo=f"{datetime.now():%Y-%m-%d %H:%M}", ultimo_erro=None)
        self.limpar()
        return {"nome": nome, "arquivos": n, "tamanho": destino.stat().st_size, "segundos": round(time.time() - inicio, 1)}

    def limpar(self):
        """Apaga as cópias mais velhas que N dias (sempre sobra pelo menos a mais nova)."""
        manter = self.config()["manter_dias"]
        limite = datetime.now() - timedelta(days=manter)
        copias = self.lista()
        for c in copias[1:]:
            if c["data"] < limite:
                (self.pasta / c["nome"]).unlink(missing_ok=True)

    def lista(self) -> list[dict]:
        out = []
        for arq in self.pasta.glob("copia-*.zip"):
            try:
                data = datetime.strptime(arq.stem[6:], "%Y-%m-%d-%H%M")
            except ValueError:
                continue
            out.append({"nome": arq.name, "data": data, "quando": f"{data:%d/%m/%Y %H:%M}", "tamanho": arq.stat().st_size})
        return sorted(out, key=lambda c: c["data"], reverse=True)

    def caminho(self, nome: str) -> Path | None:
        arq = (self.pasta / nome)
        if not nome.startswith("copia-") or not nome.endswith(".zip") or "/" in nome or "\\" in nome or not arq.exists():
            return None
        return arq

    # ---------- todo dia ----------
    def precisa(self) -> bool:
        c = self.config()
        if not c["ligado"]:
            return False
        agora = datetime.now()
        ultimo = datetime.strptime(c["ultimo"], "%Y-%m-%d %H:%M") if c["ultimo"] else None
        if ultimo is None:
            return True                                           # primeira vez: faz logo
        if agora - ultimo >= timedelta(hours=36):
            return True                                           # servidor ficou desligado na hora marcada
        return agora.hour >= c["hora"] and ultimo.date() < agora.date()

    def mandar_telegram(self, nome: str, telegram_cfg: dict | None) -> str:
        if not telegram_cfg:
            return "Telegram não configurado"
        arq = self.pasta / nome
        if arq.stat().st_size > LIMITE_TELEGRAM:
            return "cópia maior que 48 MB: baixe pelo painel"
        fronteira = uuid.uuid4().hex
        corpo = (f"--{fronteira}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{telegram_cfg['chat_id']}\r\n"
                 f"--{fronteira}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n🗄️ Cópia de segurança {nome}\r\n"
                 f"--{fronteira}\r\nContent-Disposition: form-data; name=\"document\"; filename=\"{nome}\"\r\n"
                 "Content-Type: application/zip\r\n\r\n").encode() + arq.read_bytes() + f"\r\n--{fronteira}--\r\n".encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{telegram_cfg['token']}/sendDocument", data=corpo,
                                     headers={"Content-Type": f"multipart/form-data; boundary={fronteira}"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return "enviada" if json.loads(r.read()).get("ok") else "o Telegram recusou"
