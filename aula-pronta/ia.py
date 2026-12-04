"""
Cliente da IA Qwen (Alibaba Model Studio), formato OpenAI "chat/completions".
Só biblioteca padrão do Python.

Configure por variáveis de ambiente OU pelo arquivo aula-pronta/ia.json:
  QWEN_API_KEY=sk-...           (ou DASHSCOPE_API_KEY)
  QWEN_MODELO=qwen-plus         (qwen-flash é mais barato; qwen-max é o mais forte)
  QWEN_BASE_URL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1
  QWEN_MODELO_FERRAMENTAS=...   (opcional: outro modelo para as ferramentas de 1 clique)
  QWEN_PENSAR=1                 (liga o "raciocínio" do modelo: melhor, mas bem mais lento)
ia.json: {"chave": "sk-...", "modelo": "qwen-plus", "base_url": "...", "pensar": false}

Sem chave, a plataforma funciona no "modo modelo" (planos montados a partir dos dados locais).
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(PASTA, "ia.json")
BASE_PADRAO = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"


def _config() -> dict:
    try:
        with open(ARQUIVO, encoding="utf-8") as f:
            c = json.load(f)
            c = c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        c = {}
    chave = os.environ.get("QWEN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY") or c.get("chave", "")
    return {
        "chave": chave.strip().strip('"').strip("'"),
        "modelo": os.environ.get("QWEN_MODELO") or c.get("modelo") or "qwen-plus",
        # textos curtos das ferramentas de 1 clique podem usar um modelo mais caprichoso (ex.: acerta rimas)
        "modelo_ferramentas": os.environ.get("QWEN_MODELO_FERRAMENTAS") or c.get("modelo_ferramentas") or "",
        # modelos que "pensam" antes de responder ficam lentos (2 min por plano): desligado por padrão
        "pensar": str(os.environ.get("QWEN_PENSAR", c.get("pensar", False))).lower() in ("1", "true", "sim"),
        "base_url": (os.environ.get("QWEN_BASE_URL") or c.get("base_url") or BASE_PADRAO).rstrip("/"),
    }


def disponivel() -> bool:
    return bool(_config()["chave"])


def descricao(modelo: str = "") -> str:
    c = _config()
    return f"Qwen ({modelo or c['modelo']})" if c["chave"] else "modo modelo (sem IA)"


def modelo_ferramentas() -> str:
    c = _config()
    return c["modelo_ferramentas"] or c["modelo"]


class ErroIA(Exception):
    pass


def conversar(sistema: str, usuario: str, max_tokens: int = 3500, temperatura: float = 0.7, modelo: str = "") -> tuple[str, dict]:
    """Devolve (texto, uso_de_tokens)."""
    c = _config()
    if not c["chave"]:
        raise ErroIA("IA não configurada")
    corpo = {
        "model": modelo or c["modelo"],
        "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
        "max_tokens": max_tokens,
        "temperature": temperatura,
        "response_format": {"type": "json_object"},
        "enable_thinking": c["pensar"],
    }
    req = urllib.request.Request(
        f"{c['base_url']}/chat/completions", data=json.dumps(corpo).encode(),
        headers={"Authorization": f"Bearer {c['chave']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            dados = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise ErroIA(f"{e.code}: {e.read().decode(errors='ignore')[:200]}") from e
    except Exception as e:
        raise ErroIA(f"sem resposta ({type(e).__name__})") from e
    try:
        texto = dados["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise ErroIA("resposta em formato inesperado") from e
    return texto, dados.get("usage", {})


def extrair_json(texto: str) -> dict:
    """Aceita JSON puro ou dentro de ```json ... ```."""
    texto = texto.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", texto, re.S)
    if m:
        texto = m.group(1)
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini < 0 or fim < 0:
        raise ErroIA("a IA não devolveu JSON")
    return json.loads(texto[ini:fim + 1])
