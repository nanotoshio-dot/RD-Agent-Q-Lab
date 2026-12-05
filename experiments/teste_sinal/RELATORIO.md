# Relatório — o modelo calibrado tem sinal fora da amostra?

## Protocolo (escrito antes do resultado, sem mudança)

Escrito em 2026-12-05, **antes de qualquer resultado**. Não muda depois que o teste rodar.

## Pergunta

O modelo de ranking diário (`tools/rd_mt5/modelo.py` + `gerar_sinais.py`, "calibrado": Alpha20 de
`rdagent.utils.qlib.ALPHA20` + `modelo.EXTRA`, rótulo `modelo.LABEL` = retorno de 10 pregões a partir do fechamento
de t+1, LightGBM `modelo.PARAMS` com `modelo.TREES` = 26 árvores fixas, treino desde 2010-01-01) tem um sinal
preditivo real, ano a ano, fora da amostra?

## Dados

Provedor Qlib dos EUA montado como o robô monta (`python -m rdagent.app.us_market_data build --source
~/.qlib/qlib_data/us_data --target ... --end 2026-12-04`), aprovado por `tools/rd_mt5/auditar_dados.py`. Universo:
`sp500` do provedor, que é a composição ponto a ponto no tempo (cada ação só conta nos dias em que era membro).
SPY com dividendos: série `adjclose` do Yahoo.

## Modelo (idêntico ao do robô)

A configuração do Qlib sai de `modelo.qlib_config` (mesmo modelo de fatores, mesmos processadores:
RobustZScoreNorm ajustado só no período de treino, Fillna, DropnaLabel, CSZScoreNorm no rótulo), com
`FEATURES = ALPHA20 + modelo.EXTRA`, `label = modelo.LABEL`; treino com `modelo.train` (26 árvores) e notas com
`modelo.predict`. Sem fatores da IA.

## Janela andante (walk-forward)

Para cada ano de teste Y = 2012 … 2026:
- treino: 2010-01-01 até o pregão que fica 15 pregões antes do primeiro pregão de Y (o rótulo precisa de 11 pregões à
  frente, então nenhum rótulo do treino entra no ano de teste);
- teste: todos os pregões de Y; em 2026, só até o último pregão com rótulo conhecido (11 pregões antes do fim dos
  dados);
- nota para todo membro do S&P 500 (ponto a ponto) em todo pregão do teste.

## Métrica do sinal

- IC diário: correlação de Spearman, entre as ações do dia, da nota com o rótulo realizado.
- Por ano: IC médio e p-valor unilateral (H0: IC médio ≤ 0) por **bootstrap em blocos circulares** da série de IC
  diários: blocos de 20 pregões (o dobro da sobreposição de 10 dias dos rótulos), 2000 reamostragens, série
  centrada na média; p = fração das médias reamostradas ≥ IC médio observado. Escolhido no lugar da permutação
  dentro do dia porque esta ignora a correlação entre dias criada pelos rótulos sobrepostos e daria p pequenos
  demais. Semente fixa 12345.
- Agregado 2012–2026: IC médio de todos os dias e estatística t de Newey-West (HAC) com 20 defasagens.

## Regra de aprovação (sinal)

**PASSA** se (a) IC médio > 0 com p < 0,05 em pelo menos 10 dos 15 anos **e** (b) IC médio agregado > 0 com t de
Newey-West > 2. Caso contrário, **REPROVA**.

## Checagem econômica (só informativa)

- A cada 10 pregões (o primeiro é o primeiro pregão de teste de 2012) usa a nota do dia t: compra as 20 maiores
  notas com peso igual no fechamento de t+1 e segura até o fechamento de t+11 (que é a próxima compra). Ação sem
  preço antes do fim do período sai pelo último preço conhecido.
- Comparações: (a) todos os membros do dia t com peso igual, mesmo rebalanceamento; (b) SPY com dividendos nos
  mesmos períodos.
- Custos: bruto; líquido de 0,10% por lado sobre o valor negociado (giro calculado com os pesos que derivaram no
  período); e líquido de custo **e** de financiamento de CFD de 7,8% ao ano sobre o valor mantido (7,8% × 10/252
  por período). SPY: custo só na entrada e na saída do teste; financiamento igual ao das outras.
- Por período 2012–2019 e 2020–2026 e por ano: CAGR, queda máxima e Sharpe (retornos de 10 pregões, anualizado
  por √25,2, sem taxa livre).
- Pergunta separada: o top-20 bate o peso igual do universo, líquido de 0,10%, em 2020–2026 (CAGR maior)?

## Resultado por ano (IC diário de Spearman, fora da amostra)

