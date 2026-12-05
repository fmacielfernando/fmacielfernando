"""
Aula Pronta — servidor da plataforma (só biblioteca padrão do Python 3.9+).

  python3 servidor.py                 abre em http://localhost:8100
  python3 servidor.py --porta 9000

IA: veja ia.py (QWEN_API_KEY). Vídeo: defina VIDEO_WEBHOOK_URL com o endereço do seu programa de vídeos
(ele recebe o roteiro em JSON por POST). Veja INTEGRACAO_VIDEO.md.
"""
from __future__ import annotations

import argparse
import json
import os
import hmac
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import ferramentas
import gerador
import ia
import videos

import sys as _sys
_sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "video"))
import imagens  # noqa: E402  (banco de imagens do motor: só biblioteca padrão)
import banco_klipbolt  # noqa: E402  (acervo de desenhos do KlipBolt, só leitura)
import voz  # noqa: E402  (narradores: Kokoro, Edge, voz clonada Qwen)

PASTA = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(PASTA, "web")
LIMITE_CORPO = 200_000
ARQ_OPINIOES = os.path.join(PASTA, "dados", "opinioes.json")   # respostas do teste (fora do Git)
TRAVA = threading.Lock()
# chave para ver os resultados do teste: defina ADMIN_CHAVE; sem ela, uma chave nova é sorteada a cada início
ADMIN_CHAVE = os.environ.get("ADMIN_CHAVE") or secrets.token_urlsafe(9)


