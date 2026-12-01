#!/bin/bash
# Escritório dos Robôs no seu domínio, rodando NESTE Mac, com https, pelo Túnel da Cloudflare (grátis).
#
# Antes (uma vez só): o domínio precisa estar na sua conta da Cloudflare (veja o README: "Colocar no domínio pelo Mac").
# Uso: no Terminal, digite  bash  (com espaço), arraste este arquivo para a janela e aperte Enter.
#      Outro domínio:  DOMINIO=meudominio.com.br OUTROS="" bash ligar_no_dominio.command
#
# DOMINIO é o principal: é o que aparece nos links que os robôs mandam no WhatsApp (sem acento fica mais limpo).
# OUTROS são endereços extras que abrem o mesmo sistema (ex.: o domínio com acento).
#
# Na primeira vez: instala o programa da Cloudflare (cloudflared), abre o navegador para você entrar na Cloudflare e
# escolher o domínio, cria o túnel e pede a senha do administrador. Depois é só rodar de novo para ligar.
# Enquanto esta janela estiver aberta o sistema fica no ar e o Mac não dorme. Para desligar: Ctrl + C.
cd "$(dirname "$0")" || exit 1
DOMINIO="${DOMINIO:-escritoriodosrobos.app.br}"
OUTROS="${OUTROS-escritóriodosrobôs.com.br}"
command -v python3 >/dev/null 2>&1 || { echo "Não encontrei o Python 3. No Mac, rode:  xcode-select --install   e tente de novo."; exit 1; }
# domínio com acento: a internet usa o nome "traduzido" (xn--...). O navegador mostra com acento normalmente.
idna() { python3 -c 'import sys, unicodedata; print(unicodedata.normalize("NFC", sys.argv[1]).strip().lower().encode("idna").decode())' "$1"; }
NOME_BONITO="$DOMINIO"
DOMINIO="$(idna "$DOMINIO")" || { echo "Nome de domínio inválido: $NOME_BONITO"; exit 1; }
EXTRAS=""
for d in $OUTROS; do x="$(idna "$d")" || { echo "Nome de domínio inválido: $d"; exit 1; }; EXTRAS="$EXTRAS $x"; done
TUNEL="escritorio-robos"
DADOS="$HOME/EscritorioDosRobos-dados"          # clientes, conversas, chaves e backups (fora da pasta do programa)
PORTA=8000

mkdir -p "$DADOS" && chmod 700 "$DADOS"

# ---------- 1. Python (igual ao iniciar.command) ----------
if ! command -v python3 >/dev/null 2>&1; then
  echo "Não encontrei o Python 3. No Mac, rode:  xcode-select --install   e tente de novo."; exit 1
fi
if [ ! -x .venv/bin/python ]; then
  echo "Preparando o Python na primeira vez (leva um minuto)..."
  python3 -m venv .venv || { echo "Falhou ao criar o ambiente Python."; exit 1; }
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r backend/requirements.txt || { rm -rf .venv; echo "Falhou ao instalar as dependências."; exit 1; }
fi

# ---------- 2. Programa da Cloudflare ----------
CF="$(command -v cloudflared || true)"
[ -z "$CF" ] && [ -x .ferramentas/cloudflared ] && CF="$PWD/.ferramentas/cloudflared"
if [ -z "$CF" ]; then
  echo "Instalando o programa da Cloudflare (cloudflared)..."
  if command -v brew >/dev/null 2>&1; then
    brew install cloudflared && CF="$(command -v cloudflared)"
  else
    ARQ=cloudflared-darwin-amd64.tgz; [ "$(uname -m)" = "arm64" ] && ARQ=cloudflared-darwin-arm64.tgz
    mkdir -p .ferramentas
    if curl -fsSL -o .ferramentas/cloudflared.tgz "https://github.com/cloudflare/cloudflared/releases/latest/download/$ARQ"; then
      tar -xzf .ferramentas/cloudflared.tgz -C .ferramentas && chmod +x .ferramentas/cloudflared && CF="$PWD/.ferramentas/cloudflared"
      rm -f .ferramentas/cloudflared.tgz
    fi
  fi
  [ -z "$CF" ] && { echo "Não consegui instalar o cloudflared. Instale o Homebrew (brew.sh) e rode:  brew install cloudflared"; exit 1; }
