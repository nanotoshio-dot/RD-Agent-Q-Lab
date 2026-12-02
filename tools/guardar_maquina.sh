#!/usr/bin/env bash
# guardar_maquina.sh  (versao 6)
# Guarda no GitHub (neste mesmo repositorio) o que esta na maquina e ainda falta no git.
#
# DESENHO (por que e seguro):
#  * Uma unica via de publicacao: o script COPIA cada arquivo, CONFERE a copia e publica a copia,
#    numa branch propria (maquina-arquivos), com historico proprio e sem workflows (nao dispara CI).
#  * NAO mexe na sua development, NAO faz commit na sua pasta, NAO empurra branches nem stashes
#    existentes. Commits locais, branches e stashes viram arquivos .patch de texto, que passam
#    pelo mesmo filtro dos demais arquivos.
#  * O filtro FALHA PARA O LADO SEGURO: erro, arquivo binario ou ilegivel, regex invalida ou
#    qualquer duvida = o arquivo NAO sobe. O que voce ve na lista e exatamente o que sobe.
#  * Nunca usa --force, nunca apaga nada, nao altera nenhum arquivo seu.
#  * Voce confirma a lista com S/N antes de enviar (PUBLICAR=S pula a pergunta).
# AVISO HONESTO: um filtro por padroes nao garante achar tudo. Por isso a lista final e mostrada
# e confirmada por voce, e por isso o repositorio nunca deve receber arquivos que voce nao quer publicos.
# Limites conhecidos: segredo escrito sem rotulo ou em forma exotica, numero de conta em layout incomum, e-mail
# partido em linhas, e arquivo ja rastreado e alterado (so as linhas NOVAS sao conferidas). Na duvida, use EXCLUIR.
#
# Uso:    PRIVATE_RE='termo1|termo2' bash guardar_maquina.sh     (palavras simples; nada de regex)
#         SIMULAR=1 PRIVATE_RE='...' bash guardar_maquina.sh     (so mostra o plano)
# Variaveis: REPO, REMOTE, BASE_BRANCH, OUT_BRANCH, EXTRAS (pastas separadas por :), MAX_KB,
#            MAX_TOTAL_KB, LIBERAR (nomes separados por virgula que VOCE olhou e quer enviar), PUBLICAR=S,
#            EXCLUIR (nomes de pastas ou arquivos que NAO devem subir, separados por virgula; vale em qualquer nivel do caminho)
set -u
export LC_ALL=C GIT_LITERAL_PATHSPECS=1

REPO="${REPO:-$HOME/Projetos/RD-Agent-Q-Lab}"
REMOTE="${REMOTE:-origin}"
BASE_BRANCH="${BASE_BRANCH:-development}"
OUT_BRANCH="${OUT_BRANCH:-maquina-arquivos}"
EXTRAS="${EXTRAS-$HOME/rdagent-verificacao}"
SIMULAR="${SIMULAR:-0}"
PUBLICAR="${PUBLICAR:-N}"
MAX_KB="${MAX_KB:-400}"
MAX_TOTAL_KB="${MAX_TOTAL_KB:-20480}"
LIBERAR="${LIBERAR:-}"
EXCLUIR="${EXCLUIR:-}"

say() { printf '%s\n' "$*"; }
die() { say "$*"; exit 1; }
case "$MAX_KB$MAX_TOTAL_KB" in *[!0-9]*|"") die "MAX_KB e MAX_TOTAL_KB devem ser numeros. Nada foi feito." ;; esac
TMP="$(mktemp -d)" || die "Nao consegui criar pasta temporaria."
trap 'rm -rf "$TMP"' EXIT
trap 'say ""; say "Interrompido. Nada foi enviado."; exit 130' INT TERM HUP   # Ctrl-C cancela de verdade (mesmo com PUBLICAR=S)

# ---------------- EXCLUIR: pastas/arquivos que voce NAO quer publicar (casa com qualquer parte do caminho) ----------------
EXCL_TOK=(); EXCL_COUNT=0; TYPE_COUNT=0; declare -A EXCL_HITS=()
if [ -n "$EXCLUIR" ]; then
  while IFS= read -r _t || [ -n "$_t" ]; do
    _t="$(printf '%s' "$_t" | tr -d '\r' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//' | tr 'A-Z' 'a-z')"
    [ -z "$_t" ] && continue
    case "$_t" in .|..) die "EXCLUIR: '$_t' nao e um nome valido. Nada foi feito." ;; esac
    [[ "$_t" =~ ^[a-z0-9._\ -]+$ ]] || die "EXCLUIR so aceita nomes de pasta ou arquivo (letras, numeros, ponto, hifen, sublinhado), separados por virgula. Nada foi feito."
    EXCL_TOK+=("$_t"); EXCL_HITS["$_t"]=0
  done < <(printf '%s' "$EXCLUIR" | tr ',' '\n')
  [ "${#EXCL_TOK[@]}" -gt 0 ] || die "EXCLUIR esta vazio (so virgulas ou espacos). Nada foi feito."
fi

# ---------------- termos privados (nomes de corretora e de outros projetos seus) ----------------
# Eles NAO ficam neste script (que e publico): vem de PRIVATE_RE ou de ~/.rd_termos_privados.
PRIV="${PRIVATE_RE:-}"
if [ -z "$PRIV" ] && [ -f "$HOME/.rd_termos_privados" ]; then
  PRIV="$(tr -d '\r' < "$HOME/.rd_termos_privados" | sed '1s/^\xEF\xBB\xBF//' | sed '/^[[:space:]]*$/d' | paste -sd'|' -)"
fi
PRIV="$(printf '%s' "$PRIV" | tr -d '\r')"
if [ -z "$PRIV" ] && [ "${SEM_LISTA:-0}" != 1 ]; then
  say "Falta a lista de termos privados (nomes de corretora e de outros projetos seus)."
  say "Sem ela eu nao sei o que nao pode ficar num repositorio publico. Nada foi feito."
  say "Rode assim:  PRIVATE_RE='termo1|termo2' bash $0"
  say "ou grave os termos (um por linha ou separados por |) em ~/.rd_termos_privados. (Ignorar: SEM_LISTA=1)"
  exit 1
