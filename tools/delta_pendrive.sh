#!/usr/bin/env bash
# delta_pendrive.sh  (versao 1)
# Guarda no pendrive SO o que mudou no Linux desde a ultima copia COMPLETA (a do rd_backup.ps1, o
# Ubuntu-22.04.tar.gz de ~20 GB), em vez de refazer tudo. A copia completa continua intacta: o "delta" e uma
# pasta nova ao lado dela, dentro de RD_backup.
#
#   so ver o que entraria (nao grava nada):  bash delta_pendrive.sh
#   gravar o delta no pendrive:              ATUALIZAR=1 bash delta_pendrive.sh
#
# Para restaurar: restaure a copia completa (como diz o LEIA-ME dela) e depois extraia o delta por cima:
#   tar xzf delta-linux.tar.gz -C ~
# O delta e CUMULATIVO: sempre conta desde a copia completa, entao basta a completa + o delta mais recente.
# Garantias: nunca apaga nem altera nada no pendrive nem na maquina; so cria uma pasta nova no pendrive.
# Fica de fora o que se recria sozinho e incha a copia: .venv, venv, __pycache__, node_modules, caches e o VS Code Server.
# O lado Windows (MetaTrader, tarefa agendada) nao entra aqui: use o rd_backup.ps1 quando quiser atualizar esse lado.
# Variaveis: PENDRIVE (padrao /mnt/e), BASE (pasta da copia completa; padrao a mais recente com COMPLETO.txt),
#            DESDE ('2026-11-26 23:20': comeca a contar daqui em vez da hora da copia completa), PASTA (padrao ~),
#            EXCLUIR (mais nomes de pasta a deixar de fora, separados por virgula)
set -u
export LC_ALL=C

say() { printf '%s\n' "$*"; }
die() { say "$*"; exit 1; }
human() { numfmt --to=iec --suffix=B "${1:-0}" 2>/dev/null || printf '%s bytes' "${1:-0}"; }

ATUALIZAR="${ATUALIZAR:-0}"
PENDRIVE="${PENDRIVE:-/mnt/e}"
PASTA="${PASTA:-$HOME}"
BASE="${BASE:-}"
[ -d "$PASTA" ] || die "Pasta nao encontrada: $PASTA"
TMP="$(mktemp -d)" || die "Nao consegui criar pasta temporaria."
trap 'rm -rf "$TMP"' EXIT

RB="$PENDRIVE/RD_backup"
if [ ! -d "$RB" ]; then
  say "Nao achei $RB. O pendrive esta ligado e visivel no WSL?"
  die "Se nao estiver:  sudo mkdir -p /mnt/e && sudo mount -t drvfs E: /mnt/e   (troque E pela letra dele). Nada foi feito."
fi
# base = a copia completa mais recente (pasta com COMPLETO.txt e linux/Ubuntu-22.04.tar.gz)
if [ -z "$BASE" ]; then
  while IFS= read -r d; do
    d="${d%/}"
    if [ -f "$d/COMPLETO.txt" ] && [ -f "$d/linux/Ubuntu-22.04.tar.gz" ]; then BASE="$d"; break; fi
  done < <(ls -1d "$RB"/*/ 2>/dev/null | sort -r)
fi
{ [ -n "$BASE" ] && [ -d "$BASE" ]; } || die "Nao achei em $RB uma copia completa (pasta com COMPLETO.txt e linux/Ubuntu-22.04.tar.gz). Nada foi feito."

# a partir de quando contar: a hora do arquivo mais antigo da copia completa (parte linux), menos 5 minutos de folga
if [ -n "${DESDE:-}" ]; then
  REF="$(date -d "$DESDE" +%s 2>/dev/null)" || die "DESDE invalido. Exemplo:  DESDE='2026-11-26 23:20'. Nada foi feito."
else
  REF="$(stat -c %Y "$BASE"/linux/* 2>/dev/null | sort -n | head -1)"
  case "$REF" in ""|*[!0-9]*) die "Nao consegui ler a data da copia completa em $BASE/linux. Use DESDE='AAAA-MM-DD HH:MM'. Nada foi feito." ;; esac
  REF=$(( REF - 300 ))
fi

PRUNE=(-name .venv -o -name venv -o -name __pycache__ -o -name node_modules -o -name .cache -o -name .npm -o -name .mypy_cache -o -name .ruff_cache -o -name .pytest_cache -o -name .vscode-server -o -path '*/.local/share/claude')
if [ -n "${EXCLUIR:-}" ]; then
  while IFS= read -r t || [ -n "$t" ]; do
    t="$(printf '%s' "$t" | tr -d '\r' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    [ -z "$t" ] && continue
    case "$t" in .|..) die "EXCLUIR: '$t' nao e um nome valido. Nada foi feito." ;; esac
    [[ "$t" =~ ^[A-Za-z0-9._\ -]+$ ]] || die "EXCLUIR so aceita nomes de pasta (letras, numeros, ponto, hifen, sublinhado), separados por virgula. Nada foi feito."
    PRUNE+=(-o -name "$t")
  done < <(printf '%s' "$EXCLUIR" | tr ',' '\n')
fi

