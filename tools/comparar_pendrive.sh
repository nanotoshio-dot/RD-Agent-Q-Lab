#!/usr/bin/env bash
# comparar_pendrive.sh  (versao 1)
# Compara o backup que esta no PENDRIVE com as pastas da maquina e, se voce pedir, atualiza o pendrive
# copiando SOMENTE o que e novo ou mudou. Nao precisa copiar tudo de novo.
#
#   so comparar (nao copia nem apaga nada):  bash comparar_pendrive.sh
#   atualizar o pendrive (so o que mudou):   ATUALIZAR=1 bash comparar_pendrive.sh
#
# Garantias: nunca apaga nada no pendrive (o que foi removido na maquina continua guardado la),
# nunca altera nada na maquina e nao copia o que se recria sozinho e causa a demora
# (.venv, venv, __pycache__, node_modules e caches).
# Variaveis: PENDRIVE  pasta do pendrive que CONTEM as copias (ex.: /mnt/e/backup); se faltar, procuro sozinho
#            RAIZES    onde procurar o pendrive (padrao /mnt/[d-z])
#            PASTAS    pastas da maquina separadas por : (padrao ~/Projetos/RD-Agent-Q-Lab:~/rdagent-verificacao)
set -u
export LC_ALL=C

say() { printf '%s\n' "$*"; }
die() { say "$*"; exit 1; }
command -v rsync >/dev/null 2>&1 || die "Falta o rsync. Instale com:  sudo apt-get install -y rsync   (nada foi feito)"

ATUALIZAR="${ATUALIZAR:-0}"
PASTAS="${PASTAS:-$HOME/Projetos/RD-Agent-Q-Lab:$HOME/rdagent-verificacao}"
RAIZES="${RAIZES:-/mnt/[d-z]}"
PENDRIVE="${PENDRIVE:-}"
EXCL=(--exclude=.venv --exclude=venv --exclude=__pycache__ '--exclude=*.pyc' --exclude=node_modules --exclude=.mypy_cache --exclude=.ruff_cache --exclude=.pytest_cache)
OPTS=(-rtO --modify-window=2)   # -t guarda as datas (as proximas comparacoes ficam rapidas); sem permissoes/donos (pendrive nao tem)
TMP="$(mktemp -d)" || die "Nao consegui criar pasta temporaria."
trap 'rm -rf "$TMP"' EXIT

human() { numfmt --to=iec --suffix=B "${1:-0}" 2>/dev/null || printf '%s bytes' "${1:-0}"; }

