# Calibracao do RD_Demo (S&P 500) — backtest pre-registrado

Resultado: **NAO PASSOU**. O t do excesso diario contra o SPY deu 1,59 (o minimo era 2,0) e o max drawdown deu -66%, contra -34% do SPY (o limite era 1,5 vez).

Os scripts usam a pasta de trabalho `/tmp/rdcal` (caminhos fixos no codigo). Rode-os nesta ordem:

1. `scripts/dl.py` baixa do Yahoo (API v8 chart), em serie, os membros atuais do S&P 500 e o SPY, de 2009-01-01 a 2026-11-27. Antes de rodar, salve a lista de membros em `/tmp/rdcal/sp500.csv`, a partir do SP500_URL de `rdagent/app/us_market_data.py`.
2. `scripts/build.py` monta os paineis ajustados e o universo das acoes com pelo menos 750 pregoes (ficaram 493).
3. `scripts/conf.py` reproduz o robo atual (conferencia). `scripts/conv.py` compara convencoes de preco e `scripts/seeds.py` mede a sensibilidade a seed.
4. `scripts/select.py` faz a selecao do modelo: 96 candidatos em 2 folds. Sai em `resultados/model_selection.csv`.
5. `scripts/rules.py` testa a grade de regras do EA nas previsoes fora da amostra de 2016-2019. Sai em `resultados/rules_grid.csv` e `resultados/preregistered.json`.
6. `scripts/test.py` roda o teste unico de 2020-2026, com retreino anual walk-forward, o robo atual, o SPY, o equal-weight e 100 carteiras aleatorias. Sai em `resultados/test_results.csv` e `resultados/final.json`.

`scripts/lib.py` tem as features, a normalizacao, o LightGBM, o simulador do EA e as metricas.

Convencoes fixas:
- sinal no fechamento de t, compra e venda na abertura de t+1;
- stop durante o dia, executado na abertura quando o preco ja abre abaixo dele;
- prazo contado em dias corridos;
- precos ajustados e marcacao no fechamento;
- metade do custo em cada ponta.

O `resultados/prereg.sha256` guarda os hashes do pre-registro, gerados antes do teste.

Ressalvas: o universo tem vies de sobrevivencia (so membros atuais do S&P 500), nao ha slippage e as posicoes usam fracoes de acao, enquanto o EA compra o lote minimo.