fi
# Palavras comuns que CONTEM um termo privado (ex.: uma palavra inglesa) e devem ser ignoradas: OK_PALAVRAS='palavra1|palavra2'.
# Tambem fica fora deste script (que e publico): vem do seu comando.
if [ -n "${OK_PALAVRAS:-}" ] && ! [[ "$OK_PALAVRAS" =~ ^[A-Za-z|]+$ ]]; then die "OK_PALAVRAS so aceita letras separadas por |. Nada foi feito."; fi
PRIV_RE=""
if [ -n "$PRIV" ]; then
  _out=""; TERMS=()
  while IFS= read -r _t || [ -n "$_t" ]; do
    _t="$(printf '%s' "$_t" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')"
    [ -z "$_t" ] && continue
    [[ "$_t" =~ ^[A-Za-z0-9\ ._-]+$ ]] || die "Termo invalido na lista privada: '$_t'. Use so letras, numeros e espacos (nada de regex). Nada foi feito."
    _l="$(printf '%s' "$_t" | tr 'A-Z' 'a-z' | tr -cd 'a-z0-9')"
    [ "${#_l}" -ge 2 ] || die "Termo muito curto na lista privada: '$_t'. Nada foi feito."
    _re=""; _k=0
    while [ "$_k" -lt "${#_l}" ]; do _re="${_re}${_l:$_k:1}"; _k=$(( _k + 1 )); [ "$_k" -lt "${#_l}" ] && _re="${_re}[^a-z0-9]{0,3}"; done
    TERMS+=("$_t")
    if [ "${#_l}" -ge 6 ]; then _out="${_out:+$_out|}${_re}"; else _out="${_out:+$_out|}(^|[^a-z0-9])${_re}([^a-z0-9]|$)"; fi
  done < <(printf '%s' "$PRIV" | tr '|,' '\n\n')
  [ -n "$_out" ] || die "A lista de termos privados ficou vazia. Nada foi feito."
  PRIV_RE="$_out"
  printf 'x\n' | grep -a -i -E -e "$PRIV_RE" >/dev/null 2>&1; [ $? -le 1 ] || die "Erro interno ao montar a lista de termos. Nada foi feito."
  # autoteste: CADA termo (inclusive o ultimo) precisa ser reconhecido pelo filtro
  for _t in "${TERMS[@]}"; do printf 'x %s x\n' "$_t" | grep -a -q -i -E -e "$PRIV_RE" || die "Erro interno: o termo '$_t' nao entrou no filtro. Nada foi feito."; done
fi

