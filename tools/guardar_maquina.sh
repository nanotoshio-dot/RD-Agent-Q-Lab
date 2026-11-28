#!/usr/bin/env bash
# guardar_maquina.sh
# Guarda no GitHub (neste mesmo repositorio) o que esta na maquina e ainda falta no git.
#  - So envia em "fast-forward": nunca usa --force e nunca apaga nada.
#  - Pula e avisa tudo o que parecer segredo, numero de conta ou termo privado seu
#    (o repositorio e PUBLICO). Nao imprime o valor achado, so a categoria e a quantidade.
#  - Nao altera nenhum arquivo seu.
# O que ele guarda:
#   1) arquivos alterados/novos da pasta do projeto  -> commit na branch atual (development)
#   2) branches locais e stashes que nao existem no GitHub -> branches de backup
#   3) pastas de fora do projeto (EXTRAS, padrao ~/rdagent-verificacao) -> branch propria
#      "maquina-arquivos" (historico separado, sem workflows: nao dispara CI nem lint)
# Uso:    PRIVATE_RE='termo1|termo2' bash guardar_maquina.sh
#         SIMULAR=1 PRIVATE_RE='...' bash guardar_maquina.sh     (so mostra o que faria)
# Variaveis: REPO, BRANCH, REMOTE, EXTRAS (pastas separadas por :), EXTRAS_BRANCH, MAX_KB,
#            MAX_TOTAL_KB, LIBERAR (caminhos separados por virgula que VOCE ja olhou e quer enviar)
set -u

REPO="${REPO:-$HOME/Projetos/RD-Agent-Q-Lab}"
BRANCH="${BRANCH:-development}"
REMOTE="${REMOTE:-origin}"
SIMULAR="${SIMULAR:-0}"
MAX_KB="${MAX_KB:-400}"
MAX_TOTAL_KB="${MAX_TOTAL_KB:-20480}"
EXTRAS="${EXTRAS-$HOME/rdagent-verificacao}"
EXTRAS_BRANCH="${EXTRAS_BRANCH:-maquina-arquivos}"
LIBERAR="${LIBERAR:-}"

SECRET_RE="sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|BEGIN [A-Z ]*PRIVATE KEY|eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}|bearer[[:space:]]+[A-Za-z0-9._~+/=-]{20,}|(api[_-]?key|secret|passw(or)?d|pwd|senha|chave|segredo|token)[\"']?[[:space:]]*[:=][[:space:]]*[\"']?[A-Za-z0-9_./+=-]{8,}"
# Termos privados (corretora, outros projetos) NAO ficam neste script, que e publico.
# Defina PRIVATE_RE='termo1|termo2' ou grave uma linha em ~/.rd_termos_privados (termos separados por |).
if [ -z "${PRIVATE_RE:-}" ] && [ -f "$HOME/.rd_termos_privados" ]; then PRIVATE_RE="$(head -n1 "$HOME/.rd_termos_privados")"; fi
PRIVATE_RE="${PRIVATE_RE:-}"
if [ -z "$PRIVATE_RE" ] && [ "${SEM_LISTA:-0}" != 1 ]; then
  echo "Falta a lista de termos privados (nomes de corretora e de outros projetos seus)."
  echo "Sem ela eu nao sei o que nao pode ficar num repositorio publico. Nada foi feito."
  echo "Rode assim:  PRIVATE_RE='termo1|termo2' bash $0"
  echo "ou grave uma linha em ~/.rd_termos_privados. (Para ignorar: SEM_LISTA=1)"
  exit 1
fi
ACCOUNT_RE="(^|[^0-9.])[0-9]{7,12}([^0-9]|$)"
OK_EXT="py|sh|md|ps1|txt|rst|yaml|yml|toml|cfg|ini|mq5|mqh|json"

SAFE=()        # arquivos do projeto aprovados (nomes relativos ao repositorio)
EX_SRC=()      # arquivos de fora aprovados: origem
EX_DEST=()     # arquivos de fora aprovados: nome na branch de arquivos
SKIPPED=()     # o que ficou de fora, com o motivo
PUSHED=()      # o que foi enviado
TOTAL_KB=0

