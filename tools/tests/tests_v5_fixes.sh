#!/usr/bin/env bash
# Testes de cada falha achada pela 3a verificacao (v4.1) e corrigida na v5. Uso: bash tests_v5_fixes.sh <script>
SC=$(mktemp -d); trap 'rm -rf "$SC"' EXIT; F="$1"; T=$SC/v5t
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
blocked() { printf '%s\n' "$A" | grep -qx -- "ext/$1" && ko "VAZOU: $1 ($2)" || ok "barrado: $1 ($2)"; }
passed()  { printf '%s\n' "$A" | grep -qx -- "ext/$1" && ok "aprovado: $1 ($2)" || ko "barrado por engano: $1 ($2)"; }

echo "--- F1 critica: UTF-16 BOM + byte nulo nao pode esconder texto"
mkbase; w() { printf '%b' "$2" > "$E/$1"; }
printf '\xff\xfepassword = QQhunterZZ3b multivest abcd\n\0' > "$E/e3b.txt"
printf '\xff\xfeo\0k\0 password = QQhunterZZe1 vantage\n' > "$E/e1.txt"
printf '\xfe\xff\0o\0k password = QQhunterZZe2 multivest ab\n' > "$E/e2.txt"
printf '\xff\xfepas\0sword = QQhunterZZe4 vantage\n' > "$E/e4.txt"
printf 'texto' | iconv -t UTF-16 > "$E/ok16.txt"
printf '\xff\xfe\0\0password = QQhunterZZe5 multivest\n\0\0\0\0' > "$E/e5_utf32like.txt"
A=$(R env SIMULAR=1 | appr)
for f in e3b.txt e1.txt e2.txt e4.txt e5_utf32like.txt; do blocked "$f" "BOM+NUL"; done
passed ok16.txt "UTF-16 legitimo continua aprovado"

echo "--- F2: telefone/conta com 'decimal' na frente nao passa (regressao da v4.1)"
mkbase; E="$T/home/ext"
i=0; for l in 'tel 11.98765-4321' 'tel 11.98765 4321' 'ag 0001.12345-6' 'ag 0001.12345 6' 'x 1234.5678-9' 'x 5551.2345 678' 'x 12.3456 7890' 'x 12.34567 8901' 'x 123456.7890 12' 'x 12345.6789 0123' 'agencia 1234.56789-0' 'x 24276  93235.8717 - 74' 'x 3121.796223_34' 'x 5,791.1883_78' 'x 1234.5678,90' 'acct2.12345678' 'login2.87654321' 'conta1.12345678' 'user_1.5551234567' 'a1234.56789012'; do i=$((i+1)); printf '%s\n' "$l" > "$E/num$i.txt"; done
A=$(R env SIMULAR=1 | appr); for k in $(seq 1 $i); do blocked "num$k.txt" "$(cat "$E/num$k.txt")"; done
rm -f "$E"/num*.txt; j=0
for l in 'lambda_l1: 205.6999' 'IC 0.0152 0.0301 0.0494 0.0123456 0.0234567' '[0.1234567, 0.2345678, 0.3456789]' '[0.1234567,0.2345678,0.3456789]' 'x = -0.00123456789' 'v=1.2345678e-05' 'O IC foi 0.0152.' '{"a":0.1234567,"b":0.2345678}' '0.12345678901 0.23456789012 0.34567890123 0.45678901234 0.56789012345 0.67890123456'; do j=$((j+1)); printf '%s\n' "$l" > "$E/dec$j.txt"; done
A=$(R env SIMULAR=1 | appr); for k in $(seq 1 $j); do passed "dec$k.txt" "$(cat "$E/dec$k.txt")"; done

