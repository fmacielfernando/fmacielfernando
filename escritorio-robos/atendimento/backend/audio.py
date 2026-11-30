"""
Áudios dos clientes: transforma o áudio do WhatsApp em texto para o atendente responder.

Tenta, nesta ordem:
  1. o que estiver em atendimento/ia.json -> "transcricao" (opcional):
       {"tipo": "openai", "base_url": "https://api.groq.com/openai/v1", "chave": "...", "modelo": "whisper-large-v3"}
       (qualquer serviço no formato /audio/transcriptions da OpenAI: OpenAI, Groq...)
       {"tipo": "qwen", "modelo": "qwen3-asr-flash"}  (usa a chave e o endereço do Qwen já configurados)
  2. se a IA configurada for o Qwen: o modelo de transcrição do Qwen (qwen3-asr-flash), com a mesma chave;
  3. reconhecimento grátis no próprio computador, se instalado:  .venv/bin/pip install faster-whisper
     (na primeira vez baixa o modelo, uns 500 MB; depois funciona sem internet).
Se nada funcionar, o robô pede educadamente para o cliente escrever, e o dono vê o aviso no histórico.
"""
from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
import urllib.error
import urllib.request
import uuid

import provedor_compat as pc

LIMITE_BYTES = 10 * 1024 * 1024          # o Qwen aceita até 10 MB / 5 minutos
_whisper = {"modelo": None, "erro": None}
_trava = threading.Lock()


def _post_json(url: str, chave: str, corpo: dict, timeout=60) -> dict:
    req = urllib.request.Request(url, data=json.dumps(corpo).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {chave}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _qwen(dados: bytes, mime: str, cfg_ia: dict, modelo: str, compat=None) -> str:
    base = (getattr(compat, "base_url", "") or os.environ.get("ATENDIMENTO_BASE_URL") or cfg_ia.get("base_url")
            or pc.PADROES["qwen"]["base_url"]).rstrip("/")
    chave = getattr(compat, "chave", "") or cfg_ia.get("chave") or os.environ.get("QWEN_API_KEY") or os.environ.get("DASHSCOPE_API_KEY") or ""
    mime = mime.split(";")[0] or "audio/ogg"
    if not chave:
        raise RuntimeError("sem chave do Qwen")
    b64 = base64.b64encode(dados).decode()
    corpo = {"model": modelo, "stream": False,
             "messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": {"data": f"data:{mime};base64,{b64}"}}]}],
             "asr_options": {"language": "pt", "enable_itn": True}}
    r = _post_json(base + "/chat/completions", chave, corpo)
    return (r["choices"][0]["message"].get("content") or "").strip()


