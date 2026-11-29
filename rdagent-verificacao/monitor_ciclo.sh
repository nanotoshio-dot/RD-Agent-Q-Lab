#!/usr/bin/env bash
# Prints one line per new event of the China cycle. State survives re-arming the monitor.
V=$HOME/rdagent-verificacao
LOG=$V/ciclo_china.log
PROG=$V/ciclo_progress.log
STATE=$V/monitor_ciclo.state
TASKS=$V/monitor_ciclo.tasks
PID=$(cat "$V/ciclo_china.pid")
steps=0; evals=0; stall=0; lowmem=0; unl=0
[ -f "$STATE" ] && . "$STATE"
touch "$TASKS"

save() { echo "steps=$steps evals=$evals stall=$stall lowmem=$lowmem unl=$unl" > "$STATE"; }

while true; do
    plain=$(sed 's/\x1b\[[0-9;]*m//g' "$LOG" 2>/dev/null)

    mapfile -t S < <(grep -oE "Start Loop [0-9]+, Step [0-9]+: [a-z_]+" <<< "$plain")
    while [ "$steps" -lt "${#S[@]}" ]; do echo "$(date +%T) etapa: ${S[$steps]}"; steps=$((steps + 1)); save; done

    mapfile -t E < <(grep -oE "Final decisions: \[[^]]*\] True count: [0-9]+" <<< "$plain")
    while [ "$evals" -lt "${#E[@]}" ]; do evals=$((evals + 1)); echo "$(date +%T) coder rodada $evals: ${E[$((evals - 1))]}"; save; done

    grep -oE "(Factor|Model)\[[^]]+\]" <<< "$plain" | sort -u > "$TASKS.now"
    comm -13 "$TASKS" "$TASKS.now" | sed "s/^/$(date +%T) tarefa nova: /"
    mv "$TASKS.now" "$TASKS"

    mapfile -t U < <(grep "descarregado" "$PROG" 2>/dev/null)
    while [ "$unl" -lt "${#U[@]}" ]; do echo "$(date +%T) watchdog: ${U[$unl]}"; unl=$((unl + 1)); save; done

    last=$(grep "parado ha" "$PROG" 2>/dev/null | tail -n 1)
    idle=$(grep -oE "parado ha [0-9]+" <<< "$last" | grep -oE "[0-9]+$")
    free=$(grep -oE "livre [0-9]+" <<< "$last" | grep -oE "[0-9]+$")
    if [ -n "$idle" ]; then
        if [ "$idle" -ge 30 ] && [ "$stall" -lt 30 ]; then echo "$(date +%T) ALERTA: log parado ha $idle min"; stall=30; save
        elif [ "$idle" -ge 50 ] && [ "$stall" -lt 50 ]; then echo "$(date +%T) ALERTA: log parado ha $idle min (watchdog corta aos 60)"; stall=50; save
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
