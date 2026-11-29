#!/usr/bin/env bash
# Module 4 v3: rebuild the extended US provider with the review fixes. Run after the China cycle.
# Reuses v2's Yahoo downloads, keeps v2 as us_data_2026_v2, then reruns the integration checks.
set -u
Q=$HOME/.qlib/qlib_data
P=/home/reina/Projetos/RD-Agent-Q-Lab
V=$HOME/rdagent-verificacao
PY=$P/.venv/bin/python

# Ollama keeps the 7B loaded for a few minutes after the last call; the build needs about 3 GB.
for m in $(curl -s -m 5 http://127.0.0.1:11434/api/ps | grep -oE '"name":"[^"]+"' | cut -d'"' -f4); do
    curl -s -m 30 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" > /dev/null
done

if [ ! -d "$Q/us_data_2026_v2" ]; then mv "$Q/us_data_2026" "$Q/us_data_2026_v2" || exit 1; fi
echo "=== build v3 $(date +%T)"
cd "$P" || exit 1
$PY -m rdagent.app.us_market_data build --source "$Q/us_data" --target "$Q/us_data_2026" \
    --end 2026-11-23 --reuse-raw "$Q/us_data_2026_v2/_sources/yahoo_raw" || { echo "BUILD FALHOU rc=$?"; exit 1; }

cd "$V" || exit 1
if [ -d baseline_us-sp500 ] && [ ! -d baseline_us-sp500_v2 ]; then mv baseline_us-sp500 baseline_us-sp500_v2; fi
echo "=== 1. dados de fatores us-sp500 $(date +%T)"
$PY -I verify_data.py us-sp500 "$Q/us_data_2026" 2>&1 | tail -n 1
echo "=== 2. backtest de referencia us-sp500, teste 2021-2026 $(date +%T)"
$PY -I run_baseline.py us-sp500 "$Q/us_data_2026" \
    2010-01-01,2017-12-31,2018-01-01,2019-12-31,2021-01-04,2026-11-20 2>&1 | tail -n 1
echo "=== fim $(date +%T)"
