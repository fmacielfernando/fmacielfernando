# Escritório dos Robôs

Um prédio 3D no navegador com três andares de robôs: no terraço, robôs de trading (abaixo); no 2º andar,
atendentes de WhatsApp de um salão; no 3º, vendedores de uma loja de material de construção. No terraço, eles trabalham e descansam:

- **posição aberta** → o robô vai para a mesa dele e senta para operar; o monitor mostra o resultado;
- **fechou a operação** → comemora (lucro) ou balança a cabeça (prejuízo);
- **aguardando** → vai para o sofá ver TV, para o fliperama (onde aperta botões) ou para a espreguiçadeira da piscina.

Os robôs são modelos 3D animados (RobotExpressive, CC0) com 14 animações e expressões faciais:
anda até a mesa, senta, dança quando ganha bem, faz joinha num lucro pequeno, balança a cabeça e fica triste ou bravo no prejuízo.

Clique em um robô (ou na plaquinha dele) para abrir a **ficha**: saldo, realizado do dia, posição aberta e últimas operações.

## Rodar

Abra `index.html` no navegador (ele carrega o modelo de `modelos/robo-modelo.js`, então mantenha a pasta junto) (precisa de internet para baixar o Three.js do CDN).
Sem parâmetros ele usa **dados simulados** (aleatórios, média zero).

## Rodar com o servidor no Mac (mais fácil)

1. Baixe o projeto: no GitHub, abra o branch `ccr-5c0a8f21-mgbj97`, clique em **Code → Download ZIP** e descompacte.
2. Abra o **Terminal**, digite `bash ` (com espaço), arraste o arquivo `escritorio-robos/iniciar.command` para a janela e aperte Enter.
3. Na primeira vez ele prepara tudo sozinho (cerca de um minuto). Depois abre o navegador na página.

Para desligar: `Ctrl + C` no Terminal. Para ligar de novo, repita o passo 2.

O navegador abre a **página inicial** (`http://localhost:8000/`): com atalhos para Administração, Painel dos negócios,
Escritório 3D (`/?ws=auto`) e Demonstração. Sem senha, o seu computador entra direto como administrador. Para ver a
tela de login como os clientes verão (e como fica na nuvem), inicie com senha:
`bash iniciar.command --senha UMA_SENHA` e abra `http://localhost:8000/entrar` (administrador: e-mail em branco).
Se o Mac pedir para instalar as "ferramentas de linha de comando", aceite: é o que traz o `python3`.
Funciona com o Python que vem no Mac (3.9) ou mais novo.

## Rodar 24 horas e abrir no celular

**No Mac:** o `iniciar.command` usa o `caffeinate` do macOS, então o Mac não dorme enquanto os robôs estão ligados.
Com a tampa do notebook fechada ele dorme mesmo assim (a não ser que esteja na tomada e com monitor externo).

**No celular, na mesma rede Wi-Fi:** inicie com uma senha e abra o endereço que aparece no Terminal:
```
bash iniciar.command --host 0.0.0.0 --senha UMA_SENHA
#   No celular (mesma rede Wi-Fi):  http://192.168.x.x:8000/   (pede a senha)
```
Sem `--senha`, o servidor se recusa a aceitar outros aparelhos. A senha vale para a página, a API e a conexão ao vivo.

**Num servidor na nuvem ou num Raspberry Pi (Linux), ligado o tempo todo:**
1. Copie a pasta `escritorio-robos` para a máquina (ou `git clone` do repositório).
2. Dentro dela: `bash instalar_linux.sh UMA_SENHA` (ou `bash instalar_linux.sh UMA_SENHA testnet`).
   Ele instala o Python e as dependências e cria o serviço `escritorio-robos`, que liga sozinho com a máquina
   e se reinicia se cair. A senha fica em `/etc/escritorio-robos.env`, que só o administrador lê.
3. Abra `http://IP_DA_MAQUINA:8000/` e entre com a senha. Para os avisos: `.venv/bin/python backend/avisos.py --configurar`
   e depois `sudo systemctl restart escritorio-robos`.

Opções de máquina: um Raspberry Pi em casa (gasta quase nada de energia) ou um servidor pequeno na nuvem
(Oracle Cloud tem um plano gratuito; Hetzner e DigitalOcean custam de US$ 4 a 6 por mês). Escolha uma região
fora dos EUA: a Binance bloqueia alguns serviços (como a testnet) em certos países.

Segurança: assim a página não usa HTTPS (para ter https, use o `nuvem/instalar_nuvem.sh`, abaixo). O mais seguro
para abrir a página no celular fora de casa é o **Tailscale** (gratuito): instale no servidor e no celular e use
o endereço do Tailscale; assim a porta 8000 não precisa ficar aberta para a internet.

## Vender assinaturas: clientes, planos e pagamentos (Administração)

Com o servidor rodando com senha (`--senha`, o padrão na nuvem), o sistema vira uma plataforma: cada cliente que assina
tem o próprio login, o próprio negócio (salão, loja ou consultório), robôs, WhatsApp e dados, separados dos outros.

- **Administração (`/admin`, só você, com a senha do servidor):**
  - **Resumo:** receita recorrente mensal, recebido no mês, a receber e vencido, clientes em teste (e quem termina em
    3 dias), novos e cancelados no mês, taxa de cancelamento, atrasados e suspensos, gráfico do recebido por mês,
    motivos de cancelamento e últimos acontecimentos.
  - **Clientes:** busca e filtro por situação; **+ Novo cliente** cria o negócio a partir do exemplo do ramo e mostra a
    senha inicial para mandar ao cliente. Na ficha: faturas, gerar fatura, marcar paga (valor e forma), estornar, trocar
    plano (com preço especial), dar dias de teste, pausar ou reativar os robôs, gerar nova senha, cancelar (no fim do
    período ou agora), excluir, abrir o painel do cliente para dar suporte e ver o histórico.
  - **Pagamentos:** todas as faturas, por situação e mês. **Planos:** nome, preço e o que inclui (os 3 planos que vêm
    prontos têm preços de exemplo: edite). **Configurações:** nome da plataforma, chave Pix para receber, suporte, dias de
    teste, tolerância de atraso e com quantos dias de antecedência a fatura é gerada.
- **Situações:** em teste → ativo → atrasado (fatura vencida, robôs funcionando) → suspenso (passou da tolerância: robôs
  pausados, as mensagens vão para o dono responder pelo painel) → cancelado. Pagou, volta a ativo e os robôs voltam sozinhos.
  A fatura do próximo mês é gerada sozinha alguns dias antes do vencimento.
- **O assinante** entra em `/entrar` com e-mail e senha e vê só o negócio dele no Painel do Dono. A aba **Assinatura**
  mostra plano, situação, pago até, faturas, como pagar (o seu Pix), trocar senha e **cancelar em um clique** (vale até o
  fim do período pago, com o motivo). Ele não vê a chave da IA (é da plataforma) nem os outros clientes.
- **Cobrança automática pelo Asaas** (admin › Configurações):
  1. Crie a conta no Asaas. Para testar, use a conta de **teste (sandbox)**, com dinheiro de mentira. Gere a chave em
     Integrações › Chaves de API e cole no admin (fica guardada só no servidor). Escolha o ambiente e a forma de cobrança
     (o cliente escolhe, Pix, boleto ou cartão) e toque em "Salvar e testar".
  2. Webhook (com o servidor na nuvem): toque em "Cadastrar no Asaas automaticamente", ou cadastre à mão no Asaas com o
     endereço `https://SEU-ENDERECO/webhook/asaas` e o token mostrado no admin. Sem webhook, o sistema confere no Asaas a
     cada 10 minutos (e no botão "Conferir cobranças agora").
  3. Cliente novo com plano e **CPF/CNPJ** já ganha a assinatura mensal no Asaas (a primeira cobrança vence no fim do teste);
     para quem já existia, abra o cliente e toque em "Cobrar pelo Asaas".
  - Cada cobrança do Asaas vira uma fatura no admin (com o link "Ver cobrança"); o assinante vê o botão **Pagar** na aba
    Assinatura. Pagou → ativo e robôs ligados; venceu → atrasado → suspenso; estornou → estornada. Trocar o plano muda o
    valor no Asaas; cancelar (pelo cliente ou por você) encerra a assinatura lá e apaga as cobranças futuras; reativar cria
    uma nova. "Marcar paga" numa fatura do Asaas avisa o Asaas que foi recebida por fora.
  - Nota fiscal: ligue a emissão automática de notas no próprio painel do Asaas (Notas fiscais), com os dados da sua empresa.