def _openai(dados: bytes, mime: str, t: dict) -> str:
    """POST multipart em {base_url}/audio/transcriptions (formato do Whisper da OpenAI)."""
    fronteira = uuid.uuid4().hex
    ext = {"audio/ogg": "ogg", "audio/webm": "webm", "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/wav": "wav"}.get(mime.split(";")[0], "ogg")
    partes = []
    for nome, valor in (("model", t.get("modelo", "whisper-1")), ("language", "pt"), ("response_format", "json")):
        partes.append(f"--{fronteira}\r\nContent-Disposition: form-data; name=\"{nome}\"\r\n\r\n{valor}\r\n".encode())
    partes.append(f"--{fronteira}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"audio.{ext}\"\r\n"
                  f"Content-Type: {mime.split(';')[0]}\r\n\r\n".encode() + dados + b"\r\n")
    partes.append(f"--{fronteira}--\r\n".encode())
    req = urllib.request.Request(t["base_url"].rstrip("/") + "/audio/transcriptions", data=b"".join(partes), method="POST",
                                 headers={"Authorization": f"Bearer {t.get('chave', '')}",
                                          "Content-Type": f"multipart/form-data; boundary={fronteira}"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return (json.loads(r.read()).get("text") or "").strip()


def whisper_local_disponivel() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def _local(dados: bytes, mime: str) -> str:
    from faster_whisper import WhisperModel
    with _trava:
        if _whisper["modelo"] is None:
            _whisper["modelo"] = WhisperModel(os.environ.get("ATENDIMENTO_WHISPER", "small"), device="cpu", compute_type="int8")
    ext = "webm" if "webm" in mime else "ogg"
    with tempfile.NamedTemporaryFile(suffix="." + ext, delete=False) as f:
        f.write(dados)
        caminho = f.name
    try:
        segmentos, _ = _whisper["modelo"].transcribe(caminho, language="pt", vad_filter=True)
        return " ".join(s.text.strip() for s in segmentos).strip()
    finally:
        os.unlink(caminho)


def opcoes() -> list[str]:
    """Quais caminhos de transcrição estão disponíveis agora (para o painel mostrar)."""
    cfg = pc.ler_config_ia()
    out = []
    t = cfg.get("transcricao") or {}
    if t.get("tipo") == "openai" and t.get("base_url"):
        out.append(f"serviço configurado ({t.get('modelo', 'whisper')})")
    provedor = (os.environ.get("ATENDIMENTO_PROVEDOR") or cfg.get("provedor") or "").lower()
    if t.get("tipo") == "qwen" or provedor == "qwen":
        out.append("Qwen (" + (t.get("modelo") or "qwen3-asr-flash") + ")")
    if whisper_local_disponivel():
        out.append("no próprio computador (faster-whisper)")
    return out


def transcrever(dados: bytes, mime: str = "audio/ogg", compat=None) -> tuple[str | None, str]:
    """Devolve (texto, de onde veio) ou (None, motivo)."""
    if not dados:
        return None, "áudio vazio"
    if len(dados) > LIMITE_BYTES:
        return None, "áudio maior que 10 MB"
    cfg = pc.ler_config_ia()
    t = cfg.get("transcricao") or {}
    provedor = (os.environ.get("ATENDIMENTO_PROVEDOR") or cfg.get("provedor") or "").lower()
    tentativas = []
    if t.get("tipo") == "openai" and t.get("base_url"):
        tentativas.append(("serviço configurado", lambda: _openai(dados, mime, t)))
    if t.get("tipo") == "qwen" or provedor == "qwen":
        tentativas.append(("Qwen", lambda: _qwen(dados, mime, cfg, t.get("modelo") or "qwen3-asr-flash", compat)))
    if whisper_local_disponivel():
        tentativas.append(("computador", lambda: _local(dados, mime)))
    erros = []
    for nome, f in tentativas:
        try:
            texto = f()
            if texto:
                return texto, nome
            erros.append(f"{nome}: veio vazio")
        except urllib.error.HTTPError as e:
            try:
                det = e.read().decode()[:200]
            except Exception:
                det = ""
            erros.append(f"{nome}: HTTP {e.code} {det}")
        except Exception as e:
            erros.append(f"{nome}: {type(e).__name__}: {str(e)[:160]}")
    if not tentativas:
        return None, "nenhuma transcrição configurada (veja a aba IA do painel)"
    return None, "; ".join(erros)


def baixar_midia_whatsapp(wa: dict, media_id: str) -> tuple[bytes, str]:
    """A Meta manda só o ID do áudio: pega o endereço temporário e baixa o arquivo (com o token)."""
    versao = wa.get("versao", "v21.0")
    auth = {"Authorization": f"Bearer {wa['token']}"}
    with urllib.request.urlopen(urllib.request.Request(f"https://graph.facebook.com/{versao}/{media_id}", headers=auth), timeout=20) as r:
        info = json.loads(r.read())
    with urllib.request.urlopen(urllib.request.Request(info["url"], headers=auth), timeout=60) as r:
        dados = r.read(LIMITE_BYTES + 1)
    return dados, info.get("mime_type", "audio/ogg")
