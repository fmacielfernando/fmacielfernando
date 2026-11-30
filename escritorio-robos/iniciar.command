#!/bin/bash
# Escritório dos Robôs: inicia o servidor e abre o navegador (Mac e Linux).
# Uso: no Terminal, arraste este arquivo para a janela e aperte Enter
#      (ou rode:  bash iniciar.command)
cd "$(dirname "$0")" || exit 1

if ! command -v python3 >/dev/null 2>&1; then
  echo "Não encontrei o Python 3."
  echo "No Mac, rode:  xcode-select --install   (ou instale pelo site python.org) e tente de novo."
  exit 1
fi

# na primeira vez cria um ambiente Python só para este projeto e instala o que o servidor precisa
if [ ! -x .venv/bin/python ]; then
  echo "Preparando na primeira vez (leva um minuto)..."
  python3 -m venv .venv || { echo "Falhou ao criar o ambiente Python."; exit 1; }
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r backend/requirements.txt || { rm -rf .venv; echo "Falhou ao instalar as dependências. Veja a mensagem acima."; exit 1; }
fi

echo "Para desligar o servidor: Ctrl + C nesta janela."
# Para abrir também no celular (mesma rede Wi-Fi), com senha:
#   bash iniciar.command --host 0.0.0.0 --senha UMA_SENHA
#
# padrão: robôs operando as estratégias com preço real e dinheiro fictício (troque com --modo sim / testnet)
# No Mac, "caffeinate" impede o computador de dormir enquanto o servidor roda (com a tampa do notebook
# fechada ele dorme mesmo assim, a não ser que esteja ligado a um monitor externo e à tomada).
if command -v caffeinate >/dev/null 2>&1; then
  echo "O Mac não vai dormir enquanto os robôs estiverem ligados."
  exec caffeinate -is .venv/bin/python backend/servidor.py --abrir --modo papel "$@"
fi
exec .venv/bin/python backend/servidor.py --abrir --modo papel "$@"