- Os dados ficam em `plataforma.db` e na pasta `clientes/` (na nuvem, em `/var/lib/escritorio-robos`).

## Cópia de segurança diária

Todo dia às 3h (muda no admin › Configurações) o sistema faz uma cópia completa: clientes e faturas, o negócio de cada
cliente (configurações, planilhas, conversas), os seus negócios, a chave da IA, o Telegram e o histórico. Os bancos são
copiados de um jeito que a cópia sai certa mesmo com tudo funcionando. Guarda as dos últimos 7 dias em
`/var/lib/escritorio-robos/backups` (no computador: `backend/backups`). Se o servidor ficou desligado na hora marcada, a
cópia sai assim que ele ligar. No admin dá para ver a última cópia, fazer uma agora e baixar qualquer uma.
**Para ter uma cópia fora do servidor:** baixe de vez em quando ou marque "Mandar cada cópia para o meu Telegram" (até 48 MB;
o arquivo tem dados pessoais e chaves, então só se o Telegram configurado for seu).

Restaurar no servidor:
```
sudo systemctl stop escritorio-robos
sudo unzip -o copia-AAAA-MM-DD-HHMM.zip -d /var/lib/escritorio-robos
sudo chown -R escritorio: /var/lib/escritorio-robos && sudo systemctl start escritorio-robos
```

## Colocar no domínio pelo Mac (Cloudflare, grátis)

Para colocar o seu domínio no ar rodando no próprio Mac (bom para testar o WhatsApp, o Asaas e mostrar a demonstração;
para clientes pagantes, prefira uma VPS):

O principal é `escritoriodosrobos.app.br` (sem acento: é o que vai nos links que os robôs mandam no WhatsApp) e o
`escritóriodosrobôs.com.br` abre o mesmo sistema. Outro domínio: `DOMINIO=meudominio.com.br OUTROS="" bash ligar_no_dominio.command`.

1. **Domínios na Cloudflare (uma vez):** crie uma conta grátis em cloudflare.com › "Adicionar um domínio" ›
   `escritoriodosrobos.app.br` › plano **Free**. Repita com `escritóriodosrobôs.com.br` (se a Cloudflare recusar o
   acento, digite `xn--escritriodosrobs-bvb1a.com.br`, que é o mesmo nome). Cada domínio recebe os seus servidores de nome. A Cloudflare mostra **dois servidores de nome** (terminam em
   `ns.cloudflare.com`). No **registro.br**, abra o domínio › **DNS** › **Alterar servidores DNS** e cole os dois.
   Se o domínio for administrado pela HostGator, troque no painel dela (Domínios › Servidores de nome). Em minutos ou
   algumas horas a Cloudflare avisa por e-mail que o domínio está ativo.
2. **No Mac:** no Terminal, `bash ` + arraste `ligar_no_dominio.command` + Enter. Na primeira vez ele instala o programa
   da Cloudflare, abre o navegador para você entrar e clicar no domínio, cria o túnel, liga o domínio ao Mac e pede a
   senha do administrador (e, se quiser, o seu WhatsApp para o botão da demonstração). No navegador, clique no
   `escritoriodosrobos.app.br`. O domínio com acento se liga com um registro CNAME que o próprio programa mostra na tela.
3. Pronto: `https://escritoriodosrobos.app.br` (e o com acento) no ar enquanto a janela estiver aberta (o Mac não dorme). Para ligar
   de novo, rode o mesmo arquivo. Os dados ficam em `~/EscritorioDosRobos-dados` (fora da pasta do programa: atualizar
   o programa não apaga nada), com cópia de segurança diária.

## Colocar no domínio pelo Windows

O mesmo do Mac, num computador com Windows 10 ou 11:

1. **Python (uma vez):** instale pelo python.org (Download) e, na primeira tela do instalador, marque
   **"Add python.exe to PATH"**.
2. Descompacte o zip, abra a pasta `escritorio-robos` e dê **dois cliques em `ligar_no_dominio_windows.bat`**.
   Se o Windows mostrar "O Windows protegeu o computador", toque em **Mais informações › Executar assim mesmo**.
3. Na primeira vez ele prepara o Python, baixa o programa da Cloudflare, abre o navegador para você clicar no
   `escritoriodosrobos.app.br` e autorizar, e pede a senha do administrador.
4. Pronto: o sistema fica no ar enquanto a janela estiver aberta, e o computador não dorme. Para desligar: Ctrl + C.

Os dados ficam em `C:\Usuários\<você>\EscritorioDosRobos-dados`. Para levar os dados do Mac, copie a pasta
`EscritorioDosRobos-dados` da sua pasta pessoal do Mac para a pasta pessoal do Windows antes de ligar.
Use um computador de cada vez: o domínio passa a apontar para o último que ligou (Mac ou Windows), sozinho.

## Colocar na nuvem com https (recomendado para o WhatsApp de verdade)

O `nuvem/instalar_nuvem.sh` instala tudo num servidor Ubuntu com **https automático e grátis** (Caddy), senha, serviço
que liga sozinho e se reinicia se cair, e um endereço pronto mesmo sem domínio (`https://IP-COM-TRACOS.sslip.io`).
As configurações do painel, os bancos e as chaves ficam em `/var/lib/escritorio-robos`, então atualizar o programa
nunca apaga nada.

1. **Alugue um servidor (VPS)** com Ubuntu 24.04, 1 GB de memória (2 GB se for usar o áudio grátis), de preferência
   na região de São Paulo. Opções: Hostinger VPS, Vultr, AWS Lightsail, Magalu Cloud, Oracle Cloud (tem plano
   gratuito). Custa a partir de uns US$ 5 por mês. Anote o **IP** e a senha do usuário **root**.
2. **Mande o zip** pelo Terminal do Mac:  `scp ~/Downloads/escritorio-robos.zip root@IP:`
3. **Entre no servidor e instale:**
   ```
   ssh root@IP
   apt-get install -y unzip && unzip -o escritorio-robos.zip
   sudo bash escritorio-robos/nuvem/instalar_nuvem.sh UMA_SENHA_FORTE
   ```
   Opções: `FUSO=America/Manaus` (o padrão é o horário de Brasília; o servidor vem em UTC), `AUDIO=1` (áudio grátis), `CONTATO=https://wa.me/55DDDNUMERO` (botão "Quero isso no meu negócio" da
   demonstração), um domínio próprio como segundo argumento (aponte o domínio para o IP antes).
4. No fim aparecem os endereços: painel (`/painel`), escritório 3D, **demonstração (`/demo`)** e os webhooks da Meta.
5. **Atualizar:** mande o zip novo, descompacte e rode o mesmo comando sem a senha.

## Demonstração ao vivo (/demo)

Página **pública** para mostrar o produto: o visitante escolhe o salão ou a loja, conversa como um cliente e vê os
robôs trabalhando no escritório 3D. Usa negócios de exemplo (`demo/salao` e `demo/loja`), separados dos seus:
não aparece no painel, não manda nada no Telegram nem no WhatsApp, e tudo é apagado depois de 24 horas.
Cada visitante só vê a própria conversa. Para não gastar demais a IA: até 25 mensagens por visitante e 60 por IP
por hora, e 400 por dia no total (`ESCRITORIO_DEMO_LIMITE`). O botão "Quero isso no meu negócio" aparece quando
`ESCRITORIO_DEMO_CONTATO` tem um link (ex.: o seu WhatsApp). Para desligar: `--sem-demo`.

## Radar Cripto: a sua versão (/radar/app)

Só para o administrador (atalho na página inicial e em Admin › Resumo). Com os preços públicos da Binance, sem chave:

- **20 moedas** (BTC, ETH, XRP, BNB, SOL... editáveis no botão "Moedas"), no **diário, semanal e mensal**;
- **suportes e resistências**: topos e fundos (pivôs) agrupados em zonas, com o número de toques e a distância do preço;
- **linhas de tendência** (fundos subindo e topos caindo que o preço respeitou) e **médias** de 20, 50 e 200 velas;
- **padrões**: triângulos (ascendente, descendente, simétrico), topo e fundo duplo, topos e fundos subindo ou caindo,
  lateralização, testes de suporte e resistência, rompimentos e perdas de nível;