say() { printf '%s\n' "$*"; }

# Le na entrada padrao o texto que seria publicado; devolve 1 se achar algo sensivel.
scan_text() {
  local label="$1" tmp bad=0 n
  tmp="$(mktemp)"; cat > "$tmp"
  n=$(grep -c -i -E -e "$SECRET_RE" "$tmp");  if [ "${n:-0}" -gt 0 ]; then say "      ! $label: possivel segredo ou chave em $n linha(s)"; bad=1; fi
  if [ -n "$PRIVATE_RE" ]; then n=$(grep -c -i -E -e "$PRIVATE_RE" "$tmp"); if [ "${n:-0}" -gt 0 ]; then say "      ! $label: termo privado (corretora/outro projeto) em $n linha(s)"; bad=1; fi; fi
  n=$(grep -c -i -E -e "$ACCOUNT_RE" "$tmp"); if [ "${n:-0}" -gt 0 ]; then say "      ! $label: numero longo (talvez conta) em $n linha(s)"; bad=1; fi
  rm -f "$tmp"
  return "$bad"
}

# Linhas adicionadas (sem o cabecalho) de uma saida de git diff/log -p.
added_lines() { grep '^+' | grep -v '^+++'; }

is_liberado() { case ",$LIBERAR," in *",$1,"*) return 0 ;; esac; return 1; }

# Decide se um arquivo pode ir ao git.  $1 = caminho no disco, $2 = nome no repositorio, $3 = novo | alterado
approve_file() {
  local src="$1" name="$2" kind="$3" base ext kb
  base="$(basename "$src")"
  case "$(printf '%s' "$base" | tr 'A-Z' 'a-z')" in
    .env|.env.*|*.bak|*.bak.*|*.backup|*.backup-*|*.orig|*.rej|*.log|*.pkl|*.h5|*.parquet|*.csv|*.ex5|*.zip|*.tar|*.gz|*.7z|*.db|*.sqlite|id_rsa*|*.pem|*.key|*.pfx)
      SKIPPED+=("$name  (tipo de arquivo que nao vai para o git)"); return 1 ;;
  esac
  [ -f "$src" ] && [ ! -L "$src" ] || return 1
  ext="$(printf '%s' "${base##*.}" | tr 'A-Z' 'a-z')"
  if ! [[ "$ext" =~ ^($OK_EXT)$ ]]; then SKIPPED+=("$name  (extensao nao prevista: .$ext)"); return 1; fi
  kb=$(( $(wc -c < "$src") / 1024 ))
  if [ "$kb" -gt "$MAX_KB" ]; then SKIPPED+=("$name  (grande demais: ${kb} KB)"); return 1; fi
  if is_liberado "$name"; then say "      liberado por voce: $name"; return 0; fi
  if ! printf '%s\n' "$name" | scan_text "nome do arquivo"; then SKIPPED+=("$name  (o proprio nome tem termo privado ou numero longo)"); return 1; fi
  if { if [ "$kind" = novo ]; then cat -- "$src"; else git diff HEAD -U0 -- "$src" | added_lines; fi; } | scan_text "$name"; then
    return 0
  fi
  SKIPPED+=("$name  (parece conter algo sensivel, veja acima)"); return 1
}

push_ref() {   # $1 = origem (ref ou commit), $2 = nome da branch no GitHub
  if [ "$SIMULAR" = 1 ]; then say "   [simulacao] git push $REMOTE $1:refs/heads/$2"; PUSHED+=("$2 (simulacao)"); return 0; fi
  if git push -q "$REMOTE" "$1:refs/heads/$2" 2>&1; then PUSHED+=("$2"); return 0; fi
  SKIPPED+=("$2  (o push foi recusado pelo GitHub, veja a mensagem acima)"); return 1
}