# ---------------- padroes do filtro ----------------
KW='(api[ _-]?key|apikey|secret|secret[ _-]?key|p[a4]ssw[o0]rd|passwd|pass[ _-]?phrase|pass_word|pwd|psw|pw|senha|chave|segredo|token|credential|credenciais?|authorization|bearer|private[ _-]?key|client[ _-]?secret|auth[ _-]?key|license[ _-]?key|access[ _-]?key|shared[ _-]?access[ _-]?key|master[ _-]?key|totp|mnemonic|seed[ _-]?phrase|wif)'
SECRET_RE="${KW}[A-Za-z0-9_]*[\"']?[[:space:]]*(->|=>|:=|[:=~])[[:space:]]*[\"']?[^[:space:]\"']{4,}|${KW}[A-Za-z0-9_]*[\"']?[[:space:]]*(->|=>|:=|[:=~])[[:space:]]*[\[{][[:space:]]*[\"'][^\"']{4,}|${KW}[A-Za-z0-9_]*[\"']?[[:space:]]*(=|:)?[[:space:]]*[(][[:space:]]*[\"']|(^|[^A-Za-z0-9])(pass|auth)[\"']?[[:space:]]*[:=][[:space:]]*[\"']?[^[:space:]\"']{4,}|://[^/[:space:]:@]+:[^/[:space:]@]*@|://:[^/[:space:]@]+@|(basic|bearer|token)[[:space:]]+[A-Za-z0-9._~+/=-]{12,}|sk[-_](live|test|ant|proj)[-_A-Za-z0-9]{6,}|sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{15,}|hf_[A-Za-z0-9]{20,}|npm_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|ya29[.][A-Za-z0-9_-]{20,}|1//[0-9A-Za-z_-]{20,}|(^|[^A-Za-z0-9])(trade_|account_|card_)?pin[\"']?[[:space:]]*[:=][[:space:]]*[\"']?[0-9]{4,8}([^0-9A-Za-z]|$)|rk_(live|test)_[A-Za-z0-9]{10,}|[5KL][1-9A-HJ-NP-Za-km-z]{50,51}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|[0-9]{8,10}:AA[A-Za-z0-9_-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]{5,}[.][A-Za-z0-9_-]{5,}[.][A-Za-z0-9_-]{5,}|(curl|wget)[^|]*[[:space:]]-u[[:space:]]+[^[:space:]]+:[^[:space:]]+|(password|passwd|passphrase|senha|pwd)[[:space:]]+(is[[:space:]]+|e[[:space:]]+|=[[:space:]]*|:[[:space:]]*)?[^[:space:]\"']{3,}[0-9!@#$%^&*][^[:space:]\"']*|[|][[:space:]]*(password|passwd|senha|secret|token|api[_-]?key)[[:space:]]*[|][[:space:]]*[^|[:space:]]{4,}|(sshpass|mysql|mysqldump|mongodump|mongo)[^|;&]*[[:space:]](-p|--password)[=[:space:]]*[^[:space:]-][^[:space:]]{3,}|[\"']cred[\"'][[:space:]]*:[[:space:]]*[\"'][^\"']{4,}"
EMAIL_RE="[A-Za-z0-9._%+-]+(@|%40)[A-Za-z0-9.-]+[.][A-Za-z]{2,}|[A-Za-z0-9._%+-]+[[:space:]]*[[(]at[])][[:space:]]*[A-Za-z0-9.-]+[.][A-Za-z]{2,}|[A-Za-z0-9._%+-]+[[:space:]]+at[[:space:]]+[A-Za-z0-9-]+[[:space:]]+dot[[:space:]]+[A-Za-z]{2,}"
# numero de conta/login logo depois de uma palavra (datas e timestamps nao escondem esse caso)
# --- v6: formas de segredo que o SECRET_RE nao pega, e numeros de conta em grupos ou em forma de data
Q="[\"']"
# numero de conta/login logo depois de uma palavra (datas e timestamps nao escondem esse caso)
# SECRET2: formas que o SECRET_RE nao pega (chamadas Python, linha de comando, URL com ?key=, webhooks, valores curtos entre aspas, nomes terminados em _KEY com valor misto)
SECRET2_RE="(environ|getenv)[^)]*(key|pass|secret|token|pwd|senha)[^)]*[\"'][[:space:]]*,[[:space:]]*[\"'][^\"']{4,}[\"']"
SECRET2_RE="$SECRET2_RE|environ[[]$Q[A-Za-z0-9_]*(key|pass|secret|token|pwd|senha)[A-Za-z0-9_]*$Q[]][[:space:]]*=[[:space:]]*$Q[^\"']{4,}"
SECRET2_RE="$SECRET2_RE|add_argument[(]$Q--?[A-Za-z-]*(key|pass|secret|token|pwd)[A-Za-z-]*$Q[^)]*default=$Q[^\"']{4,}"
SECRET2_RE="$SECRET2_RE|(auth|creds?|credentials?)[\"']?[[:space:]]*[=:][[:space:]]*[[(][[:space:]]*$Q[^\"']+$Q[[:space:]]*,[[:space:]]*$Q[^\"']{3,}"
SECRET2_RE="$SECRET2_RE|(HTTPBasicAuth|[.]login)[(][^)]*,[[:space:]]*$Q[^\"']{3,}$Q"
SECRET2_RE="$SECRET2_RE|[?&](api[_-]?key|apikey|key|token|access_token|auth|secret)=[A-Za-z0-9_%.-]{8,}"
SECRET2_RE="$SECRET2_RE|[A-Za-z0-9]_?(key|pass|pwd)[\"']?[[:space:]]*(->|=>|:=|[:=~])[[:space:]]*[\"']?([A-Za-z]+[0-9]|[0-9]+[A-Za-z])[A-Za-z0-9_+/=-]{6,}"
SECRET2_RE="$SECRET2_RE|(password|passwd|passphrase|senha|pwd|secret|segredo|token|api[ _-]?key|chave|credencial|credential)[\"']?[[:space:]]*(->|=>|:=|[:=~])[[:space:]]*[\"'][^\"']{3,}[\"']"
SECRET2_RE="$SECRET2_RE|hooks[.]slack[.]com/services/|discord(app)?[.]com/api/webhooks/|outlook[.]office[.]com/webhook|api[.]telegram[.]org/bot[0-9]"
SECRET2_RE="$SECRET2_RE|docker[[:space:]]+login[^|;&]*[[:space:]]-p[[:space:]=]*[^[:space:]-][^[:space:]]*|(curl|wget)[^|;&]*(--user|-u)[[:space:]=]*[^[:space:]:]+:[^[:space:]]+|redis-cli[^|;&]*[[:space:]]-a[[:space:]]+[^[:space:]-][^[:space:]]*|--pass(phrase|word)[[:space:]=]+[^[:space:]-][^[:space:]]*"
SECRET2_RE="$SECRET2_RE|(setx|SetEnvironmentVariable)[^|;&]*(key|pass|secret|token|pwd|senha)[^|;&]*$Q[^\"']{4,}$Q|ConvertTo-SecureString[[:space:]]+$Q[^\"']{3,}$Q|net[[:space:]]+use[^|;&]*/user:[^[:space:]]+[[:space:]]+[^[:space:]/][^[:space:]]*|wandb[[:space:]]+login[[:space:]]+[^[:space:]-][^[:space:]]{15,}|aws[[:space:]]+configure[[:space:]]+set[[:space:]]+aws_secret_access_key[[:space:]]+[^[:space:]]+"
# LOOSE: no texto "so letras e numeros" (marcacao, aspas e pontuacao viram espaco): palavra de segredo + ate 3 palavras + valor misto de letras e numeros
LOOSE_RE="(^| )(password|passwd|passphrase|senha|pwd|secret|segredo|credential|credentials|credencial|credenciais|apikey|api key|access key|secret key|private key|master key|chave|token|auth|bearer)( [A-Za-z0-9]{1,20}){0,3} ([A-Za-z]+[0-9][A-Za-z0-9]{5,}|[0-9]+[A-Za-z][A-Za-z0-9]{5,})( |\$)"
# ACCT: palavra de conta + numero de 7+ digitos, colado ou em grupos de separador unico (login 51 23 45 67); e a versao para numeros em forma de data
ACCT_RE="(^|[^A-Za-z])(login|conta|acct|account|agencia|cpf|cnpj|cartao|card|tel|telefone|celular|phone|mt4|mt5|usuario|cliente)((_|-)[A-Za-z0-9_-]{0,12}|[0-9]{1,3}|id|number|num|no|code)?[^0-9A-Za-z]{0,8}[0-9]([^0-9A-Za-z]?[0-9]){6,}"
ACCT2_RE="(^|[^A-Za-z])(user|usuario|cliente|client|numero|number|nro|login|conta|acct|account|mt4|mt5|tel|telefone|celular|phone)((_|-)[A-Za-z0-9_-]{0,12}|[0-9]{1,3}|id|number|num|no|code)?[^0-9A-Za-z]{0,8}(19|20)[0-9]{6}([0-9]{4}([0-9]{2})?)?([^0-9]|\$)"
LONGNUM_RE="(^|[^0-9])[0-9]{7,}([^0-9]|$)"
NAME_BAD_RE="secret|credential|passw|token|private|id_rsa|id_ed25519|id_ecdsa|apikey|api[_-]key|[.]netrc|git-credentials|(^|[^a-z])env([^a-z]|$)|keystore|wallet|senha|chave|segredo|[.]pem|[.]key|[.]pfx|[.]p12|[.]kdbx"
NAME_HARD_RE="(^|/)[.][^/]|(^|/)[.]env|id_rsa|id_ed25519|id_ecdsa|[.]pem$|[.]key$|[.]pfx$|[.]p12$|[.]kdbx$|[.]keystore$"
OK_EXT="py|sh|md|ps1|txt|rst|yaml|yml|toml|cfg|ini|mq5|mqh|json|patch"

for _re in "$SECRET_RE" "$SECRET2_RE" "$LOOSE_RE" "$EMAIL_RE" "$ACCT_RE" "$ACCT2_RE" "$LONGNUM_RE" "$NAME_BAD_RE" "$NAME_HARD_RE"; do
  printf 'x\n' | grep -a -i -E -e "$_re" >/dev/null 2>&1; [ $? -le 1 ] || die "Erro interno: um padrao do filtro e invalido. Nada foi feito."
done

SKIPPED=()   # barrados, com o motivo
LIB_HINT=()  # nomes que voce poderia liberar depois de olhar
declare -A SEEN_MAP=()   # nomes de destino ja usados
SNAPS=(); NAMES=(); MODES=(); SIZES=()
TOTAL_KB=0; NSNAP=0
mkdir -p "$TMP/snap" "$TMP/work"

