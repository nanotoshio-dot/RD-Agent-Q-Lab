#!/usr/bin/env bash
# Bateria de testes do guardar_maquina (v3). Uso: bash tests_guardar.sh <script>
SC=$(mktemp -d); trap 'rm -rf "$SC"' EXIT; F="$1"; T=$SC/v3t; rm -rf "$T"; mkdir -p "$T/home"; cd "$T"
git init -q --bare remote.git; git init -q -b development work; cd work
git config user.email t@t.t; git config user.name Teste
git config url."$T/remote.git".insteadOf "https://github.com/nanotoshio-dot/RD-Agent-Q-Lab"; git remote add origin https://github.com/nanotoshio-dot/RD-Agent-Q-Lab
mkdir -p tools/rd_mt5 rdagent; printf '.env\nlog/\n' > .gitignore
echo 'extra_volumes: dict = {}' > rdagent/conf.py
printf '# readme\nSetThreadExecutionState([uint32]2147483649)\n' > tools/rd_mt5/README.md
echo 'x = 1' > tools/rd_mt5/loc.py; echo 'ok' > tools/rd_mt5/note.md
git add -A; git commit -q -m base; git push -q origin development 2>/dev/null
# B2: segredo num commit LOCAL ainda nao enviado, depois uma linha limpa acrescentada (arquivo rastreado "alterado")
printf 'x = 1\nmultivest broker\nacct = 12345678\n' > tools/rd_mt5/loc.py; git add -A; git commit -q -m "local sem push"
echo 'y = 2' >> tools/rd_mt5/loc.py
# arquivo rastreado limpo + constante de 10 digitos que JA esta publica (nao pode virar falso positivo)
echo 'extra_volumes: Optional[dict] = None' > rdagent/conf.py
echo 'mais uma linha segura' >> tools/rd_mt5/README.md
# branch local que carrega um arquivo .env e um .netrc (nome de credencial dentro do patch)
git switch -q -c feat-env; echo 'A=1' > .env.prod; echo 'machine x login y' > netrc.txt; git add -f .env.prod netrc.txt; git commit -q -m "env"; git switch -q development
# nome sensivel liberado por mim
echo 'nada demais' > tools/rd_mt5/multivest_notas.md
E="$T/home/ext"; mkdir -p "$E/sub"; w() { printf '%b' "$2" > "$E/$1"; }
SENS=""; add() { SENS="$SENS $1"; w "$1" "$2"; }
add s_aws.sh 'export AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY\n'; add s_basic.txt 'Authorization: Basic dXNlcjpwYXNzd29yZDEyMzQ1\n'; add s_url.txt 'url = https://user:pa55w0rd@host.example.com/x\n'
add s_dsn.py 'DSN="postgres://admin:S3cretPw@db.example.com:5432/x"\n'; add s_mongo.txt 'mongodb+srv://u:p@c.mongodb.net/db\n'; add s_curl.txt 'curl -u admin:abcdefgh https://x\n'
add s_pwshort.txt 'PASSWORD = "x7Y!z"\n'; add s_pwsym.txt 'password = $ecretP@ss!\n'; add s_pwsp.txt 'password = "p@ss w0rd!"\n'; add s_azure.txt 'client_secret ~ q8Q~abcdefghijklmnopqrstuvwxyz\n'
add s_split.txt 'token\n=\nabcdefghijklmnop\n'; add s_paren.py 'password = (\n "hunter2hunter2"\n)\n'; add s_pass.txt 'pass: abcdefghijkl\n'; add s_psw.txt 'psw=abcdefghij\n'; add s_cred.txt 'credential=abcdefghij\n'; add s_auth.txt 'auth=abcdefghij\n'
add s_ya29.txt 'ya29.a0AfH6SMBabcdefghijklmnop\n'; add s_skant.txt 'sk-ant-api03-abc\n'
add s_acct1.txt 'account 1234 5678 90\n'; add s_acct2.txt 'account 1234-5678-90\n'; add s_acct3.txt 'conta 12.345.678\n'; add s_acct13.txt 'acct 1234567890123\n'; add s_cpf.md 'cpf 123.456.789-09\n'; add s_phone.md 'tel +55 11 91234-5678\n'; add s_email.md 'contato joao@example.com\n'
add s_priv1.txt 'broker V a n t a g e\n'; add s_priv2.txt 'multi-vest robot\n'; add s_priv3.txt 'Multi\xe2\x80\x8bvest\n'; add s_priv4.txt 'projeto R3R aqui\n'
# ---- rodada 2 ----
add r2_lastterm.txt 'so o ultimo termo: vantage\n'; add r2_pass1.txt 'passphrase = "correct horse battery"\n'; add r2_authkey.txt 'auth_key = "Zk39sdf8sd7f8sd7f8"\n'; add r2_mnem.txt 'mnemonic = "witch collapse practice feed shame"\n'
add r2_pw.txt 'pw = "hunter22xx"\n'; add r2_p4.txt 'p4ssw0rd = "hunter22xx"\n'; add r2_pword.txt 'pass_word = "hunter22xx"\n'; add r2_lic.txt 'license_key = "ABCD-EFGH-IJKL"\n'; add r2_list.txt 'secrets = ["abcd1234efgh"]\n'
add r2_arrow.txt 'user_pwd -> "abc123xyz"\n'; add r2_fat.txt "token_value => 'abcd1234efgh'\n"; add r2_rk.txt 'rk_live_abcdefghijklmnop\n'; add r2_wif.txt '5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ\n'; add r2_pin.txt 'trade_pin = 482193\n'
add r2_n1.txt 'conta = "123456-7"\n'; add r2_n2.txt 'acct 2012030199\n'; add r2_n3.txt 'id: 2012-3456789\n'; add r2_n4.txt 'n = 1_234_567\n'; add r2_n5.txt 'acc=1,234,567\n'; add r2_n6.txt '12-34-56-78-90\n'
add r2_camel.py 'class MultiVestBroker: pass\n'; add r2_glue1.py 'import multivestfoo\n'; add r2_glue2.py 'xmultivest = 1\n'; add r2_glue3.py 'vantagepoint=1\n'; add r2_split.txt 'multi\nvest\n'
printf 'password = abcdefghijkl\nmultivest\n' | iconv -t UTF-16 > "$E/s_u16.txt"; SENS="$SENS s_u16.txt"
printf 'x\0\npassword=abcdefghijk multivest\n' > "$E/s_nul.txt"; SENS="$SENS s_nul.txt"
w credentials.txt 'user=bob\n'; w my.pem.txt 'x\n'; SENS="$SENS credentials.txt my.pem.txt"
BEN=""; ben() { BEN="$BEN|$1"; w "$1" "$2"; }
ben ok.sh '#!/bin/sh\necho ciclo\n'; ben notes.md '# notas\nteste de 2020-2024, rodada 20261128_1832, IC 0.0152, 1000000 linhas, commit 85485af\nNo advantage has been demonstrated. disadvantage tambem.\n'
ben "sub/espaco.py" 'print("ola")\nmax_tokens = 100\nauthor = "Nano Toshio"\ng_login = AccountInfoInteger(ACCOUNT_LOGIN)\nseed = 42\npin_memory=True\nnp.random.seed(1234)\n'
ben b_sha.md 'commit 85485af09e0d80d383a59e8ed608982f45a68ebe e rdagent/scenarios/qlib/experiment/model_template/read_exp_res.py\n'; ben b_float.md 'IC 0.0152, 0.0301, 0.0494 e 5.23% 4.95%\n'
printf 'texto benigno\n' | iconv -t UTF-16 > "$E/b_u16.txt"; BEN="$BEN|b_u16.txt"
PR='r3r|multivest|vantage'; export OK_PALAVRAS='advantage|advantages|disadvantage|disadvantages|advantageous'
R() { HOME="$T/home" REPO="$T/work" EXTRAS="$E" PRIVATE_RE="$PR" "$@" bash "$F" 2>&1 </dev/null; }
OUT=$(R env SIMULAR=1); PLAN=$(printf '%s\n' "$OUT" | sed -n '/== PLANO/,/^Barrados/p')
APPR=$(printf '%s\n' "$PLAN" | grep -E '^   \+ ' | sed 's/^   + //')
leaked=0; for s in $SENS; do printf '%s\n' "$APPR" | grep -qx -- "ext/$s" && { echo "  VAZOU (extras): $s"; leaked=$((leaked+1)); }; done
wrong=0; IFS='|' read -ra B <<< "${BEN#|}"; for b in "${B[@]}"; do printf '%s\n' "$APPR" | grep -qxF -- "ext/$b" || { echo "  BENIGNO BARRADO: $b"; wrong=$((wrong+1)); }; done
echo "extras: sensiveis=$(echo $SENS | wc -w) vazaram=$leaked | benignos=${#B[@]} barrados_por_engano=$wrong"
echo "--- projeto/patches (plano):"; printf '%s\n' "$PLAN" | grep -E 'projeto/|patches/' | sed 's/^/  /'
printf '%s\n' "$APPR" | grep -q 'projeto/tools/rd_mt5/loc.py' && echo "  FALHA B2: loc.py (segredo em commit local) FOI APROVADO" || echo "  OK B2: loc.py barrado (baseline = origin)"
printf '%s\n' "$APPR" | grep -q 'projeto/tools/rd_mt5/README.md' && echo "  OK: README.md aprovado (constante antiga ja publica nao e falso positivo)" || echo "  FALHA: README barrado por engano"
printf '%s\n' "$APPR" | grep -q 'branch-feat-env' && echo "  FALHA B3: patch com .env/netrc APROVADO" || echo "  OK B3: patch com .env/netrc barrado"
echo "--- publicacao real + varredura de TODOS os blobs do remoto:"
R env PUBLICAR=S LIBERAR='projeto/tools/rd_mt5/multivest_notas.md' | tail -4 | sed 's/^/  /'
Rm="$T/remote.git"; bad=0
for needle in 'multivest broker' 'acct = 12345678' 'wJalrXUtnFEMI' 'pa55w0rd' 'S3cretPw' 'x7Y!z' 'hunter2' 'hunter22' 'abcd1234efgh' 'correct horse' 'witch collapse' 'Zk39sdf8' 'rk_live_' '5HueCGU8' '482193' 'passphrase' 'abcdefghijkl' 'machine x login'; do
  n=0; for o in $(git --git-dir=$Rm cat-file --batch-all-objects --batch-check | awk '$2=="blob"{print $1}'); do git --git-dir=$Rm cat-file -p $o | grep -a -i -q -F -e "$needle" && n=$((n+1)); done; [ $n -gt 0 ] && { echo "  VAZOU NO REMOTO: '$needle' em $n blob(s)"; bad=$((bad+1)); }