say "== Delta do Linux desde a copia completa =="
say "Copia completa: $BASE"
say "Contando o que e novo ou mudou desde: $(date -d "@$REF" '+%Y-%m-%d %H:%M') (hora do Linux, com 5 min de folga)"
[ "$ATUALIZAR" = 1 ] && say "(MODO GRAVAR: cria uma pasta nova no pendrive; nada existente e alterado ou apagado)" || say "(so olhando: nada sera gravado)"
say "Procurando em $PASTA (isso leva uns segundos)..."
find "$PASTA" \( "${PRUNE[@]}" \) -prune -o -type f \( -newermt "@$REF" -o -newerct "@$REF" \) -fprintf "$TMP/sizes" '%s %P\n' -fprintf "$TMP/paths0" '%P\0' 2> "$TMP/finderr"
: >> "$TMP/sizes"; : >> "$TMP/paths0"
n="$(wc -l < "$TMP/sizes")"; total="$(awk '{s+=$1} END{print s+0}' "$TMP/sizes")"
say ""
say "Mudaram ou sao novos: $n arquivo(s), $(human "$total") (antes de compactar)"
if [ "$n" -gt 0 ]; then
  say "Onde estao (as pastas que mais pesam):"
  awk '{sz=$1; $1=""; sub(/^ /,""); m=split($0,a,"/"); k=a[1]; if(m>2) k=k"/"a[2]; if(m>3) k=k"/"a[3]; s[k]+=sz; c[k]++} END{for(k in s) printf "%d %d %s\n", s[k], c[k], k}' "$TMP/sizes" | sort -rn | head -12 | while read -r sz c k; do printf '   %9s  %6s arquivo(s)  %s\n' "$(human "$sz")" "$c" "$k"; done
  say "Os maiores arquivos:"
  sort -rn "$TMP/sizes" | head -6 | while read -r sz p; do printf '   %9s  %s\n' "$(human "$sz")" "$p"; done
fi
if [ -s "$TMP/finderr" ]; then say "(avisos ao procurar: $(wc -l < "$TMP/finderr") linha(s), em geral arquivos sem permissao)"; fi

if [ "$ATUALIZAR" != 1 ]; then
  say ""
  if [ "$n" -gt 0 ]; then say "Para gravar so isso no pendrive:  ATUALIZAR=1 bash $0"; else say "Nada mudou desde a copia completa."; fi
  say "Se algo grande e inutil aparecer na lista, deixe de fora:  EXCLUIR='nome1,nome2' bash $0"
  exit 0
fi
[ "$n" -gt 0 ] || { say "Nada mudou desde a copia completa. Nada a gravar."; exit 0; }

# espaco livre (o delta compactado fica menor que o total acima; exigir o total e conservador)
livre="$(df -Pk "$PENDRIVE" 2>/dev/null | awk 'NR==2{print $4*1024}')"
if [ -n "${livre:-}" ] && [ "$livre" -lt $(( total + 104857600 )) ]; then
  die "Falta espaco no pendrive (livre: $(human "$livre"); o delta pode chegar a $(human "$total")). Nada foi gravado."
fi
DEST="$RB/$(date +%F_%H%M)_delta"; k=1; while [ -e "$DEST" ]; do k=$(( k + 1 )); DEST="$RB/$(date +%F_%H%M)_delta_$k"; done
mkdir "$DEST" || die "Nao consegui criar $DEST no pendrive. Nada foi gravado."
say ""
say "Compactando $n arquivo(s) para $DEST ... (alguns minutos; nao retire o pendrive)"
t0="$(date +%s)"
tar -C "$PASTA" --null -T "$TMP/paths0" -czf "$DEST/delta-linux.tar.gz" 2> "$TMP/tarerr"; rc=$?
if [ "$rc" -ge 2 ]; then
  say "O tar falhou (codigo $rc):"; tail -5 "$TMP/tarerr" | sed 's/^/   /'
  die "A pasta $DEST ficou SEM o arquivo COMPLETO.txt: considere-a incompleta e apague-a depois. Nada mais foi alterado."
fi
[ "$rc" -eq 1 ] && say "(aviso: alguns arquivos mudaram enquanto eram lidos, normal com o ciclo rodando)"
say "Conferindo (lendo o arquivo de volta)..."
if ! gzip -t "$DEST/delta-linux.tar.gz" 2>/dev/null || ! tar -tzf "$DEST/delta-linux.tar.gz" > "$DEST/lista_delta.txt" 2>/dev/null; then
  die "A conferencia FALHOU: o arquivo do delta nao pode ser lido de volta. A pasta $DEST ficou sem COMPLETO.txt (incompleta)."
fi
nl="$(wc -l < "$DEST/lista_delta.txt")"
if [ "$nl" -lt $(( n * 99 / 100 )) ]; then
  die "A conferencia FALHOU: o arquivo tem $nl itens e eram esperados cerca de $n. A pasta $DEST ficou sem COMPLETO.txt (incompleta)."
fi
( cd "$DEST" && sha256sum delta-linux.tar.gz > SHA256.txt )
printf 'Delta do Linux: guarda SO o que mudou desde a copia completa abaixo.\nCopia completa (base): %s\nCriado em: %s\nPasta de origem: %s\nPara restaurar: restaure a copia completa (LEIA-ME dela) e depois extraia este delta por cima:\n   tar xzf delta-linux.tar.gz -C ~\nATENCAO: contem dados sensiveis (.env, chaves, login do Claude Code). Guarde o pendrive em lugar seguro.\nO lado Windows (MetaTrader, tarefa agendada) NAO esta aqui: veja a copia completa e o rd_backup.ps1.\n' "$(basename "$BASE")" "$(date '+%F %H:%M')" "$PASTA" > "$DEST/LEIA-ME.txt"
printf 'Delta terminado em %s; o arquivo foi lido de volta e conferido (%s itens).\n' "$(date '+%F %H:%M')" "$nl" > "$DEST/COMPLETO.txt"
say ""
say "PRONTO em $(( $(date +%s) - t0 ))s: $nl itens, $(human "$(stat -c %s "$DEST/delta-linux.tar.gz")") no pendrive."
say "Pasta: $DEST"
say "A copia completa nao foi tocada. O delta contem segredos: guarde o pendrive em lugar seguro."