TEMPO_MAX="${TEMPO_MAX:-60}"; case "$TEMPO_MAX" in ""|*[!0-9]*|0|00*) die "TEMPO_MAX deve ser um numero de segundos maior que zero. Nada foi feito." ;; esac
TO=""; command -v timeout >/dev/null 2>&1 && TO="timeout $TEMPO_MAX"   # estourou o tempo = erro = o arquivo NAO sobe
count_hits() {   # $1=arquivo $2=regex ; imprime a contagem ; retorna 2 se o grep deu erro
  local n rc
  n="$(grep -a -c -i -E -e "$2" -- "$1" 2>/dev/null)"; rc=$?
  [ "$rc" -ge 2 ] && return 2
  printf '%s' "${n:-0}"
}

# Passes em numero FIXO (sem lacos): um laco que recomeca a busca depois de cada troca fica quadratico em linhas longas.
_rep() { local i o=""; for i in $(seq 1 "$1"); do o="${o}$2;"; done; printf '%s' "$o"; }
# decimal (4+ casas) so e "decimal" se for um item isolado: nao vale se depois vier separador + mais digitos (telefone 11.98765-4321, agencia.conta 1234.56789 0)
export NORM_DEC="$(_rep 3 's#(^|[^0-9A-Za-z_.])([0-9]+)[.][0-9]{4,}($|[^0-9.,_[:space:]:/-]|[.]($|[^0-9])|[,_[:space:]:/-]+($|[^0-9,_[:space:]:/-]|[0-9]+[.][0-9F]))#\1\2.F\3#g')"
export NORM_A="$(_rep 6 's/([0-9]{3,4})[ .-]([0-9]{2,4})/\1\2/g')"
export NORM_B="$(_rep 6 's/([0-9]{1,3})[.]([0-9]{3})/\1\2/g')"
export NORM_C="$(_rep 6 's/([0-9]{1,3}),([0-9]{3})/\1\2/g')"
export NORM_D="$(_rep 6 's/([0-9]{1,3})_([0-9]{3})/\1\2/g')"
norm_digits() {  # tira datas exatas, timestamps, 1000000 e decimais isolados; junta numeros escritos em grupos (1234 5678 90, 123.456.789-09, 123456-7, 1_234_567, 1,234,567)
  sed -E 's/(^|[^0-9])(19|20)[0-9]{2}[-_\/.]?(0[1-9]|1[0-2])[-_\/.]?(0[1-9]|[12][0-9]|3[01])([-_ T:]?[0-9]{2}[-_:]?[0-9]{2}([-_:]?[0-9]{2})?)?([^0-9]|$)/\1 \7/g; s/(^|[^0-9])(19|20)[0-9]{2}-(19|20)?[0-9]{2}([^0-9]|$)/\1 \4/g; s/(^|[^0-9])1(0{6,}|(_?000){2,})([^0-9]|$)/\1 \4/g' \
    | sed -E "$NORM_DEC" | sed -E "$NORM_A" | sed -E "$NORM_B" \
    | sed -E "$NORM_C" | sed -E "$NORM_D" | sed -E 's/([0-9]{5,})-([0-9])/\1\2/g' | sed -E 's/([0-9]{2})-([0-9]{2})-([0-9]{2})-([0-9]{2})(-[0-9]{2})*/\1\2\3\4\5/g'
}
export -f norm_digits   # para rodar com limite de tempo (timeout bash -c norm_digits)

scan_text() {    # $1=arquivo de texto ; $2=rotulo ; 0 = limpo, 1 = sensivel OU erro (fail-closed)
  local f="$1" label="$2" bad=0 n s
  tr '\n' ' ' < "$f" > "$f.j"          # o mesmo texto numa linha so: pega o que foi partido em varias linhas
  tr -d '\200-\377' < "$f" > "$f.a"    # so ASCII: some com espacos Unicode e caracteres invisiveis que quebram o rotulo (pass<zero-width>word)
  n="$(count_hits "$f" "$SECRET_RE")" || { say "      ! $label: erro no filtro de segredos"; return 1; }
  [ "$n" -gt 0 ] && { say "      ! $label: possivel segredo, senha, chave ou credencial em $n linha(s)"; bad=1; }
  if [ "$n" -eq 0 ]; then
    n="$(count_hits "$f.j" "$SECRET_RE")" || { say "      ! $label: erro no filtro de segredos"; return 1; }
    [ "$n" -gt 0 ] && { say "      ! $label: possivel segredo, senha ou chave (valor em outra linha)"; bad=1; }
  fi
  n="$(count_hits "$f" "$SECRET2_RE")" || { say "      ! $label: erro no filtro de segredos"; return 1; }
  [ "$n" -gt 0 ] && { say "      ! $label: possivel segredo em forma de codigo ou linha de comando em $n linha(s)"; bad=1; }
  if ! cmp -s "$f" "$f.a"; then
    n="$(count_hits "$f.a" "$SECRET_RE")" || { say "      ! $label: erro no filtro de segredos"; return 1; }
    [ "$n" -eq 0 ] && { n="$(count_hits "$f.a" "$SECRET2_RE")" || { say "      ! $label: erro no filtro de segredos"; return 1; }; }
    [ "$n" -gt 0 ] && { say "      ! $label: possivel segredo escondido com espacos ou caracteres invisiveis (Unicode)"; bad=1; }
  fi
  tr -c 'A-Za-z0-9' ' ' < "$f.a" | tr -s ' ' > "$f.nn"   # texto corrido: marcacao, aspas e pontuacao viram espaco (**Senha**: valor, Senha do MT5: valor)
  n="$(count_hits "$f.nn" "$LOOSE_RE")" || { say "      ! $label: erro no filtro de segredos"; return 1; }
  [ "$n" -gt 0 ] && { say "      ! $label: possivel segredo escrito em texto corrido (palavra de senha/chave seguida de um valor)"; bad=1; }
  n="$(count_hits "$f" "$EMAIL_RE")" || { say "      ! $label: erro no filtro"; return 1; }
  [ "$n" -gt 0 ] && { say "      ! $label: endereco de e-mail em $n linha(s)"; bad=1; }
  sed -E 's/(^|[^0-9])1(0{6,}|(_?000){2,})([^0-9]|$)/\1 \4/g' "$f" > "$f.r"
  n="$(count_hits "$f.r" "$ACCT_RE")" || { say "      ! $label: erro no filtro"; return 1; }
  [ "$n" -eq 0 ] && { n="$(count_hits "$f.r" "$ACCT2_RE")" || { say "      ! $label: erro no filtro"; return 1; }; }
  [ "$n" -gt 0 ] && { say "      ! $label: numero de conta/login logo depois de uma palavra em $n linha(s)"; bad=1; }
  if [ -n "$PRIV_RE" ]; then
    if [ -n "${OK_PALAVRAS:-}" ]; then sed -E "s/($OK_PALAVRAS)/ /Ig" "$f" > "$f.pv"; else cp -- "$f" "$f.pv"; fi
    n="$(count_hits "$f.pv" "$PRIV_RE")" || { say "      ! $label: erro no filtro de termos privados"; return 1; }
    if [ "$n" -eq 0 ]; then tr '\n' ' ' < "$f.pv" > "$f.pj"; n="$(count_hits "$f.pj" "$PRIV_RE")" || { say "      ! $label: erro no filtro de termos privados"; return 1; }; fi
    if [ "$n" -eq 0 ]; then   # qualquer sequencia de separadores (espacos, recuos, caracteres invisiveis) vira um espaco so
      tr -c 'A-Za-z0-9' ' ' < "$f.pv" | tr -s ' ' > "$f.pn"; n="$(count_hits "$f.pn" "$PRIV_RE")" || { say "      ! $label: erro no filtro de termos privados"; return 1; }
    fi
    [ "$n" -gt 0 ] && { say "      ! $label: termo privado (corretora/outro projeto) em $n linha(s)"; bad=1; }
  fi
  # numero longo: so precisa normalizar se o texto tem 7 digitos ou mais (juntar grupos nao cria digitos novos)
  if [ "$(tr -cd '0-9' < "$f" | wc -c)" -ge 7 ]; then
    # pipefail: se QUALQUER etapa da normalizacao falhar ou estourar o tempo, o arquivo NAO sobe
    if [ -n "$TO" ] && [ "$(wc -c < "$f")" -gt 20000 ]; then $TO bash -c 'set -o pipefail; norm_digits' < "$f" > "$f.n" 2>/dev/null; else ( set -o pipefail; norm_digits < "$f" > "$f.n" 2>/dev/null ); fi || { say "      ! $label: erro ou demora demais ao conferir os numeros (barrado por seguranca)"; return 1; }
    n="$(count_hits "$f.n" "$LONGNUM_RE")" || { say "      ! $label: erro no filtro de numeros"; return 1; }
    [ "$n" -gt 0 ] && { say "      ! $label: numero longo (talvez conta, CPF, telefone) em $n linha(s)"; bad=1; }
  fi
  return "$bad"
}