- filtros (perto de suporte, perto de resistência, rompimentos, com padrão) e o **resumo do dia**;
- para conteúdo: **copiar o texto do post** e **baixar a imagem** 1080×1350 (Instagram) de cada moeda e do resumo,
  já com o aviso "conteúdo informativo, não é recomendação de investimento" e o link da lista de espera.

Tudo é descrito como fato ("o preço está testando o suporte"), sem compra, venda, nota ou ranking.

**Guia dos padrões** (`radar-guia.js`): ao lado de cada padrão, nível, linha ou média do gráfico há um "O que é isso?",
e os nomes no resumo e as etiquetas dos cartões também abrem a explicação: o que é, como a análise técnica clássica
o descreve (Teoria de Dow, Edwards e Magee, Bulkowski) e o que os analistas costumam observar, sempre com o aviso de
que padrões não são garantia e de que não é indicação. Os avisos automáticos no Telegram trazem uma frase do guia.

**Laboratório** (`/radar/lab`, botão 🧪 no Radar): monte uma regra com até 4 condições de compra (todas valem) e
3 de venda (basta uma), mais stop, alvo e número máximo de velas, e veja como ela teria se saído desde 2017 no gráfico
de 4 horas, diário ou semanal. Condições: preço acima/abaixo de uma média, cruzamento de médias, RSI (nível ou
cruzamento), rompimento da máxima/mínima de N velas, queda ou alta de X% em N velas, cruzamento do MACD, banda de
Bollinger e velas seguidas da mesma cor. Mostra o resultado contra comprar e segurar, ganho ao ano, pior queda,
acerto, fator de lucro, resultado por ano e cada operação; "Testar nas 20 moedas" roda a mesma regra em todas.
As regras podem ser salvas, e há texto e imagem 1080×1350 prontos para post. Mesmas regras honestas do backtest
do terraço: sinal no fechamento, compra na abertura seguinte, 0,1% de taxa em cada lado e o stop ganha do alvo
quando os dois cabem na mesma vela. Teste no Terminal: `python backend/radar_lab.py`.

**Alerta da regra salva:** em "Regras salvas", escolha "avisar em BTC" (a moeda da regra) ou "avisar nas 20 moedas".
Na hora chega no Telegram a situação de agora (aguardando, comprado desde tal dia, sinal de compra...). Depois, a
cada vela fechada (4 horas, diário ou semanal), o sistema confere e avisa quando a regra der **sinal de compra**,
**sinal de venda**, ou bater o **stop**, o **alvo** ou o tempo máximo, com o resultado da operação simulada.
Tudo pelas mesmas regras do teste (sinal no fechamento, compra na abertura seguinte), sem repetir o aviso.

**Alertas no Telegram** (botão 🔔 Alertas): conecte o seu bot pela própria tela (crie no @BotFather, mande "oi" para
ele e cole o token). Depois:
- **resumo do dia** no horário escolhido (diário e/ou semanal), pronto para postar;
- **avisos automáticos** a cada 15 minutos quando uma moeda começa a testar um suporte ou resistência, rompe ou perde
  um nível, ou forma um padrão novo (o mesmo aviso não se repete por 3 dias);
- **alertas de preço**: toque no 🔔 ao lado de um nível no gráfico, ou crie à mão (com "repetir", ele volta a valer
  quando o preço se afasta 1,5%).
O Telegram é o mesmo dos outros avisos do sistema (`telegram.json`); os alertas ficam em `radar_alertas.json`.
Teste rápido no Terminal: `python backend/radar_analise.py BTCUSDT 1d`.

## Lista de espera do Radar Cripto (/radar)

Página pública para medir o interesse antes de construir o produto de cripto: `https://SEU-DOMINIO/radar`.
Quem entra deixa nome, e-mail, WhatsApp (opcional), experiência, o que interessa e quanto pagaria. O resumo e a
planilha ficam em **Admin › Resumo › Lista de espera · Radar Cripto**. Divulgue com `/radar?origem=instagram`
(ou grupo, youtube...) para saber de onde veio cada pessoa. Os dados ficam em `radar_lista.db` (entra na cópia de
segurança). A página fala em ferramenta, não em recomendação: nada de sinais, notas ou operar pela pessoa.

## Botão "Conectar WhatsApp" (cada cliente liga o próprio número sozinho)

Com o botão, o cliente não mexe em token nem em configuração: no Painel › WhatsApp ele toca em **Conectar WhatsApp**,
entra com o Facebook, escolhe a empresa, confirma o número por SMS e pronto (uns 5 minutos). O sistema recebe o acesso,
liga os avisos, registra o número e já manda para a Meta aprovar os modelos de mensagem (lembrete, aviso de vaga,
convite para voltar e, na loja, acompanhamento do orçamento). No painel ele vê quais modelos já foram aprovados.

Para isso a **plataforma** (você) faz uma vez só o cadastro na Meta como **Provedor de Tecnologia**:

1. **Conta empresarial verificada.** Em business.facebook.com crie (ou use) o portfólio empresarial do Escritório dos
   Robôs e faça a **verificação da empresa** (Configurações › Central de segurança › Verificação), com CNPJ, documento,
   site (`https://escritoriodosrobos.app.br`) e um e-mail ou telefone do domínio. Leva de 1 a alguns dias.
2. **App.** Em developers.facebook.com › Meus apps › Criar app › tipo **Empresa** (Business), ligado ao portfólio do passo 1.
   Adicione os produtos **WhatsApp** e **Login do Facebook para Empresas**.
3. **Dados do app** (Configurações do app › Básico): URL da política de privacidade `https://escritoriodosrobos.app.br/privacidade`,
   termos de uso, ícone, categoria e e-mail de contato. Em **Domínios do app**: `escritoriodosrobos.app.br`.
4. **Configuração do cadastro.** Em Login do Facebook para Empresas › **Configurações** › Criar configuração: escolha o modelo
   **Cadastro incorporado do WhatsApp** (WhatsApp Embedded Signup) com as permissões `whatsapp_business_management` e
   `whatsapp_business_messaging`. Copie o **ID da configuração**. Em Login do Facebook para Empresas › Configurações
   (do produto), em "Domínios permitidos para o SDK do JavaScript", coloque `https://escritoriodosrobos.app.br`.
5. **No sistema:** Admin › Configurações › **WhatsApp da plataforma**: cole o **ID do app**, a **chave secreta do app**
   e o **ID da configuração** e toque em Salvar e conferir.
6. **Webhook** (no app da Meta, WhatsApp › Configuração): cole o **endereço** (`https://escritoriodosrobos.app.br/webhook/meta`)
   e o **token de verificação** que aparecem no admin, toque em Verificar e salvar, e assine **messages** e
   **message_template_status_update**. O sistema precisa estar no ar no domínio nessa hora.
7. **Teste** com o seu próprio número: no painel de um negócio de teste, Conectar WhatsApp. Funciona antes da aprovação
   para contas que você administra.
8. **Análise do app e Provedor de Tecnologia.** Em Análise do app › Permissões, peça acesso avançado a
   `whatsapp_business_management` e `whatsapp_business_messaging` (grave um vídeo curto mostrando o botão funcionando
   e uma mensagem sendo respondida) e conclua o cadastro como **Provedor de Tecnologia** (Tech Provider) no painel do
   app. Depois de aprovado, qualquer cliente consegue conectar. Os nomes das telas da Meta mudam com frequência; se
   algum não bater, procure pelo nome do recurso (Embedded Signup, Tech Provider).

O que continua com o cliente: o número (só para o atendimento; quem quer continuar usando o app WhatsApp Business no
mesmo número marca a opção da tela, se a Meta oferecer para aquele número) e o cartão para pagar as mensagens
automáticas, que ele cadastra no Gerenciador do WhatsApp quando a Meta pedir. O token do cliente fica só no servidor
(`whatsapp.json` do negócio); a chave do app fica em `meta_app.json` (fora do git, entra na cópia de segurança).
A configuração à mão (token e ID do número) continua no painel, em "Configurar à mão (avançado)".

Teste sem a Meta: `ESCRITORIO_GRAPH_URL=http://localhost:PORTA` aponta o sistema para uma Meta de mentira.

## Painel do Dono (o "aplicativo" do cliente)

Com o servidor ligado, abra **http://localhost:8000/painel** (o Terminal mostra o endereço). É uma página simples, feita
para o celular, onde o dono do negócio configura tudo sem mexer em arquivos:

