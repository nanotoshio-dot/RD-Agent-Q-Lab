#!/usr/bin/env bash
# Everything `make lint` and the CI test job check, run locally before a push.
# Local folders that CI does not have (.venv, build) are skipped as well.
set -u
cd /home/reina/Projetos/RD-Agent-Q-Lab-fix || exit 1
PY=/home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/python
failed=()
run() {
    local name=$1
    shift
    echo "=== $name"
    if "$@"; then echo "--- $name ok"; else echo "--- $name FALHOU"; failed+=("$name"); fi
}
run mypy $PY -m mypy rdagent/core
run ruff /home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/ruff check rdagent/core --no-fix --ignore FBT001,FBT002,I001,E501
run isort $PY -m isort --check . -s .venv -s build -s git_ignore_folder -s test/scripts -s test/notebook/testfiles -s web -s scripts
run black $PY -m black --check . -l 120 --extend-exclude "(\.venv|build|test/scripts|test/notebook/testfiles|git_ignore_folder|web)"
run toml-sort /home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/toml-sort --check pyproject.toml
run pytest $PY -m pytest -m offline -q -p no:cacheprovider --ignore test/scripts --ignore build --ignore git_ignore_folder
if [ ${#failed[@]} -eq 0 ]; then echo "=== LINT E TESTES OK"; else echo "=== FALHARAM: ${failed[*]}"; fi
