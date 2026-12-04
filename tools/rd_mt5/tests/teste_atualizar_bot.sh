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
echo '*.log' > "$S/pc/.gitignore"
(cd "$S/pc" && git add -A && git commit -q -m v1 && git push -q origin main)
git clone -q "$S/github.git" "$S/outro"
# o main novo traz arquivos onde o computador tem coisas que nao estao no git (veja o caso 1)
(cd "$S/outro" && echo v2 > NOVO.txt && mkdir -p dados pasta && echo "do main" > dados/registro.log &&
    echo "do main" > pasta/arquivo.txt && git add NOVO.txt pasta && git add -f dados/registro.log &&
    git commit -q -m v2 && git push -q origin main)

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
ramo() { [ "$(git -C "$S/pc" rev-parse --abbrev-ref HEAD)" = "$1" ]; }
limpa() { [ -z "$(git -C "$S/pc" status --porcelain --untracked-files=no)" ]; }
guardados() { git -C "$S/pc" for-each-ref --format='%(refname:short)' 'refs/heads/guardado-*' | grep -c .; }
guardado_da_janela() { sed -n 's/.*ficaram no ramo \(guardado-[0-9-]*\):.*/\1/p' "$S/janela"; }
no_ramo() { git -C "$S/pc" show "$1:$2" 2> /dev/null | grep -q "$3"; }

echo "1. outro ramo, com commit, mudancas e arquivos fora do git no caminho do main"
git -C "$S/pc" switch -q -c development
(cd "$S/pc" && echo dev > LOCAL_DEV.txt && git add LOCAL_DEV.txt && git commit -q -m "local dev")
DEV=$(git -C "$S/pc" rev-parse development)
echo "# mudanca local" >> "$S/pc/tools/rd_mt5/comum.sh"
(cd "$S/pc" && echo nova > NOVA_LOCAL.txt && git add NOVA_LOCAL.txt)
echo "arquivo que nao e do projeto" > "$S/pc/anotacoes.txt"
echo meu > "$S/pc/NOVO.txt"
mkdir -p "$S/pc/dados" && echo "meu log" > "$S/pc/dados/registro.log"
echo "meu arquivo" > "$S/pc/pasta"
rodar
G=$(guardado_da_janela)
A=$S/estado/guardado/$G
ver "rc 0" [ "$RC" = 0 ]
ver "agora no main" ramo main
ver "versao nova" versao v2
ver "pasta igual ao GitHub" limpa
ver "development intacto" [ "$(git -C "$S/pc" rev-parse development)" = "$DEV" ]
ver "um ramo guardado" [ "$(guardados)" = 1 ]
ver "guardado em cima do development" [ "$(git -C "$S/pc" rev-parse "$G^" 2> /dev/null)" = "$DEV" ]
ver "mudanca guardada" no_ramo "$G" tools/rd_mt5/comum.sh "mudanca local"
ver "arquivo novo guardado" no_ramo "$G" NOVA_LOCAL.txt nova
ver "arquivo alheio intacto" grep -q "nao e do projeto" "$S/pc/anotacoes.txt"
ver "arquivo daqui afastado" grep -qx meu "$A/NOVO.txt"
ver "arquivo do main no lugar" grep -qx v2 "$S/pc/NOVO.txt"
ver "arquivo ignorado afastado" grep -qx "meu log" "$A/dados/registro.log"
ver "e o do main no lugar" grep -qx "do main" "$S/pc/dados/registro.log"
ver "arquivo onde o main tem pasta afastado" grep -qx "meu arquivo" "$A/pasta"
ver "e a pasta do main no lugar" grep -qx "do main" "$S/pc/pasta/arquivo.txt"
ver "diz que o ramo ficou" grep -q "o ramo development continua aqui" "$S/janela"
ver "diz o ramo guardado" grep -q "comum.sh" "$S/janela"
ver "diz a pasta" grep -q "3 arquivo(s) ou pasta(s)" "$S/janela"
ver "diz de onde para onde" grep -q "Bot atualizado:" "$S/janela"
ver "simulacao sem chamar IA" grep -q "nenhum fornecedor foi chamado" "$S/janela"
ver "sem chave" grep -q "Chaves de IA: Ordem da pesquisa: nenhuma" "$S/janela"

echo "2. de novo: nada a fazer"
rodar
ver "rc 0" [ "$RC" = 0 ]
ver "ja estava" grep -q "ja estava na versao do GitHub" "$S/janela"
ver "nada guardado de novo" [ "$(guardados)" = 1 ]
ver "nada afastado de novo" [ "$(ls "$S/estado/guardado" | grep -c .)" = 1 ]

echo "3. arquivo do projeto alterado no main"
echo "# outra mudanca" >> "$S/pc/tools/rd_mt5/comum.sh"
rodar
G=$(guardado_da_janela)
ver "rc 0" [ "$RC" = 0 ]
ver "pasta igual ao GitHub" limpa
ver "mudanca guardada" no_ramo "$G" tools/rd_mt5/comum.sh "outra mudanca"
ver "dois ramos guardados" [ "$(guardados)" = 2 ]

echo "4. o main daqui tem um commit que o GitHub nao tem, e uma mudanca"
LOCAL=$(cd "$S/pc" && echo aqui > LOCAL.txt && git add LOCAL.txt && git commit -q -m local && git rev-parse HEAD)
(cd "$S/outro" && git pull -q && echo v3 > V3.txt && git add V3.txt && git commit -q -m v3 && git push -q origin main)
echo "# mudanca no main antigo" >> "$S/pc/tools/rd_mt5/comum.sh"
rodar
G=$(guardado_da_janela)
ver "rc 0" [ "$RC" = 0 ]
ver "agora no main" ramo main
ver "versao nova" versao v3
ver "pasta igual ao GitHub" limpa
ver "o main antigo virou um ramo" [ "$(git -C "$S/pc" rev-parse "$G-main" 2> /dev/null)" = "$LOCAL" ]
ver "diz" grep -q "virou o ramo $G-main" "$S/janela"
ver "mudanca guardada" no_ramo "$G" tools/rd_mt5/comum.sh "mudanca no main antigo"
ver "guardada em cima do main antigo" [ "$(git -C "$S/pc" rev-parse "$G^" 2> /dev/null)" = "$LOCAL" ]

echo "5. uma parte do bot rodando"
(cd "$S/outro" && git pull -q && echo v4 > V4.txt && git add V4.txt && git commit -q -m v4 && git push -q origin main)
bash -c 'exec -a "python tools/rd_mt5/gerar_sinais.py" sleep 60' &
FALSO=$!
sleep 1
rodar
kill "$FALSO" 2> /dev/null
wait "$FALSO" 2> /dev/null
ver "rc != 0" [ "$RC" != 0 ]
ver "explica" grep -q "uma parte do bot esta rodando" "$S/janela"
ver "mostra o que roda" grep -q "gerar_sinais.py" "$S/janela"
ver "nada mudou" versao v3

echo "6. sem ramo (commit avulso), depois que o bot parou"
git -C "$S/pc" checkout -q --detach HEAD~1
rodar
ver "rc 0" [ "$RC" = 0 ]
ver "agora no main" ramo main
ver "versao nova" versao v4
ver "o commit avulso ficou num ramo" grep -q "o commit em que a pasta estava ficou no ramo" "$S/janela"

echo "7. falta biblioteca no Python do projeto"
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