- **Robôs**: primeiros passos (fica verde quando cada um está pronto), números do dia, o que cada robô está fazendo,
  **"Esperando você"** (responder um cliente que pediu uma pessoa e devolver a conversa para o robô), um chat para
  **testar como cliente** e o botão para ver o prédio 3D.
- **Conversas**: o histórico completo de cada cliente (o que ele escreveu, o que o robô respondeu, o que você respondeu e
  avisos como "marcou horário" ou "orçamento enviado"), com busca. Em cada resposta do robô há **Corrigir esta resposta**:
  você escreve como deveria ser e o robô aprende na hora (vai para o fim do "o que o atendente sabe"). Na loja, a conversa
  mostra os orçamentos do cliente com os botões **Vendido** e **Não fechou**.
- **Cérebro**: nome do negócio e do atendente, jeito de falar, horário de cada dia, serviços e preços (salão), regras de
  venda (loja: desconto máximo, frete grátis, validade, perda), regras da casa e o texto "o que o atendente sabe".
  Salvou, o robô já responde com as informações novas (guarda a versão anterior como `.anterior`).
- **Acompanhamento de orçamento** (loja): se o cliente não responder um orçamento em 20 horas (muda no Cérebro; 0 desliga),
  o vendedor manda sozinho "ficou alguma dúvida no orçamento nº ...?" com o link. Só no horário da loja, uma vez por
  orçamento, e nunca se o cliente já voltou a falar. Pelo WhatsApp, a Meta só deixa mandar texto livre até 24 h depois da
  última mensagem do cliente; para cobrar depois disso, crie um modelo de mensagem (categoria Utilidade, variáveis
  {{1}} nome, {{2}} número, {{3}} total) e coloque o nome dele na aba WhatsApp. Sem modelo, o painel avisa na conversa.
- **Falar com uma pessoa a qualquer momento:** pediu um atendente, o robô chama você na hora (sem insistir) e diz ao
  cliente quando a equipe responde ("em até 10 minutos" no horário de funcionamento, ou "assim que abrirmos, amanhã às 9h").
  Cliente irritado (palavras como "absurdo", "não entende", "Procon", a mesma mensagem repetida ou escrita em maiúsculas)
  também é passado para você na hora, com um pedido de desculpas. Você recebe o aviso no Telegram e, com o painel aberto,
  um som e uma notificação no aparelho (botão "Avisar neste aparelho"). Para o robô tentar resolver antes de chamar,
  coloque `"tentar_resolver_antes": true` no negocio.json.
- **Aviso de atendimento virtual:** a primeira resposta de cada conversa termina com "🤖 Este é o atendimento virtual do
  (negócio). Se quiser falar com uma pessoa, é só pedir." (desliga no Cérebro).
- **Orçamento pela foto da lista** (loja): o cliente manda a foto da lista do pedreiro (ou um PDF) e o vendedor lê os itens,
  procura no catálogo e monta o orçamento. Usa a IA ligada: Claude lê fotos e PDFs; com o Qwen usa o modelo de visão
  `qwen-vl-max` (mesma chave; outro modelo em `ia.json` › `"visao": {"modelo": "..."}`); PDF com texto também funciona sem
  IA com `.venv/bin/pip install pypdf`. Se não der para ler, o vendedor avisa você. No painel, o "Testar como cliente" tem
  um botão de câmera para testar.
- **Segundo lembrete do orçamento e motivo da perda** (loja): se o cliente não responder ao primeiro acompanhamento, vai um
  segundo e último lembrete 3 dias depois (muda no Cérebro; 0 desliga). Ao marcar "Não fechou", você escolhe o motivo
  (preço, prazo de entrega, comprou em outro lugar, desistiu ou outro), e o Resultado mostra por que os orçamentos não fecham.
- **Privacidade (LGPD):** as conversas são apagadas sozinhas depois de 180 dias (muda no Cérebro; horários e orçamentos
  ficam como registro). Página pública `/privacidade` para mandar aos clientes. Se o cliente escrever "apagar meus dados",
  você recebe o pedido; em Conversas › Privacidade › "Apagar dados deste cliente" tudo dele é apagado.
- **Clientes sem resposta:** se uma mensagem ficar 5 minutos sem resposta (`alerta_sem_resposta_minutos`), aparece um
  alerta vermelho no topo do painel e um aviso no Telegram, uma vez por mensagem.
- **Lembrete com botões** (salão): "Confirmo", "Preciso remarcar" e "Cancelar". "Preciso remarcar" já oferece novos
  horários. No WhatsApp de verdade, para quem marcou há mais de 24 h, crie o modelo do lembrete (aba WhatsApp).
- **Lista de espera** (salão): dia cheio? O robô oferece a lista de espera. Quando abrir uma vaga no período que o cliente
  pediu, ele recebe "Abriu um horário... quer que eu marque?" com os botões "Quero esse horário" e "Não, obrigado".
  Quem responder primeiro fica com a vaga.
- **Sinal por Pix** (salão, opcional, no Cérebro): chave Pix, porcentagem e a partir de qual valor. O robô informa o sinal
  ao marcar e no lembrete; quando o cliente manda o comprovante (foto ou PDF), você é avisado. Os sinais pendentes
  aparecem em "Sinais a conferir", com o botão "Recebi".
- **Resultado** (aba Robôs): números dos últimos 7 ou 30 dias comparados com o período anterior: clientes atendidos,
  horas de atendimento poupadas, mensagens respondidas fora do horário, horários e receita (salão) ou orçamentos, vendas e
  orçamentos recuperados (loja), a taxa de mensagens respondidas e o tempo típico de resposta, e o **dinheiro garantido
  pelos robôs** (horários confirmados no lembrete, clientes que voltaram, vagas preenchidas pela lista de espera e
  orçamentos que fecharam depois do acompanhamento). Toda segunda-feira, a partir das 8h, o relatório vai sozinho para o Telegram.
- **Chamar clientes de volta** (salão): quem não vem há 35 dias (muda no Cérebro; 0 desliga) recebe "já faz umas 5 semanas
  do seu corte com a Carla, quer que eu veja um horário?". No máximo 10 por dia, só no horário do salão, nunca para quem já
  tem horário marcado e no máximo um convite a cada 35 dias. No WhatsApp de verdade precisa de um modelo de mensagem aprovado
  pela Meta (categoria Marketing, variáveis {{1}} nome e {{2}} serviço), configurado na aba WhatsApp.
- **Áudios**: o cliente manda áudio e o robô entende e responde por escrito. Com o Qwen, usa a mesma chave (modelo
  qwen3-asr-flash). Sem Qwen, dá para usar grátis no próprio computador: `.venv/bin/pip install faster-whisper` (baixa
  ~500 MB na primeira vez). Também aceita um serviço no formato Whisper da OpenAI (OpenAI, Groq) em `atendimento/ia.json`:
  `"transcricao": {"tipo": "openai", "base_url": "...", "chave": "...", "modelo": "whisper-large-v3"}`.
  No "Testar como cliente" do painel há um microfone para testar.
- **Planilha** (loja): baixa a planilha atual, você edita no Excel e manda o CSV de volta. O painel confere antes de
  colocar no ar: colunas que faltam, linhas sem código, preço que não é número, códigos repetidos, produtos sem estoque.
  Aceita nomes de coluna comuns (Código, Produto, Preço, Estoque) e arquivos salvos pelo Excel do Windows.
- **WhatsApp**: passo a passo da Meta, campos para o ID do número e o token, botão **Testar** (pergunta à Meta qual é o
  número) e o endereço do webhook e o token de verificação prontos para copiar.
- **IA**: escolher Qwen, Claude ou sem IA e colar a chave; o painel testa, salva no `atendimento/ia.json` e religa os
  atendentes na hora.

No celular: no Android (Chrome) aparece "Instalar app"; no iPhone (Safari) use Compartilhar › Adicionar à Tela de Início.
A instalação como app exige o endereço com https (servidor na nuvem); pela rede de casa (http) funciona como página.
Com `--senha`, o painel pede a mesma senha do escritório. As chaves e tokens nunca voltam para a página (só os 4 últimos caracteres).

## 5º andar: Laboratório de regras

