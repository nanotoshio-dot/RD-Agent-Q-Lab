#!/usr/bin/env bash
# Emits build milestones, a progress line every 10 minutes and a stall alert for build_us_v10.sh.
# State survives re-arming (build_us_v10_monitor.state).
cd "$HOME/rdagent-verificacao" || exit 1
LOG=build_us_v10.log
STATE=build_us_v10_monitor.state
T=$HOME/.qlib/qlib_data/us_data_2026_v10
seen=0
[ -f "$STATE" ] && . "$STATE"
last_report=$(date +%s)
last_change=$(date +%s)
last_sig=""
while true; do
    alive=1; pgrep -f "[b]uild_us_v10.sh" >/dev/null || alive=0
    text=$(tr '\r' '\n' < "$LOG")
    mapfile -t M < <(grep -E "^(Old data|Nasdaq|[0-9]+ symbols|Downloading|Warning|Plan:|normalized|Bars of|sp500: cut|nasdaq100: cut|Instruments|=== |BUILD)|Traceback|^[A-Za-z]*Error:" <<< "$text")
    while [ "$seen" -lt "${#M[@]}" ]; do
        echo "$(date +%T) ${M[$seen]:0:220}"
        seen=$((seen + 1))
        echo "seen=$seen" > "$STATE"
    done
    raw=$(du -sm "$T/_sources/yahoo_raw" 2>/dev/null | cut -f1)
    count=$(find "$T/_sources/yahoo_raw" -name '*.csv' 2>/dev/null | wc -l)
    sig="$(stat -c %s "$LOG") $(du -s "$T" 2>/dev/null | cut -f1)"
    now=$(date +%s)
    if [ "$sig" != "$last_sig" ]; then last_sig=$sig; last_change=$now; fi
    if [ $((now - last_change)) -ge 600 ]; then
        echo "$(date +%T) ALERTA: build sem progresso ha $(((now - last_change) / 60)) min"; last_change=$now
    fi
    if [ $((now - last_report)) -ge 600 ]; then
        bar=$(grep -oE "[0-9]+/672 \[[^]]*\]" <<< "$text" | tail -n 1)
        free=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
        echo "$(date +%T) andamento: ${bar:-sem barra de download} | brutos $count arquivos, ${raw:-0} MB | livre ${free} MB"
        last_report=$now
    fi
    if [ "$alive" -eq 0 ]; then echo "$(date +%T) build terminou: $(tail -n 1 "$LOG" | cut -c1-200)"; exit 0; fi
    sleep 30
done
