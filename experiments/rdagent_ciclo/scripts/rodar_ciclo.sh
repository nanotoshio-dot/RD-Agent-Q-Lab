#!/usr/bin/env bash
# Roda o ciclo de fatores do RD-Agent no S&P 500 (dados até 2019-12-31).
#   scripts/rodar_ciclo.sh --ciclos 2              ensaio: mede custo e tempo por ciclo
#   scripts/rodar_ciclo.sh --ciclos 30             o plano
#   scripts/rodar_ciclo.sh --ciclos 30 --simular   só mostra o que rodaria
# Outro número de ciclos é recusado, a não ser com --forcar.
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${RDCICLO_PYTHON:-${RDCICLO_TRABALHO:-/tmp/rdagent_ciclo}/venv/bin/python}"
if [ ! -x "$PY" ]; then
  echo "Não achei o Python do ciclo em $PY. Rode antes: experiments/rdagent_ciclo/scripts/preparar.sh" >&2
  exit 1
fi
exec "$PY" "$AQUI/ciclo.py" "$@"
