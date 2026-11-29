#!/usr/bin/env bash
PY=/home/reina/Projetos/RD-Agent-Q-Lab/.venv/bin/python
for i in $(seq 1 120); do ollama list | grep -q "^qwen2.5-coder:7b " && break; sleep 10; done
ollama list | grep -q "^qwen2.5-coder:7b " || { echo "download do 7b nao terminou"; exit 1; }
printf 'FROM qwen2.5-coder:7b\nPARAMETER num_ctx 8192\n' > /tmp/mm_verify/Modelfile.coder7b8k
ollama create qwen2.5-coder:7b-8k -f /tmp/mm_verify/Modelfile.coder7b8k > /dev/null 2>&1 && echo "variante 8k criada"
echo "=== teste simples (2 tentativas) $(date +%T)"
$PY -I /tmp/mm_verify/llm_codetest.py qwen2.5-coder:7b-8k
echo "=== teste com feedback (3 rodadas, ate 4 tentativas) $(date +%T)"
$PY -I /tmp/mm_verify/llm_feedbacktest.py qwen2.5-coder:7b-8k
echo "=== fim $(date +%T)"
