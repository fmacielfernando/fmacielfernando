"""
Fotos e PDFs dos clientes: lê a lista de materiais (ou qualquer texto) para o vendedor montar o orçamento.

Tenta, nesta ordem:
  1. Claude (se a IA configurada for o Claude): lê a imagem direto;
  2. Qwen com visão (modelo qwen-vl-max, mesma chave do Qwen; troque com "visao": {"modelo": "..."} no ia.json);
  3. PDF com texto: extrai o texto sem IA (precisa de: .venv/bin/pip install pypdf).
Se nada funcionar, o robô avisa que passou para o vendedor e você vê o aviso no painel.
"""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.error
import urllib.request

import provedor_compat as pc

LIMITE_BYTES = 8 * 1024 * 1024
PEDIDO = ("Esta é uma foto ou arquivo que um cliente mandou para uma loja. Transcreva o que estiver escrito. Se for uma lista de "
          "materiais ou produtos, devolva um item por linha no formato \"quantidade unidade - produto\" (ex.: \"10 sacos - cimento\"). "
          "Não invente itens; se algo estiver ilegível, escreva [ilegível]. Responda só com a transcrição.")


def _claude(dados: bytes, mime: str, cfg: dict) -> str:
    import anthropic
    chave = cfg.get("chave") if cfg.get("provedor") == "claude" else None
    cliente = anthropic.Anthropic(api_key=chave) if chave and not os.environ.get("ANTHROPIC_API_KEY") else anthropic.Anthropic()
    modelo = os.environ.get("ATENDIMENTO_MODELO", "claude-opus-5-5")
    if mime == "application/pdf":
        bloco = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(dados).decode()}}
    else:
        bloco = {"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(dados).decode()}}
    r = cliente.messages.create(model=modelo, max_tokens=1500,
                                messages=[{"role": "user", "content": [bloco, {"type": "text", "text": PEDIDO}]}])
    return "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()


def _qwen(dados: bytes, mime: str, cfg: dict, compat=None) -> str:
    base = (getattr(compat, "base_url", "") or os.environ.get("ATENDIMENTO_BASE_URL") or cfg.get("base_url")
            or pc.PADROES["qwen"]["base_url"]).rstrip("/")
    chave = getattr(compat, "chave", "") or cfg.get("chave") or os.environ.get("QWEN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY") or ""
    if not chave:
        raise RuntimeError("sem chave do Qwen")
    modelo = (cfg.get("visao") or {}).get("modelo") or "qwen-vl-max"
    corpo = {"model": modelo, "max_tokens": 1500, "messages": [{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{base64.b64encode(dados).decode()}"}},
        {"type": "text", "text": PEDIDO}]}]}
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(corpo).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return (json.loads(r.read())["choices"][0]["message"].get("content") or "").strip()


def _pdf_texto(dados: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(dados)).pages[:5]).strip()


def ler(dados: bytes, mime: str, compat=None, usar_claude: bool = False) -> tuple[str | None, str]:
    """Devolve (texto, de onde veio) ou (None, motivo)."""
    mime = (mime or "image/jpeg").split(";")[0]
    if not dados:
        return None, "arquivo vazio"
    if len(dados) > LIMITE_BYTES:
        return None, "arquivo maior que 8 MB"
    cfg = pc.ler_config_ia()
    provedor = (os.environ.get("ATENDIMENTO_PROVEDOR") or cfg.get("provedor") or "").lower()
    tentativas = []
    if mime == "application/pdf":
        tentativas.append(("texto do PDF", lambda: _pdf_texto(dados)))
    if usar_claude or provedor == "claude":
        tentativas.append(("Claude", lambda: _claude(dados, mime, cfg)))
    if provedor == "qwen" and mime.startswith("image/"):
        tentativas.append(("Qwen", lambda: _qwen(dados, mime, cfg, compat)))
    erros = []
    for nome, f in tentativas:
        try:
            texto = f()
            if texto and len(texto) >= 3:
                return texto[:3000], nome
            erros.append(f"{nome}: não achei texto")
        except urllib.error.HTTPError as e:
            erros.append(f"{nome}: HTTP {e.code}")
        except ImportError:
            erros.append(f"{nome}: falta instalar (veja visao.py)")
        except Exception as e:
            erros.append(f"{nome}: {type(e).__name__}: {str(e)[:120]}")
    if not tentativas:
        return None, "leitura de fotos precisa da IA do Claude ou do Qwen ligada"
    return None, "; ".join(erros)