[ "$ATUALIZAR" = 1 ] && say "(MODO ATUALIZAR: copia so o que e novo ou mudou; nunca apaga nada no pendrive)" || say "(so comparando: nada sera copiado nem apagado)"
IFS=':' read -r -a pastas <<< "$PASTAS"
PENDENTE=0; ACHOU=0
for src in "${pastas[@]}"; do
  [ -n "$src" ] || continue
  name="$(basename "$src")"
  say ""; say "== $name =="
  [ -d "$src" ] || { say "   (nao existe na maquina: $src)"; continue; }
  dst=""
  if [ -n "$PENDRIVE" ]; then
    [ -d "$PENDRIVE/$name" ] && dst="$PENDRIVE/$name"
  else
    found=()
    # shellcheck disable=SC2086
    while IFS= read -r p; do [ -n "$p" ] && found+=("$p"); done < <(find $RAIZES -maxdepth 4 -type d -name "$name" 2>/dev/null)
    if [ "${#found[@]}" -eq 1 ]; then dst="${found[0]}"
    elif [ "${#found[@]}" -gt 1 ]; then
      say "   achei mais de uma copia no pendrive:"; printf '      %s\n' "${found[@]}"
      say "   Diga em qual pasta estao as copias:  PENDRIVE=/mnt/e/pasta bash $0"; continue
    fi
  fi
  if [ -z "$dst" ]; then
    say "   nao achei uma pasta '$name' no pendrive (procurei em: $RAIZES)."
    say "   Se o pendrive nao aparece no WSL:  sudo mkdir -p /mnt/e && sudo mount -t drvfs E: /mnt/e   (troque E pela letra dele)"
    say "   Se o backup for um arquivo .zip ou .tar, nao da para atualizar so o que mudou: ai e preciso gerar outro."
    continue
  fi
  ACHOU=$(( ACHOU + 1 ))
  say "   pendrive: $dst"
  say "   comparando (so olha, nao copia)..."
  rsync "${OPTS[@]}" -n --delete --itemize-changes --stats "${EXCL[@]}" -- "$src/" "$dst/" > "$TMP/out" 2> "$TMP/err"; rc=$?
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 24 ]; then say "   o rsync reclamou (codigo $rc):"; tail -4 "$TMP/err" | sed 's/^/      /'; fi
  novos="$(grep -c '^>f+++++++++' "$TMP/out")"
  alter="$(grep -c '^>f[^+]' "$TMP/out")"
  so_pen="$(grep '^\*deleting ' "$TMP/out" | grep -vc '/$')"
  reg="$(sed -n 's/^Number of files: [0-9,]* (reg: \([0-9,]*\).*/\1/p' "$TMP/out" | tr -d ',')"
  bytes="$(sed -n 's/^Total transferred file size: \([0-9,]*\) bytes.*/\1/p' "$TMP/out" | tr -d ',')"
  say "   novos (so na maquina, ainda nao estao no pendrive): $novos"
  say "   alterados desde o backup: $alter"
  say "   so no pendrive (apagados ou renomeados na maquina; ficam guardados la): $so_pen"
  say "   a copiar para deixar em dia: $(human "${bytes:-0}")"
  [ "$novos" -gt 0 ] && { say "   exemplos de novos:"; grep '^>f+++++++++' "$TMP/out" | head -8 | sed 's/^>f+++++++++ /      /'; }
  [ "$alter" -gt 0 ] && { say "   exemplos de alterados:"; grep '^>f[^+]' "$TMP/out" | head -8 | sed 's/^>f[^ ]* /      /'; }
  if [ "$alter" -gt 50 ] && [ -n "${reg:-}" ] && [ $(( alter * 10 )) -gt $(( reg * 8 )) ]; then
    say "   OBS: quase tudo aparece como alterado: a copia do pendrive nao guardou as datas dos arquivos."
    say "        A primeira atualizacao vai recopiar tudo; depois dela as proximas sao rapidas."
  fi
  [ $(( novos + alter )) -gt 0 ] && PENDENTE=$(( PENDENTE + 1 ))
  if [ "$ATUALIZAR" = 1 ]; then
    if [ $(( novos + alter )) -eq 0 ]; then say "   ja esta em dia."; continue; fi
    say "   atualizando (so o que mudou)..."
    rsync "${OPTS[@]}" --info=progress2 "${EXCL[@]}" -- "$src/" "$dst/" 2> "$TMP/err2"; rc=$?
    say ""
    if [ "$rc" -eq 0 ] || [ "$rc" -eq 24 ]; then say "   PRONTO: $name atualizado no pendrive."
    else say "   ATENCAO: o rsync terminou com erro (codigo $rc); o que ele nao conseguiu copiar:"; tail -6 "$TMP/err2" | sed 's/^/      /'; fi
  fi
done

say ""
if [ "$ACHOU" -eq 0 ]; then say "Nao achei o backup no pendrive; nada foi comparado."; exit 1; fi
if [ "$ATUALIZAR" != 1 ]; then
  if [ "$PENDENTE" -gt 0 ]; then say "Para deixar o pendrive em dia, copiando so o que mudou:  ATUALIZAR=1 bash $0"; else say "O pendrive esta em dia com a maquina (fora o que fica de fora de proposito)."; fi
fi
