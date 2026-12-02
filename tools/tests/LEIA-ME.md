# Testes do guardar_maquina.sh e do delta_pendrive.sh

Cada bateria cria uma máquina de mentira numa pasta temporária, com um repositório e um GitHub locais, e apaga tudo no fim. Nenhuma toca no seu repositório, no seu GitHub ou no seu pendrive.

```bash
bash tools/tests/tests_v6_fixes.sh "$PWD/tools/guardar_maquina.sh"
```

| Bateria | O que confere |
|---|---|
| `tests_guardar.sh` | Fluxo básico: simular, publicar e não mexer no repositório |
| `tests_v4_extra.sh` | Segredos, e-mails, números de conta, nomes privados, patches e stashes |
| `tests_v5_fixes.sh` | Achados da terceira revisão: UTF-16, Ctrl-C, tags, pushurl, desempenho |
| `tests_v6_fixes.sh` | Achados da quarta revisão: rótulos enfeitados, linha de comando, Unicode, contas |
| `tests_delta.sh` | `delta_pendrive.sh`: só olhar, gravar, conferir, restaurar e falhas simuladas |

O `tests_delta.sh` recebe o caminho do `tools/delta_pendrive.sh`. Os outros recebem o do `tools/guardar_maquina.sh`.

Cada bateria termina com `falhas: 0`. Em 2026-11-29 elas somavam 186 verificações, todas aprovadas.
