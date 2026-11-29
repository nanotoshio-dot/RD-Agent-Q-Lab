#!/usr/bin/env bash
# Item 1: lint wheels via resumable curl + sha256 check, then offline pip install.
# Item 2: shallow clone of microsoft/qlib with retries.
set -u
PROJECT=/home/reina/Projetos/RD-Agent-Q-Lab
WHEELS=/tmp/mm_verify/lint_wheels
PROGRESS=/tmp/mm_verify/small_progress.log
mkdir -p "$WHEELS"
echo "$(date +%T) inicio" > "$PROGRESS"

"$PROJECT/.venv/bin/python" -I -c "
import json
p = json.load(open('/tmp/mm_verify/lint_plan.json'))
for i in p['install']:
    d = i['download_info']; a = d.get('archive_info', {})
    h = (a.get('hashes') or {}).get('sha256') or a.get('hash', '').replace('sha256=', '')
    print(d['url'], h)
" > /tmp/mm_verify/lint_urls.txt

fail=0
while read -r url sha; do
    name=$(basename "${url%%#*}")
    name=$(printf '%b' "${name//%/\\x}")
    file="$WHEELS/$name"
    ok=0
    for attempt in $(seq 1 30); do
        if [ -f "$file" ] && echo "$sha  $file" | sha256sum -c --quiet - 2>/dev/null; then ok=1; break; fi
        curl -sS -L --fail -C - --speed-limit 1024 --speed-time 60 --connect-timeout 30 -o "$file" "$url" || true
        if [ -f "$file" ] && echo "$sha  $file" | sha256sum -c --quiet - 2>/dev/null; then ok=1; break; fi
        # A corrupt finished file cannot be resumed; start that one over.
        size_now=$(stat -c %s "$file" 2>/dev/null || echo 0)
        echo "$(date +%T) $name tentativa $attempt: $size_now bytes, retomando" >> "$PROGRESS"
        [ "$attempt" -ge 3 ] && [ "$size_now" -gt 0 ] && curl -sIL -m 20 "$url" | grep -qi "content-length: $size_now" && rm -f "$file"
        sleep 5
    done
    if [ $ok -eq 1 ]; then echo "$(date +%T) ok $name" >> "$PROGRESS"; else echo "$(date +%T) FALHOU $name" >> "$PROGRESS"; fail=1; fi
done < /tmp/mm_verify/lint_urls.txt

if [ $fail -eq 0 ]; then
    cd "$PROJECT" && .venv/bin/python -m pip install --quiet --no-index --find-links "$WHEELS" \
        -r requirements/lint.txt -c constraints/3.10.txt > /tmp/mm_verify/lint_install.log 2>&1
    echo "item1 pip rc=$?"
    for t in ruff mypy isort black toml-sort; do printf '%s: ' "$t"; "$PROJECT/.venv/bin/$t" --version 2>&1 | head -n 1; done
else
    echo "item1 FALHOU no download (ver $PROGRESS)"
fi
echo "$(date +%T) item 1 concluido" >> "$PROGRESS"

DEST="$HOME/qlib-src"
if [ -e "$DEST" ]; then
    echo "item2: $DEST ja existe, nada feito"
else
    for attempt in $(seq 1 10); do
        if git -c http.lowSpeedLimit=1024 -c http.lowSpeedTime=60 clone --quiet --depth 1 \
            https://github.com/microsoft/qlib.git "$DEST.partial" 2>> /tmp/mm_verify/qlib_clone.log; then
            mv "$DEST.partial" "$DEST"; break
        fi
        echo "$(date +%T) clone tentativa $attempt falhou, repetindo" >> "$PROGRESS"
        rm -rf -- "$DEST.partial"; sleep 10
    done
    if [ -d "$DEST/scripts/data_collector" ]; then
        echo "item2 ok: $(du -sh "$DEST" | cut -f1), commit $(git -C "$DEST" log -1 --format='%h %cs')"
        ls "$DEST/scripts/data_collector" | tr '\n' ' '; echo
    else
        echo "item2 FALHOU (ver /tmp/mm_verify/qlib_clone.log)"
    fi
fi
echo "$(date +%T) fim" >> "$PROGRESS"
