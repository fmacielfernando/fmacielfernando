#!/bin/bash
# Escritório dos Robôs num servidor na nuvem (Ubuntu 22.04 ou 24.04), com https automático e grátis.
#
# Instalar (a primeira vez):
#   sudo bash escritorio-robos/nuvem/instalar_nuvem.sh UMA_SENHA_FORTE
#   sudo bash escritorio-robos/nuvem/instalar_nuvem.sh UMA_SENHA_FORTE meudominio.com.br   (se tiver domínio)
#
# Atualizar (depois de mandar o zip novo e descompactar):
#   sudo bash escritorio-robos/nuvem/instalar_nuvem.sh
#   (sem senha: mantém a senha, o endereço e tudo o que foi configurado pelo painel)
#
# Opções por variável (antes do comando):
#   AUDIO=1      instala o reconhecimento de áudio grátis (faster-whisper; precisa de 2 GB de memória)
#   CONTATO=...  link do botão "Quero isso no meu negócio" da demonstração (ex.: https://wa.me/5511999999999)
#   MODO=sim     robôs de cripto com dados fictícios (padrão: papel, preços reais da Binance sem dinheiro)
#   FUSO=...     fuso horário dos negócios (padrão: America/Sao_Paulo; ex.: America/Manaus, America/Recife)
#
# O que fica onde:
#   /opt/escritorio-robos          o programa (trocado a cada atualização)
#   /var/lib/escritorio-robos      bancos, configurações do painel, chaves (nunca é apagado)
#   /etc/escritorio-robos.env      senha e endereço (só o administrador lê)
set -euo pipefail

if [ "$(id -u)" != 0 ]; then echo "Rode com sudo:  sudo bash $0 $*"; exit 1; fi
ORIGEM="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/escritorio-robos
DADOS=/var/lib/escritorio-robos
ENVF=/etc/escritorio-robos.env
SENHA="${1:-}"
DOMINIO="${2:-}"

# ---------- senha, endereço e opções (reaproveita o que já existe numa atualização) ----------
if [ -f "$ENVF" ]; then
  # shellcheck disable=SC1090
  source "$ENVF"
fi
SENHA="${SENHA:-${ESCRITORIO_SENHA:-}}"
if [ -z "$SENHA" ]; then
  echo "Uso: sudo bash $0 UMA_SENHA_FORTE [dominio]"
  echo "A senha protege o painel e o escritório. A demonstração (/demo) continua aberta para qualquer pessoa."
  exit 1
