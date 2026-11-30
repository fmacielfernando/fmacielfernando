"""
Avisos no Telegram: compras, vendas, stops, problemas de conexão e um resumo diário.

Configurar (uma vez):
  1. No Telegram, abra uma conversa com @BotFather, mande /newbot e siga as perguntas.
     Ele devolve um código parecido com 123456789:AAH...  (o "token" do seu bot).
  2. Abra a conversa com o bot que você criou e mande qualquer mensagem (ex.: "oi").
  3. Rode:  .venv/bin/python backend/avisos.py --configurar
     Cole o token quando pedir. O programa descobre o seu chat e manda uma mensagem de teste.

O token fica em backend/telegram.json, que NÃO vai para o GitHub (.gitignore).
Mandar uma mensagem de teste depois:  .venv/bin/python backend/avisos.py --teste
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
import urllib.parse
import urllib.request

ARQUIVO = (os.path.join(os.environ["ESCRITORIO_DADOS"], "telegram.json") if os.environ.get("ESCRITORIO_DADOS")
           else os.path.join(os.path.dirname(os.path.abspath(__file__)), "telegram.json"))
API = os.environ.get("ESCRITORIO_TELEGRAM_URL") or "https://api.telegram.org"   # (troca só em teste)
EMOJI = {"orion": "🔵", "vega": "🩷", "atlas": "🟠", "lyra": "🟢", "sirius": "🟣"}
NOMES = {"orion": "Órion", "vega": "Vega", "atlas": "Atlas", "lyra": "Lyra", "sirius": "Sírius"}


def _post(token: str, metodo: str, dados: dict, timeout: int = 15) -> dict:
    corpo = urllib.parse.urlencode(dados).encode()
    req = urllib.request.Request(f"{API}/bot{token}/{metodo}", data=corpo)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ler_config() -> dict | None:
    try:
        c = json.load(open(ARQUIVO, encoding="utf-8"))
        return c if c.get("token") and c.get("chat_id") else None
    except Exception:
        return None


class Avisos:
    """Fila de mensagens enviada por uma thread própria (o robô nunca espera o Telegram)."""

    def __init__(self, config: dict | None = None, hora_resumo: int = 21):
        self.config = config if config is not None else ler_config()
        self.hora_resumo = hora_resumo
        self.fila: queue.Queue = queue.Queue()
        self.ultimo_resumo = None
        self.ultimo_alerta_conexao = 0.0
        self.erros = 0
        if self.config:
            threading.Thread(target=self._trabalhar, daemon=True).start()

    @property
    def ativo(self) -> bool:
        return bool(self.config)

    def enviar(self, texto: str) -> None:
        if self.ativo:
            self.fila.put(texto)

    def _trabalhar(self):
        while True:
            texto = self.fila.get()
            for tentativa in range(4):
                try:
                    _post(self.config["token"], "sendMessage", {"chat_id": self.config["chat_id"], "text": texto})
                    self.erros = 0
                    break
                except Exception:
                    self.erros += 1
                    time.sleep(5 * (tentativa + 1))

    # ---- mensagens prontas ----
    @staticmethod
    def _p(v: float) -> str:
        casas = 0 if v >= 100 else 2 if v >= 1 else 4
        return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

    @staticmethod
    def _usd(v: float) -> str:
        return ("+" if v >= 0 else "−") + "US$ " + f"{abs(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

    def compra(self, rid: str, simbolo: str, valor: float, preco: float, segunda: bool, situacao: str = ""):
        o_que = "comprou a outra metade" if segunda else "comprou"
        txt = f"{EMOJI.get(rid, '🤖')} {NOMES.get(rid, rid)} {o_que}: {simbolo.replace('USDT', '')} a {self._p(preco)} (US$ {self._p(valor)})."
        self.enviar(txt + (f"\n{situacao}" if situacao else ""))

    def venda(self, rid: str, simbolo: str, preco: float, pnl: float, motivo: str):
        icone = "✅" if pnl > 0 else "🛑" if motivo == "stop" else "❌"
        self.enviar(f"{icone} {EMOJI.get(rid, '🤖')} {NOMES.get(rid, rid)} vendeu {simbolo.replace('USDT', '')} a {self._p(preco)} "
                    f"({motivo}): {self._usd(pnl)}.")

    def conexao(self, problema: str | None):
        if problema and time.time() - self.ultimo_alerta_conexao > 3600:     # no máximo 1 alerta por hora
            self.ultimo_alerta_conexao = time.time()
            self.enviar(f"⚠️ Escritório dos Robôs: {problema}. Os robôs tentam de novo sozinhos.")

    def talvez_resumo(self, montar) -> None:
        """Manda o resumo uma vez por dia, depois da hora marcada (horário deste computador)."""
        agora = time.localtime()
        hoje = time.strftime("%Y-%m-%d", agora)
        if self.ativo and agora.tm_hour >= self.hora_resumo and self.ultimo_resumo != hoje:
            self.ultimo_resumo = hoje
            self.enviar(montar())


def configurar():
    print(__doc__)
    token = input("Cole o token do seu bot e aperte Enter: ").strip()
    try:
        eu = _post(token, "getMe", {})
    except Exception as erro:
        raise SystemExit(f"Não consegui falar com o Telegram com esse token ({erro}). Confira e tente de novo.")
    print(f"Bot encontrado: @{eu['result']['username']}")
    print("Procurando a sua conversa com o bot (mande um 'oi' para ele se ainda não mandou)...")
    chat = None
    for _ in range(30):
        upd = _post(token, "getUpdates", {"timeout": 2})
        for u in reversed(upd.get("result", [])):
            m = u.get("message") or u.get("edited_message") or {}
            if m.get("chat", {}).get("id"):
                chat = m["chat"]["id"]
                break
        if chat:
            break
        time.sleep(2)
    if not chat:
        raise SystemExit("Não achei nenhuma mensagem para o bot. Mande um 'oi' para ele no Telegram e rode de novo.")
    with open(ARQUIVO, "w", encoding="utf-8") as f:
        json.dump({"token": token, "chat_id": chat}, f)
    _post(token, "sendMessage", {"chat_id": chat, "text": "🤖 Escritório dos Robôs conectado! Você vai receber aqui as compras, vendas e um resumo diário às 21h."})
    print(f"Pronto! Configuração salva em {ARQUIVO}. Veja a mensagem de teste no Telegram.")


if __name__ == "__main__":
    import sys
    if "--configurar" in sys.argv:
        configurar()
    elif "--teste" in sys.argv:
        c = ler_config()
        if not c:
            raise SystemExit("Ainda não configurado. Rode:  .venv/bin/python backend/avisos.py --configurar")
        _post(c["token"], "sendMessage", {"chat_id": c["chat_id"], "text": "🤖 Teste do Escritório dos Robôs: os avisos estão funcionando."})
        print("Mensagem de teste enviada.")
    else:
        print(__doc__)
