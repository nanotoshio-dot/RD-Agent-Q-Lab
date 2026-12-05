#!/usr/bin/env bash
# Roda o teste pre-registrado (PROTOCOLO.md) no computador do robo, onde estao os dados originais do Qlib.
# Uso: experiments/teste_sinal/rodar.sh [FIM]   (FIM padrao: 2026-12-04)
# Monta um provedor novo ate FIM como o auto_atualizar.sh monta, audita, e roda o teste. Nao mexe nos dados em uso.
set -euo pipefail
D=$(dirname "$(readlink -f "$0")")
P=${RD_PROJETO:-$(cd "$D/../.." && pwd)}
PY=${RD_PYTHON:-$P/.venv/bin/python}
Q=${RD_DADOS:-$HOME/.qlib/qlib_data}
FIM=${1:-2026-12-04}
ALVO=$Q/us_data_teste_sinal_$FIM
SAIDA=${RD_SAIDA:-$HOME/.rdagent/teste_sinal}
if [ ! -e "$ALVO/_sources/build_id.txt" ]; then
    (cd "$P" && "$PY" -u -m rdagent.app.us_market_data build --source "$Q/us_data" --target "$ALVO" --end "$FIM" \
        --reuse-raw "$Q/us_data_2026/_sources/yahoo_raw")
fi
"$PY" -I "$P/tools/rd_mt5/auditar_dados.py" "$ALVO" "$FIM" "$Q/us_data_2026"
"$PY" "$D/teste_sinal.py" "$ALVO" "$SAIDA"
mkdir -p "$D/resultado"
cp "$SAIDA"/{RELATORIO.md,ic_por_ano.csv,ic_diario.csv,economico.csv,carteira_periodos.csv,resumo.json} "$D/resultado/"
echo "Resultado em $D/resultado (copie RELATORIO.md para $D/RELATORIO.md)"