done; echo "  segredos encontrados no remoto: $bad"
echo "  mensagem do commit: $(git --git-dir=$Rm log -1 --format=%B maquina-arquivos | head -3 | tr '\n' '|')"
echo "  liberado entrou? $(git --git-dir=$Rm ls-tree -r --name-only maquina-arquivos | grep -c multivest_notas)"
echo "  development do remoto intacta? $(git --git-dir=$Rm log --format=%s development | tr '\n' '|')"
R env PUBLICAR=S | tail -2 | sed 's/^/  2a vez: /'
echo "--- lista de termos: ultimo termo vale (3 termos, CRLF+BOM)?"
H=$(mktemp -d); printf '\xef\xbb\xbfzzumzz\r\nzzdoiszz\r\nzztreszz\r\n' > "$H/.rd_termos_privados"; mkdir -p "$H/e"; for t in zzumzz zzdoiszz zztreszz; do echo "x $t y" > "$H/e/$t.md"; done; echo limpo > "$H/e/c.md"
HOME="$H" REPO="$T/work" EXTRAS="$H/e" SIMULAR=1 bash "$F" 2>&1 </dev/null | sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | sed 's/^/  aprovado: /'; rm -rf "$H"
echo "--- regex/termo invalido e lista vazia:"; HOME="$T/home" REPO="$T/work" EXTRAS="$E" PRIVATE_RE='multivest(' SIMULAR=1 bash "$F" 2>&1 </dev/null | head -1 | sed 's/^/  /'
HOME="$T/home" REPO="$T/work" EXTRAS="$E" SIMULAR=1 bash "$F" 2>&1 </dev/null | head -1 | sed 's/^/  /'
echo "--- meu repositorio de teste continua intacto? stashes=$(cd $T/work; git stash list | wc -l) branch=$(cd $T/work; git rev-parse --abbrev-ref HEAD) aheads=$(cd $T/work; git rev-list --count origin/development..HEAD)"
