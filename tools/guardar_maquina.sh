#!/usr/bin/env bash
# guardar_maquina.sh
# Guarda no GitHub o que esta na maquina e ainda falta no git.
#  - So envia em "fast-forward": nunca usa --force e nunca apaga nada.
#  - Pula e avisa tudo o que parecer segredo, numero de conta, corretora ou outro projeto
#    (o repositorio e PUBLICO). Nao imprime o valor achado, so a categoria e a quantidade.
#  - Nao mexe em arquivos: so faz git add/commit dos arquivos aprovados e git push.
# Uso:    bash guardar_maquina.sh              (guarda de verdade)
#         SIMULAR=1 bash guardar_maquina.sh    (so mostra o que faria)
set -u

REPO="${REPO:-$HOME/Projetos/RD-Agent-Q-Lab}"
BRANCH="${BRANCH:-development}"
REMOTE="${REMOTE:-origin}"
SIMULAR="${SIMULAR:-0}"
MAX_KB="${MAX_KB:-400}"

SECRET_RE="sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY|(api[_-]?key|secret|passw(or)?d|senha|token)[[:space:]]*[:=][[:space:]]*[\"']?[A-Za-z0-9_./+=-]{8,}"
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

SAFE=()      # arquivos aprovados
SKIPPED=()   # o que ficou de fora, com o motivo
PUSHED=()    # o que foi enviado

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

consider_file() {   # $1 = caminho, $2 = novo | alterado
  local f="$1" kind="$2" base ext kb
  base="$(basename "$f")"
  case "$base" in
    .env|.env.*|*.bak|*.bak.*|*.backup|*.backup-*|*.orig|*.rej|*.log|*.pkl|*.h5|*.parquet|*.csv|*.ex5|*.zip|*.tar|*.gz|*.7z|*.db|*.sqlite|id_rsa*|*.pem|*.key|*.pfx)
      SKIPPED+=("$f  (tipo de arquivo que nao vai para o git)"); return ;;
  esac
  [ -f "$f" ] || return
  ext="${f##*.}"
  if ! [[ "$ext" =~ ^($OK_EXT)$ ]]; then SKIPPED+=("$f  (extensao nao prevista: .$ext)"); return; fi
  kb=$(( $(wc -c < "$f") / 1024 ))
  if [ "$kb" -gt "$MAX_KB" ]; then SKIPPED+=("$f  (grande demais: ${kb} KB)"); return; fi
  if { if [ "$kind" = novo ]; then cat -- "$f"; else git diff HEAD -U0 -- "$f" | added_lines; fi; } | scan_text "$f"; then
    SAFE+=("$f")
  else
    SKIPPED+=("$f  (parece conter algo sensivel, veja acima)")
  fi
}

push_ref() {   # $1 = origem (ref local), $2 = nome da branch no GitHub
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
[ -z "$PRIVATE_RE" ] && say "AVISO: sem lista de termos privados (PRIVATE_RE ou ~/.rd_termos_privados); so confiro segredos e numeros longos."
say "Pasta: $REPO | branch: $BRANCH | remoto: $REMOTE"
[ "$SIMULAR" = 1 ] && say "(MODO SIMULACAO: nada sera alterado)"
say ""
say "1) Arquivos que mudaram ou sao novos na pasta"

while IFS= read -r f; do [ -n "$f" ] && consider_file "$f" alterado; done < <(git diff HEAD --name-only)
while IFS= read -r f; do [ -n "$f" ] && consider_file "$f" novo; done < <(git ls-files --others --exclude-standard)
say "   aprovados: ${#SAFE[@]} | de fora: ${#SKIPPED[@]}"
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
      git branch -f "$name" "$sha" >/dev/null 2>&1 && push_ref "refs/heads/$name" "$name"
    fi
  else
    SKIPPED+=("$ref  (conteudo sensivel; NAO enviado)")
  fi
done < <(git stash list --format='%H|%gd|%gs')
[ "$found" = 0 ] && say "   nenhum"

say ""
say "== RESULTADO =="
say "Enviado ao GitHub (${#PUSHED[@]}):"
for p in "${PUSHED[@]}"; do say "   + $p"; done
say "De fora, com o motivo (${#SKIPPED[@]}):"
for s in "${SKIPPED[@]}"; do say "   - $s"; done
say ""
say "Ver no GitHub: https://github.com/nanotoshio-dot/RD-Agent-Q-Lab/branches"
say "Nada foi apagado ou forcado. Os arquivos de fora continuam na maquina."
