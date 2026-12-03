# Ciclo de fatores do RD-Agent no S&P 500: pronto para rodar, falta só a chave

**Nada no robô, no ramo `main` nem na tarefa das 07:00 mudou.** Tudo o que existe aqui está na pasta `experiments/rdagent_ciclo/` do ramo `claude/rdagent-ciclo`. Nenhum modelo de linguagem foi chamado e nada foi gasto.

O plano da pesquisa está em [`PLANO.md`](PLANO.md) e foi publicado antes de qualquer rodada.

## O que está pronto

- **Os dados.** Preços diários dos EUA, do Yahoo, de 2005-01-03 a 2019-12-31, no formato do Qlib. Nada depois de 2019-12-31 entra: nem calendário, nem preços, nem lista de membros.
  - Membros do S&P 500 de cada dia, sem as nove séries que pertencem a outra empresa.
  - Referência: SPY com dividendos.
  - Os preços são os que se viam em 2019. O Yahoo entrega tudo na unidade de hoje, o que mostraria ao ciclo quais ações se desdobraram depois; isso foi desfeito.
  - Cada ação leva o código que tinha em 2019 (FB, e não META).
- **A checagem** (`scripts/checar.py`): confere tudo sem chamar modelo.
- **O lançador** (`scripts/rodar_ciclo.sh`): roda 2 ciclos de ensaio ou os 30 do plano, e recusa o resto.
- **Os testes:** 29, todos passam.

## Resultado da checagem (2026-12-03)

| Item | Resultado |
|---|---|
| 1. rdagent e qlib importam | passou (qlib 0.9.7, Python 3.11) |
| 2. O provedor existe e não tem data depois de 2019-12-31 | passou (3.775 pregões) |
| 3a. A lista de membros tem passagens válidas | passou (520 passagens de 512 ações) |
| 3b. Nenhuma das nove séries alheias aparece | passou |
| 4. O gerador de dados de fatores roda nos dados cortados | passou (499 ações, 2008-12-29 a 2019-12-31) |
| 5. O modelo de base roda e dá o IC do teste | passou: IC = -0,0013 em 2018-2019 |
| 6. As variáveis de ambiente estão definidas | passou |
| 7. A chave do modelo de linguagem | **falta a chave** |

O modelo de base (os 20 fatores de fábrica) não prevê nada em 2018-2019: IC perto de zero e 9,6% ao ano abaixo da SPY, com custos. É o ponto de partida que o ciclo tenta melhorar.

Também conferi que o ciclo se monta até a véspera da primeira chamada ao modelo. O texto que o modelo receberá diz: "Market: US equities, sp500 universe, benchmark SPY".

## O que falta

1. **A chave do modelo de linguagem.** Há dois jeitos, explicados em `config/env.exemplo`:
   - **Na nuvem:** peça ao Claude para salvar a chave da OpenAI. Ele abre o formulário seguro do ambiente; a chave não passa pela conversa. Depois copie `config/env.exemplo` para `config/.env` e troque `RDCICLO_CHAVE_NO_PROXY` para `sim`.
   - **No seu computador:** copie `config/env.exemplo` para `config/.env` e ponha a chave nele. O Git ignora esse arquivo.
2. **O limite de US$ 50** no painel do provedor do modelo. Só você pode pôr.

## Alternativa sem custo: modelo local no Ollama

`config/env.exemplo` traz, comentada, a configuração de um modelo servido pelo Ollama (`qwen2.5-coder:7b-8k` e `nomic-embed-text`). Não rodei nem testei essa opção aqui.

- **Só roda no seu computador**, não em sessão na nuvem.
- **Não gasta nada com API**, mas em novembro levou cerca de 27 minutos por ciclo antes de a simulação começar, e escreveu fatores com o sinal invertido que o avaliador aceitou.
- **Um resultado negativo com ele não decide se o método funciona.** Para o teste do plano, a opção recomendada continua sendo o modelo por API.

## Como começar, em dois passos

Se a sessão for nova, prepare antes o ambiente e os dados (cerca de 15 minutos; não precisa de chave):

```
experiments/rdagent_ciclo/scripts/preparar.sh
```

**Passo 1: o ensaio de 2 ciclos.** Mede o custo e o tempo por ciclo. Depois dele o trabalho para e espera a sua decisão.

```
experiments/rdagent_ciclo/scripts/rodar_ciclo.sh --ciclos 2
```

**Passo 2: os 30 ciclos do plano.**

```
experiments/rdagent_ciclo/scripts/rodar_ciclo.sh --ciclos 30
```

Para ver o que rodaria, sem rodar nada, acrescente `--simular`.

Cada rodada grava seus registros em uma pasta com a data, em `~/.rdagent/rdagent_ciclo/execucoes/`. No fim ela mostra o tempo e o custo por ciclo.

## Proteções de custo

- **Limite de US$ 50 no provedor**, posto por você. É a proteção principal.
- **Número fixo de ciclos:** o lançador só aceita 2 ou 30. Outro número exige `--forcar`.
- **Teto no lançador:** ele encerra a rodada se o custo que o RD-Agent registra passar de US$ 50 (`RDCICLO_TETO_USD`). Esse registro cobre só as conversas com o modelo, por isso o limite no provedor continua necessário.
- **Tempo máximo:** 48 horas por rodada; 1 hora para o código de cada fator.
- **Sem chave, não começa.** Com dados depois de 2019, também não.
- Antes de começar, o lançador confere a chave com uma consulta gratuita à lista de modelos. Essa consulta não chama modelo.

