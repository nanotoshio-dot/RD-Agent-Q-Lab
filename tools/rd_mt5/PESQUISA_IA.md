# Pesquisa da IA do bot

> **Nenhum ganho foi demonstrado.** A IA pode propor fatores que não servem para nada. O juiz abaixo existe
> para que só entre no ranking o que passar duas vezes em dias que a IA nunca viu. Conta demo apenas; não é
> recomendação de investimento.

Uma vez por semana o bot chama a IA sozinho, sem ninguém olhando. A IA (o RD-Agent, com um modelo do Groq ou da
NVIDIA) propõe fatores novos, escreve o código deles e testa. O que o RD-Agent aceitar fica guardado e vai para o
juiz. O ranking das 10:00 só passa a usar um fator depois que o juiz o aprova duas vezes. Se nada for aprovado, o
ranking continua exatamente como hoje.

## O que acontece toda semana

A tarefa "RD pesquisa IA" do Windows roda `pesquisa_ia.sh` (sábado às 10:00, se você seguir o passo 3).

1. **Juiz primeiro.** Os candidatos que estão esperando são julgados: a regra B para os que já têm seis meses de
   dados novos, a regra A para algum que tenha ficado sem julgamento.
2. **Fila cheia, sem pesquisa.** Com 3 candidatos em observação, a semana não tem pesquisa nova.
3. **Fornecedor.** NVIDIA primeiro, se a chave dela estiver gravada; senão, Groq. Se a NVIDIA parar no meio (limite
   do dia, crédito, chave recusada, qualquer falha), os ciclos que faltam vão para o Groq, se a chave dele estiver
   gravada. Tempo máximo e teto de custo encerram a semana: não passam para o outro fornecedor.
4. **Dados escondidos.** A IA só vê os dados até um ano antes do último pregão (uma cópia cortada em
   `ia/dados`). Esse último ano é o teste da regra A.
5. **Ciclos.** O RD-Agent roda até 30 ciclos de fatores, com as ferramentas de `experiments/rdagent_ciclo`
   (ritmo, esperas no HTTP 429, paradas limpas, embeddings).
6. **Congelar.** Os fatores dos ciclos que o RD-Agent aceitou viram um candidato: o código fica guardado com a
   impressão digital (sha256), e qualquer mudança depois disso o invalida.
7. **Regra A** no ano escondido, logo em seguida.
8. **Resumo.** `ia/resumo.txt` diz o que aconteceu, em português simples.

A atualização das 10:00 gera os sinais mesmo com a pesquisa rodando; enquanto a pesquisa está ativa, ela não
constrói nem troca os dados em uso. A pesquisa espera a atualização diária terminar antes de começar, porque o
juiz lê esses dados.

**Memória:** antes de iniciar cada parte e a cada 5 segundos durante a pesquisa, uma guarda confere a memória
livre (`MemAvailable` e `SwapFree`). Se faltar memória, a pesquisa para de forma limpa em `parada_memoria.json`,
sem passar para o outro fornecedor e sem congelar nem julgar o candidato. Os tetos de threads
(`RD_MARKET_THREADS`, padrão 2) também valem para a pesquisa e para o juiz.

## As regras do juiz (versão 1, escritas antes de qualquer candidato)

Cada vez, duas cópias do modelo do ranking são treinadas nos mesmos dias e avaliadas na mesma janela: o modelo em
uso (o calibrado mais os fatores da IA já aprovados) e o mesmo modelo mais o candidato.

- **K1.** O modelo com o candidato tem IC de ranking diário médio positivo (notas contra os 10 pregões seguintes).
- **K2.** Ele ganha do modelo em uso: a diferença de IC diário, em médias de blocos de 10 dias, tem estatística t
  de pelo menos 2,0, com pelo menos 12 blocos.
- **K3.** Os 20 primeiros dele, os que o robô compra, rendem pelo menos o mesmo nos 10 pregões seguintes.

**Regra A:** as três condições no ano escondido. O treino vai até 31 dias antes do corte. Antes dela, cada fator
precisa dar os mesmos valores quando os dados param no corte (99% dos valores dos 30 dias anteriores ao corte).
Um fator que lê o futuro é recusado aí.

**Regra B:** as três condições nos primeiros 126 pregões depois do congelamento (cerca de seis meses), quando os
rótulos deles já são conhecidos. O treino vai até 31 dias antes do congelamento. Só então o candidato é aprovado.

