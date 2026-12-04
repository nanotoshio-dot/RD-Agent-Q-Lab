# Fatores da rodada de 30 ciclos com a NVIDIA

Rodada que decide (EMENDA_NVIDIA.md), código do commit `740ac93`, modelo `nvidia/nemotron-3-ultra-550b-a55b`.
Aqui estão os 26 fatores, de 17 ciclos, que passaram pela poda do RD-Agent e chegaram à simulação.
Os outros ciclos não levaram fator novo à simulação e não têm pasta.

Em cada pasta `ciclo_NN/`:

- `<fator>/factor.py`: o código do fator, como o RD-Agent o registrou;
- `hipotese.txt`: a hipótese do ciclo, em texto;
- `ciclo.json`: número do ciclo, hipótese, o que a poda disse de cada fator proposto, o resultado da simulação
  que o próprio RD-Agent registrou e a decisão dele.

**Aviso:** os números da simulação são de 2018-2019, dados de desenvolvimento. Servem só como sinal de que o
ciclo funciona; não são resultado. Nenhum dado de 2020 em diante foi aberto, e nenhuma auditoria foi feita aqui.

O ciclo 19 levou à simulação o mesmo código do ciclo 18 (`Volume_Price_Rank_Corr_20D`); são 25 códigos distintos.

| Ciclo | Fatores que foram à simulação | O RD-Agent aceitou o ciclo? |
|---|---|---|
| 1 | `Momentum_5D`, `Momentum_20D` | sim |
| 3 | `DollarVolume_20D` | não |
| 4 | `DollarVolume_Volatility_20D` | não |
| 7 | `Volume_Return_Corr_20D`, `Skewness_20D` | sim |
| 9 | `Momentum_Volatility_Interaction_20D`, `Volume_Weighted_Momentum_20D` | sim |
| 10 | `Volume_Price_Divergence_20D`, `Close_Position_Volatility_Interaction_20D` | não |
| 14 | `Momentum_Consistency_20D` | não |
| 16 | `Fractal_Efficiency_20D`, `Volume_Weighted_Efficiency_20D` | não |
| 18 | `Volume_Price_Rank_Corr_20D` | não |
| 19 | `Volume_Price_Rank_Corr_20D` | não |
| 21 | `Volume_Weighted_Intraday_Momentum_20D`, `Intraday_Overnight_Divergence_20D` | não |
| 23 | `Volume_Regime_Return_Spread_20D` | não |
| 25 | `Rolling_OLS_Predicted_Return_1D`, `Garman_Klass_Volatility_20D`, `Volume_Weighted_Garman_Klass_Volatility_20D` | não |
| 26 | `Momentum_12M_1M_252D_21D` | não |
| 27 | `CS_Rank_DollarVolume_20D` | não |
| 29 | `Rolling_Quantile_Prediction_1D_60D` | não |
| 30 | `Rolling_Quantile_Prediction_1D_120D`, `Rolling_PCA_Factor_120D` | sim |