As regras do Radar viram robôs no escritório 3D (`/?ws=auto#laboratorio`, ou o 5º andar no elevador e na cidade).
Cada mesa é uma regra: primeiro as que têm alerta ligado no laboratório, depois as clássicas. O robô mostra o que a
regra faria agora, com preços reais e na simulação:
- **aguardando sinal**: descansa no sofá ou no café;
- **comprado**: trabalha na mesa, e o monitor e o balão mostram a moeda e o resultado desde a entrada;
- **sinal** (compra, venda, stop ou alvo na última vela): levanta a mão, com o balão "⚡ Sinal".
A TV mostra o resumo do dia do Radar, o painel mostra quantas operações estão abertas, e a ficha do robô traz a
regra em português e a situação em cada moeda. O andar tem parede de telas com gráficos, rack de servidores e um
quadro de ideias. Sem servidor (ou na demonstração privada) ele mostra um exemplo; na demonstração pública fica escondido.

**As clássicas no laboratório:** o Órion (média de 200 no diário) e as 5 estratégias de 4 horas que os robôs do
terraço rodavam (médias 9 × 21, Bollinger, canal 20/10, RSI 30/55 e MACD, com o filtro da média de 200) entram
sozinhas nas regras salvas, marcadas como clássicas. Dão exatamente o mesmo resultado do simulador original. Vega,
Atlas, Lyra e Sírius continuam só no terraço (usam tamanho pela volatilidade, compra em duas metades, carteira e
votação, que o laboratório não tem).

## A cidade (a sua visão de dono)

Ao abrir o Escritório 3D como administrador (`/?ws=auto`, ou o atalho na página inicial), você vê a **cidade** com o
prédio do Escritório dos Robôs pronto: térreo com o letreiro, um andar de vidro para cada negócio (2º salão, 3º loja,
4º consultório) e o terraço das criptos no topo. Cada andar mostra ao vivo quantos robôs estão atendendo, acende as
janelas conforme o movimento e pisca em laranja quando alguém espera você. Clique no andar (ou na etiqueta ao lado)
e a câmera entra no escritório; o botão **Ver a cidade** no elevador volta para fora.

Em volta ficam os **prédios dos seus clientes** (um por assinante, com a cor do ramo): clique para ver o andar dele.
Há sempre um lote com a placa "seu próximo cliente aqui". A cidade segue a hora do dia: dia, entardecer e noite com
as janelas acesas, postes e faróis dos carros. Os clientes não veem a cidade: entram direto no andar deles.

## Como cada andar se parece

Cada andar tem a cara do negócio, e cada mesa tem os objetos da função do robô:

| Andar | O ambiente | Pela janela |
|---|---|---|
| Salão | piso quadriculado de barbearia, 3 bancadas com espelho e luminária, lavatórios, poste de barbeiro girando, expositor de produtos | rua comercial com lojinhas, árvores e carros |
| Loja | piso de cimento, gôndolas de tintas e de pisos com placas, caixa, doca de ENTREGAS com portão, carrinho de mão e paletes | pátio com galpão, areia, brita, tijolos e o caminhão de entrega |
| Consultório | porcelanato claro, sala de atendimento com divisória de vidro, raio-X na parede, esterilizador, aquário com peixes na sala de espera | parque com árvores e bancos |

Nas mesas: fone e campainha (recepção), calendário com a data de hoje (agenda), tabela de preços, impressora soltando
o orçamento ou arcada dentária (orçamentos), telefone, despertador e bilhetes (lembretes), estante e leitor de código
de barras (estoque), mapa com a rota e caminhãozinho (entregas), caneca e plaquinha "VOCÊ" (a mesa do dono).
A paisagem segue a hora de verdade: dia, entardecer e noite com as luzes acesas.

Para o cliente acompanhar: um balão em cima do robô mostra a conversa que ele está atendendo agora, o robô acena com a
cabeça a cada mensagem nova, a etiqueta pisca em laranja quando ele precisa de você, o robô brilha quando o mouse passa
por cima, e clicar no robô ou na mesa dele aproxima a câmera e abre a ficha.

## 2º andar: atendimento de WhatsApp para pequenos negócios

O prédio tem um elevador (botões à direita, ou o endereço com `#atendimento`): no terraço ficam os robôs das
criptos; no 2º andar, cinco atendentes de um salão de exemplo atendem clientes pelo WhatsApp.

| Robô | Função |
|---|---|
| Bia (ciano) | Recepção: recebe a mensagem e responde dúvidas gerais |
| Léo (verde) | Agenda: horários livres por profissional, marcar, trocar e cancelar |
| Duda (amarelo) | Orçamentos: serviços, preços e duração |
| Rafa (coral) | Lembretes: avisa na véspera e registra quem confirmou ou cancelou |
| Sol (prata) | Ajuda humana: passa a conversa para o dono e levanta a mão até ele responder |

O robô vai para a mesa quando está atendendo (o monitor mostra a conversa) e descansa quando está livre.
A TV mostra a agenda do dia; o topo e o painel, clientes atendidos e a **receita agendada**.

- **Simular cliente**: converse como se fosse um cliente, direto na página.
- **Esperando você**: conversas que precisam de uma pessoa. **Quem responde é você, o dono**: escreva ali e depois
  clique em "Devolver para o robô". O painel abre sozinho quando chega alguém (no celular, o botão mostra quantos esperam),
  e o cliente recebe na hora um "já chamei a equipe".
  - O pedido é reconhecido pelas palavras do cliente ("atendente", "falar com uma pessoa", "gerente", "reclamação"...),
    com qualquer IA; e se a IA disser que chamou alguém sem acionar a ferramenta, o chamado é aberto mesmo assim.
  - Se ninguém responder em 10 minutos (`espera_dono_minutos` no `negocio.json`), o robô volta, pede desculpas e continua.
- **Atendente autônoma**: com IA ligada, a "Bia" conversa de forma natural, tira dúvidas, faz orçamento, sugere
  serviços e marca horários sozinha. Ela só chama o dono se o cliente insistir em falar com uma pessoa (no primeiro
  pedido ela oferece ajuda), em reclamação séria, em algo que precisa de decisão do dono (preço especial, evento) ou
  quando não tem a informação. Se perguntarem se é robô, ela diz que é a assistente virtual do salão.
- **Base de conhecimento** em `atendimento/conhecimento.md`, escrita em português comum: perguntas frequentes, o que
  cada serviço inclui, faixas de preço, promoções, cuidados, o que o salão não faz. É o "treino" da atendente:
  edite e reinicie o servidor. (`chamar_dono_na_primeira_vez: true` no `negocio.json` volta ao jeito antigo.)
- **Os dados do negócio** (serviços, preços, profissionais, horários, regras e tom de voz) ficam em
  `atendimento/negocio.json`: para outro cliente, é só editar esse arquivo.
- **Ligar a IA (jeito mais fácil)**: rode uma vez `.venv/bin/python atendimento/backend/configurar_ia.py`.
  Ele pergunta se é Qwen ou Claude, pede a chave sem mostrá-la, testa a chave em todos os endereços conhecidos
  (Token Plan do Qwen Cloud, internacional, China, EUA) e salva em `atendimento/ia.json` (só no seu computador,
  fora do GitHub). Depois é só `bash iniciar.command`, sem `export`. As variáveis de ambiente abaixo, se definidas,
  têm prioridade sobre o arquivo.
- **Com IA**: defina a chave da API da Anthropic antes de iniciar (`export ANTHROPIC_API_KEY=...`).
  Usa o Claude Opus 5.5 com esforço baixo (conversa rápida), cache do texto fixo e plano B automático se o modelo
  recusar uma mensagem. Para trocar de modelo: `export ATENDIMENTO_MODELO=claude-haiku-5-5` (bem mais barato).
  A IA só mexe nos horários do próprio cliente (o telefone vem do WhatsApp, não do texto).
- **Com Qwen (Alibaba)** ou outra IA no formato da OpenAI, em vez do Claude:
  ```
  export ATENDIMENTO_PROVEDOR=qwen
  export QWEN_API_KEY=sk-...                 # chave do Model Studio da Alibaba Cloud
  export ATENDIMENTO_MODELO=qwen-plus        # opcional: qwen-turbo (mais barato) ou qwen-max (mais forte)
  # conta da região China? export ATENDIMENTO_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
  # chave do Token Plan do Qwen Cloud? export ATENDIMENTO_BASE_URL=https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1
  # chave recusada? o teste (testar_ia.py) experimenta a chave em cada endereço e diz qual usar
  ```
  As mesmas ferramentas (horários, agendar, cancelar, chamar o dono) e as mesmas regras valem para qualquer IA.
  Outro provedor compatível: `ATENDIMENTO_PROVEDOR=compat` + `ATENDIMENTO_BASE_URL` + `ATENDIMENTO_MODELO` + `ATENDIMENTO_API_KEY`.
