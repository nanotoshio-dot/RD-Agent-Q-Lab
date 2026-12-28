#!/usr/bin/env bash
# Pesquisa da IA do bot, uma vez por semana, pelo Agendador de Tarefas do Windows (veja PESQUISA_IA.md).
# O bot chama a IA sozinho (NVIDIA se houver chave; senao, ou se a NVIDIA parar, Groq), congela os fatores que o
# RD-Agent aceitar e o juiz decide se entram no ranking das 10:00. Registro: $RD_ESTADO/pesquisa_ia.log
# Uso: tools/rd_mt5/pesquisa_ia.sh [--simular | --so-juiz | --ciclos N]
set -euo pipefail
D=$(dirname "$(readlink -f "$0")")
. "$D/comum.sh"
LOG=$E/pesquisa_ia.log
mkdir -p "$E"
exec 3>&1
if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG")" -gt 5000000 ]; then mv -f -- "$LOG" "$LOG.antigo"; fi
echo "RD: pesquisa da IA. Pode levar varias horas: minimize esta janela, mas nao feche." >&3
exec >> "$LOG" 2>&1
trap 'rc=$?; echo "=== $(date "+%F %T") fim rc=$rc"; if [ "$rc" -eq 0 ]; then echo "RD: fim. Resumo em $E/ia/resumo.txt" >&3; else echo "RD: nao deu certo (veja $LOG)" >&3; fi' EXIT
# interrompida (Ctrl+C ou fim da tarefa): sai com erro, nao com o codigo do ultimo comando que terminou
trap 'exit 130' INT
trap 'exit 143' TERM
echo "=== $(date '+%F %T') inicio $*"
export RD_IA_INICIO="${RD_IA_INICIO:-$(date +%s)}"  # the loop's time limit counts from here (pesquisa_ia.py)
exec 9> "$E/pesquisa_ia.lock"
flock -n 9 || { echo "outra pesquisa da IA em andamento"; exit 0; }
# a atualizacao diaria olha os dados em uso: espera ela terminar (ate 4 horas)
for _ in $(seq 48); do
    pgrep -f "[a]uto_atualizar\.sh" > /dev/null || break
    echo "esperando a atualizacao diaria terminar"
    sleep 300
done
cd "$P"
# os processos da pesquisa levam esta marca: enquanto ela roda, a atualizacao diaria nao mexe nos dados,
# mas continua gerando os sinais do dia
export RD_PESQUISA_IA=1
"$PY" -I "$D/pesquisa_ia.py" "$@"
