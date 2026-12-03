#!/usr/bin/env bash
# Prepara tudo o que não depende da chave: o ambiente Python 3.11 (com uv) e os dados cortados em 2019-12-31.
# Pode ser rodado de novo: o que já existe é aproveitado.
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$AQUI/../../.." && pwd)"
TRABALHO="${RDCICLO_TRABALHO:-/tmp/rdagent_ciclo}"
PROVEDOR="${RDCICLO_PROVEDOR:-$HOME/.qlib/qlib_data/us_pit_2019}"
mkdir -p "$TRABALHO"
if [ ! -x "$TRABALHO/venv/bin/python" ]; then
  echo "== Criando o ambiente Python 3.11 em $TRABALHO/venv =="
  uv venv --python 3.11 "$TRABALHO/venv"
  uv pip install --python "$TRABALHO/venv/bin/python" -e "$REPO" pyqlib lightgbm pytest
fi
if [ ! -d "$PROVEDOR" ]; then
  echo "== Montando os dados em $PROVEDOR =="
  "$TRABALHO/venv/bin/python" "$AQUI/montar_dados.py" --destino "$PROVEDOR"
fi
echo "Pronto. Confira com: $TRABALHO/venv/bin/python $AQUI/checar.py"
