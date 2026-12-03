# O lançador de mercados do RD-Agent (rdagent/app/market_launcher.py), sem mudar uma linha dele, com uma
# troca feita só na memória deste processo: a referência do mercado us-sp500 passa de ^GSPC para SPY.
# O provedor cortado em 2019 tem a SPY (com dividendos) e não tem o índice de preços.
import dataclasses
import sys

from rdagent.app import market_launcher as ml

ml.MARKET_PROFILES["us-sp500"] = dataclasses.replace(ml.MARKET_PROFILES["us-sp500"], benchmark="SPY")

if __name__ == "__main__":
    raise SystemExit(ml.main(sys.argv[1:]))