prep_text() {    # $1=arquivo $2=saida ; falha se for binario ou ilegivel. UTF-16 (PowerShell/Bloco de Notas) e convertido.
  local src="$1" out="$2"
  if ! tr -d '\000' < "$src" | cmp -s - "$src"; then
    case "$(head -c2 -- "$src" | od -An -tx1 | tr -d ' \n')" in fffe|feff) ;; *) return 1 ;; esac
    iconv -f UTF-16 -t UTF-8 -- "$src" > "$out.u" 2>/dev/null || return 1
    tr -d '\000' < "$out.u" | cmp -s - "$out.u" || return 1
    # confere as DUAS leituras: o texto convertido E os bytes crus sem os nulos (um arquivo "meio UTF-16" nao esconde texto simples)
    { tr -d '\r' < "$out.u"; printf '\n'; tr -d '\000\r' < "$src"; } > "$out"; [ -s "$out" ] || return 1
    return 0
  fi
  tr -d '\r' < "$src" | sed '1s/^\xEF\xBB\xBF//' > "$out"
}

is_liberado() { case "$1" in *,*) return 1 ;; esac; case ",$LIBERAR," in *",$1,"*) return 0 ;; esac; return 1; }

# gate_file SRC NAME KIND   (KIND = novo | alterado) -> 0 aprovado (copia em SNAPS), 1 barrado
gate_file() {
  local src="$1" name="$2" kind="$3" lname base ext kb snap txt n lp t drc
  case "$name" in *[[:cntrl:]]*) SKIPPED+=("(nome com caracter de controle ou quebra de linha)  nao enviado"); return 1 ;; esac
  if [ "${#EXCL_TOK[@]}" -gt 0 ]; then
    lp="/$(printf '%s' "$name" | tr 'A-Z' 'a-z')/"
    for t in "${EXCL_TOK[@]}"; do case "$lp" in *"/$t/"*) EXCL_COUNT=$(( EXCL_COUNT + 1 )); EXCL_HITS["$t"]=$(( ${EXCL_HITS["$t"]} + 1 )); return 1 ;; esac; done
  fi
  if [ -L "$src" ]; then SKIPPED+=("$name  (link simbolico)"); return 1; fi
  [ -f "$src" ] || return 1
  lname="$(printf '%s' "$name" | tr 'A-Z' 'a-z')"; base="${lname##*/}"
  if printf '%s\n' "$lname" | grep -a -q -E -e "$NAME_HARD_RE"; then SKIPPED+=("$name  (nome de arquivo de credencial ou pasta oculta: nunca vai)"); return 1; fi
  ext="${base##*.}"
  if [ "$ext" = "$base" ] || ! [[ "$ext" =~ ^($OK_EXT)$ ]]; then
    TYPE_COUNT=$(( TYPE_COUNT + 1 ))
    if [ "$ext" = "$base" ]; then printf '%s\n' "(sem extensao)" >> "$TMP/ext.list"; else printf '.%s\n' "$ext" | tr -cd '[:alnum:]._\n' | cut -c1-12 >> "$TMP/ext.list"; fi
    return 1
  fi
  kb=$(( ( $(wc -c < "$src") + 1023 ) / 1024 ))
  if [ "$kb" -gt "$MAX_KB" ]; then SKIPPED+=("$name  (grande demais: ${kb} KB)"); return 1; fi
  if [ -n "${SEEN_MAP["$name"]+x}" ]; then SKIPPED+=("$name  (nome repetido)"); return 1; fi
  NSNAP=$(( NSNAP + 1 )); snap="$TMP/snap/$NSNAP"; txt="$TMP/work/$NSNAP"
  [ $(( NSNAP % 100 )) -eq 0 ] && say "   ... $NSNAP arquivos conferidos ate agora (continua)"
  cp -- "$src" "$snap" 2>/dev/null || { SKIPPED+=("$name  (nao consegui copiar)"); return 1; }
  if ! is_liberado "$name"; then
    if printf '%s\n' "$lname" | grep -a -q -E -e "$NAME_BAD_RE"; then say "      ! $name: o nome parece de credencial"; SKIPPED+=("$name  (nome parece de credencial)"); LIB_HINT+=("$name"); return 1; fi
    printf '%s\n' "$name" > "$txt.name"
    scan_text "$txt.name" "nome do arquivo" >/dev/null || { say "      ! $name: o nome tem termo privado ou numero longo"; SKIPPED+=("$name  (o proprio nome parece privado)"); LIB_HINT+=("$name"); return 1; }
    prep_text "$snap" "$txt" || { say "      ! $name: arquivo binario ou ilegivel (nao consigo conferir o conteudo)"; SKIPPED+=("$name  (binario ou ilegivel)"); LIB_HINT+=("$name"); return 1; }
    if [ "$ext" = patch ]; then
      grep -a '^diff --git ' "$txt" | tr -d '"' | sed -E 's#^diff --git a/(.*) b/(.*)$#\1\n\2#' | tr 'A-Z' 'a-z' > "$txt.paths"
      if grep -a -q -E -e "$NAME_HARD_RE|$NAME_BAD_RE" "$txt.paths"; then say "      ! $name: o patch contem arquivo com nome de credencial"; SKIPPED+=("$name  (o patch inclui arquivo com nome de credencial)"); LIB_HINT+=("$name"); return 1; fi
      for t in "${EXCL_TOK[@]:-}"; do
        [ -n "$t" ] || continue
        if sed 's#^#/#; s#$#/#' "$txt.paths" | grep -a -q -F -e "/$t/"; then SKIPPED+=("$name  (o patch inclui caminho de EXCLUIR: $t)"); return 1; fi
      done
    fi
    if [ "$kind" = alterado ]; then
      # linhas novas = texto convertido da versao nova menos o da versao do HEAD (funciona com UTF-16 e sem depender do diff do git)
      : > "$txt.old.t"
      if git show "refs/remotes/$REMOTE/$BASE_BRANCH:$src" > "$txt.old" 2>/dev/null && prep_text "$txt.old" "$txt.old.t.n"; then cp -- "$txt.old.t.n" "$txt.old.t"; fi
      $TO diff -- "$txt.old.t" "$txt" > "$txt.diff" 2>/dev/null; drc=$?
      if [ "$drc" -gt 1 ]; then say "      ! $name: nao consegui comparar com a versao ja publica (barrado por seguranca)"; SKIPPED+=("$name  (comparacao falhou)"); LIB_HINT+=("$name"); return 1; fi
      sed -n 's/^> //p' "$txt.diff" > "$txt.add"
      scan_text "$txt.add" "$name" || { SKIPPED+=("$name  (parece conter algo sensivel, veja acima)"); LIB_HINT+=("$name"); return 1; }
    else
      scan_text "$txt" "$name" || { SKIPPED+=("$name  (parece conter algo sensivel, veja acima)"); LIB_HINT+=("$name"); return 1; }
    fi
  else
    say "      liberado por voce: $name"
  fi
  TOTAL_KB=$(( TOTAL_KB + kb ))
  if [ "$TOTAL_KB" -gt "$MAX_TOTAL_KB" ]; then TOTAL_KB=$(( TOTAL_KB - kb )); SKIPPED+=("$name  (passaria do limite total de ${MAX_TOTAL_KB} KB)"); return 1; fi
  local mode=100644; [ -x "$src" ] && mode=100755
  SNAPS+=("$snap"); NAMES+=("$name"); MODES+=("$mode"); SEEN_MAP["$name"]=1
  return 0
}

