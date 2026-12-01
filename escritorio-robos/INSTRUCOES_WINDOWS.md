# Instruções para o Claude (VS Code) ligar o Escritório dos Robôs neste Windows

Você está no computador Windows do dono do projeto. Ele não é programador: explique em português simples,
um passo de cada vez, e peça confirmação antes de instalar qualquer coisa.

## Objetivo

Colocar o sistema no ar em **https://escritoriodosrobos.app.br** rodando neste computador, pelo Túnel da
Cloudflare, usando o script pronto `ligar_no_dominio_windows.ps1` (aberto pelo `ligar_no_dominio_windows.bat`).
O domínio já está ativo na conta da Cloudflare do dono. O mesmo sistema já rodou num Mac com
`ligar_no_dominio.command`; o script do Windows faz os mesmos passos.

## Onde está o código

- Repositório: `fmacielfernando/fmacielfernando`, branch **`ccr-5c0a8f21-mgbj97`**, pasta `escritorio-robos`.
- Se a pasta ainda não existe neste computador:
  `git clone https://github.com/fmacielfernando/fmacielfernando.git` e depois
  `git checkout ccr-5c0a8f21-mgbj97` (o dono entra com a conta do GitHub dele se pedir).
- Se ele já descompactou o `escritorio-robos.zip`, use essa pasta.

## Passo a passo

1. **Conferir o Python 3.9+**: `py -3 --version` (ou `python --version`).
   - Se faltar: proponha `winget install -e --id Python.Python.3.12` ou o instalador do python.org com
     "Add python.exe to PATH" marcado. Peça autorização antes.
   - Se `python` abrir a Microsoft Store: desligue o alias em Configurações › Aplicativos › Aliases de execução
     de aplicativo (python.exe e python3.exe) ou use `py -3`.
2. **Preparar o ambiente** (pode fazer você mesmo, não é interativo), dentro de `escritorio-robos`:
   `py -3 -m venv .venv` e `.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`.
3. **Testar o servidor localmente** antes do domínio, sem senha e em outra porta:
   `.venv\Scripts\python.exe backend\servidor.py --modo papel --porta 8010` em segundo plano, depois confira
   `http://localhost:8010/entrar` (deve responder 200) e `http://localhost:8010/radar/app`. Desligue em seguida.
   Se algo quebrar só no Windows, corrija o código (veja "Se precisar mudar código").
4. **Ligar de verdade**: peça para o DONO dar dois cliques em `ligar_no_dominio_windows.bat`
   (ou rodar `powershell -NoProfile -ExecutionPolicy Bypass -File .\ligar_no_dominio_windows.ps1` num terminal
   que ele mesmo usa). Essa parte é interativa e fica rodando sem parar:
   - abre o navegador para ele entrar na Cloudflare e clicar em `escritoriodosrobos.app.br` › Authorize;
   - pede a senha do administrador (quem digita é ele; você nunca digita, lê ou mostra a senha).
   Não rode esse script no seu próprio terminal: ele não termina (é o túnel) e precisa das respostas dele.
5. **Conferir**: com a janela dele aberta, verifique `https://escritoriodosrobos.app.br/` (página inicial),
   `/entrar`, `/admin` (ele entra com a senha e o e-mail em branco) e `/radar/app`.

## Dados do Mac (opcional)

Se ele quiser os mesmos clientes, regras do Radar, Telegram e senha do Mac: copiar a pasta
`EscritorioDosRobos-dados` da pasta pessoal do Mac para `%USERPROFILE%\EscritorioDosRobos-dados` ANTES do passo 4.
Sem isso, o Windows começa do zero. Use um computador de cada vez: o domínio aponta para o último que ligou.

## Problemas comuns

- **"O Windows protegeu o computador"** ao abrir o .bat: Mais informações › Executar assim mesmo.
- **"Não consegui ligar … ao túnel" / domínio não ativo**: o domínio precisa aparecer como *Active* no painel da
  Cloudflare. Não crie registros A à mão.
- **"A autorização da Cloudflare foi para outro domínio"**: abra de novo e, no navegador, escolha
  `escritoriodosrobos.app.br` (o script já apaga a autorização errada).
- **Porta 8000 ocupada**: o script desliga sozinho um Escritório antigo; se for outro programa, feche-o.
- **"O sistema não ligou"**: veja `%USERPROFILE%\EscritorioDosRobos-dados\servidor-erros.log`.
- **Erro do PowerShell no script**: este script nunca foi executado num Windows de verdade (foi revisado à mão).
  Se der erro, corrija o `ligar_no_dominio_windows.ps1` mantendo o comportamento e salvando o arquivo em
  UTF-8 **com BOM** (senão o PowerShell 5 estraga os acentos).

## Segurança (obrigatório)

- Nunca mostre, copie para o chat nem faça commit de: `.senha_admin`, `telegram.json`, `ia.json`,
  `meta_app.json`, `whatsapp.json`, `%USERPROFILE%\.cloudflared\*.pem` e `*.json` do túnel,
  nem do conteúdo de `EscritorioDosRobos-dados`.
- Não mexa na conta da Cloudflare além do que o script faz (túnel `escritorio-robos-windows` e os CNAME do domínio).

## Se precisar mudar código

Trabalhe na branch `ccr-5c0a8f21-mgbj97`, faça commits pequenos explicando a correção e só dê `git push`
com a autorização do dono. Não abra pull request sem ele pedir.

## No fim, diga ao dono

1. O que foi instalado.
2. Se o teste local passou.
3. Se o domínio abriu.
4. Qualquer correção feita no código.
5. Como ligar de novo: dois cliques no `.bat`, com a janela aberta, e Ctrl + C para desligar.
