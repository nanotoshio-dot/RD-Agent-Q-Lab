#!/usr/bin/env bash
# Caminhos usados pelos scripts desta pasta. D (a pasta dos scripts) vem de quem inclui este arquivo.
# Cada caminho pode ser trocado pela variavel de ambiente indicada.
P=${RD_PROJETO:-$(cd "$D/../.." && pwd)}      # raiz do projeto
PY=${RD_PYTHON:-$P/.venv/bin/python}          # Python do projeto
Q=${RD_DADOS:-$HOME/.qlib/qlib_data}          # dados do Qlib
E=${RD_ESTADO:-$HOME/.rdagent/rd_mt5}         # registros, trava e ultimo arquivo de sinais
export RD_PROJETO="$P" RD_DADOS="$Q" RD_ESTADO="$E"
# A WSL e pequena (veja .wslconfig): o Qlib, o LightGBM e o NumPy usam no maximo 2 threads por padrao.
# Para outro limite, defina RD_MARKET_THREADS antes de chamar o script.
RD_MARKET_THREADS=${RD_MARKET_THREADS:-2}
case "$RD_MARKET_THREADS" in ''|*[!0-9]*|0) RD_MARKET_THREADS=2 ;; esac
export RD_MARKET_THREADS
export OMP_NUM_THREADS="$RD_MARKET_THREADS" OPENBLAS_NUM_THREADS="$RD_MARKET_THREADS" \
    MKL_NUM_THREADS="$RD_MARKET_THREADS" NUMEXPR_NUM_THREADS="$RD_MARKET_THREADS" \
    VECLIB_MAXIMUM_THREADS="$RD_MARKET_THREADS"

pasta_mt5() {  # pasta comum do MetaTrader onde os robos leem os sinais (RD_MT5_COMUM)
    local appdata achadas
    if [ -n "${RD_MT5_COMUM:-}" ]; then
        printf '%s\n' "$RD_MT5_COMUM"
        return
    fi
    # chcp 65001: um nome de usuario com acento chega em UTF-8
    appdata=$(cd /mnt/c && /mnt/c/Windows/System32/cmd.exe /d /c 'chcp 65001 >nul & echo %APPDATA%' < /dev/null 2> /dev/null |
        tr -d '\r') || appdata=""
    if [[ -n "$appdata" && "$appdata" != %* ]] && appdata=$(wslpath -u "$appdata") && [ -d "$appdata" ]; then
        printf '%s/MetaQuotes/Terminal/Common/Files/RD\n' "$appdata"
        return
    fi
    # depois de uma hibernacao o Linux as vezes nao consegue rodar o cmd.exe: procura a pasta comum direto
    # no disco do Windows, e so a usa se houver uma unica (um so usuario do Windows com o MetaTrader)
    achadas=$(compgen -G '/mnt/c/Users/*/AppData/Roaming/MetaQuotes/Terminal/Common/Files' || true)
    [ -n "$achadas" ] && [ "$(printf '%s\n' "$achadas" | wc -l)" -eq 1 ] || return 1
    printf '%s/RD\n' "$achadas"
}