excl_filter_patch() {   # tira do .patch as partes de arquivos cujo caminho tem uma pasta/arquivo de EXCLUIR
  local p="$1" toks
  [ "${#EXCL_TOK[@]}" -gt 0 ] || return 0
  toks="$(IFS='|'; printf '%s' "${EXCL_TOK[*]}")"
  awk -v toks="$toks" -v cnt="$p.exn" 'BEGIN{n=split(toks,T,"|"); skip=0}
    /^diff --git /{ skip=0; h=tolower($0); gsub(/"/,"",h); h=h " "; for(k=1;k<=n;k++){ if (index(h,"/" T[k] "/")>0 || index(h,"/" T[k] " ")>0) { skip=1; print T[k] > cnt; break } } }
    { if (!skip) print }' "$p" > "$p.f" || return 1
  : >> "$p.exn"
  while IFS= read -r tk; do [ -n "$tk" ] && { EXCL_COUNT=$(( EXCL_COUNT + 1 )); EXCL_HITS["$tk"]=$(( ${EXCL_HITS["$tk"]:-0} + 1 )); }; done < "$p.exn"
  mv -- "$p.f" "$p"
}

slugify() { printf '%s' "$1" | sed -E 's/^(WIP on|On) [^:]+: //; s/^[0-9a-f]{7,} //' | tr 'A-Z' 'a-z' | sed 's/[^a-z0-9]\{1,\}/-/g; s/^-//; s/-$//' | cut -c1-40; }

# ---------------- verificacoes iniciais ----------------
cd "$REPO" 2>/dev/null || die "Pasta nao encontrada: $REPO"
git rev-parse --git-dir >/dev/null 2>&1 || die "Isto nao e um repositorio git: $REPO"
url="$(git config --get "remote.$REMOTE.url" 2>/dev/null)"
case "$(printf '%s' "$url" | tr 'A-Z' 'a-z')" in
  *nanotoshio-dot/rd-agent-q-lab*) ;;
  *) die "Remoto inesperado ($url). Por seguranca, nao vou enviar nada." ;;
esac
while IFS= read -r pu; do   # pushurl configurada
  [ -z "$pu" ] && continue
  case "$(printf '%s' "$pu" | tr 'A-Z' 'a-z')" in *nanotoshio-dot/rd-agent-q-lab*) ;; *) die "O envio esta configurado para outro destino (pushurl: $pu). Por seguranca, nao vou enviar nada." ;; esac
done < <(git config --get-all "remote.$REMOTE.pushurl" 2>/dev/null)
while IFS= read -r line; do   # url.<base>.pushInsteadOf que reescreve o destino do envio
  [ -z "$line" ] && continue
  key="${line%% *}"; val="${line#* }"; base="${key#url.}"; base="${base%.pushinsteadof}"
  case "$url" in "$val"*) newurl="${base}${url#"$val"}"
    case "$(printf '%s' "$newurl" | tr 'A-Z' 'a-z')" in *nanotoshio-dot/rd-agent-q-lab*) ;; *) die "O envio seria redirecionado para outro destino ($newurl, por pushInsteadOf). Por seguranca, nao vou enviar nada." ;; esac ;;
  esac
