"""
Qual robô roda qual estratégia (o "laboratório"). Cada robô testa uma hipótese ao vivo.
valor=None: cada compra usa todo o dinheiro livre do robô (capital fictício de 1000 USDT no modo papel).

Teste antes de trocar:
  python backend/tendencia.py              (tendência e filtros de bolsa)
  python backend/suporte_resistencia.py    (suporte e resistência)
  python backend/backtest.py               (estratégias de vela única)
"""
from estrategias import Consenso, TendenciaDiaria
from suporte_resistencia import EstrategiaSR

ROBOS_ESTRATEGIA = {
    "orion": dict(estrategia=TendenciaDiaria("BTCUSDT", media=200), valor=None),
    "vega": dict(estrategia=TendenciaDiaria("ETHUSDT", media=200, bolsa="nasdaq"), valor=None),
    "atlas": dict(estrategia=EstrategiaSR("BTCUSDT", stop=0.03, stop_tf="1d", filtro=True), valor=None),
    "lyra": dict(estrategia=TendenciaDiaria("SOLUSDT", media=50, bolsa="nasdaq"), valor=None),
    "sirius": dict(estrategia=Consenso("ETHUSDT"), valor=None),
}
