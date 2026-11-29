#!/usr/bin/env bash
# Extend the US provider to 2026-11-25 into a new folder, reusing the raw files of the active build.
# Builds into us_data_2026_v9 from the original us_data; us_data_2026 (v8) is only read and stays active.
set -u
Q=$HOME/.qlib/qlib_data
P=/home/reina/Projetos/RD-Agent-Q-Lab
PY=$P/.venv/bin/python

echo "=== build v9 $(date +%T)"
cd "$P" || exit 1
$PY -u -m rdagent.app.us_market_data build --source "$Q/us_data" --target "$Q/us_data_2026_v9" \
    --end 2026-11-25 --reuse-raw "$Q/us_data_2026/_sources/yahoo_raw" || { echo "BUILD FALHOU rc=$?"; exit 1; }
echo "=== fim $(date +%T)"