done < <(git config --get-regexp '^url\..*\.pushinsteadof$' 2>/dev/null)
git fetch -q "$REMOTE" || die "Nao consegui falar com o GitHub (git fetch falhou). Nada foi feito."

say "== Guardar a maquina no git (versao 6) =="
[ -z "$PRIV" ] && say "AVISO: sem lista de termos privados; so confiro segredos, e-mails e numeros longos."
[ "$SIMULAR" = 1 ] && say "(MODO SIMULACAO: nada sera enviado)"
say "(cada arquivo leva uma fracao de segundo; com mais de mil arquivos a conferencia pode levar alguns minutos)"
[ "${#EXCL_TOK[@]}" -gt 0 ] && say "Fora da publicacao por pedido seu (EXCLUIR): ${EXCL_TOK[*]}"
# So testa o login (git push --dry-run: nao cria nada no GitHub). Se falhar, avisa ANTES de gastar tempo.
if [ "$SIMULAR" != 1 ] && ! git rev-parse -q --verify HEAD >/dev/null 2>&1; then
  say "(este repositorio ainda nao tem commits: pulei o teste de login)"
elif [ "$SIMULAR" != 1 ]; then
  if GIT_TERMINAL_PROMPT=0 git push -q --dry-run --no-verify --no-follow-tags --recurse-submodules=no "$REMOTE" "HEAD:refs/heads/zz-teste-de-acesso-nunca-sera-criada" > "$TMP/pushcheck" 2>&1; then
    say "Login no GitHub: ok (so testei, nada foi enviado)."
  else
    say "O git deste computador NAO conseguiu entrar no GitHub para enviar:"
    sed 's/^/   /' "$TMP/pushcheck" | tail -5
    die "Sem esse login nao da para guardar nada la. Faca o login (por exemplo:  gh auth login ) e rode de novo. Nada foi feito."
  fi
fi
say ""

# ---------------- 1) pasta do projeto ----------------
say "1) Arquivos da pasta do projeto que mudaram ou sao novos"
while IFS= read -r -d '' f; do [ -n "$f" ] && gate_file "$f" "projeto/$f" alterado; done < <(git diff HEAD --name-only -z)
while IFS= read -r -d '' f; do [ -n "$f" ] && gate_file "$f" "projeto/$f" novo; done < <(git ls-files --others --exclude-standard -z)

# ---------------- 2) commits locais e branches locais (viram .patch) ----------------
say "2) Commits locais ainda nao enviados e branches so locais (viram arquivos .patch)"
base_ref="refs/remotes/$REMOTE/$BASE_BRANCH"
if git rev-parse -q --verify "$base_ref" >/dev/null; then
  while IFS= read -r b; do
    [ -z "$b" ] && continue
    if git rev-parse -q --verify "refs/remotes/$REMOTE/$b" >/dev/null; then ref="refs/remotes/$REMOTE/$b"; else ref="$base_ref"; fi
    mb="$(git merge-base "$ref" "refs/heads/$b" 2>/dev/null)" || continue
    [ "$mb" = "$(git rev-parse "refs/heads/$b")" ] && continue
    pn="branch-$(slugify "$b")-$(printf '%s' "$b" | sha1sum | cut -c1-6).patch"; p="$TMP/patch-$pn"
    git diff "$mb" "refs/heads/$b" 2>/dev/null | sed '/^index [0-9a-f]*[.][.][0-9a-f]*/d' > "$p" || continue
    excl_filter_patch "$p" || continue
    [ -s "$p" ] || continue
    printf '%s\n' "$b" > "$TMP/nm.txt"; scan_text "$TMP/nm.txt" "nome da branch" >/dev/null || { say "      ! branch '$b': o nome parece sensivel"; SKIPPED+=("branch $b  (nome sensivel)"); continue; }
    gate_file "$p" "patches/$pn" novo && say "   + patches/$pn"
  done < <(git for-each-ref --format='%(refname:short)' refs/heads)
else
  say "   (nao achei $REMOTE/$BASE_BRANCH; pulei)"
fi

# ---------------- 3) stashes (viram .patch) ----------------
say "3) Stashes (rascunhos guardados com git stash)"
si=0
while IFS='|' read -r sha ref msg; do
  [ -z "$sha" ] && continue; si=$(( si + 1 ))
  if git rev-parse -q --verify "$sha^3" >/dev/null; then SKIPPED+=("$ref  (stash com arquivos nao rastreados: veja antes)"); continue; fi
  p="$TMP/stash-$si.patch"; git diff "$sha^1" "$sha" 2>/dev/null | sed '/^index [0-9a-f]*[.][.][0-9a-f]*/d' > "$p" || continue; excl_filter_patch "$p" || continue; [ -s "$p" ] || continue
  printf '%s\n' "$msg" > "$TMP/nm.txt"; scan_text "$TMP/nm.txt" "mensagem do stash" >/dev/null || { say "      ! $ref: a mensagem parece sensivel"; SKIPPED+=("$ref  (mensagem sensivel)"); continue; }
  gate_file "$p" "patches/stash-$si-$(slugify "$msg").patch" novo && say "   + patches/stash-$si-$(slugify "$msg").patch"
done < <(git stash list --format='%H|%gd|%gs')

# ---------------- 4) pastas de fora do projeto ----------------
say "4) Pastas de fora do projeto"
if [ -z "$EXTRAS" ]; then say "   nenhuma configurada"; else
  IFS=':' read -r -a extra_dirs <<< "$EXTRAS"
  used=()
  for d in "${extra_dirs[@]}"; do
    [ -n "$d" ] || continue
    [ -d "$d" ] || { say "   (nao existe: $d)"; continue; }
    d="$(cd "$d" && pwd -P)"; fname="$(basename "$d")"; k=1
    for u in "${used[@]:-}"; do [ "$u" = "$fname" ] && { k=$(( k + 1 )); fname="$(basename "$d")-$k"; }; done
    used+=("$fname"); say "   pasta: $fname"
    while IFS= read -r -d '' src; do
      rel="${src#"$d"/}"; gate_file "$src" "$fname/$rel" novo
    done < <(find "$d" \( -name '.*' -o -name __pycache__ -o -name node_modules -o -name venv -o -name logs -o -name log \) -prune -o -type f -print0)
  done
fi

