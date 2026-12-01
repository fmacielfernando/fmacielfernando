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


def modelo_inexistente(detalhe: str) -> bool:
    """A API aceitou a chave mas não conhece o modelo (ex.: 404 'Model not exist')."""
    return detalhe.startswith(("400", "404")) and "model" in detalhe.lower()


# nomes de modelos de texto comuns, testados quando a API não lista os modelos do plano
MODELOS_COMUNS = ["qwen3.5-plus", "qwen3-max", "qwen-plus-latest", "qwen-max", "qwen-plus", "qwen3-coder-plus",
                  "qwen-flash", "qwen-turbo", "qwen3-235b-a22b-instruct-2507", "qwen3-max-preview"]
NAO_TEXTO = ("wan", "image", "vl", "audio", "tts", "asr", "embed", "rerank", "ocr", "omni", "video", "speech", "mt-")


def listar_modelos(base_url: str, chave: str) -> list:
    """GET /models (formato OpenAI). Lista vazia se o endereço não oferecer a lista."""
    req = urllib.request.Request(f"{base_url.rstrip('/')}/models", headers={"Authorization": f"Bearer {chave}"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            dados = json.loads(r.read())
        return [m.get("id", "") for m in dados.get("data", []) if isinstance(m, dict) and m.get("id")]
    except Exception:
        return []


def achar_modelo(base_url: str, chave: str, relatorio: list) -> str | None:
    """Descobre um modelo de texto que funcione nesse endereço (pela lista do plano ou pelos nomes comuns)."""
    ids = listar_modelos(base_url, chave)
    if ids:
        relatorio.append("modelos do seu plano: " + ", ".join(ids[:20]))
        texto = [m for m in ids if not any(x in m.lower() for x in NAO_TEXTO)]
        candidatos = sorted(texto, key=lambda m: (0 if "plus" in m else 1 if "max" in m else 2 if "qwen" in m else 3, m))
    else:
        candidatos = MODELOS_COMUNS
    for m in candidatos[:12]:
        ok, det = testar_endereco(base_url, chave, m)
        if ok:
            relatorio.append(f"modelo '{m}' funcionou")
            return m
    relatorio.append("nenhum modelo de texto testado funcionou")
    return None


def resolver_qwen(chave: str, modelo: str, preferido: str | None = None):
    """Acha endereço e modelo que funcionam com a chave. Devolve (endereço, modelo, relatório) ou (None, None, relatório)."""
    urls = list(ENDERECOS_QWEN.items())
    if preferido:
        urls.sort(key=lambda kv: kv[1].rstrip("/") != preferido.rstrip("/"))
    relatorio = []
    for regiao, url in urls:
        ok, det = testar_endereco(url, chave, modelo)
        if ok:
            relatorio.append(f"{regiao}: funcionou com '{modelo}'")
            return url.rstrip("/"), modelo, relatorio
        if modelo_inexistente(det):
            relatorio.append(f"{regiao}: chave ACEITA, mas o modelo '{modelo}' não existe nesse plano")
            m = achar_modelo(url, chave, relatorio)
            if m:
                return url.rstrip("/"), m, relatorio
        else:
            relatorio.append(f"{regiao}: {det[:70]}")
    return None, None, relatorio


def salvar_config(cfg_novo: dict):
    cfg = ler_config_ia()
    cfg.update(cfg_novo)
    try:
        with open(ARQUIVO_IA, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.chmod(ARQUIVO_IA, 0o600)
    except OSError:
        pass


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


ARQUIVO_IA = (os.path.join(os.environ["ESCRITORIO_DADOS"], "ia.json") if os.environ.get("ESCRITORIO_DADOS")    # servidor na nuvem
              else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ia.json"))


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
        """Ao iniciar: testa chave e modelo. Se não funcionarem, procura o endereço e o modelo certos
        (só para o Qwen), passa a usá-los e guarda em ia.json. Devolve um texto para o Terminal."""
        ok, detalhe = testar_endereco(self.base_url, self.chave, self.modelo)
        if ok:
            return f"chave e modelo conferidos em {self.host}"
        if self.nome != "Qwen" or not (detalhe.startswith(("401", "403")) or modelo_inexistente(detalhe)):
            return f"não deu para conferir agora ({detalhe[:120]}); seguindo com {self.host}"
        url, modelo, relatorio = resolver_qwen(self.chave, self.modelo, self.base_url)
        if url:
            mudou = []
            if url != self.base_url:
                mudou.append(f"endereço {url.split('//')[-1].split('/')[0]}")
            if modelo != self.modelo:
                mudou.append(f"modelo '{modelo}' (o '{self.modelo}' não existe no seu plano)")
            self.base_url, self.modelo = url, modelo
            salvar_config({"provedor": "qwen", "chave": self.chave, "base_url": url, "modelo": modelo})
            return "passei a usar " + " e ".join(mudou) + ". Guardado para as próximas vezes."
        if any("ACEITA" in r for r in relatorio):
            raise ErroProvedor("a chave é aceita, mas nenhum modelo de texto funcionou (" + "; ".join(relatorio) +
                               "). Veja no console do Qwen Cloud o nome de um modelo de texto do seu plano e configure com"
                               " configurar_ia.py")
        raise ErroChave("a chave foi recusada em todos os endereços do Qwen (" + "; ".join(relatorio) +
                        "). Gere uma chave nova no console do Qwen Cloud, dentro do workspace do seu plano")

    @staticmethod
    def ferramentas(ferramentas_claude: list) -> list:
        """Converte as ferramentas (formato do Claude) para o formato da OpenAI."""
        return [{"type": "function", "function": {"name": f["name"], "description": f["description"],
                                                   "parameters": f["input_schema"]}} for f in ferramentas_claude]

    def conversar(self, mensagens: list, ferramentas: list) -> dict:
        """Uma chamada a /chat/completions. Devolve a mensagem do assistente (com ou sem tool_calls)."""
        corpo = {"model": self.modelo, "messages": mensagens, "tools": ferramentas, "temperature": 0.3,
                 "max_tokens": 1000}                 # resposta de WhatsApp é curta: o teto evita gasto fora do normal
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