- **Sem chave**: modo demonstração com menu guiado (1 a 4), sem custo.
- **Como saber se a IA está funcionando**:
  1. Ao iniciar, o Terminal mostra `Atendimento: modo IA · Qwen (qwen-plus)` (ou Claude).
  2. No 2º andar, a etiqueta do topo diz "IA ligada · Qwen".
  3. Teste direto, sem a página (no mesmo Terminal dos `export`):
     `.venv/bin/python atendimento/backend/testar_ia.py` manda 3 perguntas e mostra as respostas ou o **erro exato** da API.
  Se a IA der erro numa conversa, o cliente recebe o menu (nunca fica sem resposta), o erro aparece em vermelho na
  página e no Terminal (`ERRO DA IA: ...`) e chega um aviso no Telegram.
- **WhatsApp de verdade** (API oficial da Meta, paga por conversa): crie `atendimento/whatsapp.json` com
  `token`, `phone_number_id`, `verify_token`, `app_secret` e `versao`, e cadastre `https://SEU-ENDERECO/webhook/whatsapp`
  no painel da Meta (precisa de um endereço público com HTTPS, ex.: servidor na nuvem).
- Avisos no Telegram para horários marcados, cancelados e clientes que pediram uma pessoa.
- No link do Claude (sem servidor) o 2º andar mostra conversas de exemplo.

## 3º andar: loja de material de construção (vendedores que fazem orçamento)

Mesmos robôs e mesmo servidor do 2º andar, agora vendendo material de construção. Os vendedores consultam o
**estoque, os preços e o frete** de duas planilhas e mandam ao cliente um **orçamento com link** para ver e imprimir.

- **Beto** (atendimento) conversa com o cliente; **Nina** (estoque) procura os produtos, mesmo com erro de digitação
  ("porselanato", "cimento cp2"); **Caio** (orçamentos) calcula quantidades e monta o orçamento; **Lia** (entregas)
  calcula o frete; **Seu Zé** é você: aparece em "Esperando você" quando o cliente pede uma pessoa.
- **As planilhas** (abra no Excel, Numbers ou Google Planilhas e salve como CSV com `;`):
  - `loja/catalogo.csv`: `sku;nome;categoria;unidade;preco;estoque;peso_kg;rendimento_m2;sinonimos`
    (`rendimento_m2` = quantos m² uma unidade cobre, ex.: caixa de piso 1,44; lata de tinta 100 por demão;
    `sinonimos` separados por vírgula, ex.: `cimento, cp2, saco de cimento`).
  - `loja/frete.csv`: `bairro;taxa_ate_500kg;taxa_acima_500kg;prazo_dias` (acima de 500 kg vai de caminhão).
  - Salvou a planilha? O robô já usa os preços novos na próxima mensagem, sem reiniciar.
- **Regras** em `loja/negocio.json`: nome e endereço da loja, desconto máximo (5%), frete grátis acima de R$ 1.500,
  validade do orçamento (5 dias) e horário. Dúvidas gerais (prazo, troca, pagamento) em `loja/conhecimento.md`.
- **O que o vendedor sabe fazer**: buscar produtos, calcular quantidade pela área (ex.: sala de 4×5 m com 10% de perda
  = 16 caixas de piso; tinta já conta as demãos), calcular frete por bairro ou retirada, montar o orçamento (confere
  o estoque e nunca passa do desconto máximo), lembrar os orçamentos do cliente e chamar você.
- **O orçamento** vira uma página `http://SEU-ENDERECO/orcamento/xxxx` (número, itens, frete, total, validade, botão
  imprimir). O link é secreto e não pede senha, para o cliente abrir no celular.
- **IA**: usa a mesma chave do 2º andar (`configurar_ia.py` / `atendimento/ia.json`). Sem chave, o modo demonstração
  tem um menu (1 buscar produto, 2 frete, 3 meus orçamentos, 4 falar com o vendedor).
- **WhatsApp de verdade**: `loja/whatsapp.json` (mesmo formato do salão) e webhook `https://SEU-ENDERECO/webhook/whatsapp-loja`.
- Quando tiver a loja de verdade: troque as planilhas pelas suas (pode exportar do sistema da loja em CSV) e o
  `negocio.json`. Para ligar direto no sistema da loja, troque só a leitura da planilha em `atendimento/backend/loja.py`.

## 4º andar: consultório odontológico

Mesma agenda do salão, com as regras de uma clínica. Pasta `consultorio/` (dados de exemplo; troque pelos reais no painel).

- **Robôs:** Clara (recepção e convênios), Davi (agenda e lista de espera), Íris (avaliação e convênios), Téo (confirmações) e
  você (dentista).
- **Avaliação primeiro:** tratamentos marcados com `"so_com_avaliacao": true` (restauração, clareamento...) só são agendados
  depois de uma consulta de avaliação; o preço aparece como "após avaliação" (`preco_texto`). O robô não dá diagnóstico nem
  orça tratamento pelo WhatsApp.
- **Urgência:** dor forte, inchaço, sangramento, dente quebrado ou batida vão na hora para você (🚨 no Telegram), com
  orientação de procurar pronto-socorro nos casos graves.
- **Convênios:** lista editável no Cérebro; o robô informa quais aceita e nunca promete cobertura.
- **Confirmação dupla:** lembrete na véspera e, para quem não confirmou, de novo no dia (`confirmar_no_dia`), com botões.
- **Retorno por procedimento:** `retorno_dias` em cada serviço (limpeza a cada 180 dias, manutenção de aparelho a cada 30).
  A mensagem tem tom de cuidado ("já faz 6 meses desde a sua limpeza... quer que eu veja um horário para a sua revisão?"),
  sem promoção, como pedem os conselhos profissionais.
- **Privacidade:** dado de saúde é sensível. O robô não pede detalhes clínicos além do necessário para marcar, as conversas
  ficam guardadas por 90 dias e o prontuário continua no sistema da clínica.
- Webhook da Meta: `https://SEU-ENDERECO/webhook/whatsapp-consultorio`. Também aparece na demonstração (`/demo`).
- **Antes de vender para clínicas:** confira as regras de publicidade do CFO (e do CFM, para médicos) com um profissional.

## Avisos no Telegram

O servidor avisa no celular quando um robô compra ou vende (com o resultado), quando um stop é acionado,
quando perde a conexão com a Binance (no máximo 1 vez por hora) e manda um **resumo diário às 21h**
(horário do computador): preços, quem está comprado, banca e placar de cada robô.

Configurar uma vez:
1. No Telegram, abra uma conversa com **@BotFather**, mande `/newbot` e siga as perguntas. Ele devolve um código (o *token*).
2. Abra a conversa com o bot que você criou e mande "oi".
3. Na pasta `escritorio-robos`, no Terminal: `.venv/bin/python backend/avisos.py --configurar` e cole o token.
   O programa descobre o seu chat sozinho e manda uma mensagem de teste.
4. Reinicie o servidor. No Terminal aparece "Avisos no Telegram: ligados".

O token fica em `backend/telegram.json`, que não vai para o GitHub. Teste a qualquer hora com `backend/avisos.py --teste`.
As mensagens saem por uma fila em segundo plano: se o Telegram estiver fora do ar, os robôs não param.

## TV com vídeo de verdade

No botão **Canal da TV** (canto inferior direito):

- **Notícias simuladas**: o padrão, desenhado pela própria página.
- **YouTube**: cole o link de um vídeo ou de uma live (`watch?v=…`, `youtu.be/…`, `/live/…`).
  Para uma live, o mais garantido é abrir a transmissão no YouTube e copiar o link dela.
  Link de canal (`youtube.com/@nome`, `/@nome/live` ou `/channel/UC…`) mostra a live que estiver no ar naquele canal.
  O formato `@nome` é convertido no ID do canal pelo servidor (`GET /api/youtube-canal?u=…`), então só funciona com ele rodando.
  Se o vídeo não abrir, o painel explica o motivo: YouTube bloqueado pelo visualizador, página aberta como arquivo,
  incorporação proibida pelo dono do vídeo (erro 101/150), vídeo privado ou canal fora do ar (erro 100).
  O vídeo começa sem som (regra dos navegadores para autoplay); use **Ligar som**.
  Dá para abrir já sintonizado: `http://localhost:8000/?tv=LINK_DO_YOUTUBE`.
