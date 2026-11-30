#!/bin/bash
# Escritório dos Robôs 24 horas num Linux (servidor na nuvem ou Raspberry Pi).
# Instala as dependências e cria um serviço que liga sozinho com a máquina e se reinicia se cair.
#
# Uso (dentro da pasta escritorio-robos):
#   bash instalar_linux.sh UMA_SENHA            # modo papel (padrão)
#   bash instalar_linux.sh UMA_SENHA testnet    # com as chaves da testnet (veja o README)
#
# Depois:  sudo systemctl status escritorio-robos     (ver se está rodando)
#          sudo journalctl -u escritorio-robos -f     (ver as mensagens)
set -e
cd "$(dirname "$0")"
PASTA="$(pwd)"
SENHA="$1"
MODO="${2:-papel}"
if [ -z "$SENHA" ]; then
  echo "Uso: bash instalar_linux.sh UMA_SENHA [papel|testnet|sim]"
  echo "A senha protege a página quando você abrir pelo celular."
  exit 1
fi

if ! python3 -m venv --help >/dev/null 2>&1; then
  echo "Instalando o Python (pede a senha do usuário do Linux)..."
  sudo apt-get update -y && sudo apt-get install -y python3 python3-venv
fi
if [ ! -x .venv/bin/python ]; then
  echo "Preparando o ambiente Python..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
fi
.venv/bin/python -m pip install --quiet -r backend/requirements.txt
echo "Dependências instaladas."

if [ ! -d /run/systemd/system ]; then   # systemd não está ativo (ex.: dentro de um container)
  echo "Este Linux não tem systemd. Para rodar à mão:"
  echo "  ESCRITORIO_SENHA='$SENHA' .venv/bin/python backend/servidor.py --modo $MODO --host 0.0.0.0"
  exit 0
fi

# a senha fica num arquivo que só o administrador lê (não no arquivo do serviço)
echo "ESCRITORIO_SENHA=$SENHA" | sudo tee /etc/escritorio-robos.env >/dev/null
[ -n "$BINANCE_TESTNET_KEY" ] && echo "BINANCE_TESTNET_KEY=$BINANCE_TESTNET_KEY" | sudo tee -a /etc/escritorio-robos.env >/dev/null
[ -n "$BINANCE_TESTNET_SECRET" ] && echo "BINANCE_TESTNET_SECRET=$BINANCE_TESTNET_SECRET" | sudo tee -a /etc/escritorio-robos.env >/dev/null
sudo chmod 600 /etc/escritorio-robos.env

sudo tee /etc/systemd/system/escritorio-robos.service >/dev/null <<SERVICO
[Unit]
Description=Escritório dos Robôs
After=network-online.target
Wants=network-online.target

[Service]
User=$(whoami)
WorkingDirectory=$PASTA
EnvironmentFile=/etc/escritorio-robos.env
ExecStart=$PASTA/.venv/bin/python $PASTA/backend/servidor.py --modo $MODO --host 0.0.0.0 --porta 8000
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
SERVICO

sudo systemctl daemon-reload
sudo systemctl enable --now escritorio-robos
sleep 3
sudo systemctl --no-pager --lines=5 status escritorio-robos || true
echo
echo "Pronto! Os robôs ligam sozinhos quando a máquina liga."
echo "Abra no navegador:  http://IP_DA_MAQUINA:8000/   (pede a senha)"
echo "Avisos no Telegram: .venv/bin/python backend/avisos.py --configurar   e depois   sudo systemctl restart escritorio-robos"