| Ano | Dias | Ações/dia | IC médio | p (bootstrap em blocos) | Positivo e p<0,05 |
|---|---|---|---|---|---|
| 2012 | 250 | 413 | -0.0182 | 0.883 | não |
| 2013 | 252 | 429 | 0.0035 | 0.470 | não |
| 2014 | 252 | 436 | 0.0118 | 0.241 | não |
| 2015 | 252 | 447 | -0.0073 | 0.662 | não |
| 2016 | 252 | 469 | 0.0082 | 0.326 | não |
| 2017 | 251 | 483 | 0.0217 | 0.014 | sim |
| 2018 | 251 | 490 | 0.0094 | 0.230 | não |
| 2019 | 252 | 495 | 0.0149 | 0.266 | não |
| 2020 | 253 | 496 | 0.0155 | 0.254 | não |
| 2021 | 252 | 465 | 0.0175 | 0.221 | não |
| 2022 | 251 | 470 | 0.0112 | 0.203 | não |
| 2023 | 250 | 478 | -0.0077 | 0.662 | não |
| 2024 | 252 | 482 | 0.0069 | 0.305 | não |
| 2025 | 250 | 489 | 0.0281 | 0.010 | sim |
| 2026 | 222 | 496 | 0.0133 | 0.236 | não |

Anos aprovados: **2 de 15** (precisa de 10 de 15). IC médio agregado 0.0086, t de Newey-West (20 defasagens) = 1.85 (precisa > 2).

## Veredito: **REPROVA**

## Checagem econômica (informativa) — líquido de 0,10% por lado

| Período | Série | CAGR | Queda máx. | Sharpe |
|---|---|---|---|---|
| 2012-2019 | Top-20 (líquido) | 13.5% | -28.9% | 0.80 |
| 2012-2019 | Peso igual (universo) (líquido) | 14.5% | -16.9% | 1.16 |
| 2012-2019 | SPY (líquido) | 14.7% | -15.9% | 1.24 |
| 2012-2019 | Top-20 (líquido + CFD 7,8%) | 5.0% | -33.0% | 0.36 |
| 2012-2019 | Peso igual (universo) (líquido + CFD 7,8%) | 5.9% | -21.0% | 0.53 |
| 2012-2019 | SPY (líquido + CFD 7,8%) | 6.2% | -17.7% | 0.57 |
| 2012-2019 | Top-20 (bruto) | 17.5% | -27.2% | 0.99 |
| 2012-2019 | Peso igual (universo) (bruto) | 14.6% | -16.9% | 1.17 |
| 2012-2019 | SPY (bruto) | 14.8% | -15.9% | 1.24 |
| 2020-2026 | Top-20 (líquido) | 8.6% | -46.5% | 0.42 |
| 2020-2026 | Peso igual (universo) (líquido) | 11.9% | -29.9% | 0.71 |
| 2020-2026 | SPY (líquido) | 14.1% | -24.4% | 0.85 |
| 2020-2026 | Top-20 (líquido + CFD 7,8%) | 0.5% | -47.2% | 0.18 |
| 2020-2026 | Peso igual (universo) (líquido + CFD 7,8%) | 3.5% | -30.6% | 0.28 |
| 2020-2026 | SPY (líquido + CFD 7,8%) | 5.6% | -27.8% | 0.40 |
| 2020-2026 | Top-20 (bruto) | 12.3% | -46.2% | 0.52 |
| 2020-2026 | Peso igual (universo) (bruto) | 12.0% | -29.9% | 0.71 |
| 2020-2026 | SPY (bruto) | 14.1% | -24.4% | 0.85 |

Top-20 bate o peso igual do universo, líquido de 0,10%, em 2020-2026? **não**.
Por ano: `economico.csv`. IC diário: `ic_diario.csv`. Por ano: `ic_por_ano.csv`.

## O que isso quer dizer (para quem não é técnico)

1. O modelo não mostrou, de forma repetida e confiável, que ordena as ações melhor do que o acaso.
2. O teste usou só dados que o modelo não tinha visto, um ano de cada vez, como seria na vida real.
3. Algum ano bom pode ter sido sorte: a regra pedia acerto consistente em pelo menos 10 de 15 anos.
4. Sem sinal comprovado, qualquer lucro do robô depende do mercado subir, não da escolha das ações.
5. Não use dinheiro real com este modelo; se continuar, só em conta demo.

## Execução (2026-12-05, sessão na nuvem)

- `rodar.sh 2026-12-04`, sem os dados em uso (`us_data_2026`): montado do zero a partir do `us_data` original do Qlib
  (até 2020-11-10) com `~/qlib-src` na tag v0.9.7 e pyqlib 0.9.7.
- Yahoo: 672 papéis baixados com o atraso padrão do coletor (1 s), sem nenhum 429. 4 membros ficaram sem dados novos
  (KVUE, PSKY, TECH, WBD), dentro da tolerância da montagem.
- `auditar_dados.py`: aprovada ("dados até 2026-12-04, 4 papel(is) sem dados novos"), sem referência para comparar.
- A primeira execução do teste parou no fim por falta do pacote `statsmodels` (t de Newey-West) no `.venv`; foi
  instalado e o teste rodou de novo sobre os mesmos dados, sem mudar nada do protocolo nem do código.
- Arquivos completos em `resultado/`.
