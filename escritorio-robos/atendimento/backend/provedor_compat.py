"""
IAs com API no formato da OpenAI ("chat/completions"): Qwen (Alibaba), DeepSeek, OpenAI, Groq...
Sem bibliotecas extras: só HTTP com a biblioteca padrão do Python.

Configuração por variáveis de ambiente (antes de iniciar o servidor):
  ATENDIMENTO_PROVEDOR=qwen            usa os padrões do Qwen abaixo
  QWEN_API_KEY=sk-...                  a sua chave (ou DASHSCOPE_API_KEY)
  ATENDIMENTO_MODELO=qwen-plus         opcional (qwen-turbo é mais barato, qwen-max é o mais forte)
  ATENDIMENTO_BASE_URL=...             opcional. Padrão: endereço internacional do Model Studio.
                                       Conta da China: https://dashscope.aliyuncs.com/compatible-mode/v1

Para outro provedor compatível: ATENDIMENTO_PROVEDOR=compat + ATENDIMENTO_BASE_URL + ATENDIMENTO_MODELO
+ ATENDIMENTO_API_KEY.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

PADROES = {
    "qwen": {"base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "modelo": "qwen-plus",
             "chaves": ("QWEN_API_KEY", "DASHSCOPE_API_KEY", "ATENDIMENTO_API_KEY"), "nome": "Qwen"},
    "compat": {"base_url": "", "modelo": "", "chaves": ("ATENDIMENTO_API_KEY",), "nome": "IA compatível"},
}


class ErroChave(Exception):
    """Chave recusada (401/403)."""


class ErroProvedor(Exception):
    """Qualquer outra falha da API (fora do ar, limite, modelo inexistente...)."""


class ProvedorCompat:
    def __init__(self, tipo: str):
        p = PADROES[tipo]
        self.base_url = (os.environ.get("ATENDIMENTO_BASE_URL") or p["base_url"]).rstrip("/")
        self.modelo = os.environ.get("ATENDIMENTO_MODELO") or p["modelo"]
        self.chave = next((os.environ[k] for k in p["chaves"] if os.environ.get(k)), "")
        self.nome = p["nome"]
        if not self.chave:
            raise ErroChave(f"faltou a chave ({' ou '.join(p['chaves'])})")
        if not self.base_url or not self.modelo:
            raise ErroProvedor("defina ATENDIMENTO_BASE_URL e ATENDIMENTO_MODELO")

    @property
    def descricao(self) -> str:
        return f"{self.nome} ({self.modelo})"

    @staticmethod
    def ferramentas(ferramentas_claude: list) -> list:
        """Converte as ferramentas (formato do Claude) para o formato da OpenAI."""
        return [{"type": "function", "function": {"name": f["name"], "description": f["description"],
                                                   "parameters": f["input_schema"]}} for f in ferramentas_claude]

    def conversar(self, mensagens: list, ferramentas: list) -> dict:
        """Uma chamada a /chat/completions. Devolve a mensagem do assistente (com ou sem tool_calls)."""
        corpo = {"model": self.modelo, "messages": mensagens, "tools": ferramentas, "temperature": 0.3}
        if self.nome == "Qwen":
            corpo["enable_thinking"] = False        # modelos Qwen3 híbridos: resposta direta, mais rápida
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=json.dumps(corpo).encode(),
            headers={"Authorization": f"Bearer {self.chave}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                dados = json.loads(r.read())
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="ignore")[:300]
            if e.code in (401, 403):
                raise ErroChave(f"{e.code}: {texto}") from None
            raise ErroProvedor(f"{e.code}: {texto}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise ErroProvedor(f"sem conexão: {e}") from None
        try:
            return dados["choices"][0]["message"]
        except (KeyError, IndexError):
            raise ErroProvedor(f"resposta inesperada: {str(dados)[:200]}") from None
