# Teste do sinal do modelo calibrado — protocolo pré-registrado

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