fi

# ---------- 3. Entrar na Cloudflare (abre o navegador na primeira vez) ----------
# a autorização vale para um domínio só: se antes foi feita com outro, pede de novo para o principal
# (uma autorização antiga, sem registro de qual domínio foi escolhido, também é refeita uma vez)
if [ -f "$HOME/.cloudflared/cert.pem" ] && [ "$(cat "$DADOS/.autorizado_para" 2>/dev/null)" != "$DOMINIO" ]; then
  mv "$HOME/.cloudflared/cert.pem" "$HOME/.cloudflared/cert-antigo-$(date +%Y%m%d%H%M%S).pem"
fi
if [ ! -f "$HOME/.cloudflared/cert.pem" ]; then
  echo
  echo "Vai abrir o navegador: entre na sua conta da Cloudflare e clique em $NOME_BONITO para autorizar."
  "$CF" tunnel login || { echo "Não deu para entrar na Cloudflare. Tente de novo."; exit 1; }
  echo "$DOMINIO" > "$DADOS/.autorizado_para"
fi

# ---------- 4. Túnel e endereço ----------
id_do_tunel() { "$CF" tunnel list --output json 2>/dev/null | python3 -c "
import json, sys
try:
    print(next((t['id'] for t in json.load(sys.stdin) if t.get('name') == '$TUNEL' and str(t.get('deleted_at') or '0001').startswith('0001')), ''))
except Exception:
    print('')"; }
ID="$(id_do_tunel)"
if [ -z "$ID" ]; then
  echo "Criando o túnel..."
  "$CF" tunnel create "$TUNEL" || { echo "Não consegui criar o túnel."; exit 1; }
  ID="$(id_do_tunel)"
fi
[ -z "$ID" ] && { echo "Não achei o túnel '$TUNEL' na sua conta."; exit 1; }
# liga o domínio a ESTE computador toda vez (assim dá para alternar entre o Mac e o Windows)
if true; then
  echo "Ligando $DOMINIO e www.$DOMINIO ao túnel deste Mac..."
  for h in "$DOMINIO" "www.$DOMINIO"; do
    SAIDA="$("$CF" tunnel route dns --overwrite-dns "$TUNEL" "$h" 2>&1)"; OK=$?; echo "$SAIDA" | grep -v WRN
    if echo "$SAIDA" | grep -q "$h\.[a-z]"; then        # a autorização foi para outro domínio (ficou "nome.outrodominio")
      rm -f "$HOME/.cloudflared/cert.pem" "$DADOS/.autorizado_para"
      echo "A autorização da Cloudflare foi para outro domínio. Rode de novo e, no navegador, clique em $NOME_BONITO."
      echo "(Na Cloudflare, em DNS do outro domínio, pode apagar o registro errado que começa com $h)"; exit 1
    fi
    [ $OK = 0 ] || { echo "Não consegui criar o endereço na Cloudflare. O domínio $NOME_BONITO já aparece como Active na sua conta da Cloudflare?"; exit 1; }
  done
  touch "$DADOS/.dns_ok_$DOMINIO"
fi
cat > "$DADOS/tunel.yml" <<EOF
tunnel: $ID
credentials-file: $HOME/.cloudflared/$ID.json
ingress:
  - hostname: $DOMINIO
    service: http://localhost:$PORTA
  - hostname: www.$DOMINIO
    service: http://localhost:$PORTA
$(for x in $EXTRAS; do printf '  - hostname: %s\n    service: http://localhost:%s\n  - hostname: www.%s\n    service: http://localhost:%s\n' "$x" "$PORTA" "$x" "$PORTA"; done)
  - service: http_status:404
EOF

# ---------- 5. Senha do administrador e contato (primeira vez) ----------
if [ ! -s "$DADOS/.senha_admin" ]; then
  echo
  while true; do
    read -r -s -p "Crie a senha do administrador (mín. 8 caracteres): " S1; echo
    read -r -s -p "Repita a senha: " S2; echo
    if [ "$S1" = "$S2" ] && [ ${#S1} -ge 8 ]; then break; fi
    echo "As senhas não conferem ou são curtas. De novo."
  done
  printf '%s' "$S1" > "$DADOS/.senha_admin"; chmod 600 "$DADOS/.senha_admin"
  read -r -p "Link do seu WhatsApp para o botão 'Quero isso no meu negócio' (ex.: https://wa.me/5511999999999) ou Enter para pular: " CONTATO
  printf '%s' "$CONTATO" > "$DADOS/.contato"
fi
SENHA="$(cat "$DADOS/.senha_admin")"
CONTATO="$(cat "$DADOS/.contato" 2>/dev/null)"
# chaves que você já configurou no Mac vêm junto na primeira vez
[ -f atendimento/ia.json ] && [ ! -f "$DADOS/ia.json" ] && cp atendimento/ia.json "$DADOS/ia.json"
[ -f backend/telegram.json ] && [ ! -f "$DADOS/telegram.json" ] && cp backend/telegram.json "$DADOS/telegram.json"
[ -f atendimento/meta_app.json ] && [ ! -f "$DADOS/meta_app.json" ] && cp atendimento/meta_app.json "$DADOS/meta_app.json"

# ---------- 6. Ligar ----------
if curl -s -o /dev/null "http://localhost:$PORTA/"; then
  echo "A porta $PORTA já está em uso (outro Escritório dos Robôs aberto?). Feche e rode de novo."; exit 1
fi
echo
echo "Ligando o Escritório dos Robôs..."
ACORDADO=""; command -v caffeinate >/dev/null 2>&1 && ACORDADO="caffeinate -is"      # Mac: não dormir
ESCRITORIO_DADOS="$DADOS" ESCRITORIO_URL="https://$DOMINIO" ESCRITORIO_SENHA="$SENHA" ESCRITORIO_DEMO_CONTATO="$CONTATO" \
  $ACORDADO .venv/bin/python backend/servidor.py --modo papel --porta $PORTA > "$DADOS/servidor.log" 2>&1 &
SERVIDOR=$!
trap 'echo; echo "Desligando..."; kill $SERVIDOR 2>/dev/null; exit 0' INT TERM
trap 'kill $SERVIDOR 2>/dev/null' EXIT
for _ in $(seq 1 40); do curl -s -o /dev/null "http://localhost:$PORTA/entrar" && break; sleep 1; done
if ! curl -s -o /dev/null "http://localhost:$PORTA/entrar"; then
  echo "O sistema não ligou. Veja o motivo em: $DADOS/servidor.log"; tail -20 "$DADOS/servidor.log"; exit 1
fi

cat <<EOF

  Escritório dos Robôs no ar (enquanto esta janela estiver aberta):

  Página inicial:   https://$DOMINIO/
  Administração:    https://$DOMINIO/admin     (entre com a senha, e-mail em branco)
  Demonstração:     https://$DOMINIO/demo
  Webhook da Meta:  https://$DOMINIO/webhook/whatsapp  (e -loja, -consultorio)
  Webhook do Asaas: https://$DOMINIO/webhook/asaas
EOF
for x in $EXTRAS; do cat <<EOF
  Também abre por:  https://$x/
                    (se ainda não abrir: no site da Cloudflare, entre nesse domínio › DNS › Add record › tipo CNAME,
                     nome @, destino $ID.cfargotunnel.com, Proxied ligado; repita com o nome www)
EOF
done
cat <<EOF

  Dados e cópias de segurança: $DADOS
  O Mac não vai dormir enquanto estiver ligado (com a tampa fechada só se estiver na tomada e com monitor externo).
  Para desligar: Ctrl + C.

EOF
(sleep 4 && open "https://$DOMINIO/") >/dev/null 2>&1 &
"$CF" tunnel --no-autoupdate --config "$DADOS/tunel.yml" run
