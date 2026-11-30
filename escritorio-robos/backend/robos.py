"""
Qual robô roda qual estratégia (o "laboratório"). Cada robô testa uma hipótese ao vivo.
valor=None: cada compra usa todo o dinheiro livre do robô (capital fictício de 1000 USDT no modo papel).

Teste antes de trocar:
  python backend/risco.py                  (controle de risco: saída rápida, volatilidade, carteira)
  python backend/tendencia.py              (tendência e filtros de bolsa)
  python backend/suporte_resistencia.py    (suporte e resistência)
  python backend/backtest.py               (estratégias de vela única)
"""
from estrategias import Consenso, TendenciaDiaria
from risco import Alocacao
from suporte_resistencia import EstrategiaSR

CARTEIRA = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT"]

ROBOS_ESTRATEGIA = {
    # referência: a tendência simples, para comparar com as versões de menor risco
    "orion": dict(estrategia=TendenciaDiaria("BTCUSDT", media=200), valor=None),
    # mesma moeda do Órion, com saída rápida e tamanho pela volatilidade
    "vega": dict(estrategia=Alocacao(["BTCUSDT"], "vol+rapida"), valor=None),
    # a estratégia do Fernando
    "atlas": dict(estrategia=EstrategiaSR("BTCUSDT", stop=0.03, stop_tf="1d", filtro=True), valor=None),
    # carteira de 5 moedas com saída rápida e volatilidade (a menor queda nos testes)
    "lyra": dict(estrategia=Alocacao(CARTEIRA, "vol+rapida"), valor=None),
    # o que "segue todas": compra quando 3 de 4 sinais concordam
    "sirius": dict(estrategia=Consenso("ETHUSDT"), valor=None),
}