# ---------------- plano ----------------
say ""
say "Ignorados em silencio (por seguranca): pastas ocultas, .git, venv, node_modules, __pycache__, logs, links simbolicos e o que o .gitignore exclui ($(git ls-files --others --ignored --exclude-standard 2>/dev/null | wc -l) arquivo(s) do projeto)."
say "== PLANO =="
say "Vai para a branch $OUT_BRANCH (historico proprio; NAO mexe na sua development): ${#NAMES[@]} arquivo(s), cerca de ${TOTAL_KB} KB"
for n in "${NAMES[@]:-}"; do [ -n "$n" ] && say "   + $n"; done
say "   + LEIA-ME.txt (gerado pelo script)"
say "Barrados (${#SKIPPED[@]}):"
for s in "${SKIPPED[@]:-}"; do [ -n "$s" ] && say "   - $s"; done
if [ "$TYPE_COUNT" -gt 0 ]; then
  say "Tipos que nunca sobem (binarios, logs, dados, modelos): $TYPE_COUNT arquivo(s). Mais comuns: $(sort "$TMP/ext.list" | uniq -c | sort -rn | head -6 | sed -E 's/^ *([0-9]+) (.*)$/\2 \1/' | paste -sd',' - | sed 's/,/, /g')"
fi
_u="${USER:-$(id -un 2>/dev/null)}"; hp=0
if [ -n "$_u" ]; then for sn in "${SNAPS[@]:-}"; do [ -n "$sn" ] && grep -a -q -F -e "/home/$_u/" -e '\Users\' -- "$sn" && hp=$(( hp + 1 )); done; fi
[ "$hp" -gt 0 ] && say "Aviso: $hp arquivo(s) aprovados mostram o caminho da sua pasta pessoal (/home/$_u/...). Isso fica publico; se nao quiser, use EXCLUIR."
[ "$EXCL_COUNT" -gt 0 ] && say "Deixados de fora por pedido seu (EXCLUIR): $EXCL_COUNT arquivo(s)"
for t in "${EXCL_TOK[@]:-}"; do [ -n "$t" ] && [ "${EXCL_HITS["$t"]:-0}" -eq 0 ] && say "   (EXCLUIR '$t' nao casou com nenhum arquivo ou pasta; confira o nome)"; done
if [ "${#LIB_HINT[@]}" -gt 0 ]; then
  say "Os arquivos marcados com ! acima foram barrados por parecer ter segredo, e-mail, termo privado ou numero longo."
  say "Se VOCE abriu um deles, conferiu o conteudo e quer enviar mesmo assim, rode de novo com LIBERAR='caminho' (so os que voce conferiu, separados por virgula; nunca todos de uma vez)."
fi
[ "${#NAMES[@]}" -gt 0 ] || { say "Nada a publicar."; exit 0; }
[ "$SIMULAR" = 1 ] && { say "(simulacao: nada foi enviado)"; exit 0; }

if [ "$PUBLICAR" != S ]; then
  if [ -t 0 ]; then
    printf '\nPublicar estes %s arquivo(s) no repositorio PUBLICO? (S/N) ' "${#NAMES[@]}"; read -r ans
    case "$ans" in S|s|Sim|sim) ;; *) die "Cancelado. Nada foi enviado." ;; esac
  else
    die "Sem terminal para confirmar. Rode no seu terminal, ou use PUBLICAR=S. Nada foi enviado."
  fi
fi

# ---------------- publicar (plumbing: nao toca na sua pasta nem no seu indice) ----------------
parent=""
git ls-remote --exit-code --heads "$REMOTE" "refs/heads/$OUT_BRANCH" >/dev/null 2>&1; rc=$?
case "$rc" in
  0) git fetch -q "$REMOTE" "refs/heads/$OUT_BRANCH" || die "Nao consegui baixar $OUT_BRANCH. Nada foi enviado."; parent="$(git rev-parse FETCH_HEAD)" ;;
  2) parent="" ;;
  *) die "Nao consegui consultar o GitHub. Nada foi enviado." ;;
esac

OKN=0
export GIT_INDEX_FILE="$TMP/index"
[ -n "$parent" ] && { git read-tree "$parent" || die "Falha ao ler a branch anterior. Nada foi enviado."; }
i=0
while [ "$i" -lt "${#NAMES[@]}" ]; do
  blob="$(git hash-object -w --no-filters -- "${SNAPS[$i]}" 2>/dev/null)"
  if [ -n "$blob" ] && git update-index --add --cacheinfo "${MODES[$i]},$blob,${NAMES[$i]}" 2>/dev/null; then OKN=$(( OKN + 1 )); else say "   ! nao consegui incluir (fica de fora): ${NAMES[$i]}"; fi
  i=$(( i + 1 ))
done
leia="$(printf 'Arquivos guardados da maquina (nao fazem parte do projeto principal).\nUltima atualizacao: %s\nCada arquivo passou por uma verificacao automatica e pela confirmacao do dono antes de subir.\nPastas: projeto/ = arquivos da pasta do projeto; patches/ = commits locais, branches e stashes; as demais = pastas de fora.\nPara restaurar uma pasta:  git fetch origin %s && git checkout FETCH_HEAD -- <pasta>\n' "$(date +%F)" "$OUT_BRANCH" | git hash-object -w --stdin)"
git update-index --add --cacheinfo "100644,$leia,LEIA-ME.txt"
tree="$(git write-tree)" || die "Falha ao montar a arvore. Nada foi enviado."
if [ -n "$parent" ] && [ "$tree" = "$(git rev-parse "$parent^{tree}")" ]; then say "A branch $OUT_BRANCH ja esta igual. Nada a enviar."; exit 0; fi
{
  echo "chore: store local files that exist only on the machine"; echo
  echo "Files: ${#NAMES[@]} (see the tree of the branch)"; echo
  echo "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
  echo "Claude-Session: https://claude.ai/code/session_01VPcNP9YxPfMSPZ1hq2VjMH"
} > "$TMP/msg"
commit="$(git commit-tree "$tree" ${parent:+-p "$parent"} -F "$TMP/msg")" || die "Falha ao criar o commit (o git sabe quem voce e? git config user.name / user.email). Nada foi enviado."
unset GIT_INDEX_FILE
if git push -q --no-verify --no-follow-tags --recurse-submodules=no "$REMOTE" "$commit:refs/heads/$OUT_BRANCH" 2>&1; then
  say ""
  say "PRONTO: ${OKN} arquivo(s) guardados na branch $OUT_BRANCH."
  say "Ver:  https://github.com/nanotoshio-dot/RD-Agent-Q-Lab/tree/$OUT_BRANCH"
  say "Nada foi apagado ou forcado, e a sua pasta e a sua development nao foram alteradas."
else
  die "O GitHub recusou o envio (veja a mensagem acima). Nada foi forcado e nada foi perdido: pode rodar de novo."
fi
