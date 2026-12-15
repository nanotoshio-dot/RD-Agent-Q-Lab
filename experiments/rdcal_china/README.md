# Teste pré-registrado: ranking do RD nas ações chinesas — resultado

**Veredito: NÃO PASSOU.** Os quatro critérios falharam.

## Como foi feito

- Plano fixo em `preregistro.json` e `PREREGISTRO.md`, escritos antes de qualquer resultado (sha256 conferido).
- Dados diários do Yahoo (API v8), 2009-01-01 a 2026-11-27, ajustados como em `experiments/rdcal/scripts/build.py`.
- Modelo: o LightGBM calibrado do RD (Alpha20 + 9 extras, rótulo de 10 dias, 26 rodadas), retreinado todo ano de 2020 a 2026.
- Variante principal: treino só nas 493 ações do S&P 500 com 750+ pregões; o modelo dá notas às 15 chinesas. Variante informativa: treino com S&P + chinesas.
- Robô: lista das 5 melhores, até 3 posições e 3 compras por dia, 10 dias corridos, stop de 20%, sai quando a ação deixa a lista. Sinal no fechamento, ordem na abertura seguinte.
- Período do teste: 2020-01-02 a 2026-11-27. Custo de 0,15% (base) e 0,40% (estresse) na ida e volta.
- Conferência antes do teste: o resultado calibrado do S&P 500 foi reproduzido (CAGR +30,5% contra +30,1% antes, Sharpe 0,79 contra 0,79, IC 0,016 contra 0,016). Ver `resultados/check_sp500.json`.

## Resultados (custo de 0,15%)

| | Retorno ao ano | Sharpe | Queda máx. | t vs EW | IC | Vence aleatórias |
|---|---|---|---|---|---|---|
| **Principal** | **-10,4%** | 0,08 | -88,4% | -1,01 | -0,025 | 19/100 |
| Informativa | -5,2% | 0,18 | -87,7% | -0,50 | -0,040 | 35/100 |
| Aleatória persistente (mediana) | -1,4% | 0,20 | -77,4% | -0,70 | | |
| Aleatória diária (mediana, info) | -19,3% | -0,22 | -89,3% | -2,98 | | |
| Carteira igual chinesa (EW) | +6,9% | 0,36 | -72,1% | | | |
| MCHI | -2,3% | 0,07 | -62,8% | | | |
| FXI | -2,4% | 0,07 | -60,8% | | | |
| SPY | +14,2% | 0,76 | -33,7% | | | |

No custo de 0,40%: principal -20,9% ao ano, queda máx. -94,3%, t vs EW -2,15, vence 17/100 aleatórias. A informativa dá -16,3%.

O IC diário (Spearman entre nota e retorno de 10 dias, dias com 8+ ações) é negativo nas duas variantes. A queda da principal chega a -15% (trava do expert) já em 2020-03-12.

Tabela completa em `resultados/test_results.csv` e `resultados/final.json`.

## Critérios (custo base, variante principal)

| Critério | Exigido | Obtido | |
|---|---|---|---|
| t do excesso diário sobre EW | ≥ 2,0 | -1,01 | falhou |
| Retorno ao ano acima do EW e de zero | > +6,9% e > 0 | -10,4% | falhou |
| Queda máxima não pior que a do EW | ≥ -72,1% | -88,4% | falhou |
| Supera 95 de 100 aleatórias | ≥ 95 | 19 | falhou |

## Ressalvas

- **Sobrevivência:** o universo tem só ações ainda listadas e oferecidas hoje; isso tende a favorecer o EW e as aleatórias, não o modelo.
- Sem slippage.
- Posições com frações de ação.
- O financiamento do CFD não foi modelado (pioraria o resultado).
- Universo pequeno: 12 a 15 ações elegíveis por dia, com a lista de 5 cobrindo um terço delas.

## Arquivos

- `scripts/`: `dl.py` (download), `build.py` (painéis), `check_sp500.py` (conferência), `test_china.py` (teste), `common.py` e `lib.py` (cópia de `experiments/rdcal/scripts/lib.py`, só com a pasta trocada). Pasta de trabalho: `/tmp/rdcal_china`.
- `resultados/china_predictions.csv`: notas das chinesas nas duas variantes (vazio quando a ação não é elegível).
- `resultados/random_persistent_*.csv` e `random_daily_*.csv`: as 100 carteiras aleatórias (seeds 1000 a 1099).

Nota: na primeira execução o script parou num erro de nome de índice no cálculo do IC, antes de mostrar qualquer resultado; foi corrigido e rodado de novo. Depois mudou só a forma de salvar as previsões (sem linhas vazias) e o t do EW contra ele mesmo (ruído de arredondamento, agora vazio); os números não mudaram.