## Diferenças em relação ao pedido

| Pedido | O que ficou | Motivo |
|---|---|---|
| Treino desde 2008-01-01 | desde **2008-12-29** | os dados de fatores do RD-Agent começam nesse dia e o lançador recusa data anterior |
| Teste até 2019-12-31 | até **2019-12-30** | a simulação precisa do pregão seguinte, e não pode haver data depois de 2019-12-31 |
| Comando `fin_factor` | o lançador de mercados, com a ação presa em "fator" | o `fin_factor` puro descreve a China ao modelo; o lançador roda o mesmo ciclo de fatores com o aviso do mercado americano, a poda e a trava de retorno |
| Docker ou conda | ambiente **local** (Python 3.11, criado com `uv`) | o Docker não está ligado aqui, o lançador recusa Docker para os EUA e não há conda |
| Referência SPY | SPY, trocada só na memória do processo (`scripts/lancador_spy.py`) | o perfil do lançador usa o índice de preços `^GSPC` |
| Preço médio do dia (vwap) | não existe | o Yahoo não dá, e nenhum modelo de fator daqui o usa |

Os dois ajustes de data já estavam no plano publicado.

## Limites que você precisa conhecer

- **Faltam as empresas que saíram da bolsa.** O Yahoo não guarda o histórico delas. Dos cerca de 500 membros de cada dia, os dados têm 312 em 2008, 386 em 2015 e 443 em 2019. As que faltam são, em geral, as compradas ou falidas, o que favorece qualquer estratégia testada aqui. Vale para a referência e para os fatores do mesmo jeito.
- **O modelo de linguagem conhece 2008-2019.** O corte nos dados impede o ciclo de ver preços futuros, mas não apaga o que o modelo leu. Por isso a conferência que decide é a de dados futuros, aos 6 e 12 meses.
- **O avaliador do RD-Agent já aceitou código de fator errado** (nota de 2026-11-26). É por isso que o plano exige a auditoria depois dos 30 ciclos.

## Pendente

Nada disto impede o ensaio.

- **Treino desde 2008-01-01.** Exigiria mudar `DATA_START` em `rdagent/scenarios/qlib/experiment/factor_data_template/generate.py` e `FACTOR_DATA_START` em `rdagent/app/market_launcher.py`, de `2008-12-29` para uma data anterior. Não foi feito: está fora desta pasta.
- **SPY no perfil do mercado.** A troca permanente seria `benchmark="SPY"` no perfil `us-sp500` de `rdagent/app/market_launcher.py`. Não foi feita; a troca na memória dá o mesmo resultado.
- **A conferência de 2020-2026.** Falta escrever a ponte entre os fatores aceitos e o simulador de `experiments/godmode`. É trabalho para depois dos 30 ciclos, como diz o plano.
- **A nota `docs/research/docker-run-2026-11-28.md`** não existe no `main`. Li no lugar `market-validation-2026-11-26.md` e `calibration-2026-11-29.md`.

## Como os dados são montados

`scripts/preparar.sh` faz tudo. Os passos, um a um:

1. Cria o Python 3.11 com `uv` em `/tmp/rdagent_ciclo/venv` e instala o RD-Agent deste repositório, `pyqlib`, `lightgbm` e `pytest`.
2. `scripts/montar_dados.py` baixa do Yahoo as ações que foram do S&P 500 e a SPY (`scripts/dl.py`, cerca de 8 minutos).
3. Aplica as trocas de código e retira as nove séries alheias (`scripts/renames.py`), e derruba as passagens com volume diário abaixo de US$ 5 milhões (`scripts/triagem.py`). Esses três arquivos vieram de `experiments/godmode`.
4. Corta tudo em 2019-12-31 e refaz o ajuste dos preços como em 2019.
5. Clona `microsoft/qlib` e grava o binário com a ferramenta do próprio Qlib, `scripts/dump_bin.py dump_all`.
6. Escreve `instruments/sp500.txt` e confere o resultado. Se a conferência falha, nada é instalado.

O resultado fica em `~/.qlib/qlib_data/us_pit_2019`. O relatório da montagem fica dentro dele, em `_sources/relatorio.json`. Dados e downloads não vão para o repositório.

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `PLANO.md`, `plano.json` | o plano, fixado antes |
| `config/env.exemplo` | a configuração da rodada, sem segredo |
| `dados/sp500_ticker_start_end.csv` | a história de membros do S&P 500 (fonte fja05680) |
| `scripts/preparar.sh` | cria o ambiente e monta os dados |
| `scripts/montar_dados.py` | monta os dados cortados |
| `scripts/checar.py` | a checagem |
| `scripts/rodar_ciclo.sh`, `ciclo.py`, `lancador_spy.py` | o lançador |
| `scripts/provedor.py`, `ambiente.py` | as conferências dos dados e da configuração |
| `scripts/test_*.py`, `falso.py` | os testes |

Para rodar os testes:

```
/tmp/rdagent_ciclo/venv/bin/python -m pytest experiments/rdagent_ciclo/scripts -p no:cacheprovider
```
