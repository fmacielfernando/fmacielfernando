# Escritório dos Robôs

Um terraço 3D no navegador onde robôs de trading trabalham e descansam:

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
Se o Mac pedir para instalar as "ferramentas de linha de comando", aceite: é o que traz o `python3`.
Funciona com o Python que vem no Mac (3.9) ou mais novo.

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

## Estratégias dos robôs

Cada robô roda uma estratégia clássica (só compra), definida em `backend/estrategias.py`:

| Robô | Estratégia | Mercado |
|---|---|---|
| Órion | Cruzamento de médias (9/21) | BTCUSDT, velas de 4h |
| Vega | Bandas de Bollinger (volta à média) | ETHUSDT 4h |
| Atlas | Rompimento de canal (máxima de 20 velas) | BTCUSDT 4h |
| Lyra | Reversão por RSI (sai da sobrevenda) | ETHUSDT 4h |
| Sírius | Momento MACD | ETHUSDT 4h |

Todas só compram com o preço acima da média de 200 velas (filtro de tendência) e toda posição tem
**stop**, **alvo** e **tempo máximo**. Cada robô para de abrir posições no dia se perder 3% do capital.
O robô só age em velas que fecham com ele ligado (não usa sinal antigo ao iniciar), e posições abertas
ficam no banco: se o servidor reiniciar, ele continua vigiando.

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

Com velas de 4h, cada robô opera poucas vezes por semana: na maior parte do tempo eles estão no sofá.
Isso é esperado (veja o backtest abaixo).

### Backtest

```
.venv/bin/python backend/backtest.py --dias 365
```

Simula cada estratégia no histórico real da Binance: o sinal sai no fechamento e a ordem entra na abertura
seguinte, stop e alvo na mesma vela contam como stop, e há taxa de 0,1% por ordem + 0,02% de deslize.
A coluna **Sem taxas** mostra quanto as taxas custam e **Segurar** compara com comprar e esperar.

O que os testes mostraram (2 anos, separados em duas metades, num período de queda):
- em velas de 15m/5m sem filtro, todas perderam muito: ~200 operações por trimestre e as taxas comem tudo;
- velas de 4h + filtro de tendência perderam bem menos que segurar a moeda, principalmente por ficar fora do mercado na queda;
- **nenhuma estratégia mostrou lucro consistente**. As poucas positivas tiveram 8 a 16 operações, pouco demais para concluir algo.

Para criar a sua estratégia: copie uma classe em `estrategias.py`, mude `entrar`/`sair`, troque em `ROBOS_ESTRATEGIA`,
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
├── modelos/             # modelo 3D dos robôs (.glb e versão embutida em .js)
└── backend/
    ├── servidor.py      # servidor de estado (FastAPI + WebSocket) e API do histórico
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

## Próximos passos

- Uma página de relatório com gráfico por dia e por robô, usando `/api/dias`.

> Aviso: isto é uma visualização. Resultado de robô depende da estratégia e do risco; teste em conta demo.