cd "$REPO" 2>/dev/null || { say "Pasta nao encontrada: $REPO"; exit 1; }
git rev-parse --git-dir >/dev/null 2>&1 || { say "Isto nao e um repositorio git: $REPO"; exit 1; }

url="$(git config --get "remote.$REMOTE.url" 2>/dev/null)"
case "$(printf '%s' "$url" | tr 'A-Z' 'a-z')" in
  *nanotoshio-dot/rd-agent-q-lab*) ;;
  *) say "Remoto inesperado ($url). Por seguranca, nao vou enviar nada."; exit 1 ;;
esac
cur="$(git rev-parse --abbrev-ref HEAD)"
if [ "$cur" != "$BRANCH" ]; then say "Voce esta na branch '$cur' e nao em '$BRANCH'. Troque de branch (git switch $BRANCH) ou use BRANCH=$cur. Nada foi feito."; exit 1; fi
if [ -n "$(git diff --name-only --diff-filter=U)" ]; then say "Ha conflito de merge pendente. Resolva antes. Nada foi feito."; exit 1; fi
git fetch -q "$REMOTE" || { say "Nao consegui falar com o GitHub (git fetch falhou). Nada foi feito."; exit 1; }

say "== Guardar a maquina no git =="
[ -z "$PRIVATE_RE" ] && say "AVISO: sem lista de termos privados; so confiro segredos e numeros longos."
say "Pasta: $REPO | branch: $BRANCH | remoto: $REMOTE"
[ "$SIMULAR" = 1 ] && say "(MODO SIMULACAO: nada sera alterado)"
say ""
say "1) Arquivos que mudaram ou sao novos na pasta do projeto"

while IFS= read -r -d '' f; do [ -n "$f" ] && { approve_file "$f" "$f" alterado && SAFE+=("$f"); }; done < <(git diff HEAD --name-only -z)
while IFS= read -r -d '' f; do [ -n "$f" ] && { approve_file "$f" "$f" novo && SAFE+=("$f"); }; done < <(git ls-files --others --exclude-standard -z)
say "   aprovados: ${#SAFE[@]}"
for f in "${SAFE[@]}"; do say "   + $f"; done

if [ "${#SAFE[@]}" -gt 0 ]; then
  if [ "$SIMULAR" = 1 ]; then
    say "   [simulacao] git add e git commit dos ${#SAFE[@]} arquivo(s)"
  else
    msgfile="$(mktemp)"
    {
      echo "chore: save local work that was missing from git"
      echo
      echo "Files that existed only on the local machine:"
      for f in "${SAFE[@]}"; do echo "- $f"; done
      echo
      echo "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
      echo "Claude-Session: https://claude.ai/code/session_01VPcNP9YxPfMSPZ1hq2VjMH"
    } > "$msgfile"
    if git add -- "${SAFE[@]}" && git commit -q -F "$msgfile" -- "${SAFE[@]}"; then say "   commit feito: $(git log -1 --format='%h %s')"; else say "   ! o commit falhou; nada foi enviado"; rm -f "$msgfile"; exit 1; fi
    rm -f "$msgfile"
  fi
fi

say ""
say "2) Enviar a branch $BRANCH para o GitHub (sem --force)"
if git rev-parse -q --verify "refs/remotes/$REMOTE/$BRANCH" >/dev/null; then
  base="refs/remotes/$REMOTE/$BRANCH"
  if git merge-base --is-ancestor "$base" HEAD; then
    ahead=$(git rev-list --count "$base"..HEAD)
    if [ "$ahead" -eq 0 ]; then say "   o GitHub ja esta igual a esta branch"; else
      if git log -p --format= -U0 "$base"..HEAD | added_lines | scan_text "commits locais ainda nao enviados"; then
        say "   $ahead commit(s) a enviar"; push_ref HEAD "$BRANCH"
      else
        SKIPPED+=("commits locais de $BRANCH  (conteudo sensivel nos commits; NAO enviados)")
      fi
    fi
  else
    alt="maquina-$(date +%Y%m%d-%H%M)"
    say "   O GitHub tem commits em $BRANCH que esta maquina nao tem. NAO vou forcar."
    say "   Guardando a maquina numa branch separada: $alt"
    if git log -p --format= -U0 "$base"..HEAD | added_lines | scan_text "commits locais"; then push_ref HEAD "$alt"; else SKIPPED+=("commits locais  (conteudo sensivel; NAO enviados)"); fi
  fi
