#!/usr/bin/env bash
# Atualiza o bot neste computador com a versao do GitHub (ramo main) e confere que ele roda.
# Na pasta do projeto, a primeira vez (antes de existir este arquivo aqui):
#     git fetch origin main && git show origin/main:tools/rd_mt5/atualizar_bot.sh | bash
# Depois: tools/rd_mt5/atualizar_bot.sh
# Nao apaga nada e nao envia nada ao GitHub. Se o projeto estiver em outro ramo, ou com arquivos do projeto
# alterados neste computador, guarda antes o que e so daqui: as mudancas num ramo novo (guardado-<data>) e os
# arquivos que estiverem no caminho do main numa pasta ($RD_ESTADO/guardado/<o mesmo nome>). O ramo de antes fica
# como estava, e um main daqui com commits que o GitHub nao tem vira o ramo guardado-<data>-main. Para sem mudar
# nada se alguma parte do bot estiver rodando.
set -euo pipefail

# tudo em funcoes: com "| bash", nada roda antes de o script inteiro ser lido

ocupado() {  # alguma parte do bot ou do RD-Agent rodando: trocar o codigo no meio quebraria a rodada
    local scripts='(^|[ /])(auto_atualizar|atualizar_sinais|pesquisa_ia)\.sh|(^|[ /])(gerar_sinais|pesquisa_ia)\.py'
    local linha p=$$ achou=1
    local -A meus=()  # quem chamou este script (um terminal cuja linha de comando cite um script nao conta)
    while [ -n "$p" ] && [ "$p" -gt 1 ] 2> /dev/null; do
        meus[$p]=1
        p=$(ps -o ppid= -p "$p" 2> /dev/null | tr -d ' ')
    done
    while IFS= read -r linha; do
        [ -z "${meus[${linha%% *}]:-}" ] || continue
        printf '%s\n' "$linha"
        achou=0
    done < <(pgrep -af "$scripts|rdagent\.app\.|rdagent fin_|bin/rdagent|bin/qrun|us_market_data (build|audit)")
    return "$achou"
}

guardar_mudancas() {  # um commit com HEAD mais as mudancas locais; a pasta e o indice do git nao mudam
    local indice arvore
    indice=$(mktemp) || return 1
    if cp "$(git rev-parse --git-path index)" "$indice" && GIT_INDEX_FILE=$indice git add -u :/ &&
        arvore=$(GIT_INDEX_FILE=$indice git write-tree); then
        rm -f "$indice"
        git commit-tree "$arvore" -p HEAD -m "Guardado pelo atualizar_bot.sh antes de passar para o main"
    else
        rm -f "$indice"
        return 1
    fi
}