fi
if [ ${#SENHA} -lt 8 ]; then echo "Use uma senha com pelo menos 8 caracteres."; exit 1; fi
if [ -z "$DOMINIO" ] && [ -n "${ESCRITORIO_URL:-}" ]; then DOMINIO="${ESCRITORIO_URL#https://}"; fi
if [ -z "$DOMINIO" ]; then
  IP="$(curl -s4 --max-time 8 https://api.ipify.org || true)"
  [ -z "$IP" ] && IP="$(hostname -I | awk '{print $1}')"
  DOMINIO="$(echo "$IP" | tr . -).sslip.io"        # endereço grátis que aponta para o IP do servidor
fi
CONTATO="${CONTATO:-${ESCRITORIO_DEMO_CONTATO:-}}"
MODO="${MODO:-${ESCRITORIO_MODO:-papel}}"
FUSO="${FUSO:-${TZ:-America/Sao_Paulo}}"            # servidores na nuvem vêm em UTC: agenda e lembretes precisam do horário local
[ -e "/usr/share/zoneinfo/$FUSO" ] || { echo "Fuso horário desconhecido: $FUSO"; exit 1; }

echo "==> Instalando programas do sistema (Python, Caddy para o https)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y -q
apt-get install -y -q python3 python3-venv rsync curl caddy

echo "==> Copiando o programa para $APP..."
id escritorio >/dev/null 2>&1 || useradd --system --home "$DADOS" --shell /usr/sbin/nologin escritorio
mkdir -p "$APP" "$DADOS"
rsync -a --delete --exclude .venv --exclude '__pycache__' --exclude '*.db' --exclude '*.db-*' \
  --exclude 'atendimento/ia.json' --exclude 'atendimento/whatsapp.json' --exclude 'loja/whatsapp.json' \
  --exclude 'backend/telegram.json' --exclude 'atendimento/meta_app.json' --exclude '*.anterior' "$ORIGEM"/ "$APP"/

# chaves que você já tinha configurado no computador vão junto na primeira vez (se estiverem na pasta do zip)
copiar_se_novo() { if [ -f "$1" ] && [ ! -f "$2" ]; then mkdir -p "$(dirname "$2")"; cp "$1" "$2"; echo "    trouxe $(basename "$1")"; fi; }
copiar_se_novo "$ORIGEM/atendimento/ia.json" "$DADOS/ia.json"
copiar_se_novo "$ORIGEM/backend/telegram.json" "$DADOS/telegram.json"
copiar_se_novo "$ORIGEM/atendimento/meta_app.json" "$DADOS/meta_app.json"
copiar_se_novo "$ORIGEM/atendimento/whatsapp.json" "$DADOS/salao/whatsapp.json"
copiar_se_novo "$ORIGEM/loja/whatsapp.json" "$DADOS/loja/whatsapp.json"

echo "==> Preparando o Python (pode levar alguns minutos na primeira vez)..."
[ -x "$APP/.venv/bin/python" ] || python3 -m venv "$APP/.venv"
"$APP/.venv/bin/python" -m pip install -q --upgrade pip
"$APP/.venv/bin/python" -m pip install -q -r "$APP/backend/requirements.txt"
if [ "${AUDIO:-0}" = 1 ]; then
  echo "==> Instalando o reconhecimento de áudio (faster-whisper)..."
  "$APP/.venv/bin/python" -m pip install -q faster-whisper
fi
chown -R escritorio: "$DADOS"
chmod 700 "$DADOS"

echo "==> Guardando senha e endereço em $ENVF..."
umask 077
cat > "$ENVF" <<EOF
ESCRITORIO_SENHA='${SENHA//\'/}'
ESCRITORIO_DADOS=$DADOS
ESCRITORIO_URL=https://$DOMINIO
ESCRITORIO_DEMO_CONTATO='${CONTATO//\'/}'
ESCRITORIO_MODO=$MODO
TZ=$FUSO
HOME=$DADOS
EOF
chmod 600 "$ENVF"

echo "==> Criando o serviço (liga sozinho e se reinicia se cair)..."
cat > /etc/systemd/system/escritorio-robos.service <<EOF
[Unit]
Description=Escritório dos Robôs
After=network-online.target
Wants=network-online.target

[Service]
User=escritorio
WorkingDirectory=$APP
EnvironmentFile=$ENVF
ExecStart=$APP/.venv/bin/python backend/servidor.py --modo \${ESCRITORIO_MODO} --porta 8000
Restart=always
RestartSec=5
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=$DADOS
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

echo "==> Configurando o https ($DOMINIO)..."
cat > /etc/caddy/Caddyfile <<EOF
$DOMINIO {
	encode gzip
	reverse_proxy 127.0.0.1:8000
}
EOF
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 80/tcp >/dev/null; ufw allow 443/tcp >/dev/null
fi

systemctl daemon-reload
systemctl enable --now escritorio-robos >/dev/null
systemctl restart escritorio-robos
systemctl reload caddy || systemctl restart caddy

echo "==> Conferindo..."
for _ in $(seq 1 30); do
  if curl -s -o /dev/null http://127.0.0.1:8000/entrar; then OK=1; break; fi
  sleep 1
done
if [ "${OK:-0}" != 1 ]; then
  echo "O programa não respondeu. Veja o motivo com:  sudo journalctl -u escritorio-robos -n 50"
  exit 1
fi

cat <<EOF

  Escritório dos Robôs no ar! (o certificado https pode levar até 1 minuto na primeira vez)

  Painel do Dono:   https://$DOMINIO/painel        (senha que você escolheu)
  Escritório 3D:    https://$DOMINIO/?ws=auto
  Demonstração:     https://$DOMINIO/demo          (aberta, para mostrar a clientes)
  Webhook da Meta:  https://$DOMINIO/webhook/whatsapp       (salão)
                    https://$DOMINIO/webhook/whatsapp-loja  (loja)

  Horário usado:    $FUSO (agenda, lembretes e cópia de segurança diária às 3h)
  Cópias de segurança: $DADOS/backups (todo dia; baixe pelo admin › Configurações)

  Ver se está rodando:   sudo systemctl status escritorio-robos
  Ver as mensagens:      sudo journalctl -u escritorio-robos -f
  Atualizar:             mande o zip novo, descompacte e rode de novo:  sudo bash escritorio-robos/nuvem/instalar_nuvem.sh

EOF
