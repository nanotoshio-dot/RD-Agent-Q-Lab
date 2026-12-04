#!/usr/bin/env bash
# Testa o atualizar_bot.sh com um GitHub falso (um repositorio local) numa area temporaria. Nada fora dela e tocado.
# Uso: tools/rd_mt5/tests/teste_atualizar_bot.sh (alguns segundos)
set -uo pipefail
ORIG=$(dirname "$(dirname "$(readlink -f "$0")")")
S=$(mktemp -d /tmp/rd_teste_bot.XXXXXX) || exit 1
[ -n "$S" ] && [ -d "$S" ] || exit 1
REAL_PY=${REAL_PY:-$(command -v python3)}
export REAL_PY RD_DADOS=$S/q RD_ESTADO=$S/estado RD_CHAVES=$S/chaves RD_PYTHON=$S/bin/python FAKE_LIBS=$S/libs_ok
export GIT_AUTHOR_NAME=teste GIT_AUTHOR_EMAIL=teste@example.invalid
export GIT_COMMITTER_NAME=teste GIT_COMMITTER_EMAIL=teste@example.invalid GIT_CONFIG_GLOBAL=/dev/null
unset RD_PROJETO
mkdir -p "$S/bin" "$S/q/us_data_2026/calendars"
# o Python do projeto falso: "-c" confere as bibliotecas (o arquivo FAKE_LIBS diz se estao instaladas)
cat > "$S/bin/python" <<'FIM'
#!/usr/bin/env bash
if [ "$1" = -c ]; then [ -e "$FAKE_LIBS" ]; exit; fi
exec "$REAL_PY" "$@"
FIM
chmod +x "$S/bin/python"
touch "$FAKE_LIBS"
"$REAL_PY" - "$S/q/us_data_2026/calendars/day.txt" <<'FIM'
import datetime, sys
day, days = datetime.date(2008, 12, 29), []
while day <= datetime.date(2026, 11, 30):
    if day.weekday() < 5:
        days.append(day.isoformat())
    day += datetime.timedelta(days=1)
open(sys.argv[1], "w").write("\n".join(days) + "\n")
FIM
git init -q --bare -b main "$S/github.git"
git clone -q "$S/github.git" "$S/pc" 2> /dev/null
mkdir -p "$S/pc/tools/rd_mt5"
cp "$ORIG"/*.py "$ORIG"/*.sh "$S/pc/tools/rd_mt5/"
(cd "$S/pc" && git add -A && git commit -q -m v1 && git push -q origin main)
git clone -q "$S/github.git" "$S/outro"
(cd "$S/outro" && echo v2 > NOVO.txt && git add NOVO.txt && git commit -q -m v2 && git push -q origin main)

FALHAS=0
rodar() {  # roda como a primeira vez: o script vem do GitHub, pela entrada padrao
    (cd "$S/pc/tools" && git fetch -q origin main && git show origin/main:tools/rd_mt5/atualizar_bot.sh | bash) \
        > "$S/janela" 2>&1
    RC=$?
}
ver() {
    local d=$1
    shift
    if "$@"; then echo "  ok    $d"; else echo "  FALHA $d"; FALHAS=$((FALHAS + 1)); fi
}
versao() { [ "$(git -C "$S/pc" log -1 --format=%s)" = "$1" ]; }

echo "1. ramo que nao e o main"
git -C "$S/pc" switch -q -c outro
rodar
ver "rc != 0" [ "$RC" != 0 ]
ver "explica" grep -q "esta no ramo outro" "$S/janela"
ver "nada mudou" versao v1
git -C "$S/pc" switch -q main

echo "2. arquivo do projeto alterado aqui"
echo "# mudanca local" >> "$S/pc/tools/rd_mt5/comum.sh"
rodar
ver "rc != 0" [ "$RC" != 0 ]
ver "mostra o arquivo" grep -q "tools/rd_mt5/comum.sh" "$S/janela"
ver "nada mudou" versao v1
ver "mudanca local intacta" grep -q "mudanca local" "$S/pc/tools/rd_mt5/comum.sh"
git -C "$S/pc" checkout -q -- tools/rd_mt5/comum.sh

echo "3. atualiza e mostra a simulacao"
echo "arquivo que nao e do projeto" > "$S/pc/anotacoes.txt"
rodar
ver "rc 0" [ "$RC" = 0 ]
ver "versao nova" versao v2
ver "diz de onde para onde" grep -q "Bot atualizado:" "$S/janela"
ver "simulacao sem chamar IA" grep -q "nenhum fornecedor foi chamado" "$S/janela"
ver "sem chave" grep -q "Chaves de IA: Ordem da pesquisa: nenhuma" "$S/janela"
ver "arquivo alheio intacto" [ -f "$S/pc/anotacoes.txt" ]

echo "4. de novo: nada a fazer"
rodar
ver "rc 0" [ "$RC" = 0 ]
ver "ja estava" grep -q "ja estava na versao do GitHub" "$S/janela"

echo "5. o main daqui e o do GitHub seguiram caminhos diferentes"
(cd "$S/pc" && echo aqui > LOCAL.txt && git add LOCAL.txt && git commit -q -m local)
(cd "$S/outro" && git pull -q && echo v3 > V3.txt && git add V3.txt && git commit -q -m v3 && git push -q origin main)
rodar
ver "rc != 0" [ "$RC" != 0 ]
ver "explica" grep -q "seguiram caminhos diferentes" "$S/janela"
ver "commit local intacto" versao local
git -C "$S/pc" reset -q --hard origin/main~1

echo "6. falta biblioteca no Python do projeto"
rm -f "$FAKE_LIBS"
rodar
ver "rc != 0" [ "$RC" != 0 ]
ver "explica" grep -q "falta biblioteca" "$S/janela"

if [ "$FALHAS" = 0 ]; then
    echo "TODOS OS TESTES PASSARAM"
    rm -rf -- "$S"
else
    echo "$FALHAS FALHA(S); area mantida em $S"
fi
exit "$FALHAS"
