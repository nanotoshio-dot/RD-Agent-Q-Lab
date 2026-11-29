#!/usr/bin/env bash
# Testes extras da v4: decimais, EXCLUIR, resumo de tipos, dica de LIBERAR, pre-teste de login. Uso: bash tests_v4_extra.sh <script>
SC=$(mktemp -d); trap 'rm -rf "$SC"' EXIT; F="$1"; T=$SC/v4t; rm -rf "$T"; mkdir -p "$T/home"; cd "$T"
git init -q --bare remote.git; git init -q -b development work; cd work
git config user.email t@t.t; git config user.name Teste
git config url."$T/remote.git".insteadOf "https://github.com/nanotoshio-dot/RD-Agent-Q-Lab"; git remote add origin https://github.com/nanotoshio-dot/RD-Agent-Q-Lab
echo base > a.md; git add -A; git commit -q -m base; git push -q origin development 2>/dev/null
E="$T/home/ext"; mkdir -p "$E/ponte_mt5/scripts" "$E/head_core" "$E/sub/ponte_mt5" "$E/keep"; w() { printf '%b' "$2" > "$E/$1"; }
fail=0; ok() { echo "  OK   $1"; }; ko() { echo "  FALHA $1"; fail=$((fail+1)); }
# --- decimais que DEVEM passar
w d_lgb.yaml 'lambda_l1: 205.6999\nlambda_l2: 580.9768\ncolsample_bytree: 0.8879\n'
w d_json.json '{"IC": 0.0123456789012, "ir": -1.2345678e-05, "arr": [0.1234567, 0.2345678]}\n'
w d_space.txt '0.0152 0.0301 0.0494 0.0123456 0.0234567\n'
w d_sentence.md 'O IC foi 0.0152.\nEra 0.123456.\nMedia 0.1234567.\n'
w d_neg.txt 'x = -0.00123456789\ny=+3.14159265358979\n'
w d_multi.txt '0.12345678901 0.23456789012 0.34567890123\n'; w d_comma.txt '0.1234567,0.2345678,0.3456789\n'; w d_json2.json '{"a":0.1234567,"b":0.2345678,"c":[0.3456789,0.4567890]}\n'
DEC="d_lgb.yaml d_json.json d_space.txt d_sentence.md d_neg.txt d_multi.txt d_comma.txt d_json2.json"
# --- numeros que NAO podem passar
w n_login.txt 'login = 12345678.0\n'; w n_login2.txt 'login: 12345678.00\n'; w n_dotted.txt 'conta 1234.5678.90\n'; w n_cpf.md 'cpf 123.456.789-09\n'
w n_thou.txt 'saldo 1.234.567\n'; w n_decint.txt '1234567.8901\n'; w n_plain.txt 'acct 12345678\n'; w n_phone.md 'tel (11) 91234-5678\n'; w n_facct.txt 'account_number=12345678.123456\n'
w n_mixed.txt 'IC 0.0152 e conta 87654321\n'; w n_mixed2.txt 'x = 0.1234567 y = 12345678\n'
w n_dphone.md 'tel 11.91234.5678\n'; w n_dphone2.md 'tel 55.11.91234.5678\n'; w n_after.txt '0.12345678901 depois 87654321 e 0.23456789012\n'
NUM="n_dphone.md n_dphone2.md n_after.txt n_login.txt n_login2.txt n_dotted.txt n_cpf.md n_thou.txt n_decint.txt n_plain.txt n_phone.md n_facct.txt n_mixed.txt n_mixed2.txt"
# --- EXCLUIR
w ponte_mt5/ok.py 'x = 1\n'; w ponte_mt5/scripts/y.py 'x = 2\n'; w head_core/x.py 'x = 3\n'; w sub/ponte_mt5/z.py 'x = 4\n'; w keep/my_head_core.py 'x = 5\n'; w keep/ok.sh '#!/bin/sh\necho ok\n'; w ok_top.sh '#!/bin/sh\necho top\n'
# --- tipos que nunca sobem
printf 'x' > "$E/a.pkl"; printf 'x' > "$E/b.pkl"; printf 'x' > "$E/c.log"; printf 'x' > "$E/semext"
# --- nomes de arquivos sensiveis (so p/ checar a dica de LIBERAR)
w s_pass.txt 'password = "hunter22xx"\n'
PR='r3r|multivest|vantage'
R() { HOME="$T/home" REPO="$T/work" EXTRAS="$E" PRIVATE_RE="$PR" "$@" bash "$F" 2>&1 </dev/null; }
appr() { sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | sed 's/^   + //'; }
echo "--- 1) decimais passam / inteiros longos continuam barrados (sem EXCLUIR)"
OUT=$(R env SIMULAR=1); A=$(printf '%s\n' "$OUT" | appr)
for f in $DEC; do printf '%s\n' "$A" | grep -qx -- "ext/$f" && ok "decimal aprovado: $f" || ko "decimal barrado por engano: $f"; done
for f in $NUM; do printf '%s\n' "$A" | grep -qx -- "ext/$f" && ko "VAZOU numero: $f" || ok "numero barrado: $f"; done
printf '%s\n' "$A" | grep -qx -- 'ext/s_pass.txt' && ko "VAZOU senha" || ok "senha barrada"
echo "--- 2) EXCLUIR (varios nomes, qualquer nivel, sem diferenciar maiusculas)"
OUT=$(R env SIMULAR=1 EXCLUIR='Ponte_MT5, head_core'); A=$(printf '%s\n' "$OUT" | appr)
for f in ponte_mt5/ok.py ponte_mt5/scripts/y.py head_core/x.py sub/ponte_mt5/z.py; do printf '%s\n' "$A" | grep -qx -- "ext/$f" && ko "EXCLUIR falhou: $f" || ok "excluido: $f"; done
for f in keep/my_head_core.py keep/ok.sh ok_top.sh; do printf '%s\n' "$A" | grep -qx -- "ext/$f" && ok "mantido: $f" || ko "EXCLUIR exagerou: $f"; done
printf '%s\n' "$OUT" | grep -q 'Deixados de fora por pedido seu (EXCLUIR): 4 arquivo(s)' && ok "contagem de excluidos = 4" || { ko "contagem de excluidos"; printf '%s\n' "$OUT" | grep -i exclu | sed 's/^/     /'; }
printf '%s\n' "$OUT" | grep -q 'Fora da publicacao por pedido seu (EXCLUIR): ponte_mt5 head_core' && ok "aviso no inicio" || ko "aviso no inicio"
echo "--- 3) EXCLUIR invalido"
for bad in 'a/b' '.' '..' 'x;y' '$(id)'; do o=$(R env SIMULAR=1 EXCLUIR="$bad" | head -1); printf '%s' "$o" | grep -q 'EXCLUIR' && ok "recusou '$bad'" || ko "aceitou EXCLUIR='$bad' -> $o"; done
echo "--- 4) resumo de tipos e dica de LIBERAR"
OUT=$(R env SIMULAR=1)
printf '%s\n' "$OUT" | grep -q 'Tipos que nunca sobem.*: 4 arquivo(s)\. Mais comuns: .pkl 2' && ok "resumo de tipos (4 arquivos, .pkl 2)" || { ko "resumo de tipos"; printf '%s\n' "$OUT" | grep -i 'tipos' | sed 's/^/     /'; }
printf '%s\n' "$OUT" | grep -q 'semext\|a\.pkl\|c\.log' && ko "tipos listados um a um" || ok "tipos nao listados um a um"
printf '%s\n' "$OUT" | grep -c "LIBERAR='caminho'" | grep -qx 1 && ok "dica de LIBERAR curta" || ko "dica de LIBERAR"
printf '%s\n' "$OUT" | grep 'LIBERAR=' | grep -q 's_pass\|n_login\|ext/' && ko "dica de LIBERAR lista nomes" || ok "dica de LIBERAR nao lista nomes"
echo "--- 5) pre-teste de login (nao cria nada no remoto; hook pre-push do usuario que SEMPRE falha nao pode atrapalhar)"
printf '#!/bin/sh\nexit 1\n' > "$T/work/.git/hooks/pre-push"; chmod +x "$T/work/.git/hooks/pre-push"
OUT=$(R env PUBLICAR=S EXCLUIR='ponte_mt5,head_core'); printf '%s\n' "$OUT" | grep -q 'Login no GitHub: ok' && ok "login ok detectado" || { ko "login ok"; printf '%s\n' "$OUT" | head -5 | sed 's/^/     /'; }
git --git-dir="$T/remote.git" branch --list 'zz-teste*' | grep -q . && ko "o teste criou branch no remoto" || ok "teste de login nao criou branch"
git --git-dir="$T/remote.git" branch --list 'maquina-arquivos' | grep -q . && ok "maquina-arquivos publicada" || ko "nao publicou"
# remoto inalcancavel para push -> precisa recusar ANTES de varrer
git -C "$T/work" config remote.origin.pushurl "$T/nanotoshio-dot/rd-agent-q-lab-inexistente.git"
OUT=$(R env PUBLICAR=S); printf '%s\n' "$OUT" | grep -q 'NAO conseguiu entrar no GitHub' && ok "login falho recusado" || { ko "login falho nao recusado"; printf '%s\n' "$OUT" | head -6 | sed 's/^/     /'; }
printf '%s\n' "$OUT" | grep -q '== PLANO' && ko "varreu mesmo sem login" || ok "recusou antes da varredura"
OUT=$(R env SIMULAR=1); printf '%s\n' "$OUT" | grep -q '== PLANO' && ok "simulacao nao depende do login" || ko "simulacao quebrou"
git -C "$T/work" config --unset remote.origin.pushurl
echo "--- 6) banner"
R env SIMULAR=1 | head -1 | grep -q 'versao 6' && ok "banner versao 6" || ko "banner"
echo "=== falhas: $fail"
echo "--- 7) desempenho e fail-closed da normalizacao de numeros"
P=$(mktemp -d); mkdir -p "$P/e" "$P/bin" "$P/home"
python3 - "$P/e" <<'PY'
import random, sys
random.seed(3); d=sys.argv[1]
rows=["[%d, %.2f, %.2f, %.2f]" % (1700000000+i*60, 100+random.random()*5, 100+random.random()*5, 100+random.random()*5) for i in range(8000)]
open(d+"/big_ohlc.json","w").write("["+",".join(rows)+"]\n")
open(d+"/big_groups.txt","w").write("".join(random.choice(["1,234","12,345","123.456","1_234","123 45","1234-56"])+random.choice([" ",";",","]) for _ in range(30000))+"\n")
open(d+"/big_csv.txt","w").write(",".join(str(random.randint(100,999)) for _ in range(80000))+"\n")
open(d+"/clean.txt","w").write("x"*25000+" a 1 2 3 4 5 6 7 8 b\n")
PY
t0=$(date +%s); OUT=$(HOME="$P/home" REPO="$T/work" EXTRAS="$P/e" PRIVATE_RE="$PR" SIMULAR=1 bash "$F" 2>&1 </dev/null); t1=$(( $(date +%s) - t0 ))
[ "$t1" -le 30 ] && ok "3 arquivos de linha unica (~400KB) conferidos em ${t1}s" || ko "demorou ${t1}s"
printf '%s\n' "$OUT" | sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | grep -q 'e/clean.txt' && ok "arquivo limpo aprovado" || ko "limpo barrado"
for b in big_ohlc.json big_groups.txt big_csv.txt; do printf '%s\n' "$OUT" | sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | grep -q "e/$b" && ko "numeros longos aprovados: $b" || ok "barrado: $b"; done
# sed falhando no meio do pipeline (fail-closed): um sed falso que da erro no estagio ':d'
cat > "$P/bin/sed" <<'SH'
#!/bin/sh
case "$*" in *"_([0-9]{3})"*) exit 3 ;; esac
exec /usr/bin/sed "$@"
SH
chmod +x "$P/bin/sed"; rm -f "$P/e/big_"*
OUT=$(PATH="$P/bin:$PATH" HOME="$P/home" REPO="$T/work" EXTRAS="$P/e" PRIVATE_RE="$PR" SIMULAR=1 bash "$F" 2>&1 </dev/null)
printf '%s\n' "$OUT" | sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | grep -q 'e/clean.txt' && ko "aprovou mesmo com a normalizacao falhando" || ok "normalizacao falhou -> arquivo barrado (fail-closed)"
# estouro de tempo: sed falso que dorme no estagio ':c' e TEMPO_MAX=2
cat > "$P/bin/sed" <<'SH'
#!/bin/sh
case "$*" in *",([0-9]{3})"*) sleep 6 ;; esac
exec /usr/bin/sed "$@"
SH
t0=$(date +%s); OUT=$(PATH="$P/bin:$PATH" TEMPO_MAX=2 HOME="$P/home" REPO="$T/work" EXTRAS="$P/e" PRIVATE_RE="$PR" SIMULAR=1 bash "$F" 2>&1 </dev/null); t1=$(( $(date +%s) - t0 ))
printf '%s\n' "$OUT" | sed -n '/== PLANO/,/^Barrados/p' | grep -E '^   \+ ' | grep -q 'e/clean.txt' && ko "aprovou apos estourar o tempo" || ok "estourou o tempo -> arquivo barrado (${t1}s)"
printf '%s\n' "$OUT" | grep -q 'demora demais\|o nome tem termo privado' && ok "motivo mostrado (barrado ao conferir o nome/numeros)" || ko "sem motivo"
for bad in 0 abc -1 ''; do o=$(HOME="$P/home" REPO="$T/work" EXTRAS="$P/e" PRIVATE_RE="$PR" TEMPO_MAX="$bad" SIMULAR=1 bash "$F" 2>&1 </dev/null | head -1); [ -z "$bad" ] && { ok "TEMPO_MAX vazio = padrao"; continue; }; printf '%s' "$o" | grep -q 'TEMPO_MAX' && ok "recusou TEMPO_MAX='$bad'" || ko "aceitou TEMPO_MAX='$bad'"; done
rm -rf "$P"
echo "=== falhas (total): $fail"
