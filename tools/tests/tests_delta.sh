#!/usr/bin/env bash
# Testes do delta_pendrive.sh. Uso: bash tests_delta.sh <script>
SC=$(mktemp -d); trap 'rm -rf "$SC"' EXIT; F="$1"; T=$SC/dt
fail=0; ok() { echo "  OK   $1"; }; ko() { echo "  FALHA $1"; fail=$((fail+1)); }
snap() { find "$1" -type f -printf '%p %s %T@\n' 2>/dev/null | sort | md5sum | cut -d' ' -f1; }
NOW=$(date +%s); M=$(( NOW + 3600 ))       # marcador da copia completa no FUTURO: assim o ctime de tudo que criamos agora e anterior a ele
mk() {
  rm -rf "$T"; H="$T/home"; B="$T/mnt/e/RD_backup/2026-11-26_2327"
  mkdir -p "$H/Projetos/RD-Agent-Q-Lab/sub" "$H/Projetos/RD-Agent-Q-Lab/.venv/lib" "$H/Projetos/RD-Agent-Q-Lab/log" "$H/Projetos/RD-Agent-Q-Lab/__pycache__" "$H/rdagent-verificacao/com espaco" "$H/.cache/pip" "$H/.local/share/claude/versions" "$H/.ollama/models" "$B/linux" "$B/windows"
  echo velho > "$H/Projetos/RD-Agent-Q-Lab/old.py"; echo velho > "$H/rdagent-verificacao/old.sh"; touch -d '2020-01-01' "$H/Projetos/RD-Agent-Q-Lab/old.py" "$H/rdagent-verificacao/old.sh"
  echo novo > "$H/Projetos/RD-Agent-Q-Lab/sub/new.py"; echo log > "$H/Projetos/RD-Agent-Q-Lab/log/run1.log"; echo novo > "$H/rdagent-verificacao/novo.sh"
  echo espaco > "$H/rdagent-verificacao/com espaco/arquivo com espaço.txt"; echo u > "$H/rdagent-verificacao/ação_ü.txt"; echo m > "$H/.ollama/models/blob-novo"
  echo margem > "$H/rdagent-verificacao/dentro_da_margem.txt"; echo fora > "$H/rdagent-verificacao/fora_da_margem.txt"
  echo v > "$H/Projetos/RD-Agent-Q-Lab/.venv/lib/x.py"; echo c > "$H/Projetos/RD-Agent-Q-Lab/__pycache__/m.pyc"; echo p > "$H/.cache/pip/p"; echo claude > "$H/.local/share/claude/versions/v1"; ln -s "$H/rdagent-verificacao/novo.sh" "$H/link-novo"
  for f in sub/new.py log/run1.log .venv/lib/x.py __pycache__/m.pyc; do touch -d "@$((M+10))" "$H/Projetos/RD-Agent-Q-Lab/$f"; done
  for f in novo.sh "com espaco/arquivo com espaço.txt" "ação_ü.txt"; do touch -d "@$((M+10))" "$H/rdagent-verificacao/$f"; done
  touch -d "@$((M+10))" "$H/.ollama/models/blob-novo" "$H/.cache/pip/p" "$H/.local/share/claude/versions/v1"
  touch -d "@$((M-120))" "$H/rdagent-verificacao/dentro_da_margem.txt"; touch -d "@$((M-600))" "$H/rdagent-verificacao/fora_da_margem.txt"
  echo dummy > "$B/linux/Ubuntu-22.04.tar.gz"; echo b > "$B/linux/rd-agent.bundle"; echo o > "$B/linux/ollama-modelos.txt"; echo ok > "$B/COMPLETO.txt"; echo w > "$B/windows/x.txt"
  touch -d "@$M" "$B/linux/"*; touch -d "@$((M+1800))" "$B/linux/Ubuntu-22.04.tar.gz"
}
R() { HOME="$T/home" PENDRIVE="$T/mnt/e" "$@" bash "$F" 2>&1 </dev/null; }
echo "--- 1) so ver (nao grava nada)"
mk; s1=$(snap "$T/home"); s2=$(snap "$T/mnt/e"); OUT=$(R env)
printf '%s\n' "$OUT" | grep -q 'Mudaram ou sao novos: 7 arquivo(s)' && ok "7 arquivos (new, run1, novo, espaco, acao, blob, dentro_da_margem)" || { ko "contagem esperada 7"; printf '%s\n' "$OUT" | sed -n '1,25p'; }
printf '%s\n' "$OUT" | grep -q 'x.py\|m.pyc\|pip\|versions' && ko "listou pasta que deveria ficar de fora" || ok ".venv, __pycache__, .cache e .local/share/claude ficam de fora"
printf '%s\n' "$OUT" | grep -q 'fora_da_margem\|old.py\|old.sh' && ko "listou arquivo antigo" || ok "arquivos antigos e fora da margem nao entram"
[ "$(snap "$T/home")" = "$s1" ] && [ "$(snap "$T/mnt/e")" = "$s2" ] && ok "nada foi gravado nem na maquina nem no pendrive" || ko "algo mudou ao so olhar"
ls "$T/mnt/e/RD_backup" | grep -q delta && ko "criou pasta delta so de olhar" || ok "nenhuma pasta delta criada"
echo "--- 2) gravar: conteudo, conferencia, restauracao, copia completa intacta"
sb=$(snap "$T/mnt/e/RD_backup/2026-11-26_2327"); sh=$(snap "$T/home")
OUT=$(R env ATUALIZAR=1); D=$(ls -d "$T"/mnt/e/RD_backup/*_delta* 2>/dev/null | head -1)
printf '%s\n' "$OUT" | grep -q '^PRONTO' && ok "terminou com PRONTO" || { ko "sem PRONTO"; printf '%s\n' "$OUT" | tail -12; }
for f in delta-linux.tar.gz lista_delta.txt SHA256.txt COMPLETO.txt LEIA-ME.txt; do [ -s "$D/$f" ] && ok "existe $f" || ko "falta $f"; done
( cd "$D" && sha256sum -c SHA256.txt >/dev/null 2>&1 ) && ok "SHA256 confere" || ko "SHA256 nao confere"
[ "$(wc -l < "$D/lista_delta.txt")" = 7 ] && ok "tar tem 7 itens" || ko "tar tem $(wc -l < "$D/lista_delta.txt") itens"
X="$T/restaura"; mkdir -p "$X"; tar xzf "$D/delta-linux.tar.gz" -C "$X"
cmp -s "$X/rdagent-verificacao/com espaco/arquivo com espaço.txt" "$T/home/rdagent-verificacao/com espaco/arquivo com espaço.txt" && cmp -s "$X/ação_ü.txt" /dev/null 2>/dev/null;
[ "$(cat "$X/rdagent-verificacao/com espaco/arquivo com espaço.txt")" = espaco ] && [ "$(cat "$X/rdagent-verificacao/ação_ü.txt")" = u ] && [ "$(cat "$X/Projetos/RD-Agent-Q-Lab/sub/new.py")" = novo ] && ok "restaurar extrai nomes com espaco e acentos corretamente" || ko "restauracao"
[ "$(snap "$T/mnt/e/RD_backup/2026-11-26_2327")" = "$sb" ] && ok "copia completa intacta" || ko "copia completa MUDOU"
[ "$(snap "$T/home")" = "$sh" ] && ok "maquina intacta" || ko "maquina mudou"
 grep -qi 'delta' "$D/COMPLETO.txt" && ok "COMPLETO.txt escrito so depois de conferir" || ko "COMPLETO.txt"
echo "--- 3) segunda rodada no mesmo minuto: pasta nova, sem sobrescrever"
OUT=$(R env ATUALIZAR=1); [ "$(ls -d "$T"/mnt/e/RD_backup/*_delta* | wc -l)" = 2 ] && ok "duas pastas delta distintas" || ko "nome repetido: $(ls "$T/mnt/e/RD_backup")"
echo "--- 4) falhas simuladas nao deixam pasta marcada como completa"
FB="$SC/dtbin"; rm -rf "$FB"; mkdir -p "$FB"
mk; printf '#!/bin/sh\nexit 2\n' > "$FB/tar"; chmod +x "$FB/tar"
OUT=$(PATH="$FB:$PATH" R env ATUALIZAR=1); D=$(ls -d "$T"/mnt/e/RD_backup/*_delta* 2>/dev/null | head -1)
printf '%s\n' "$OUT" | grep -q 'tar falhou' && [ ! -e "$D/COMPLETO.txt" ] && ok "tar falhou: sem COMPLETO.txt e avisa" || { ko "tar falhou"; printf '%s\n' "$OUT" | tail -5; }
rm -f "$FB/tar"; mk; printf '#!/bin/sh\n[ "$1" = "-t" ] && exit 1\nexec /usr/bin/gzip "$@"\n' > "$FB/gzip"; chmod +x "$FB/gzip"
OUT=$(PATH="$FB:$PATH" R env ATUALIZAR=1); D=$(ls -d "$T"/mnt/e/RD_backup/*_delta* 2>/dev/null | head -1)
printf '%s\n' "$OUT" | grep -q 'conferencia FALHOU' && [ ! -e "$D/COMPLETO.txt" ] && ok "conferencia falhou: sem COMPLETO.txt" || { ko "conferencia"; printf '%s\n' "$OUT" | tail -5; }
rm -f "$FB/gzip"; mk
printf '#!/bin/sh\necho "Filesystem 1024-blocks Used Available Capacity Mounted on"\necho "x 1000 900 100 90%% /mnt/e"\n' > "$FB/df"; chmod +x "$FB/df"
OUT=$(PATH="$FB:$PATH" R env ATUALIZAR=1); printf '%s\n' "$OUT" | grep -q 'Falta espaco' && [ -z "$(ls -d "$T"/mnt/e/RD_backup/*_delta* 2>/dev/null)" ] && ok "pouco espaco: recusa antes de gravar" || ko "espaco"
echo "--- 5) base ausente / pendrive ausente / DESDE / EXCLUIR / ctime"
mk; rm "$T/mnt/e/RD_backup/2026-11-26_2327/COMPLETO.txt"; OUT=$(R env); printf '%s\n' "$OUT" | grep -q 'Nao achei em .* uma copia completa' && ok "sem COMPLETO.txt: nao usa a copia incompleta" || ko "base incompleta"
rm -rf "$T/mnt/e/RD_backup"; OUT=$(R env); printf '%s\n' "$OUT" | grep -q 'drvfs' && ok "sem RD_backup: explica como montar" || ko "sem RD_backup"
mk; OUT=$(R env DESDE='isso nao e data'); printf '%s\n' "$OUT" | grep -q 'DESDE invalido' && ok "DESDE invalido recusado" || ko "DESDE invalido"
mk; OUT=$(R env EXCLUIR='.ollama,com espaco'); printf '%s\n' "$OUT" | grep -q 'Mudaram ou sao novos: 5 arquivo(s)' && ok "EXCLUIR tira .ollama e a pasta com espaco (5 arquivos)" || { ko "EXCLUIR"; printf '%s\n' "$OUT" | grep Mudaram; }
for bad in 'a/b' '.' '..' 'x;y' '$(id)'; do mk; o=$(R env EXCLUIR="$bad" | head -3 | tr '\n' ' '); printf '%s' "$o" | grep -q 'EXCLUIR' && ok "recusou EXCLUIR='$bad'" || ko "aceitou EXCLUIR='$bad'"; done
# ctime: arquivo antigo (mtime 2020) que e MOVIDO depois do marcador entra; chmod tambem
mk; sleep 1; T0=$(date +%s); sleep 2; mv "$T/home/rdagent-verificacao/old.sh" "$T/home/rdagent-verificacao/old_movido.sh"; chmod +x "$T/home/Projetos/RD-Agent-Q-Lab/old.py"
OUT=$(R env DESDE="@$T0"); printf '%s\n' "$OUT" | grep -q 'old_movido.sh' && ok "arquivo antigo movido entra (ctime)" || { ko "ctime do movido"; printf '%s\n' "$OUT" | sed -n '5,20p'; }
printf '%s\n' "$OUT" | grep -q 'old.py' && ok "arquivo antigo com permissao mudada entra (ctime)" || ko "ctime do chmod"
echo "=== falhas: $fail"