else
  say "   $BRANCH ainda nao existe no GitHub"; push_ref HEAD "$BRANCH"
fi

say ""
say "3) Branches locais que nao existem no GitHub"
remote_heads="$(git ls-remote --heads "$REMOTE" | awk '{print $2}' | sed 's#^refs/heads/##')"
found=0
while IFS= read -r b; do
  [ -z "$b" ] && continue; [ "$b" = "$BRANCH" ] && continue
  printf '%s\n' "$remote_heads" | grep -qxF -- "$b" && continue
  found=1; say "   - $b"
  if git log -p --format= -U0 "refs/remotes/$REMOTE/$BRANCH..$b" | added_lines | scan_text "branch $b"; then push_ref "refs/heads/$b" "$b"; else SKIPPED+=("branch $b  (conteudo sensivel no historico dela; NAO enviada)"); fi
done < <(git for-each-ref --format='%(refname:short)' refs/heads)
[ "$found" = 0 ] && say "   nenhuma"

say ""
say "4) Stashes (rascunhos guardados com git stash)"
found=0
while IFS='|' read -r sha ref msg; do
  [ -z "$sha" ] && continue; found=1; say "   - $ref  $msg"
  if git rev-parse -q --verify "$sha^3" >/dev/null; then SKIPPED+=("$ref  (stash com arquivos nao rastreados: nao envio sem voce ver)"); continue; fi
  slug="$(printf '%s' "$msg" | sed -E 's/^(WIP on|On) [^:]+: //; s/^[0-9a-f]{7,} //' | tr 'A-Z' 'a-z' | sed 's/[^a-z0-9]\{1,\}/-/g; s/^-//; s/-$//' | cut -c1-40)"
  [ -n "$slug" ] || slug="sem-nome"
  name="backup/stash-${slug}-${sha:0:7}"
  if printf '%s\n' "$remote_heads" | grep -qxF -- "$name"; then say "      ja esta no GitHub: $name"; continue; fi
  if { git diff -U0 "$sha^1" "$sha" | added_lines; git diff -U0 "$sha^1" "$sha^2" | added_lines; } | scan_text "$ref"; then
    if [ "$SIMULAR" = 1 ]; then say "   [simulacao] branch $name -> GitHub"; PUSHED+=("$name (simulacao)"); else
      { git rev-parse -q --verify "refs/heads/$name" >/dev/null || git branch "$name" "$sha" >/dev/null 2>&1; } && push_ref "refs/heads/$name" "$name"
    fi
  else
    SKIPPED+=("$ref  (conteudo sensivel; NAO enviado)")
  fi
done < <(git stash list --format='%H|%gd|%gs')
[ "$found" = 0 ] && say "   nenhum"

