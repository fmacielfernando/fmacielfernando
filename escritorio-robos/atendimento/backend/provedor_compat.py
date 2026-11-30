"""
IAs com API no formato da OpenAI ("chat/completions"): Qwen (Alibaba), DeepSeek, OpenAI, Groq...
Sem bibliotecas extras: só HTTP com a biblioteca padrão do Python.

Configuração por variáveis de ambiente (antes de iniciar o servidor):
  ATENDIMENTO_PROVEDOR=qwen            usa os padrões do Qwen abaixo
  QWEN_API_KEY=sk-...                  a sua chave (ou DASHSCOPE_API_KEY)
  ATENDIMENTO_MODELO=qwen-plus         opcional (qwen-turbo é mais barato, qwen-max é o mais forte)
  ATENDIMENTO_BASE_URL=...             opcional. Padrão: endereço internacional do Model Studio.
                                       Conta da China: https://dashscope.aliyuncs.com/compatible-mode/v1
                                       Token Plan (Qwen Cloud): https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1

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


# endereços conhecidos do Model Studio (Alibaba Cloud): a chave só vale na região onde foi criada
ENDERECOS_QWEN = {
    "Token Plan do Qwen Cloud (Singapura)": "https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1",
    "internacional (Singapura)": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    "China (Pequim)": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "EUA (Virgínia)": "https://dashscope-us.aliyuncs.com/compatible-mode/v1",
}


def testar_endereco(base_url: str, chave: str, modelo: str) -> tuple[bool, str]:
    """Uma chamada mínima (poucos tokens) para ver se a chave funciona naquele endereço."""
    corpo = {"model": modelo, "messages": [{"role": "user", "content": "oi"}], "max_tokens": 5}
    req = urllib.request.Request(f"{base_url.rstrip('/')}/chat/completions", data=json.dumps(corpo).encode(),
                                 headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            r.read()
        return True, "funcionou"
    except urllib.error.HTTPError as e:
        return False, f"{e.code}: {e.read().decode(errors='ignore')[:160]}"
    except Exception as e:
        return False, f"não respondeu ({type(e).__name__})"


def pista_da_chave(chave: str) -> str:
    """Pelo começo da chave, de onde ela parece ser (sem mostrar a chave)."""
    if chave.startswith("sk-or-"):
        return ("parece ser do OpenRouter. Use: export ATENDIMENTO_PROVEDOR=compat; "
                "export ATENDIMENTO_BASE_URL=https://openrouter.ai/api/v1; export ATENDIMENTO_API_KEY=sua-chave; "
                "export ATENDIMENTO_MODELO=qwen/qwen-plus (confira o nome do modelo no site do OpenRouter)")
    if chave.startswith("sk-ant-"):
        return "parece ser uma chave da Anthropic (Claude), não do Qwen: use ANTHROPIC_API_KEY e não defina ATENDIMENTO_PROVEDOR"
    if not chave.startswith("sk-"):
        return "não começa com 'sk-' como as chaves do Model Studio da Alibaba: confira se copiou a chave certa (e inteira)"
    return ""


ARQUIVO_IA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ia.json")


def ler_config_ia() -> dict:
    """atendimento/ia.json, criado por configurar_ia.py (as variáveis de ambiente, se existirem, têm prioridade)."""
    try:
        with open(ARQUIVO_IA, encoding="utf-8") as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


class ProvedorCompat:
    def __init__(self, tipo: str, config: dict | None = None):
        p = PADROES[tipo]
        c = config or {}
        self.base_url = (os.environ.get("ATENDIMENTO_BASE_URL") or c.get("base_url") or p["base_url"]).rstrip("/")
        self.modelo = os.environ.get("ATENDIMENTO_MODELO") or c.get("modelo") or p["modelo"]
        bruta = next((os.environ[k] for k in p["chaves"] if os.environ.get(k)), "") or c.get("chave", "")
        self.chave = bruta.strip().strip('"').strip("'").strip()      # tira espaços e aspas coladas por engano
        self.nome = p["nome"]
        if not self.chave:
            raise ErroChave(f"faltou a chave ({' ou '.join(p['chaves'])})")
        if not self.base_url or not self.modelo:
            raise ErroProvedor("defina ATENDIMENTO_BASE_URL e ATENDIMENTO_MODELO")

    @property
    def descricao(self) -> str:
        return f"{self.nome} ({self.modelo})"

    @property
    def host(self) -> str:
        return self.base_url.split("//")[-1].split("/")[0]

    def verificar(self) -> str:
        """Ao iniciar: testa a chave. Se for recusada no endereço atual, tenta os outros endereços do Qwen
        e, achando um que funcione, passa a usá-lo e guarda em ia.json. Devolve um texto para o Terminal."""
        ok, detalhe = testar_endereco(self.base_url, self.chave, self.modelo)
        if ok:
            return f"chave conferida em {self.host}"
        if not detalhe.startswith(("401", "403")) or self.nome != "Qwen":
            return f"não deu para conferir agora ({detalhe[:120]}); seguindo com {self.host}"
        resultados = [f"{self.host}: recusada"]
        for regiao, url in ENDERECOS_QWEN.items():
            if url.rstrip("/") == self.base_url:
                continue
            ok, det = testar_endereco(url, self.chave, self.modelo)
            if ok:
                self.base_url = url.rstrip("/")
                cfg = ler_config_ia()
                cfg.update({"provedor": cfg.get("provedor", "qwen"), "chave": cfg.get("chave", self.chave),
                            "base_url": self.base_url, "modelo": self.modelo})
                try:
                    with open(ARQUIVO_IA, "w", encoding="utf-8") as f:
                        json.dump(cfg, f, ensure_ascii=False, indent=2)
                    os.chmod(ARQUIVO_IA, 0o600)
                except OSError:
                    pass
                return f"a chave não valia em {resultados[0].split(':')[0]}, mas funciona no endereço {regiao}: passei a usar esse"
            resultados.append(f"{regiao}: {det[:60]}")
        raise ErroChave("a chave foi recusada em todos os endereços do Qwen (" + "; ".join(resultados) +
                        "). Gere uma chave nova no console do Qwen Cloud, dentro do workspace do seu plano")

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
            onde = self.base_url.split("//")[-1].split("/")[0]          # mostra para onde a chave foi enviada
            if e.code in (401, 403):
                raise ErroChave(f"{e.code} em {onde}: {texto}") from None
            raise ErroProvedor(f"{e.code} em {onde}: {texto}") from None
        except (urllib.error.URLError, TimeoutError) as e:
            raise ErroProvedor(f"sem conexão: {e}") from None
        try:
            return dados["choices"][0]["message"]
        except (KeyError, IndexError):
            raise ErroProvedor(f"resposta inesperada: {str(dados)[:200]}") from None