def _ler_opinioes() -> dict:
    try:
        with open(ARQ_OPINIOES, encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _limpar_registro(r) -> dict:
    """Só os campos esperados, com tamanho limitado."""
    r = r if isinstance(r, dict) else {}
    form = r.get("form") if isinstance(r.get("form"), dict) else None
    if form:
        form = {str(k)[:30]: (v if isinstance(v, bool) else [str(x)[:60] for x in v][:20] if isinstance(v, list) else str(v)[:600])
                for k, v in list(form.items())[:20]}
    reacoes = {}
    for k, v in list((r.get("reacoes") or {}).items())[:40] if isinstance(r.get("reacoes"), dict) else []:
        if isinstance(v, dict):
            reacoes[str(k)[:60]] = {"up": int(v.get("up") or 0), "down": int(v.get("down") or 0)}
    return {"form": form, "reacoes": reacoes}
with open(os.path.join(PASTA, "dados", "videoaulas.json"), encoding="utf-8") as _f:
    VIDEOAULAS = json.load(_f)


_BUSCAS: dict = {}          # termo -> (hora, candidatas): a mesma busca não vai duas vezes ao Commons
_TRAVA_BUSCA = threading.Lock()


def candidatas_de_imagem(termo: str) -> list:
    termo = re.sub(r"\s+", " ", termo).strip()[:80]
    if not termo:
        return []
    chave = termo.lower()
    with _TRAVA_BUSCA:
        if chave in _BUSCAS and time.time() - _BUSCAS[chave][0] < 6 * 3600:
            return _BUSCAS[chave][1]
    lista = [{"titulo": c["titulo"], "miniatura": c["url"], "autor": re.sub(r"\s+", " ", c["autor"])[:60],
              "licenca": c["licenca"], "pagina": c["pagina"]} for c in imagens.buscar(termo, n=8, largura=480)]
    with _TRAVA_BUSCA:
        if len(_BUSCAS) > 500:
            _BUSCAS.clear()
        _BUSCAS[chave] = (time.time(), lista)
    return lista


def _roteiro_limpo(r) -> dict:
    """Só o que o motor de vídeo usa, com tamanhos limitados (o roteiro vem do navegador)."""
    r = r if isinstance(r, dict) else {}
    txt = lambda v, n: str(v or "")[:n]  # noqa: E731
    cenas = []
    for c in r.get("cenas", [])[:24] if isinstance(r.get("cenas"), list) else []:
        if not isinstance(c, dict) or not txt(c.get("narracao"), 1500).strip():
            continue
        des = c.get("desenho") if isinstance(c.get("desenho"), dict) else None
        if des:
            des = {str(k)[:12]: (v if isinstance(v, (int, float)) else [str(x)[:8] for x in v][:6] if isinstance(v, list) else str(v)[:30])
                   for k, v in list(des.items())[:6]}
        commons = txt(c.get("commons"), 200)
        cenas.append({"n": len(cenas) + 1, "narracao": txt(c.get("narracao"), 1500), "texto_na_tela": txt(c.get("texto_na_tela"), 80),
                      "busca_imagem": txt(c.get("busca_imagem"), 80), "desenho": des,
                      "commons": commons if commons.startswith("File:") and "\n" not in commons else "",
                      "sem_imagem": bool(c.get("sem_imagem")),
                      "visual": c.get("visual") if c.get("visual") in ("foto", "desenho", "cartao") else "",
                      "lousa": [str(x)[:120] for x in c.get("lousa", [])][:6] if isinstance(c.get("lousa"), list) else [],
                      "desenhos": [str(x)[:40] for x in c.get("desenhos", [])][:6] if isinstance(c.get("desenhos"), list) else [],
                      "seta": bool(c.get("seta"))})
    fontes = [{"nome": txt(f.get("nome"), 120), "url": txt(f.get("url"), 300)}
              for f in (r.get("fontes") or [])[:5] if isinstance(f, dict) and str(f.get("url", "")).startswith("http")]
    seg = r.get("seg") if r.get("seg") in ("EI", "AI", "AF") else ""
    return {"titulo": txt(r.get("titulo"), 90) or "Videoaula", "ano": txt(r.get("ano"), 30), "comp": txt(r.get("comp"), 80),
            "seg": seg, "cenas": cenas, "fontes": fontes, "narrador": _narrador(r.get("narrador"))}


def _narrador(n) -> str:
    """Só um narrador que existe neste computador (kokoro, edge ou qwen:<voz própria>)."""
    validos = [x["id"] for x in voz.narradores()]  # o primeiro é o padrão (a voz do professor, se houver uma aprovada)
    return n if isinstance(n, str) and n in validos else (validos[0] if validos else "edge")


def _int(v, padrao, minimo, maximo):
    try:
        return max(minimo, min(maximo, int(v)))
    except (TypeError, ValueError):
        return padrao


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=WEB, **kw)

    def log_message(self, fmt, *args):
        if "/api/" in (self.path or ""):
            super().log_message(fmt, *args)

    def _json(self, obj, status=200):
        corpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _arquivo(self, caminho: str):
        """Serve um arquivo do vídeo com suporte a Range (para o tocador poder avançar e voltar)."""
        tipos = {".mp4": "video/mp4", ".vtt": "text/vtt; charset=utf-8", ".srt": "application/x-subrip; charset=utf-8",
                 ".html": "text/html; charset=utf-8", ".png": "image/png", ".json": "application/json; charset=utf-8"}
        tam = os.path.getsize(caminho)
        ini, fim, status = 0, tam - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                ini = int(m.group(1))
                fim = min(int(m.group(2)), tam - 1) if m.group(2) else tam - 1
            else:
                ini = max(0, tam - int(m.group(2)))
            if ini > fim:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{tam}")
                self.end_headers()
                return
            status = 206
        self.send_response(status)
        self.send_header("Content-Type", tipos.get(os.path.splitext(caminho)[1], "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(fim - ini + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {ini}-{fim}/{tam}")
        if caminho.endswith((".mp4", ".srt")):
            self.send_header("Content-Disposition", f'inline; filename="videoaula{os.path.splitext(caminho)[1]}"')
        self.end_headers()
        with open(caminho, "rb") as f:
            f.seek(ini)
            falta = fim - ini + 1
            try:
                while falta > 0:
                    bloco = f.read(min(256 * 1024, falta))
                    if not bloco:
                        break
                    self.wfile.write(bloco)
                    falta -= len(bloco)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _corpo(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > LIMITE_CORPO:
            raise ValueError("pedido grande demais")
        dados = json.loads(self.rfile.read(n) or b"{}")
        if not isinstance(dados, dict):
            raise ValueError("JSON inválido")
        return dados

    def do_GET(self):
        rota = self.path.split("?")[0]
        if rota == "/api/info":
            return self._json({"ia": ia.descricao(), "ia_ativa": ia.disponivel(),
                               "video_integrado": bool(os.environ.get("VIDEO_WEBHOOK_URL")),
                               "video_motor": videos.disponivel(),
                               "narradores": voz.narradores() if videos.disponivel() else []})
        if rota == "/api/curriculo":
            return self._json(gerador.CURRICULO)
        if rota == "/api/sequencias":
            return self._json(gerador.SEQUENCIAS)
        if rota == "/api/acervo":
            return self._json(gerador.ACERVO)
        if rota == "/api/diversidade":
            return self._json(gerador.DIVERSIDADE)
        if rota == "/api/videoaulas":
            return self._json(VIDEOAULAS)
        if rota == "/api/opiniao":
            q = dict(p.split("=", 1) for p in (self.path.split("?", 1) + [""])[1].split("&") if "=" in p)
            return self._json({"ok": True, "registro": _ler_opinioes().get(q.get("id", ""), {})})
        if rota == "/api/opinioes":
            q = dict(p.split("=", 1) for p in (self.path.split("?", 1) + [""])[1].split("&") if "=" in p)
            if not hmac.compare_digest(q.get("chave", ""), ADMIN_CHAVE):
                return self._json({"erro": "chave inválida"}, 403)
            return self._json({"registros": list(_ler_opinioes().values())})
        if rota == "/api/video/estado":
            q = dict(p.split("=", 1) for p in (self.path.split("?", 1) + [""])[1].split("&") if "=" in p)
            r = videos.estado(q.get("id", ""))
            return self._json(r, 404 if "erro" in r and "estado" not in r else 200)
        if rota == "/api/video/desenho":
            q = dict(p.split("=", 1) for p in (self.path.split("?", 1) + [""])[1].split("&") if "=" in p)
            it = banco_klipbolt.por_id(urllib.parse.unquote(q.get("id", "")))
            if not it:
                return self._json({"erro": "desenho não encontrado"}, 404)
            if it["tipo"] == "figura":
                return self._arquivo(it["arquivo"])
            corpo = banco_klipbolt.miniatura_svg(it).encode()
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "max-age=86400")
            self.end_headers()
            self.wfile.write(corpo)
            return
        if rota.startswith("/api/video/arquivo/"):
            partes = rota[len("/api/video/arquivo/"):].split("/", 1)
            arq = videos.caminho(partes[0], partes[1]) if len(partes) == 2 else None
            if not arq:
                return self._json({"erro": "arquivo não encontrado"}, 404)
            return self._arquivo(arq)
        if rota == "/app":
            self.path = "/app.html"
        return super().do_GET()

    def do_POST(self):
        rota = self.path.split("?")[0]
        try:
            d = self._corpo()
        except (ValueError, json.JSONDecodeError) as e:
            return self._json({"erro": str(e)}, 400)

        if rota == "/api/plano":
            seg = d.get("seg")
            if seg not in gerador.CURRICULO["segmentos"] or not str(d.get("tema", "")).strip():
                return self._json({"erro": "informe segmento, ano, componente e tema"}, 400)
            p = {"tema": str(d["tema"]).strip()[:200], "seg": seg, "ano": str(d.get("ano", ""))[:30],
                 "comp": str(d.get("comp", ""))[:80], "aulas": _int(d.get("aulas"), 4, 1, 10),
                 "minutos": _int(d.get("minutos"), 50, 20, 120), "obs": str(d.get("obs", ""))[:800],
                 "habilidades": [str(h) for h in d.get("habilidades", [])][:6],
                 "saberes": [str(s) for s in d.get("saberes", [])][:9], "ods": [str(o) for o in d.get("ods", [])][:5]}
            return self._json(gerador.gerar_plano(p))

        if rota == "/api/video/roteiro":
            if not str(d.get("tema", "")).strip():
                return self._json({"erro": "informe o tema"}, 400)
            r = gerador.roteiro_video({"tema": str(d["tema"])[:200], "ano": str(d.get("ano", ""))[:30],
                                       "comp": str(d.get("comp", ""))[:80], "minutos": _int(d.get("minutos"), 3, 1, 15),
                                       "contexto": str(d.get("contexto", ""))[:1500],
                                       "publico": "pequenos" if d.get("publico") == "pequenos" else "grandes"})
            r["srt"] = gerador.legenda_srt(r)
            return self._json(r)

        if rota == "/api/video/imagens":
            try:
                return self._json({"candidatas": candidatas_de_imagem(str(d.get("termo", "")))})
            except Exception as e:  # noqa: BLE001  (sem internet ou Commons fora do ar)
                return self._json({"erro": f"o banco de imagens não respondeu ({type(e).__name__})"}, 502)

        if rota == "/api/video/desenhos":
            if isinstance(d.get("nomes"), list):  # os desenhos que a IA escolheu para a cena, na ordem
                lista = []
                for nome in [n for n in d["nomes"][:6] if str(n).strip().lower() not in ("seta", "setas")]:
                    it = banco_klipbolt.resolver(str(nome)[:40])
                    if it and it["id"] not in {x["id"] for x in lista}:
                        lista.append({"id": it["id"], "rotulo": banco_klipbolt.rotulo(it)})
            elif d.get("termo"):
                itens = banco_klipbolt.buscar(str(d["termo"])[:60], 12)
                lista = [{"id": it["id"], "rotulo": banco_klipbolt.rotulo(it)} for it in itens]
            else:
                texto = str(d.get("texto", ""))[:1500]
                itens = banco_klipbolt.citados(texto, 6)
                lista = [{"id": it["id"], "rotulo": banco_klipbolt.rotulo(it, texto)} for it in itens]
            for x in lista:
                x["miniatura"] = "/api/video/desenho?id=" + urllib.parse.quote(x["id"])
            return self._json({"itens": lista, "acervo": banco_klipbolt.disponivel()})

        if rota == "/api/video/gerar":
            r = _roteiro_limpo(d.get("roteiro"))
            if not r["cenas"]:
                return self._json({"erro": "o roteiro não tem cenas com narração"}, 400)
            formato = "cheio" if d.get("formato") == "cheio" else "libras"
            resp = videos.pedir(r, formato)
            return self._json(resp, 400 if "erro" in resp else 200)

        if rota == "/api/opiniao":
            tid = str(d.get("id", ""))
            if not re.fullmatch(r"[a-z0-9]{8,40}", tid):
                return self._json({"erro": "id inválido"}, 400)
            with TRAVA:
                todos = _ler_opinioes()
                if tid not in todos and len(todos) >= 2000:
                    return self._json({"erro": "limite de participantes"}, 400)
                todos[tid] = _limpar_registro(d.get("registro"))
                tmp = ARQ_OPINIOES + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(todos, f, ensure_ascii=False)
                os.replace(tmp, ARQ_OPINIOES)
            return self._json({"ok": True})

        if rota == "/api/ferramenta":
            turma = d.get("turma") if isinstance(d.get("turma"), dict) else {}
            params = d.get("params") if isinstance(d.get("params"), dict) else {}
            turma = {k: str(turma.get(k, ""))[:80] for k in ("seg", "ano", "comp")}
            if turma["seg"] not in gerador.CURRICULO["segmentos"]:
                turma["seg"] = "AI"
            try:
                return self._json(ferramentas.executar(str(d.get("tipo", "")), turma, params))
            except ValueError as e:
                return self._json({"erro": str(e)}, 400)

        if rota == "/api/video/enviar":
            url = os.environ.get("VIDEO_WEBHOOK_URL")
            if not url:
                return self._json({"erro": "programa de vídeo ainda não ligado (defina VIDEO_WEBHOOK_URL). "
                                           "Baixe o roteiro em JSON e abra no seu programa."}, 400)
            req = urllib.request.Request(url, data=json.dumps(d, ensure_ascii=False).encode(),
                                         headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    resposta = r.read().decode(errors="ignore")[:2000]
                return self._json({"ok": True, "resposta": resposta})
            except Exception as e:
                return self._json({"erro": f"o programa de vídeo não respondeu ({type(e).__name__})"}, 502)

        return self._json({"erro": "rota inexistente"}, 404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=8100)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    print(f"Aula Pronta em http://localhost:{a.porta}  |  IA: {ia.descricao()}")
    print(f"Resultados do teste (só para você): http://localhost:{a.porta}/app?chave={ADMIN_CHAVE}#resultados")
    ThreadingHTTPServer((a.host, a.porta), Handler).serve_forever()


if __name__ == "__main__":
    main()