echo "--- F3 alta: Ctrl-C cancela de verdade (inclusive com PUBLICAR=S)"
mkbase; printf 'ok\n' > "$E/ok.txt"
mkdir -p "$T/fb2"; printf '#!/bin/sh\ncase "$*" in *",([0-9]{3})"*) sleep 8 ;; esac\nexec /usr/bin/sed "$@"\n' > "$T/fb2/sed"; chmod +x "$T/fb2/sed"
python3 -c "open('$E/slow.txt','w').write('x'*25000+' 1 2 3 4 5 6 7 8\n')"
CC=$(python3 - "$SC" "$T" "$F" <<'PY'
import os, signal, subprocess, sys, time
sc, T, F = sys.argv[1:4]
env = dict(os.environ, PATH=T+"/fb2:"+os.environ["PATH"], HOME=T+"/home", REPO=T+"/work", EXTRAS=T+"/home/ext", PRIVATE_RE="r3r|multivest|vantage", PUBLICAR="S", TEMPO_MAX="30")
p = subprocess.Popen(["bash", F], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
time.sleep(2.0)
os.killpg(p.pid, signal.SIGINT)     # o que o terminal faz no Ctrl-C
try:
    out = p.communicate(timeout=60)[0].decode(errors="replace")
except subprocess.TimeoutExpired:
    p.kill(); out = "TRAVOU"
print("rc=%s" % p.returncode); print("PRONTO" if "PRONTO" in out else "sem-PRONTO"); print("interrompido" if "Interrompido" in out else "sem-aviso")
PY
)
echo "$CC" | tr '\n' ' '; echo
printf '%s' "$CC" | grep -q 'rc=130' && ok "terminou com codigo 130 (interrompido)" || ko "nao terminou como interrompido"
printf '%s' "$CC" | grep -q 'sem-PRONTO' && ok "nao chegou a publicar" || ko "publicou depois do Ctrl-C"
printf '%s' "$CC" | grep -q 'interrompido' && ok "avisou que foi interrompido" || ko "sem aviso"
git --git-dir="$T/remote.git" branch --list 'maquina-arquivos' | grep -q . && ko "publicou apesar do Ctrl-C" || ok "nada foi publicado"
ls /tmp/tmp.* >/dev/null 2>&1 && echo "  (obs: sobraram pastas /tmp/tmp.* de outras execucoes)" || true

echo "--- F4 alta: tags locais nao sobem junto (push.followTags)"
mkbase; printf 'ok\n' > "$E/ok.txt"
( cd "$T/work" && git config push.followTags true && git tag -a rel-multivest -m 'release multivest vantage' && git tag -a v2 -m 'nota privada vantage' )
R env PUBLICAR=S >/dev/null
git --git-dir="$T/remote.git" tag -l | grep -q . && ko "tags foram publicadas: $(git --git-dir=$T/remote.git tag -l | tr '\n' ' ')" || ok "nenhuma tag publicada com push.followTags=true"
git --git-dir="$T/remote.git" branch --list maquina-arquivos | grep -q . && ok "a branch foi publicada normalmente" || ko "nao publicou"

echo "--- F5 alta: EXCLUIR vale tambem dentro dos patches de branches e stashes"
mkbase; printf 'ok\n' > "$E/ok.txt"
( cd "$T/work" && mkdir -p privado publico && echo base > privado/base.py && git add -A && git commit -q -m priv && git push -q origin development 2>/dev/null
  git switch -q -c feat && echo 'conteudo_secreto_do_privado_QQ1' > privado/x.py && echo 'conteudo_publico_QQ2' > publico/y.py && git add -A && git commit -q -m feat && git switch -q development
  echo 'stash_privado_QQ3' >> privado/base.py && git stash -q )
OUT=$(R env SIMULAR=1 EXCLUIR=privado); A=$(printf '%s\n' "$OUT" | appr)
R env PUBLICAR=S EXCLUIR=privado >/dev/null; Rm="$T/remote.git"; leak=0
for o in $(git --git-dir=$Rm cat-file --batch-all-objects --batch-check | awk '$2=="blob"{print $1}'); do git --git-dir=$Rm cat-file -p $o | grep -a -q -e 'conteudo_secreto_do_privado_QQ1' -e 'stash_privado_QQ3' && leak=$((leak+1)); done
[ "$leak" = 0 ] && ok "conteudo da pasta excluida nao chegou ao remoto" || ko "VAZOU conteudo de EXCLUIR dentro de patch ($leak blobs)"
for o in $(git --git-dir=$Rm cat-file --batch-all-objects --batch-check | awk '$2=="blob"{print $1}'); do git --git-dir=$Rm cat-file -p $o | grep -a -q 'conteudo_publico_QQ2' && pub=1; done
[ "${pub:-0}" = 1 ] && ok "a parte nao excluida do mesmo patch continua indo" || ko "o patch inteiro sumiu (so deveria sumir a parte excluida)"
printf '%s\n' "$OUT" | grep -q 'Deixados de fora por pedido seu (EXCLUIR): [1-9]' && ok "contagem de excluidos inclui as partes dos patches" || ko "sem contagem"

echo "--- F6 baixa: diff que falha nao aprova o arquivo (fail-closed)"
mkbase; printf 'ok\n' > "$E/ok.txt"; mkdir -p "$T/fb"; printf '#!/bin/sh\nexit 2\n' > "$T/fb/diff"; chmod +x "$T/fb/diff"
( cd "$T/work" && printf 'x = 1\n' > ok.py && git add ok.py && git commit -q -m ok && git push -q origin development 2>/dev/null; printf 'x = 1\npassword = "hunter22xx"\n' > ok.py )
OUT=$(PATH="$T/fb:$PATH" R env SIMULAR=1); printf '%s\n' "$OUT" | sed -n '/== PLANO/,/^Barrados/p' | grep -q 'projeto/ok.py' && ko "aprovou arquivo alterado com diff falhando" || ok "diff falhou: arquivo barrado"

echo "--- F7 baixa: pushurl / pushInsteadOf para outro lugar sao recusados"
mkbase; printf 'ok\n' > "$E/ok.txt"; git -C "$T/work" config remote.origin.pushurl "$T/outro.git"
OUT=$(R env SIMULAR=1 | head -3); printf '%s' "$OUT" | grep -q 'outro destino' && ok "pushurl estranha recusada" || ko "pushurl aceita: $OUT"
git -C "$T/work" config --unset remote.origin.pushurl; git -C "$T/work" config url."$T/outro/".pushInsteadOf "https://github.com/nanotoshio-dot/RD-Agent-Q-Lab"
OUT=$(R env SIMULAR=1 | head -3); printf '%s' "$OUT" | grep -q 'redirecionado para outro destino' && ok "pushInsteadOf estranho recusado" || ko "pushInsteadOf aceito: $OUT"
git -C "$T/work" config --unset-all url."$T/outro/".pushInsteadOf; git -C "$T/work" config url."git@github.com:".pushInsteadOf "https://github.com/"
OUT=$(R env SIMULAR=1 | head -3); printf '%s' "$OUT" | grep -q 'redirecionado' && ko "recusou pushInsteadOf legitimo (ssh do mesmo repositorio)" || ok "pushInsteadOf legitimo para o mesmo repositorio e aceito"

echo "--- F8 baixa: caracteres de controle em nomes; LIBERAR com virgula"
mkbase; printf 'ok\n' > "$E/ok.txt"; printf 'x\n' > "$E/z$(printf '\033')[1Aq.py"; printf 'x\n' > "$E/tab$(printf '\t')x.py"; printf 'segredo\n' > "$E/a,b.txt"
OUT=$(R env SIMULAR=1); A=$(printf '%s\n' "$OUT" | appr)
printf '%s' "$OUT" | grep -q $'\033' && ko "ESC apareceu na saida" || ok "nenhum ESC na saida"
printf '%s\n' "$A" | grep -q 'z.*q.py\|tab' && ko "nome com controle aprovado" || ok "nomes com controle barrados"
printf 'password = abcdefghijk\n' > "$E/a.txt"; printf 'password = abcdefghijk\n' > "$E/b.txt"; printf 'password = abcdefghijk\n' > "$E/a,b.txt"
A=$(R env SIMULAR=1 LIBERAR='ext/a.txt,ext/b.txt' | appr); printf '%s\n' "$A" | grep -qx 'ext/a,b.txt' && ko "LIBERAR liberou nome com virgula usando dois nomes" || ok "nome com virgula nao e liberado por LIBERAR"
printf '%s\n' "$A" | grep -qx 'ext/a.txt' && ok "LIBERAR normal funciona" || ko "LIBERAR normal quebrou"

echo "--- F9 baixa: sem commits; EXCLUIR que nao casa avisa"
mkbase; printf 'ok\n' > "$E/ok.txt"
OUT=$(R env SIMULAR=1 EXCLUIR=naoexiste); printf '%s\n' "$OUT" | grep -q "EXCLUIR 'naoexiste' nao casou" && ok "avisa quando EXCLUIR nao casou com nada" || ko "sem aviso de EXCLUIR sem efeito"
for v in ',' ' ' ' , '; do o=$(R env SIMULAR=1 EXCLUIR="$v" | head -2 | tr '\n' ' '); printf '%s' "$o" | grep -q 'vazio' && ok "EXCLUIR vazio ('$v') recusado" || ko "EXCLUIR vazio aceito ('$v')"; done
rm -rf "$T/nc"; mkdir -p "$T/nc"; ( cd "$T/nc" && git init -q -b development . && git config user.email t@t.t && git config user.name T && git config url."$T/remote.git".insteadOf "https://github.com/nanotoshio-dot/RD-Agent-Q-Lab" && git remote add origin https://github.com/nanotoshio-dot/RD-Agent-Q-Lab )
OUT=$(HOME="$T/home" REPO="$T/nc" EXTRAS="$E" PRIVATE_RE="$PR" PUBLICAR=S bash "$F" 2>&1 </dev/null | head -4); printf '%s' "$OUT" | grep -q 'ainda nao tem commits' && ok "repositorio sem commits: mensagem certa (nao fala em login)" || ko "sem commits: $OUT"

echo "--- G1 media: termos privados com varios separadores/invisiveis; e-mail partido; numero logo depois de 'login'; segredos sem ':'"
mkbase; E="$T/home/ext"; mkdir -p "$E"
printf 'B = ("multi"\n     "vest")\n' > "$E/t1.py"; printf 'multi    vest\n' > "$E/t2.txt"; printf 'Multi\xe2\x80\x8b\xe2\x80\x8b\xe2\x80\x8bvest\n' > "$E/t3.txt"; printf 'multi-\n    vest\n' > "$E/t4.txt"
printf 'contato joao\n@example.com\n' > "$E/m1.txt"; printf 'joao%%40example.com\n' > "$E/m2.txt"; printf 'joao [at] example.com\n' > "$E/m3.txt"
printf 'login 20150312\n' > "$E/n1.txt"; printf 'conta: 201503121234\n' > "$E/n2.txt"; printf 'account 19991231\n' > "$E/n3.txt"
printf '| password | QQhunterZZs1 |\n' > "$E/s1.md"; printf 'senha QQhunterZZs2\n' > "$E/s2.txt"; printf 'the password is QQhunterZZs3\n' > "$E/s3.txt"; printf 'access_key=QQhunterZZs5\n' > "$E/s5.txt"; printf 'SharedAccessKey=QQhunterZZs7\n' > "$E/s7.txt"; printf 'mysql -p QQhunterZZs19\n' > "$E/s19.sh"; printf 'sshpass -p QQhunterZZs20 ssh x\n' > "$E/s20.sh"; printf 'Credenciais: QQhunterZZs21\n' > "$E/s21.txt"; printf '{"cred":"QQhunterZZs23"}\n' > "$E/s23.json"
printf 'a senha do wifi e simples\npassword reset instructions\nthe password manager is nice\n' > "$E/benigno.txt"
A=$(R env SIMULAR=1 | appr)
for f in t1.py t2.txt t3.txt t4.txt m2.txt m3.txt n1.txt n2.txt n3.txt s1.md s2.txt s3.txt s5.txt s7.txt s19.sh s20.sh s21.txt s23.json; do blocked "$f" "$(head -c 40 "$E/$f" | tr '\n' '|')"; done
passed benigno.txt "prosa sem valor (nao vira falso positivo)"

echo "--- H: desempenho com a v5 (cadeias de 2 digitos ate o limite de 400 KB; muitos arquivos pequenos)"
mkbase; E="$T/home/ext"; mkdir -p "$E"
python3 - "$E" <<'PY'
import sys
d=sys.argv[1]
open(d+"/chain2.txt","w").write("1234"+" 56"*98000+"\n")      # ~390 KB
open(d+"/chain3.txt","w").write("123"+".45"*98000+"\n")
open(d+"/chain4.txt","w").write("1234"+"-56"*98000+"\n")
open(d+"/chain5.txt","w").write("12"+" 3"*190000+"\n")
PY
t0=$(date +%s); OUT=$(R env SIMULAR=1); t1=$(( $(date +%s) - t0 ))
[ "$t1" -le 20 ] && ok "4 cadeias de digitos (~390KB cada) conferidas em ${t1}s" || ko "cadeias demoraram ${t1}s"
printf '%s\n' "$OUT" | grep -q 'demora demais' && ko "algum arquivo estourou o tempo" || ok "nenhum estouro de tempo"
rm -f "$E"/chain*.txt; python3 -c "
import sys
for i in range(600): open('$E/f%d.txt'%i,'w').write('linha %d\n'%i)"
t0=$(date +%s); OUT=$(R env SIMULAR=1); t1=$(( $(date +%s) - t0 ))
A=$(printf '%s\n' "$OUT" | appr); n=$(printf '%s\n' "$A" | grep -c '^ext/f'); [ "$n" = 600 ] && ok "600 arquivos pequenos aprovados em ${t1}s" || ko "so $n de 600"
[ "$t1" -le 100 ] && ok "tempo por arquivo razoavel" || ko "600 arquivos levaram ${t1}s"

echo "--- I: nomes de patch unicos (duas branches com o mesmo comeco de nome)"
mkbase; printf 'ok\n' > "$E/ok.txt"; ( cd "$T/work" && for b in feature-uma-branch-com-nome-muito-comprido-aaaa feature-uma-branch-com-nome-muito-comprido-bbbb; do git switch -q -c "$b" development; echo "$b" > "x_$b.md"; git add -A; git commit -q -m "$b"; git switch -q development; done )
A=$(R env SIMULAR=1 | appr); [ "$(printf '%s\n' "$A" | grep -c '^patches/branch-feature')" = 2 ] && ok "duas branches de nome parecido geram dois patches" || ko "patches: $(printf '%s\n' "$A" | grep patches/ | tr '\n' ' ')"
echo "=== falhas: $fail"
