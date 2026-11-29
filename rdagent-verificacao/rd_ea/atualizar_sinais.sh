#!/usr/bin/env bash
# Gera o ranking do RD com os dados ativos e copia para a pasta comum do MetaTrader, onde os robos o leem.
# So copia um arquivo novo, gerado sem erro nesta execucao.
# Uso: ~/rdagent-verificacao/rd_ea/atualizar_sinais.sh
set -euo pipefail
D=$(dirname "$(readlink -f "$0")")
PY=/home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/python
DEST="/mnt/c/Users/reina/AppData/Roaming/MetaQuotes/Terminal/Common/Files/RD"
NOVO=$(mktemp -u "$D/sinais.XXXXXX")
LOG="$D/atualizar_sinais.log"
if ! "$PY" -I "$D/gerar_sinais.py" us-sp500 20 "$NOVO" > "$LOG" 2>&1; then
    grep -E "Sem previsao|Error|Traceback" "$LOG" | tail -n 5 || true
    echo "FALHOU: nada foi copiado (veja $LOG)"
    exit 1
fi
grep -E "sinais de|modelo:" "$LOG" || true
test -s "$NOVO"
cp "$NOVO" "$D/rd_sinais.csv"
mkdir -p "$DEST"
cp "$NOVO" "$DEST/rd_sinais.tmp"
mv -f "$DEST/rd_sinais.tmp" "$DEST/rd_sinais.csv"
rm -f "$NOVO"
echo "sinais copiados para o MetaTrader"
