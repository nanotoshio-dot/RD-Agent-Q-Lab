#!/usr/bin/env bash
# Module 4 v4: rebuild the extended US provider with the membership, broken-series and raw-reuse fixes.
# Builds into us_data_2026_v4 from the original us_data, reusing v3's Yahoo downloads; v3 is not touched.
set -u
Q=$HOME/.qlib/qlib_data
P=/home/reina/Projetos/RD-Agent-Q-Lab
PY=$P/.venv/bin/python

# Ollama keeps a model loaded for a few minutes after the last call; the build needs about 3 GB.
for m in $(curl -s -m 5 http://127.0.0.1:11434/api/ps | grep -oE '"name":"[^"]+"' | cut -d'"' -f4); do
    curl -s -m 30 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" > /dev/null
done

echo "=== build v4 $(date +%T)"
cd "$P" || exit 1
$PY -u -m rdagent.app.us_market_data build --source "$Q/us_data" --target "$Q/us_data_2026_v4" \
    --end 2026-11-23 --reuse-raw "$Q/us_data_2026/_sources/yahoo_raw" || { echo "BUILD FALHOU rc=$?"; exit 1; }
echo "=== fim $(date +%T)"
