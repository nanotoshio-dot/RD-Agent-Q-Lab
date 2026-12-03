# Plano: o ciclo de fatores do RD-Agent no S&P 500

Escrito em 2026-12-03, antes de montar os dados e antes de qualquer rodada. É só pesquisa: nada no robô, no ramo `main` nem na tarefa das 07:00 muda por causa dela. A versão para máquina é `plano.json`.

## Pergunta

O ciclo de fatores do RD-Agent, com um modelo de linguagem capaz, acha fatores que ganham do ranking atual, de rankings sorteados e de segurar o índice, depois dos custos, em dados que ele nunca viu?

## O ciclo

- **Só fatores.** O ciclo de modelos pede placa de vídeo e fica fora.
- **30 ciclos, número fixado agora.** Não se roda "mais um pouco" depois de ver o resultado.
- **Os dados do ciclo param em 2019-12-31.** Nenhum arquivo dos dados tem data posterior.
- **Períodos:**

| Parte | De | Até |
|---|---|---|
| Treino | 2008-01-01 | 2015-12-31 |
| Validação | 2016-01-01 | 2017-12-31 |
| Teste | 2018-01-01 | 2019-12-31 |

- **Dois ajustes de um dia útil, já conhecidos pela leitura do código** (nenhum resultado foi visto):
  - O treino começa de fato em **2008-12-29**: é o primeiro dia dos dados de fatores do RD-Agent, e o lançador recusa data anterior.
  - O teste termina de fato em **2019-12-30**: a simulação precisa do pregão seguinte, e o último dia dos dados é 2019-12-31.
- **Como roda.** O lançador de mercados do repositório (`rdagent/app/market_launcher.py`), com a ação presa em "fator". O comando `fin_factor` puro descreve a China ao modelo de linguagem; o lançador roda o mesmo ciclo de fatores com o aviso de que o mercado é o americano, a poda de fatores fracos e a trava que só troca o melhor resultado por um retorno maior.
- **Modelo de linguagem.** Família OpenAI, como no artigo do RD-Agent. O nome exato fica em `config/env.exemplo` e é anotado no relatório da rodada.

## O mercado

- **Universo:** os membros do S&P 500 em cada dia, e não só os de hoje. As nove séries do Yahoo que pertencem a outra empresa ficam de fora, como em `experiments/godmode`.
- **Referência:** SPY com dividendos.
- **Custos:** os dos EUA no lançador: 0,10% na compra, 0,10% na venda, mínimo de US$ 1 por ordem. Carteira de 50 ações, trocando 5 por dia.

## Paradas

O trabalho para e espera uma decisão em três pontos:

1. **Depois de 2 ciclos de ensaio:** informar o custo e o tempo medidos por ciclo. Só então se decide rodar os 30.
2. **Depois dos 30 ciclos:** uma auditoria independente compara o código de cada fator aceito com a fórmula que ele diz calcular. Os resultados precisam se manter sem os fatores reprovados.
3. **Depois da conferência em 2020-2026.**

## Conferências (para depois; nenhuma roda agora)

**2020-2026: só informativa.** O modelo de linguagem conhece esses anos, então isto não prova nada sozinho.
- Passa pelo simulador e pelos critérios de `experiments/godmode`: regras do robô atual (C0), membros de cada dia, custos de CFD.
- Critérios:
  - Sharpe pelo menos 0,10 acima do robô atual (que teve 0,08);
  - acima de 90% dos rankings sorteados;
  - retorno positivo com o custo de estresse;
  - Sharpe acima do índice (0,59).

**A que decide: para frente.** Em dados posteriores ao congelamento dos fatores, aos 6 e aos 12 meses.

## Orçamento

- O usuário põe um limite de gasto de **US$ 50** no provedor do modelo de linguagem.
- O lançador também para no número fixo de ciclos: 2 no ensaio, 30 no plano.

## O que não muda depois de ver resultados

O número de ciclos, os períodos, o universo, os custos, os critérios e as paradas. Se aparecer um erro depois de um resultado visto, ele é corrigido e os dois resultados são relatados, com o motivo.
