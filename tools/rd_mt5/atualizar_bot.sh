#!/usr/bin/env bash
# Atualiza o bot neste computador com a versao do GitHub (ramo main) e confere que ele roda.
# Na pasta do projeto, a primeira vez (antes de existir este arquivo aqui):
#     git fetch origin main && git show origin/main:tools/rd_mt5/atualizar_bot.sh | bash
# Depois: tools/rd_mt5/atualizar_bot.sh
# Nao apaga nem sobrescreve nada: se houver arquivos do projeto alterados neste computador, ou se o ramo nao for
# main, ou se o main daqui tiver commits que o GitHub nao tem, para sem mudar nada.
set -euo pipefail

# tudo numa funcao: com "| bash", nada roda antes de o script inteiro ser lido
atualizar() {
    local raiz ramo antes depois D
    raiz=$(git rev-parse --show-toplevel 2> /dev/null) || {
        echo "Rode na pasta do projeto (onde esta o .git)."
        return 1
    }
    cd "$raiz"
    ramo=$(git rev-parse --abbrev-ref HEAD)
    if [ "$ramo" != main ]; then
        echo "Nada mudou: o projeto esta no ramo $ramo, e o bot anda no main (git switch main)."
        return 1
    fi
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo "Nada mudou: ha arquivos do projeto alterados neste computador:"
        git status --short --untracked-files=no
        echo "Guarde essas mudancas (git stash) ou desfaca-as, e rode de novo."
        return 1
    fi
    git fetch -q origin main
    antes=$(git rev-parse --short HEAD)
    if ! git merge -q --ff-only origin/main; then
        echo "Nada mudou: o main deste computador e o do GitHub seguiram caminhos diferentes."
        return 1
    fi
    depois=$(git rev-parse --short HEAD)
    D=$raiz/tools/rd_mt5
    . "$D/comum.sh"
    if ! "$PY" -c "import pandas, tables, pyarrow, lightgbm, qlib, litellm" 2> /dev/null; then
        echo "O codigo foi atualizado ($antes -> $depois), mas falta biblioteca no Python do projeto ($PY)."
        echo "Instale o projeto de novo: $PY -m pip install -e ."
        return 1
    fi
    if [ "$antes" = "$depois" ]; then
        echo "O bot ja estava na versao do GitHub ($depois)."
    else
        echo "Bot atualizado: $antes -> $depois."
    fi
    echo
    "$PY" -I "$D/pesquisa_ia.py" --simular
    echo
    echo "Chaves de IA: $("$PY" -I "$D/chaves.py" ver | tail -n 1)"
    echo "Instrucoes: tools/rd_mt5/PESQUISA_IA.md"
}

atualizar < /dev/null
