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

## Ligar em dados de verdade

```
escritorio-robos/
├── index.html           # cena 3D + HUD (Three.js)
├── modelos/             # modelo 3D dos robôs (.glb e versão embutida em .js)
└── backend/
    ├── servidor.py      # servidor de estado (FastAPI + WebSocket)
    └── requirements.txt
```

1. `pip install -r backend/requirements.txt`
2. Simulação no servidor: `python backend/servidor.py --modo sim`
3. Abra `index.html?ws=ws://localhost:8000/ws`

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
```

Qualquer outra fonte (prop firm de futuros, corretora de cripto) pode alimentar a cena: basta enviar essas mensagens.

## Próximos passos

- Pôr um vídeo de verdade na TV (`THREE.VideoTexture`).
- Guardar o histórico num banco para o gráfico sobreviver a recarregar a página.

> Aviso: isto é uma visualização. Resultado de robô depende da estratégia e do risco; teste em conta demo.
