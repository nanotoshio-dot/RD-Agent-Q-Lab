#!/usr/bin/env bash
# Instala ou atualiza o RD_Multi_v2 no MetaTrader 5 deste computador (WSL2, MetaTrader no Windows).
# Copia o RD_Multi_v2.mq5 para MQL5\Experts\RD dos terminais onde o RD_Demo ja esta instalado e compila
# com o MetaEditor do proprio terminal. Nao mexe na pasta do projeto nem nos parametros do robo.
#
# Uso, em um comando e sem trocar de branch:
#   cd ~/Projetos/RD-Agent-Q-Lab && git fetch -q origin main &&
#     git show origin/main:tools/mt5_multi/instalar.sh | bash -s origin/main
#
# Para testes: RD_MT5_TERMINAIS aponta outra pasta de terminais; RD_SEM_COMPILAR=1 nao compila.
#
# Tudo fica dentro de principal(): o bash le o script inteiro antes de rodar. Quando o script chega por um
# cano, um programa do Windows (cmd.exe, MetaEditor) que le a entrada padrao comeria o resto dele; por
# isso eles tambem rodam com a entrada em /dev/null.
set -euo pipefail

texto_utf16() { # le um arquivo do MetaTrader (UTF-16 com BOM ou texto comum)
    local t
    t=$(iconv -f UTF-16LE -t UTF-8 "$1" 2>/dev/null | sed 's/^\xEF\xBB\xBF//' | tr -d '\r') || t=""
    if [ -z "$t" ] || ! printf '%s' "$t" | grep -q '[[:alnum:]]'; then
        t=$(tr -d '\r\000' < "$1")
    fi
    printf '%s\n' "$t"
}

principal() {
    local REF=${1:-}
    local EA_REL=tools/mt5_multi/mql5/Experts/RD/RD_Multi_v2.mq5
    TMP=$(mktemp -d)
    trap 'rm -rf "$TMP"' EXIT

    # 1. o codigo do robo: da branch pedida, ou da pasta deste script
    if [ -n "$REF" ]; then
        git show "$REF:$EA_REL" > "$TMP/RD_Multi_v2.mq5" 2>/dev/null ||
            { echo "FALHOU: nao achei $EA_REL em $REF. Rode dentro da pasta do projeto, depois do git fetch."; exit 1; }
    else
        local D
        D=$(dirname "$(readlink -f "$0")")
        cp "$D/mql5/Experts/RD/RD_Multi_v2.mq5" "$TMP/RD_Multi_v2.mq5"
    fi
    grep -q 'OnInit' "$TMP/RD_Multi_v2.mq5" || { echo "FALHOU: o arquivo do robo veio vazio ou incompleto"; exit 1; }
    local VERSAO
    VERSAO=$(grep -m1 -oE '#property version +"[0-9.]+"' "$TMP/RD_Multi_v2.mq5" | grep -oE '[0-9.]+' || echo "?")
    echo "RD_Multi_v2 $VERSAO: procurando o MetaTrader 5..."

    # 2. as pastas de dados dos terminais
    local BASE APPDATA_WIN
    if [ -n "${RD_MT5_TERMINAIS:-}" ]; then
        BASE=$RD_MT5_TERMINAIS
    else
        # chcp 65001: um nome de usuario com acento chega em UTF-8
        APPDATA_WIN=$(cd /mnt/c && /mnt/c/Windows/System32/cmd.exe /d /c 'chcp 65001 >nul & echo %APPDATA%' \
            < /dev/null 2>/dev/null | tr -d '\r') || true
        [[ -n "$APPDATA_WIN" && "$APPDATA_WIN" != %* ]] || { echo "FALHOU: nao achei a pasta APPDATA do Windows"; exit 1; }
        BASE="$(wslpath -u "$APPDATA_WIN")/MetaQuotes/Terminal"
    fi
    [ -d "$BASE" ] || { echo "FALHOU: nao achei $BASE. O MetaTrader 5 esta instalado?"; exit 1; }

    local ALVOS=() d
    for d in "$BASE"/*/; do
        d=${d%/}
        [ -d "$d/MQL5/Experts" ] || continue
        if compgen -G "$d/MQL5/Experts/RD/RD_Demo.*" > /dev/null || [ -e "$d/MQL5/Experts/RD/RD_Multi_v2.mq5" ]; then
            ALVOS+=("$d")
        fi
    done
    if [ ${#ALVOS[@]} -eq 0 ]; then # nenhum terminal com o RD ainda: todos os terminais
        for d in "$BASE"/*/; do
            d=${d%/}
            [ -d "$d/MQL5/Experts" ] && ALVOS+=("$d")
        done
    fi
    [ ${#ALVOS[@]} -gt 0 ] || { echo "FALHOU: nenhum terminal do MetaTrader 5 em $BASE"; exit 1; }

    # 3. copia e compila em cada terminal
    local FALHAS=0 nome origem pasta editor cand log resultado
    for d in "${ALVOS[@]}"; do
        nome=$(basename "$d")
        origem=""
        if [ -f "$d/origin.txt" ]; then
            origem=$(texto_utf16 "$d/origin.txt" | head -n 1)
            [ -n "$origem" ] && nome=$(basename "${origem//\\//}")
        fi
        pasta="$d/MQL5/Experts/RD"
        mkdir -p "$pasta"
        if [ -f "$pasta/RD_Multi_v2.mq5" ] && ! cmp -s "$pasta/RD_Multi_v2.mq5" "$TMP/RD_Multi_v2.mq5"; then
            cp -p "$pasta/RD_Multi_v2.mq5" "$pasta/RD_Multi_v2.mq5.anterior"
        fi
        cp "$TMP/RD_Multi_v2.mq5" "$pasta/RD_Multi_v2.mq5"
        echo "RD_Multi_v2 $VERSAO copiado para o terminal: $nome"
        [ -z "${RD_SEM_COMPILAR:-}" ] || continue
        editor=""
        if [ -n "$origem" ]; then
            cand="$(wslpath -u "$origem" 2>/dev/null || true)/metaeditor64.exe"
            [ -f "$cand" ] && editor=$cand
        fi
        if [ -z "$editor" ]; then
            echo "  Compile no MetaEditor (F4, abra o RD_Multi_v2.mq5, F7): nao achei o metaeditor64.exe deste terminal."
            continue
        fi
        log="$pasta/RD_Multi_v2.log"
        rm -f "$log"
        "$editor" /compile:"$(wslpath -w "$pasta/RD_Multi_v2.mq5")" /log:"$(wslpath -w "$log")" < /dev/null > /dev/null 2>&1 || true
        resultado=""
        [ -f "$log" ] && resultado=$(texto_utf16 "$log" | grep -iE 'result' | tail -n 1 || true)
        if [ -z "$resultado" ]; then
            echo "  Nao consegui ler o resultado da compilacao. Compile no MetaEditor (F7)."
            FALHAS=$((FALHAS + 1))
        elif printf '%s' "$resultado" | grep -qiE '(^|[^0-9])0 errors?'; then
            echo "  Compilado: $resultado"
        else
            echo "  ERRO NA COMPILACAO: $resultado"
            texto_utf16 "$log" | grep -iE 'error' | head -n 10 | sed 's/^/    /'
            FALHAS=$((FALHAS + 1))
        fi
    done
    if [ "$FALHAS" -eq 0 ]; then
        echo "PRONTO. No MT5, tire o robo do grafico e coloque de novo: o painel deve mostrar a versao $VERSAO."
    else
        echo "Terminou com $FALHAS problema(s). Me mande esta saida."
        exit 1
    fi
}

principal "$@"
