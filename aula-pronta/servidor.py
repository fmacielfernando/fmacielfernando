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
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import ferramentas
import gerador
import ia

PASTA = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(PASTA, "web")
LIMITE_CORPO = 200_000
with open(os.path.join(PASTA, "dados", "videoaulas.json"), encoding="utf-8") as _f:
    VIDEOAULAS = json.load(_f)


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
                               "video_integrado": bool(os.environ.get("VIDEO_WEBHOOK_URL"))})
        if rota == "/api/curriculo":
            return self._json(gerador.CURRICULO)
        if rota == "/api/sequencias":
            return self._json(gerador.SEQUENCIAS)
        if rota == "/api/acervo":
            return self._json(gerador.ACERVO)
        if rota == "/api/videoaulas":
            return self._json(VIDEOAULAS)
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
                                       "comp": str(d.get("comp", ""))[:80], "cenas": _int(d.get("cenas"), 6, 3, 10),
                                       "contexto": str(d.get("contexto", ""))[:1500],
                                       "publico": "pequenos" if d.get("publico") == "pequenos" else "grandes"})
            r["srt"] = gerador.legenda_srt(r)
            return self._json(r)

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
    ThreadingHTTPServer((a.host, a.porta), Handler).serve_forever()


if __name__ == "__main__":
    main()
