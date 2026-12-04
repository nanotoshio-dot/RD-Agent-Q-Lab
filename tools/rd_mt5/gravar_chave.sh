#!/usr/bin/env bash
# Grava a chave de um fornecedor de IA so neste computador, para a pesquisa do bot.
#   tools/rd_mt5/gravar_chave.sh nvidia     pede a chave sem mostrar, confere e grava
#   tools/rd_mt5/gravar_chave.sh groq
#   tools/rd_mt5/gravar_chave.sh apagar groq
#   tools/rd_mt5/gravar_chave.sh ver        quais chaves estao gravadas (nunca a chave)
# A chave fica em ~/.rdagent/chaves/<nome>, que so o seu usuario le. Nunca vai para o GitHub.
set -euo pipefail
D=$(dirname "$(readlink -f "$0")")
. "$D/comum.sh"
case "${1:-}" in
    nvidia|groq) exec "$PY" -I "$D/chaves.py" gravar "$1" ;;
    apagar) exec "$PY" -I "$D/chaves.py" apagar "${2:-}" ;;
    ver) exec "$PY" -I "$D/chaves.py" ver ;;
    *) echo "uso: $0 nvidia | groq | apagar nvidia|groq | ver"; exit 2 ;;
esac