- **Vídeo do aparelho**: escolhe um vídeo do computador ou da galeria do celular. Funciona em qualquer lugar.

O YouTube **só funciona com a página servida por http** (ele recusa tocar em páginas abertas com dois cliques, `file://`).
Para isso use o próprio servidor, `python backend/servidor.py`, e abra o endereço que ele mostra (normalmente `http://localhost:8000/?ws=auto`).
Se a porta 8000 já estiver ocupada por outro programa, o servidor usa a próxima livre (8001, 8002…) e avisa qual é; para escolher, use `--porta 8080`.
Ou, sem backend, rode `python -m http.server 8000` dentro de `escritorio-robos/`.
Alguns visualizadores, como o link de prévia do Claude, bloqueiam iframes; ali use "Vídeo do aparelho".

Como funciona: o iframe do YouTube fica numa camada `CSS3DRenderer` **atrás** do canvas 3D.
A tela da TV é desenhada com um material que deixa os pixels transparentes, abrindo um "buraco" por onde o vídeo aparece.
Por isso os robôs que passam na frente da TV continuam cobrindo a imagem.

## Estratégias dos robôs (o laboratório)

Cada robô testa uma hipótese ao vivo. A escalação fica em `backend/robos.py`:

| Robô | Estratégia | Mercado |
|---|---|---|
| Órion | Tendência no diário: comprado com o preço acima da média de 200 dias (referência) | BTC |
| Vega | Tendência com controle de risco: saída rápida (médias de 50 e 200) + tamanho pela volatilidade | BTC |
| Atlas | Suporte e resistência com preço médio (ideia do Fernando), stop 3% no fechamento diário + tendência | BTC |
| Lyra | Carteira de 5 moedas (BTC, ETH, BNB, XRP, ADA) com saída rápida + volatilidade | 5 moedas |
| Sírius | Consenso: 4 votos (médias de 50, 100, 200 e Nasdaq); comprado com 3 ou mais | ETH |

Com o servidor em modo papel ou testnet, a TV do escritório mostra o **preço real do BTC** (gráfico de 1h dos últimos 4 dias,
variação em 24h) e a faixa de baixo mostra as cotações e quem está comprado; o topo da página e a ficha de cada robô mostram o preço
atual do ativo. No modo simulação (sem servidor, ou no link do Claude) a TV mostra preços fictícios e avisa "simulação".

Cada robô tem uma cor (Órion azul, Vega rosa, Atlas laranja, Lyra verde, Sírius roxo), usada no corpo, na plaquinha
com o nome e na faixa da mesa. A **legenda** (canto esquerdo; no celular, botão "Legenda dos robôs") mostra a cor, a estratégia,
o placar ao vivo e o resultado do teste desde 2017. Na ficha, a seção **Histórico da estratégia** explica em palavras os acertos
e erros do teste (quanto ganha quando acerta, quanto perde quando erra, melhor e pior ano) e mostra ano a ano contra "segurar".
O servidor calcula esse histórico em segundo plano ao iniciar e guarda por 24 h em `backend/historico_estrategias.json`.

A ficha de cada robô mostra a estratégia, as regras e a **situação** em palavras
("Esperando o preço descer até o suporte de 58.200", "2 de 4 sinais a favor. Fora do mercado.").
Os robôs de tendência usam a banca toda; o de suporte e resistência entra com metade e depois a outra metade.
Cada robô para de abrir posições no dia se perder 3% do capital. O robô só age em velas que fecham com ele ligado
(não usa sinal antigo ao iniciar), e posições abertas ficam no banco: se o servidor reiniciar, ele continua vigiando.
O código que roda ao vivo é o mesmo do backtest (para suporte e resistência, a mesma `MaquinaSR`).

As estratégias de 4h da primeira versão (cruzamento de médias, Bollinger, rompimento, RSI, MACD) continuam em
`estrategias.py` para estudo: `backend/backtest.py --antigas`.

### Controle de risco: como diminuir as quedas

`backend/risco.py` testa, em 6 moedas desde 2017 e numa carteira de 5 moedas, três ideias para reduzir as quedas da tendência:
**saída rápida** (só comprado acima das médias de 50 e 200 dias), **tamanho pela volatilidade**
(fração = 50% ÷ volatilidade anual dos últimos 30 dias) e **carteira** (partes iguais entre moedas).
A regra de quanto comprar/vender em cada moeda (`ajustes()`) é a mesma no teste e no robô ao vivo (Vega e Lyra).

| | Ao ano | Pior queda | 2ª metade (ao ano / queda) |
|---|---|---|---|
| Moeda sozinha · comprar e segurar (mediana) | +15% | −87% | +9% / −71% |
| Moeda sozinha · tendência média 200 | +30% | −75% | +2% / −56% |
| Moeda sozinha · saída rápida | +49% | −58% | +10% / −48% |
| Moeda sozinha · saída rápida + volatilidade | +37% | −37% | +17% / −36% |
| Carteira · comprar e segurar | +48% | −75% | +20% / −65% |
| Carteira · saída rápida | +60% | −37% | +21% / −35% |
| Carteira · saída rápida + volatilidade | +38% | **−25%** | +22% / −23% |

As melhorias aparecem nas duas metades do período (inclusive na recente, onde a tendência simples tinha parado de funcionar).
A carteira com volatilidade tem a menor queda, mas rende menos que segurar nos anos de euforia (ex.: 2021).

### Tendência e o filtro da bolsa americana

`backend/tendencia.py` compara, em 6 moedas desde 2017: comprar e segurar; tendência (preço acima da média);
tendência + S&P 500; tendência + Nasdaq; e só o filtro do S&P 500. O índice vem do Yahoo Finance; o fechamento
da bolsa (21h UTC) já é conhecido quando o dia do cripto fecha (00:00 UTC), então não há olhada no futuro.

| Mediana das 6 moedas (média de 200 dias) | Retorno ao ano | Pior queda |
|---|---|---|
| Comprar e segurar | +15% | −87% |
| Tendência | +30% | −75% |
| Tendência + S&P 500 | +34% | −72% |
| Tendência + Nasdaq | **+38%** | **−71%** |

- Com médias de 50, 100, 150 ou 200 dias a tendência bateu "segurar" na mediana; a de 50 venceu em 6 de 6 moedas.
- O filtro da Nasdaq ajudou um pouco na maioria dos casos; o do S&P 500 sozinho foi pior que a tendência.
- **Ressalva importante:** quase toda a vantagem veio da 1ª metade (2017 a 2021). Na 2ª metade a tendência rendeu
  +2% a +6% ao ano contra +9% de segurar (mediana). XRP perdeu com qualquer versão de tendência.
- A pior queda continua grande (−60% a −75%): a média de 200 dias sai tarde nas quedas rápidas.

### Modos de operação

```
bash iniciar.command                 # padrão: papel
bash iniciar.command --modo sim      # números aleatórios, sem internet
bash iniciar.command --modo testnet  # ordens reais na Binance de teste
```

- **papel**: preço real da Binance e ordens simuladas (taxa de 0,1% + deslize). Não precisa de conta.
- **testnet**: crie chaves em https://testnet.binance.vision (entra com a conta do GitHub) e, no Terminal:
  `export BINANCE_TESTNET_KEY=...` e `export BINANCE_TESTNET_SECRET=...` antes de iniciar.
  A testnet tem preços próprios, que às vezes ficam bem diferentes do mercado real.
- Não há modo com dinheiro real, de propósito.

Os robôs de tendência mudam de posição poucas vezes por mês e passam longos períodos fora do mercado (no sofá).
Isso é esperado.

### Backtest

```
.venv/bin/python backend/backtest.py            # robôs atuais, 1200 dias
.venv/bin/python backend/backtest.py --antigas  # estratégias de 4h da primeira versão
.venv/bin/python backend/tendencia.py           # tendência e filtros de bolsa
```

Simula cada estratégia no histórico real da Binance: o sinal sai no fechamento e a ordem entra na abertura
seguinte, stop e alvo na mesma vela contam como stop, e há taxa de 0,1% por ordem + 0,02% de deslize.
A coluna **Sem taxas** mostra quanto as taxas custam e **Segurar** compara com comprar e esperar.

