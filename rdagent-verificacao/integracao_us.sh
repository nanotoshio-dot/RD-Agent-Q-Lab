#!/usr/bin/env bash
cd /home/reina/rdagent-verificacao
PY=/home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/python
echo "=== 1. dados de fatores us-sp500 (universo do indice) $(date +%T)"
$PY -I verify_data.py us-sp500 ~/.qlib/qlib_data/us_data_2026 2>&1 | tail -n 1
echo "=== 2. backtest de referencia us-sp500, teste 2021-2026 $(date +%T)"
rm -rf /home/reina/rdagent-verificacao/baseline_us-sp500
$PY -I run_baseline.py us-sp500 ~/.qlib/qlib_data/us_data_2026 2010-01-01,2017-12-31,2018-01-01,2019-12-31,2021-01-04,2026-11-20 2>&1 | tail -n 1
echo "=== fim $(date +%T)"