say ""
say "5) Pastas de fora do projeto -> branch $EXTRAS_BRANCH (historico proprio, sem CI)"
if [ -z "$EXTRAS" ]; then say "   nenhuma configurada"; else
  IFS=':' read -r -a extra_dirs <<< "$EXTRAS"
  for d in "${extra_dirs[@]}"; do
    [ -n "$d" ] || continue
    if [ ! -d "$d" ]; then say "   (nao existe: $d)"; continue; fi
    d="$(cd "$d" && pwd -P)"; name="$(basename "$d")"; say "   pasta: $d"
    while IFS= read -r -d '' src; do
      rel="${src#"$d"/}"; dest="$name/$rel"
      approve_file "$src" "$dest" novo || continue
      kb=$(( $(wc -c < "$src") / 1024 )); TOTAL_KB=$(( TOTAL_KB + kb ))
      if [ "$TOTAL_KB" -gt "$MAX_TOTAL_KB" ]; then SKIPPED+=("$dest  (passaria do limite total de ${MAX_TOTAL_KB} KB)"); continue; fi
      EX_SRC+=("$src"); EX_DEST+=("$dest")
    done < <(find "$d" \( -name .git -o -name __pycache__ -o -name node_modules -o -name .venv -o -name venv -o -name .mypy_cache -o -name .pytest_cache -o -name logs -o -name log \) -prune -o -type f -print0)
  done
  say "   aprovados: ${#EX_SRC[@]} arquivo(s), cerca de ${TOTAL_KB} KB"
  if [ "${#EX_SRC[@]}" -gt 0 ]; then
    if [ "$SIMULAR" = 1 ]; then say "   [simulacao] commit na branch $EXTRAS_BRANCH e push"; PUSHED+=("$EXTRAS_BRANCH: ${#EX_SRC[@]} arquivo(s) (simulacao)"); else
      parent=""
      if git ls-remote --exit-code --heads "$REMOTE" "refs/heads/$EXTRAS_BRANCH" >/dev/null 2>&1; then
        git fetch -q "$REMOTE" "refs/heads/$EXTRAS_BRANCH" && parent="$(git rev-parse FETCH_HEAD)"
      fi
      newc="$(
        export GIT_INDEX_FILE; GIT_INDEX_FILE="$(mktemp -u)"
        [ -n "$parent" ] && git read-tree "$parent"
        i=0
        while [ "$i" -lt "${#EX_SRC[@]}" ]; do
          mode=100644; [ -x "${EX_SRC[$i]}" ] && mode=100755
          blob="$(git hash-object -w -- "${EX_SRC[$i]}")" && git update-index --add --cacheinfo "$mode,$blob,${EX_DEST[$i]}"
          i=$(( i + 1 ))
        done
        leia="$(printf 'Arquivos guardados da maquina (nao fazem parte do projeto principal).\nOrigem: %s\nUltima atualizacao: %s\nVerificados automaticamente: o que parecia segredo, conta ou termo privado ficou de fora.\nPara restaurar uma pasta:  git fetch origin %s && git checkout FETCH_HEAD -- <pasta>\n' "$EXTRAS" "$(date +%F)" "$EXTRAS_BRANCH" | git hash-object -w --stdin)"
        git update-index --add --cacheinfo "100644,$leia,LEIA-ME.txt"
        tree="$(git write-tree)"
        if [ -n "$parent" ] && [ "$tree" = "$(git rev-parse "$parent^{tree}")" ]; then echo "IGUAL"; rm -f "$GIT_INDEX_FILE"; exit 0; fi
        {
          echo "chore: store local files that exist only on the machine"; echo
          echo "Source: $EXTRAS (${#EX_SRC[@]} files checked and approved)"; echo
          echo "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
          echo "Claude-Session: https://claude.ai/code/session_01VPcNP9YxPfMSPZ1hq2VjMH"
        } | git commit-tree "$tree" ${parent:+-p "$parent"} -F -
        rm -f "$GIT_INDEX_FILE"
      )"
      if [ "$newc" = "IGUAL" ]; then say "   a branch $EXTRAS_BRANCH ja esta igual"; elif [ -n "$newc" ]; then push_ref "$newc" "$EXTRAS_BRANCH"; else SKIPPED+=("$EXTRAS_BRANCH  (nao consegui montar o commit)"); fi
    fi
  fi
fi

say ""
say "== RESULTADO =="
say "Enviado ao GitHub (${#PUSHED[@]}):"
for p in "${PUSHED[@]}"; do say "   + $p"; done
say "De fora, com o motivo (${#SKIPPED[@]}):"
for s in "${SKIPPED[@]}"; do say "   - $s"; done
say ""
say "Ver no GitHub: https://github.com/nanotoshio-dot/RD-Agent-Q-Lab/branches"
say "Nada foi apagado ou forcado. Os arquivos de fora continuam na maquina."