O que os testes das estratégias de 4h mostraram (2 anos, separados em duas metades, num período de queda):
- em velas de 15m/5m sem filtro, todas perderam muito: ~200 operações por trimestre e as taxas comem tudo;
- velas de 4h + filtro de tendência perderam bem menos que segurar a moeda, principalmente por ficar fora do mercado na queda;
- **nenhuma estratégia mostrou lucro consistente**. As poucas positivas tiveram 8 a 16 operações, pouco demais para concluir algo.

Para criar a sua estratégia: copie uma classe em `estrategias.py`, mude `entrar`/`sair`, troque o robô em `robos.py`,
rode o backtest e só depois deixe rodando em papel. Desconfie de qualquer ajuste que só melhore o passado.

### Suporte e resistência com preço médio

`backend/suporte_resistencia.py` testa a ideia: comprar metade da banca num suporte forte (níveis de 4h, diário e semanal);
se romper, comprar a outra metade no suporte de baixo e vender tudo quando o preço voltar ao suporte rompido.

```
.venv/bin/python backend/suporte_resistencia.py      # 6 moedas desde 2017 (leva alguns minutos)
```

Resultado (6 moedas, 6 a 9 anos, com taxas):

| Versão | Acerto | Problema |
|---|---|---|
| A: a regra exata, sem stop | 56% a 79% | ciclos com perda de 50% a 95% e dinheiro preso até 5 anos; perdeu para segurar em 4 de 6 moedas |
| B: + vende se o 2º suporte romper | 45% a 54% | muitas operações, taxas altas; perdeu dinheiro em 4 de 6 |
| C: B + só com tendência diária de alta | 48% a 55% | quedas bem menores (−37% a −57%), positiva em 5 de 6, mas abaixo de segurar em 5 de 6 |

E a pergunta principal, se os suportes são respeitados: em ~13 mil toques em suportes fortes, o preço subiu 3% antes de
cair 3% em **51%** das vezes, contra **49%** em momentos aleatórios. Suportes "muito fortes" (50%) não foram melhores que os fracos (52%).
Ou seja: do jeito que os níveis foram medidos aqui, a vantagem é menor que o custo das taxas.

#### E com um stop largo?

Testamos 36 combinações: stop de 1% a 20% abaixo do 2º suporte, confirmado no fechamento de 4h, diário ou semanal,
com e sem filtro de tendência (6 moedas, 6 a 9 anos). "Falso" = o preço voltou ao suporte rompido em até 30 dias.

- Stop curto (1%): **~70% dos stops foram falsos**. A preocupação de "o preço vai até o stop e volta" é real.
- Stop largo (20%): só ~15% de falsos, mas cada stop custa muito; o resultado piorou (ex.: ADA −91%, SOL −80%).
- Não há como fugir da troca: stop curto erra muitas vezes e perde pouco; stop largo erra pouco e perde muito.
- Melhor combinação: **stop 3% abaixo do 2º suporte, no fechamento diário, + filtro de tendência**. Positiva em 4 de 6 moedas,
  pior queda de −43% a −61% (contra −73% a −95% sem stop), mas abaixo de "segurar" em 4 de 6 (BTC −41% contra +419%).
  Metade dos stops dela foram falsos, e mesmo assim foi a melhor: o stop falso é o preço do seguro.
- Cuidado: escolher a melhor entre 36 favorece a sorte. As vizinhas (1% e 5% no diário + tendência) deram resultados parecidos, o que é um bom sinal.

## Histórico

O histórico de operações e a curva do dia ficam guardados e voltam quando você recarrega a página.
A ficha de cada robô mostra as últimas operações e o **resultado por dia**.

- **Com o servidor** (`?ws=…`): banco **SQLite** em `backend/historico.db` (troque com `--banco caminho.db`).
  - `operacoes`: uma linha por operação fechada. A chave única impede duplicar (no MT5 é o ticket do deal).
  - `curva`: total realizado do dia, gravado a cada 10 s e a cada operação fechada.
  - Ao reiniciar, o modo simulação continua de onde parou: saldo, realizado do dia e últimas operações.
  - No modo MT5, as operações do dia são regravadas sem duplicar, então o que fechou com o servidor desligado também entra.
  - Consultas prontas: `GET /api/operacoes?robo=orion&dias=7` e `GET /api/dias?n=30` (resultado por dia e por robô).
  - Para abrir o banco em outra ferramenta: `sqlite3 backend/historico.db "select * from operacoes order by fechada_em desc limit 20"`.
- **Sem servidor** (modo simulação, inclusive no link do Claude): o histórico fica no banco do próprio navegador (`localStorage`).
  Ele é de cada navegador e aparelho, e some se você limpar os dados do site.
  A ficha tem um botão **Apagar histórico salvo neste navegador** (pede dois toques).

## Ligar em dados de verdade

```
escritorio-robos/
├── index.html           # cena 3D + HUD (Three.js)
├── iniciar.command      # Mac/Linux: prepara e liga o servidor (o Mac não dorme)
├── instalar_linux.sh    # servidor na nuvem / Raspberry Pi: instala como serviço 24 h
├── modelos/             # modelo 3D dos robôs (.glb e versão embutida em .js)
├── atendimento/         # 2º andar: atendimento de WhatsApp (negocio.json, conhecimento.md, backend/)
└── backend/
    ├── servidor.py      # servidor de estado (FastAPI + WebSocket) e API do histórico
    ├── avisos.py        # avisos no Telegram
    ├── banco.py         # histórico em SQLite
    └── requirements.txt
```

1. `pip install -r backend/requirements.txt`
2. Simulação no servidor: `python backend/servidor.py --modo sim`
3. Abra `http://localhost:8000/?ws=auto` (o servidor também entrega a página)

Para ler uma conta MetaTrader 5 (ex.: conta **demo** da Exness), no Windows:

1. `pip install MetaTrader5` e deixe o terminal MT5 aberto e logado.
2. Cada robô (EA) precisa usar um **magic number** próprio nas ordens.
   Ajuste a lista `ROBOS` em `servidor.py` (id ↔ magic) e a lista `ROBOS` em `index.html` (id, nome, cor) com os mesmos ids.
3. `python backend/servidor.py --modo mt5`

O servidor **só lê** a conta (posições abertas e negócios do dia). Quem opera são os seus robôs.

### Mensagens do WebSocket

```json
{"tipo": "estado", "robos": [{"id": "orion", "saldo": 10000, "pnlDia": 12.5,
  "aberto": {"lado": "Compra", "pnl": 3.1, "hora": "14:02"} , "hist": [{"hora": "13:40", "lado": "Venda", "pnl": 4.2}]}]}
{"tipo": "fechou", "id": "orion", "pnl": 3.1}
{"tipo": "historico", "curva": [0, 2.5, 7.8], "robos": {"orion": {"pnlDia": 7.8, "opsDia": 2, "hist": [], "dias": [{"data": "2026-11-29", "pnl": 9.3, "ops": 2}]}}}
```

`historico` é enviado uma vez, logo que a página conecta.

Qualquer outra fonte (prop firm de futuros, corretora de cripto) pode alimentar a cena: basta enviar essas mensagens.

## Relatório dos robôs (/relatorio)

Com o servidor ligado, abra `http://localhost:8000/relatorio` (também tem o cartão **Relatório dos robôs** na página inicial
do administrador e o link **Ver relatório completo** na ficha de cada robô no escritório 3D).

- **Filtros**: período (últimos 7, 30 ou 90 dias com operação) e robô (todos ou um só). O filtro fica no endereço,
  então `/relatorio?n=7&robo=orion` abre direto no Órion.
- **Números do período**: resultado, dias positivos, melhor e pior dia, operações e média por operação.
- **Resultado por dia**: barras azuis (dia positivo) e vermelhas (negativo); passe o mouse para ver quanto cada robô fez no dia.
- **Acumulado por robô**: uma linha por robô, na cor dele, com o nome no fim da linha.
- **Tabelas**: por robô (resultado, dias, % de dias positivos, média, melhor e pior dia) e, ao tocar em *Ver tabela por dia*, dia a dia.
- Atualiza sozinho a cada minuto. Só o administrador vê (clientes e visitantes são mandados para o painel ou para a tela de entrar).

Os dados vêm de `GET /api/dias?n=…`. No gráfico, laranja (Atlas) e verde (Lyra) ficam um pouco mais escuros que no prédio
para os dois se distinguirem também para quem é daltônico.

## Próximos passos

- Exportar o relatório (CSV/PDF) e mandar um resumo semanal no Telegram.

> Aviso: isto é uma visualização. Resultado de robô depende da estratégia e do risco; teste em conta demo.
