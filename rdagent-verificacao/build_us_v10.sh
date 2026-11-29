#!/usr/bin/env bash
# Extend the US provider to 2026-11-25 with the fix that discards single stale quotes of delisted tickers,
# reusing the raw files v9 downloaded (v9 was stopped before touching its provider). Runs the code of the fix
# worktree. Builds into us_data_2026_v10; us_data_2026 (v8) is only read and stays active.
set -u
Q=$HOME/.qlib/qlib_data
P=/home/reina/Projetos/RD-Agent-Q-Lab-fix
PY=/home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/python

echo "=== build v10 $(date +%T)"
cd "$P" || exit 1
$PY -c "import rdagent.app.us_market_data as m; print('codigo:', m.__file__)"
$PY -u -m rdagent.app.us_market_data build --source "$Q/us_data" --target "$Q/us_data_2026_v10" \
    --end 2026-11-25 --reuse-raw "$Q/us_data_2026_v9/_sources/yahoo_raw" || { echo "BUILD FALHOU rc=$?"; exit 1; }
echo "=== fim $(date +%T)"