**Limites:**

- no máximo 3 candidatos em observação;
- no máximo 10 fatores por candidato;
- no máximo 20 fatores da IA no robô.

Um candidato em que o juiz falhar 3 vezes é reprovado.

**Mudar as regras.** Elas estão em `juiz.py`. Qualquer mudança exige uma nota nova aqui e um número de versão novo
em `RULES_VERSION`.

Por que duas regras: um candidato sem valor nenhum passa na regra A por acaso no máximo cerca de 1 vez em 40. Ele precisa
passar de novo, em seis meses que não existiam quando foi congelado.

## Instalar (uma vez só)

No terminal do Ubuntu (WSL), na pasta do projeto:

**1. Atualizar o bot**

```bash
git fetch origin main && git show origin/main:tools/rd_mt5/atualizar_bot.sh | bash
```

O script traz a versão nova e confere o Python. Depois mostra o que a pesquisa faria, sem chamar nenhuma IA.

Se o projeto estiver em outro ramo, ou com arquivos do projeto alterados neste computador, ele guarda isso antes
de passar para o `main`:

- as mudanças locais vão para um ramo novo, `guardado-<data>`;
- os arquivos daqui que estiverem no caminho do `main` vão para `~/.rdagent/rd_mt5/guardado/`;
- o ramo de antes continua como estava;
- um `main` daqui com commits que o GitHub não tem vira o ramo `guardado-<data>-main`.

Nada é apagado nem enviado ao GitHub. Se alguma parte do bot estiver rodando, o script para sem mudar nada.

**2. Gravar a chave** (de um fornecedor ou dos dois)

```bash
tools/rd_mt5/gravar_chave.sh nvidia
```

```bash
tools/rd_mt5/gravar_chave.sh groq
```

A chave é pedida sem aparecer na tela e conferida com o fornecedor antes de ser gravada. Ela fica em
`~/.rdagent/chaves/`, que só o seu usuário lê, e nunca vai para o GitHub. Para ver quais estão gravadas, rode
`tools/rd_mt5/gravar_chave.sh ver`; para apagar uma, `tools/rd_mt5/gravar_chave.sh apagar groq`. Use uma chave
só deste projeto. A pesquisa não lê nenhuma chave das variáveis do computador, e também não as repassa.

**3. Agendar** (no PowerShell do Windows)

Este passo reaproveita o `atualizar.ps1` da tarefa "RD sinais" (README.md), trocando só o script que ele chama:

```powershell
(Get-Content "$env:LOCALAPPDATA\RD\atualizar.ps1") -replace 'auto_atualizar\.sh', 'pesquisa_ia.sh' | Set-Content -Encoding ASCII "$env:LOCALAPPDATA\RD\pesquisa_ia.ps1"
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$env:LOCALAPPDATA\RD\pesquisa_ia.ps1`""
$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Saturday -At 10:00
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 72)
Register-ScheduledTask -TaskName "RD pesquisa IA" -Action $a -Trigger $t -Settings $s
```

Como na tarefa diária, o computador precisa estar ligado, com você conectado (tela bloqueada serve) e com a tampa
aberta. Uma semana perdida roda alguns minutos depois que o computador volta. Para rodar agora:
`Start-ScheduledTask -TaskName "RD pesquisa IA"`. Para remover:
`Unregister-ScheduledTask -TaskName "RD pesquisa IA" -Confirm:$false`.

## Acompanhar

Tudo fica em `~/.rdagent/rd_mt5`:

| Arquivo | O que tem |
| --- | --- |
| `ia/resumo.txt` | O que aconteceu na última vez, em português simples |
| `pesquisa_ia.log` | O registro completo |
| `ia/historico.csv` | Uma linha por evento: pesquisa, congelamento, cada regra, cada falha do juiz |
| `ia/candidatos/<id>/` | O código congelado de cada candidato e o `candidato.json` (situação e números do juiz) |
| `ia/aprovados.json` | Os candidatos aprovados: os fatores deles entram no ranking das 10:00 |
| `ia/pesquisa/rodadas/` | A saída de cada rodada do RD-Agent (as 8 mais novas) |

Para ver sem rodar nada: `tools/rd_mt5/pesquisa_ia.sh --simular`. Só o juiz: `tools/rd_mt5/pesquisa_ia.sh --so-juiz`.
Julgar de novo um candidato recusado antes de ter números (código recusado ou juiz que falhou):
`tools/rd_mt5/pesquisa_ia.sh --rejulgar 2026-12-07_003`. Um candidato recusado pelos números não é julgado de novo.

Cada fator do candidato é julgado por si: o que for recusado, falhar ou ler dias depois do corte sai sozinho
(fica em `fatores_fora` no `candidato.json`), e o juiz testa os outros.

A tarefa que já existe guarda o limite antigo de 13 h. Para passar a 72 h (PowerShell):
`Set-ScheduledTask -TaskName "RD pesquisa IA" -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 72))`

## Parar

| Para quê | Como |
| --- | --- |
| Tirar os fatores da IA do ranking, na hora | crie o arquivo `~/.rdagent/rd_mt5/ia/DESLIGAR` (apague para voltar) |
| Parar de pesquisar, mantendo o juiz | crie o arquivo `~/.rdagent/rd_mt5/ia/PAUSAR` |
| Não chamar nenhuma IA | apague as chaves (`gravar_chave.sh apagar nvidia`) |
| Parar tudo | remova a tarefa "RD pesquisa IA" |

`RD_IA=nao` no ambiente também deixa o ranking sem os fatores da IA. Em qualquer problema com eles (código que
falha, mudado, sem valor no último dia), o ranking sai do modelo calibrado sozinho, com um aviso.

## Ajustes

| Variável | Padrão | O que é |
| --- | --- | --- |
| `RD_IA_CICLOS` | 30 | Ciclos do RD-Agent por semana |
| `RD_IA_TEMPO_MAXIMO_S` | 172800 (48 h) | Tempo máximo da pesquisa da semana, somando os fornecedores |
| `RD_IA_TETO_USD` | 15 | Teto do custo acumulado que o RD-Agent registra, em cada fornecedor |
| `RD_IA_TEMPO_FATOR_S` | 3600 | Tempo máximo de um fator rodando fora da pesquisa |
| `RD_MARKET_THREADS` | 2 | Limite de threads nativas do Qlib, LightGBM e NumPy (ranking, juiz e pesquisa) |
| `RD_IA_MEM_MIN_MB` | 512 | Memória livre mínima (`MemAvailable`, em MB) para iniciar e manter cada parte; abaixo disso para por memória |
| `RD_IA_SWAP_MIN_MB` | 128 | Swap livre mínimo (`SwapFree`, em MB) para a mesma guarda |
| `RD_CHAVES` | `~/.rdagent/chaves` | Pasta das chaves |

## Limites e riscos

- **O código da IA roda no seu computador.** Durante a pesquisa o RD-Agent executa os fatores que a IA escreve,
  como sempre fez, sem filtro. Fora da pesquisa (juiz e ranking diário) cada fator passa por uma checagem e roda
  isolado:
  - só pandas, numpy e alguns módulos comuns; nada de arquivo além dos dois dele, rede ou sistema;
  - processo separado, pasta vazia, sem rede quando o Linux deixa;
  - sem nenhuma chave no ambiente e com tempo máximo.

  A checagem reduz o risco, mas não é uma caixa de areia completa.
- **A chave fica no processo da pesquisa** enquanto ela roda, como em qualquer programa que chama uma API.
- **Custo.** A NVIDIA não cobra pelos modelos marcados como grátis em build.nvidia.com. No lugar dos antigos
  créditos, ela limita os pedidos por minuto e não publica o número (os usuários falam em cerca de 40). O bot faz
  no máximo 35 por minuto (20 de conversa e 15 de embeddings). O acesso grátis é para protótipo, pesquisa e teste;
  uso em produção pede a licença paga NVIDIA AI Enterprise. Se a NVIDIA recusar a chave (HTTP 402 ou 403), a
  pesquisa passa para o Groq, se a chave dele estiver gravada; sem Groq, ela para e o resumo diz isso. O plano
  gratuito do Groq tem limite por dia. Na rodada de teste com a NVIDIA, cada ciclo fez de 2 a 24 pedidos.
- **O ano escondido não é perfeitamente cego.** Os preços ajustados (dividendos e desdobramentos) de antes do corte
  usam ajustes conhecidos depois dele. A regra B, em dias que ainda não existiam, não tem esse problema.
- **Disco.** A cópia cortada dos dados, as pastas de trabalho do RD-Agent e as cópias do juiz são apagadas no
  fim de cada semana.