no_caminho() {  # o que esta na pasta fora do git (ou ignorado) onde o main tem arquivos, separado por \0
    local p q
    local -A rastreado=()
    while IFS= read -r -d '' p; do rastreado[$p]=1; done < <(git ls-files -z)
    while IFS= read -r -d '' p; do
        [ -z "${rastreado[$p]:-}" ] || continue
        if [ -L "$p" ] || [ -e "$p" ]; then
            if [ -d "$p" ] && [ ! -L "$p" ] && [ -n "$(git ls-files -- ":(literal)$p" | head -n 1)" ]; then
                git ls-files -z --others -- ":(literal)$p"  # pasta com arquivos do git onde o main tem um arquivo
            else
                printf '%s\0' "$p"
            fi
            continue
        fi
        q=$p
        while [[ "$q" == */* ]]; do  # um arquivo daqui onde o main tem uma pasta
            q=${q%/*}
            if [ -z "${rastreado[$q]:-}" ] && { [ -L "$q" ] || { [ -e "$q" ] && [ ! -d "$q" ]; }; }; then
                printf '%s\0' "$q"
                break
            fi
        done
    done < <(git ls-tree -r -z --name-only origin/main)
}

afastar() {  # move para a pasta $1, com o mesmo caminho, o que vier pela entrada (\0); imprime quantos
    local p n=0
    while IFS= read -r -d '' p; do
        [ -L "$p" ] || [ -e "$p" ] || continue  # ja foi junto com uma pasta acima
        mkdir -p "$1/$(dirname "$p")" && mv -- "$p" "$1/$p" || return 1
        n=$((n + 1))
    done
    echo "$n"
}

passar_para_o_main() {  # guarda o que e so deste computador e poe a pasta no main do GitHub
    local ramo=$1 divergiu=$2 mudados nome commit pasta caminhos n
    mudados=$(git status --porcelain --untracked-files=no)
    nome=guardado-$(date +%Y%m%d-%H%M%S)
    pasta=${RD_ESTADO:-$HOME/.rdagent/rd_mt5}/guardado/$nome
    if git show-ref -q --verify "refs/heads/$nome" || git show-ref -q --verify "refs/heads/$nome-main" ||
        [ -e "$pasta" ]; then
        nome=$nome-$$
        pasta=$pasta-$$
    fi
    if [ -n "$mudados" ]; then
        if ! commit=$(guardar_mudancas) || ! git branch "$nome" "$commit"; then
            echo "Nada mudou: nao consegui guardar as mudancas locais num ramo novo."
            return 1
        fi
    elif [ "$ramo" = HEAD ]; then
        git branch "$nome" HEAD  # sem ramo: o ramo novo segura os commits de onde a pasta estava
    fi
    if [ -n "$divergiu" ] && ! git branch -m main "$nome-main"; then
        echo "Parei antes de trocar a versao: nao consegui guardar o main daqui como $nome-main."
        return 1
    fi
    caminhos=$(mktemp) || return 1
    no_caminho > "$caminhos"
    if ! n=$(afastar "$pasta" < "$caminhos"); then
        rm -f "$caminhos"
        echo "Parei antes de trocar a versao: nao consegui mover para $pasta um arquivo que estava no caminho."
        echo "O que ja foi movido esta la, intacto."
        return 1
    fi
    rm -f "$caminhos"
    if ! git checkout -q -f -B main origin/main; then
        echo "Nao consegui passar para o main. O que era so daqui esta guardado (ramo $nome, pasta $pasta)."
        return 1
    fi
    echo "Guardei antes o que era so deste computador (nada foi apagado nem enviado):"
    if [ "$ramo" != main ] && [ "$ramo" != HEAD ]; then
        echo "  - o ramo $ramo continua aqui, como estava"
    fi
    if [ -n "$mudados" ]; then
        echo "  - as mudancas locais ficaram no ramo $nome:"
        printf '%s\n' "$mudados" | sed 's/^/        /'
    elif [ "$ramo" = HEAD ]; then
        echo "  - o commit em que a pasta estava ficou no ramo $nome"
    fi
    if [ -n "$divergiu" ]; then
        echo "  - o main antigo daqui, com commits que o GitHub nao tem, virou o ramo $nome-main"
    fi
    if [ "$n" != 0 ]; then
        echo "  - $n arquivo(s) ou pasta(s) que estavam no caminho do main foram para $pasta"
    fi
    echo "Para ver um ramo guardado: git show --stat <ramo>"
    echo
}

atualizar() {
    local raiz ramo antes depois D rodando divergiu=""
    raiz=$(git rev-parse --show-toplevel 2> /dev/null) || {
        echo "Rode na pasta do projeto (onde esta o .git)."
        return 1
    }
    cd "$raiz"
    if rodando=$(ocupado); then
        echo "Nada mudou: uma parte do bot esta rodando agora. Rode de novo quando ela terminar:"
        printf '%s\n' "$rodando" | cut -c1-160
        return 1
    fi
    git fetch -q origin main
    if git show-ref -q --verify refs/heads/main && ! git merge-base --is-ancestor refs/heads/main origin/main; then
        divergiu=1  # o main daqui e o do GitHub seguiram caminhos diferentes
    fi
    ramo=$(git rev-parse --abbrev-ref HEAD)
    antes=$(git rev-parse --short HEAD)
    if [ "$ramo" != main ] || [ -n "$divergiu" ] || [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        passar_para_o_main "$ramo" "$divergiu" || return 1
    else
        git merge -q --ff-only origin/main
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
