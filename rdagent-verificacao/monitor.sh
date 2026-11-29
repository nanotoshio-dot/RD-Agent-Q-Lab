#!/usr/bin/env bash
# Prints one line per new event of a run started by ciclo.sh. Usage: monitor.sh NAME
# State survives re-arming the monitor (NAME_monitor.state).
V=$HOME/rdagent-verificacao
NAME=$1
LOG=$V/$NAME.log
PROG=$V/${NAME}_progress.log
STATE=$V/${NAME}_monitor.state
PID=$(cat "$V/$NAME.pid")
steps=0; evals=0; stall=0; lowmem=0; unl=0; hyp=0; act=0; res=0; dec=0; tok=0; skp=0
[ -f "$STATE" ] && . "$STATE"

save() {
    echo "steps=$steps evals=$evals stall=$stall lowmem=$lowmem unl=$unl hyp=$hyp act=$act res=$res dec=$dec tok=$tok skp=$skp" > "$STATE"
}
# emit NAME_OF_COUNTER PREFIX LINES...: print the lines after the first $counter ones, and advance it.
emit() {
    local var=$1 prefix=$2; shift 2
    local count=${!var}
    while [ "$count" -lt "$#" ]; do
        count=$((count + 1))
        echo "$(date +%T) $prefix${!count}"
    done
    printf -v "$var" '%s' "$count"
    save
}

while true; do
    plain=$(sed 's/\x1b\[[0-9;]*m//g' "$LOG" 2>/dev/null)

    mapfile -t S < <(grep -oE "Start Loop [0-9]+, Step [0-9]+: [a-z_]+" <<< "$plain")
    emit steps "etapa: " "${S[@]}"

    mapfile -t A < <(grep -oE '"action": ?"(factor|model)"' <<< "$plain")
    emit act "acao escolhida: " "${A[@]}"

    mapfile -t H < <(grep -oE '"hypothesis": ?"[^"]{1,200}' <<< "$plain" | grep -v "The new hypothesis generated" | awk '!seen[$0]++')
    emit hyp "" "${H[@]}"

    mapfile -t E < <(grep -oE "Final decisions: \[[^]]*\] True count: [0-9]+" <<< "$plain")
    emit evals "coder: " "${E[@]}"

    mapfile -t R < <(grep -E "'IC': np\.float64|^annualized_return" <<< "$plain" | awk '
        /IC/ { s = $0; sub(/.*float64\(/, "", s); sub(/\).*/, "", s); ic = s; n = 0; next }
        { n++; if (n == 3 && ic != "") { printf "backtest: IC %.4f | excesso com custos %.2f%% a.a.\n", ic, $2 * 100; ic = "" } }' | uniq)
    emit res "" "${R[@]}"

    mapfile -t D < <(grep -oE '"Replace Best Result": ?"(yes|no)"' <<< "$plain")
    emit dec "analise: " "${D[@]}"

    mapfile -t K < <(grep -oE "Skip loop [0-9]+ due to .{0,160}" <<< "$plain")
    emit skp "ciclo pulado: " "${K[@]}"

    mapfile -t T < <(grep -oE "Token count: +[0-9]+" <<< "$plain" | awk '$3 > 5500 {print "prompt com " $3 " tokens (limite 6144)"}')
    emit tok "ALERTA: " "${T[@]}"

    mapfile -t U < <(grep "descarregado" "$PROG" 2>/dev/null)
    emit unl "watchdog: " "${U[@]}"

    last=$(grep "parado ha" "$PROG" 2>/dev/null | tail -n 1)
    idle=$(grep -oE "parado ha [0-9]+" <<< "$last" | grep -oE "[0-9]+$")
    free=$(grep -oE "livre [0-9]+" <<< "$last" | grep -oE "[0-9]+$")
    if [ -n "$idle" ]; then
        if [ "$idle" -ge 50 ] && [ "$stall" -lt 50 ]; then echo "$(date +%T) ALERTA: log parado ha $idle min (watchdog corta aos 60)"; stall=50; save
        elif [ "$idle" -ge 30 ] && [ "$stall" -lt 30 ]; then echo "$(date +%T) ALERTA: log parado ha $idle min"; stall=30; save
        elif [ "$idle" -lt 5 ] && [ "$stall" -gt 0 ]; then stall=0; save; fi
    fi
    if [ -n "$free" ]; then
        if [ "$free" -lt 1500 ] && [ "$lowmem" -eq 0 ]; then echo "$(date +%T) ALERTA: memoria livre $free MB"; lowmem=1; save
        elif [ "$free" -gt 2500 ] && [ "$lowmem" -eq 1 ]; then lowmem=0; save; fi
    fi

    if ! kill -0 "$PID" 2>/dev/null; then
        for _ in $(seq 1 24); do grep -q " FIM " "$PROG" && break; sleep 5; done
        echo "$(date +%T) processo terminou: $(grep " FIM " "$PROG" | tail -n 1)"
        exit 0
    fi
    sleep 30
done
