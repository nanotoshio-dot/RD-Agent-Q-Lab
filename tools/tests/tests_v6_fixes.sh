#!/usr/bin/env bash
# Testes da v6: cada achado da 4a verificacao (v5). Uso: bash tests_v6_fixes.sh <script>
SC=$(mktemp -d); trap 'rm -rf "$SC"' EXIT; F="$1"; T=$SC/v6t
fail=0; ok() { echo "  OK   $1"; }; ko() { echo "  FALHA $1"; fail=$((fail+1)); }
mkbase() {
  rm -rf "$T"; mkdir -p "$T/home"; cd "$T"
  git init -q --bare "$T/remote.git"; git init -q -b development work; cd work
  git config user.email t@t.t; git config user.name Teste
  git config url."$T/remote.git".insteadOf "https://github.com/nanotoshio-dot/RD-Agent-Q-Lab"; git remote add origin https://github.com/nanotoshio-dot/RD-Agent-Q-Lab
  echo base > a.md; git add -A; git commit -q -m base; git push -q origin development 2>/dev/null; cd "$T"
  E="$T/home/ext"; mkdir -p "$E"
}
PR='r3r|multivest|vantage'; export OK_PALAVRAS='advantage|advantages|disadvantage'
R() { HOME="$T/home" REPO="$T/work" EXTRAS="$E" PRIVATE_RE="$PR" "$@" bash "$F" 2>&1 </dev/null; }
appr() { sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | sed 's/^   + //'; }
# lista de amostras "nome|conteudo" (conteudo com \n e \x.. interpretados por printf %b)
put() { printf '%b\n' "$2" > "$E/$1"; }
V='Zq8xK2mPw9Lz'
echo "--- F1/F2: Markdown com enfeite e rotulo com palavras no meio"
mkbase
i=0; for l in "**Password**: $V" "**Password:** $V" "**Senha:** $V" "- **senha**: $V" "**API Key**: $V" "**Token:** $V" '`password`: '"$V" '`password` = `'"$V"'`' "<td>Password</td><td>$V</td>" "[password](x): $V" "**Password**:$V" "Senha do MT5: $V" "Senha da conta demo: $V" "Senha (demo): $V" "Password for MT5: $V" "Password - $V" "OpenAI API key: $V" "api key = $V" "Secret key: $V" "Private key: $V" "Access key: $V" "Chave de API: $V" "chave da API = $V" "Bearer: $V" "Auth code: $V"; do i=$((i+1)); put "m$i.md" "$l"; done
A=$(R env SIMULAR=1 | appr); n=0; for k in $(seq 1 $i); do printf '%s\n' "$A" | grep -qx "ext/m$k.md" && { ko "VAZOU: $(cat "$E/m$k.md")"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "todos os $i rotulos decorados ou com palavras no meio foram barrados"
echo "--- F3: chamadas e valores padrao em Python"
mkbase; i=0
for l in "os.environ.get(\"MT5_PASSWORD\", \"$V\")" "os.getenv(\"OPENAI_API_KEY\", \"$V\")" "os.environ[\"OPENROUTER_API_KEY\"] = \"$V\"" "os.environ.setdefault(\"OPENAI_API_KEY\", \"$V\")" "p.add_argument(\"--api-key\", default=\"$V\")" "requests.get(url, auth=(\"joao\",\"$V\"))" "HTTPBasicAuth(\"joao\",\"$V\")" "s.login(\"bot\",\"$V\")" "mt5.login(LOGIN, \"$V\", server)" "CREDS = (\"joao\",\"$V\")"; do i=$((i+1)); put "p$i.py" "$l"; done
A=$(R env SIMULAR=1 | appr); n=0; for k in $(seq 1 $i); do printf '%s\n' "$A" | grep -qx "ext/p$k.py" && { ko "VAZOU: $(cat "$E/p$k.py")"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "as $i formas de codigo foram barradas"
echo "--- F4: linha de comando e PowerShell"
mkbase; i=0
for l in "docker login -u joao -p $V" "curl --user joao:$V https://x" "curl -ujoao:$V https://x" "redis-cli -a $V" "gpg --passphrase Zqxkmpwlz" "setx OPENAI_API_KEY \"$V\"" "[Environment]::SetEnvironmentVariable(\"OPENAI_API_KEY\",\"$V\",\"User\")" "\$secure = ConvertTo-SecureString \"$V\" -AsPlainText -Force" "wandb login 0123456789abcdef0123456789abcdef01234567" "aws configure set aws_secret_access_key wJalrXUtnFEMIK7MDENG" "net use Z: \\\\\\\\srv\\\\share /user:joao $V"; do i=$((i+1)); put "c$i.sh" "$l"; done
A=$(R env SIMULAR=1 | appr); n=0; for k in $(seq 1 $i); do printf '%s\n' "$A" | grep -qx "ext/c$k.sh" && { ko "VAZOU: $(cat "$E/c$k.sh")"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "as $i formas de linha de comando foram barradas"
echo "--- F5/F10/F12/F13: nomes _KEY, URL ?key=, webhook, valores curtos, TOTP, e-mail 'at dot'"
mkbase; i=0
SLK=slack  # montado na hora: o texto do webhook falso nao fica literal no arquivo (o GitHub barra)
for l in "OPENAI_KEY = \"$V\"" "FMP_KEY = $V" "https://maps.example.com/api?key=Zq8xK2mPw9" "MT5PASS=$V" "master_key: $V" "HOOK = \"https://hooks.$SLK.com/services/T01AB2CDE3F/B04GH5IJK6L/Zq8xK2mPw9LzQr4tUv7WxYz1\"" "password = \"my pass phrase here\"" "password: 'two words'" "TOTP_SEED = \"JBSWY3DPEHPK3PXP\"" "joao.silva at gmail dot com"; do i=$((i+1)); put "k$i.txt" "$l"; done
A=$(R env SIMULAR=1 | appr); n=0; for k in $(seq 1 $i); do printf '%s\n' "$A" | grep -qx "ext/k$k.txt" && { ko "VAZOU: $(cat "$E/k$k.txt")"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "as $i formas variadas foram barradas"
echo "--- F11: espacos Unicode e caracteres invisiveis no rotulo"
mkbase
printf 'password\xc2\xa0= %s\n' "$V" > "$E/u1.txt"; printf 'pass\xe2\x80\x8bword = %s\n' "$V" > "$E/u2.txt"; printf 'api\xe2\x80\x8d_key = %s\n' "$V" > "$E/u3.txt"; printf 'senha\xe3\x80\x80= %s\n' "$V" > "$E/u4.txt"; printf 'pass\xc2\xadword = %s\n' "$V" > "$E/u5.txt"; printf 'pass\xef\xbb\xbfword = %s\n' "$V" > "$E/u6.txt"
A=$(R env SIMULAR=1 | appr); n=0; for k in 1 2 3 4 5 6; do printf '%s\n' "$A" | grep -qx "ext/u$k.txt" && { ko "VAZOU unicode u$k"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "6 variantes com Unicode barradas"
echo "--- F7/F8/R5-3: numero de conta em grupos e em forma de data"
mkbase; i=0
for l in 'Demo login: 5 123 456' 'login: 51 234 567' 'ACCOUNT_LOGIN = "51 234 567"' 'Conta demo MT5: 51 23 45 67' 'login 51 23 45 67 89' 'login: 51,23,45,67' 'login: 51_23_45_67' 'tel 01 23 45 67 89' 'login 51-234-567' 'ACCOUNT_NUMBER = 20240115' '{"account_id": 19980512}' 'MT5_ID = 20231105' 'user 20150312' 'usuario 19991231' 'cliente: 20150312' 'tel 20150312' 'mt5 201503121234'; do i=$((i+1)); put "a$i.txt" "$l"; done
A=$(R env SIMULAR=1 | appr); n=0; for k in $(seq 1 $i); do printf '%s\n' "$A" | grep -qx "ext/a$k.txt" && { ko "VAZOU: $(cat "$E/a$k.txt")"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "os $i layouts de conta/login foram barrados"
echo "--- benignos que NAO podem virar falso positivo"
mkbase; i=0
for l in 'key = lambda x: x[0]' 'cache_key = "abc"' 'for key in d.keys():' 'os.getenv("MODEL", "gpt-4o")' 'password reset instructions are below' 'Use a strong password manager' 'account: 100000000' 'telescope e cardinality' 'run_id = 20261128' 'date = 20261128 e 2026-11-28' 'headers = {"Authorization": f"Bearer {token}"}' 'secret: str' 'the token limit is 8192 per request' 'commit 85485af09e0d80d383a59e8ed608982f45a68ebe em rdagent/x.py' 'IC 0.0152, 0.0301 e 0.0494'; do i=$((i+1)); put "b$i.txt" "$l"; done
A=$(R env SIMULAR=1 | appr); n=0; for k in $(seq 1 $i); do printf '%s\n' "$A" | grep -qx "ext/b$k.txt" || { ko "barrado por engano: $(cat "$E/b$k.txt")"; n=$((n+1)); }; done; [ "$n" = 0 ] && ok "os $i benignos continuam aprovados"
echo "--- R5-1/R5-6: EXCLUIR com cabecalho de patch entre aspas e contagem por termo"
mkbase; printf 'ok\n' > "$E/ok.txt"
( cd "$T/work" && mkdir -p 'q"d' 'café' top && git switch -q -c feat && printf 'ZZLEAK5a\n' > 'q"d/ponte.py' && printf 'ZZLEAK5b\n' > 'café/ponte.py' && printf 'ZZLEAK5c\n' > top/ponte.py && printf 'KEEP_ME_QQ9\n' > top/ok.py && git add -A && git commit -q -m feat && git switch -q development )
OUT=$(R env SIMULAR=1 EXCLUIR='ponte.py'); R env PUBLICAR=S EXCLUIR='ponte.py' >/dev/null; Rm="$T/remote.git"; leak=0; keep=0
for o in $(git --git-dir=$Rm cat-file --batch-all-objects --batch-check | awk '$2=="blob"{print $1}'); do c=$(git --git-dir=$Rm cat-file -p $o); printf '%s' "$c" | grep -a -q 'ZZLEAK5' && leak=$((leak+1)); printf '%s' "$c" | grep -a -q 'KEEP_ME_QQ9' && keep=1; done
[ "$leak" = 0 ] && ok "arquivo de nome excluido nao vazou (nem com nome entre aspas ou acentuado)" || ko "VAZOU $leak blob(s) de ponte.py"
[ "$keep" = 1 ] && ok "o resto do patch continua indo" || ko "o patch inteiro sumiu"
printf '%s\n' "$OUT" | grep -q "nao casou" && ko "avisou 'nao casou' mesmo com casamentos dentro de patches" || ok "sem aviso falso de EXCLUIR sem efeito"
echo "--- aviso: caminho da pasta pessoal nos arquivos aprovados"
mkbase; printf 'caminho /home/%s/Projetos/x\n' "${USER:-root}" > "$E/p.txt"; printf 'limpo\n' > "$E/q.txt"
OUT=$(R env SIMULAR=1); printf '%s\n' "$OUT" | grep -q 'Aviso: 1 arquivo(s) aprovados mostram o caminho da sua pasta pessoal' && ok "avisa quando um arquivo aprovado mostra /home/usuario" || { ko "sem aviso de pasta pessoal"; printf '%s\n' "$OUT" | grep -i aviso; }
echo "=== falhas: $fail"
