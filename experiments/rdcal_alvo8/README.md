# Stop no zero a +5% e alvo de +8% no robô dos EUA, 2016 a 2026

O plano está em `plano.json`, escrito antes de rodar (sha256 conferido: `029dc99b…5b15a`). É só um teste: nada no robô muda.

**Pergunta.** Pôr o stop no preço de compra depois que a ação sobe 5%, e vender com +8%, é melhor do que a saída de hoje?

## Como foi feito

- Tudo igual a `experiments/rdcal_saidas`: dados do Yahoo baixados de novo, 493 ações atuais do S&P 500, o mesmo modelo retreinado todo ano de 2016 a 2026, o mesmo robô, as mesmas travas e os mesmos custos. Os scripts foram copiados para `scripts/`.
- **V1 atual:** vende depois de 10 dias corridos ou quando a ação sai da lista das 20, com stop de 20% e sem alvo.
- **V7:** igual ao V1, mais duas regras:
  - quando a máxima de um dia chega a +5% sobre a compra, o stop vai para o preço de compra a partir do pregão seguinte e nunca desce;
  - um alvo de +8% sobre a compra.
- Execução: se a abertura já passou do stop ou do alvo, vende na abertura. Durante o dia, vende no preço do stop ou do alvo. Se os dois acontecem no mesmo dia, conta o stop. A decisão de mover o stop é tomada no fechamento.
- Testes (todos passam):
  - `test_ea_sim.py` e `test_saidas.py`, copiados de `rdcal_saidas`;
  - `test_alvo8.py`, novo: o stop vai para o zero só no pregão seguinte e nunca desce; o alvo de +8% durante o dia e na abertura; o stop no zero e o alvo no mesmo dia, em que conta o stop.

## 2016-2019, cenário A (sem travas), custo base

| Forma | Retorno ao ano | Sharpe | Queda máx. | Pior ano | Operações | Acerto | Dias corridos médios | Ganho médio | Perda média |
|---|---|---|---|---|---|---|---|---|---|
| V1 atual | **+24,2%** | 1,97 | -11,0% | 2018: +17,9% | 806 | 59,2% | 8,4 | +5,5% | -4,6% |
| V7 zero +5% e alvo +8% | +19,8% | 1,78 | -12,4% | 2017: +17,4% | 959 | 55,8% | 6,7 | +5,1% | -4,2% |
| SPY com dividendos | +14,3% | 1,11 | -19,3% | 2018: -4,6% | | | | | |

## 2020-2026, cenário A (sem travas), custo base

| Forma | Retorno ao ano | Sharpe | Queda máx. | Pior ano | Operações | Acerto | Dias corridos médios | Ganho médio | Perda média |
|---|---|---|---|---|---|---|---|---|---|
| V1 atual | **+9,9%** | 0,60 | -33,8% | 2022: -25,5% | 1431 | 52,0% | 8,0 | +7,7% | -7,0% |
| V7 zero +5% e alvo +8% | +4,8% | 0,38 | -30,5% | 2022: -23,6% | 1889 | 50,5% | 5,6 | +6,2% | -5,8% |
| SPY com dividendos | +14,2% | 0,76 | -33,7% | 2022: -18,2% | | | | | |

Ganho e perda médios são o resultado líquido de cada operação (com custos e financiamento) sobre o valor da posição.

## Saídas por motivo (cenário A, custo base)

| Período | Forma | Prazo | Saiu da lista | Stop de 20% | Alvo +8% | Stop no zero |
|---|---|---|---|---|---|---|
| 2016-2019 | V1 | 482 | 315 | 9 | 0 | 0 |
| 2016-2019 | V7 | 361 | 286 | 9 (0,9%) | 223 (23,3%) | 80 (8,3%) |
| 2020-2026 | V1 | 788 | 584 | 59 | 0 | 0 |
| 2020-2026 | V7 | 503 | 477 | 79 (4,2%) | 576 (30,5%) | 254 (13,4%) |

Uma parte dessas saídas foi na abertura, por salto. Em 2020-2026: 110 dos 576 alvos (vendidos acima de +8%) e 92 dos 254 stops no zero (vendidos abaixo do preço de compra). Em 2016-2019: 34 de 223 e 16 de 80.

## Outros cenários e custos (retorno ao ano / queda máx.)

| Período | Cenário | Custo | V1 | V7 |
|---|---|---|---|---|
| 2016-2019 | A | estresse | +20,1% / -12,3% | +16,3% / -12,2% |
| 2016-2019 | C | base | +24,2% / -11,0% | +19,8% / -12,4% |
| 2016-2019 | C | estresse | +20,1% / -12,3% | +16,3% / -12,2% |
| 2020-2026 | A | estresse | +3,0% / -37,2% | -1,7% / -39,8% |
| 2020-2026 | C | base | +9,7% / -33,8% | +4,8% / -30,5% |
| 2020-2026 | C | estresse | +2,5% / -38,0% | -1,8% / -39,8% |

Em 2016-2019 as travas não dispararam nenhuma vez, por isso o cenário C é igual ao A. O resto está em `resultados/tabela.csv` e `resultados/final.json`.

## Resposta

**O V7 não é melhor.** A regra do plano pedia que o V7 ganhasse do V1 no retorno ao ano nos dois períodos e não tivesse queda máxima pior em 2020-2026. Ele perde no retorno nos dois períodos:

- 2016-2019: +19,8% contra +24,2%;
- 2020-2026: +4,8% contra +9,9%.

A queda máxima em 2020-2026 foi um pouco menor (-30,5% contra -33,8%), mas isso não basta pela regra. O V7 também perde em todos os outros cenários e custos.

Por quê: o alvo de +8% corta as operações boas (ganho médio cai de +7,7% para +6,2% em 2020-2026). O stop no zero vende ações que voltam ao preço de compra e depois subiriam. O robô passa a operar mais (1889 contra 1431 operações) e paga mais custo. O acerto também cai.

## Conferência

- O V1 daqui foi comparado com o V1 de `rdcal_saidas`, com as mesmas chaves. 2020-2026, A, base: **+9,9% ao ano aqui, contra +9,1% lá** (queda -33,8% contra -35,3%, 1431 operações nos dois). 2016-2019, A, base: +24,2% contra +22,3%.
- A maior diferença é em 2016-2019 com custo de estresse: +20,1% contra +13,4%. É a sensibilidade já descrita em `rdcal_travas` e `rdcal_saidas`: com lote de 8% e 5 vagas, mudanças pequenas nas notas mexem vários pontos no retorno ao ano. Aqui as notas mudaram porque os dados foram baixados de novo e o modelo foi retreinado.
- Para ter certeza de que a mudança no simulador não mexeu no V1, rodei o `ea_sim.py` original de `rdcal_saidas` com estas previsões. Ele deu exatamente o mesmo patrimônio do V1 daqui, nos dois períodos, cenários e custos (diferença 0). As duas formas usam as mesmas previsões, então a comparação entre elas vale. O nível absoluto tem incerteza de vários pontos.
- O check de `rdcal_travas` (5 partes iguais, `lib.simulate`, 2020-2026) deu +32,2% ao ano aqui, contra +35,3% lá (`resultados/check_previsoes.json`). É a mesma sensibilidade.

## Ressalvas

- Viés de sobrevivência: só as ações que estão hoje no S&P 500. Isso pesa mais em 2016-2019.
- Sem slippage. Com barras diárias não dá para saber se o stop ou o alvo veio primeiro, então conta o stop. Isso é contra o V7, que tem um stop bem mais perto da compra.
- Lote fracionado.
- Posições abertas no fim de cada período ficam marcadas no fechamento, não fechadas. Cada período começa do zero.
- No limite de risco, uma posição com stop no zero conta como risco zero, que é a fórmula de `rdcal_saidas`. Isso pode liberar uma compra que o V1 não faria depois de uma queda do patrimônio. O limite de 5 posições continua valendo.

## Arquivos

- `scripts/`:
  - `dl.py`, `build.py`, `lib.py`, `common.py` e `pred.py`, copiados de `rdcal_saidas`;
  - `ea_sim.py`, com a variante V7 (`be_trigger`) em `VARIANTS`;
  - `test_ea_sim.py`, `test_saidas.py` e `test_alvo8.py`;
  - `run.py`, que roda V1 e V7, aplica a regra do plano e faz a conferência.
- `resultados/`:
  - `final.json`: tudo, mais a resposta e a conferência;
  - `tabela.csv`: forma × cenário × custo × período;
  - `check_previsoes.json`;
  - `curvas_patrimonio_selection.csv` e `curvas_patrimonio_test.csv`: patrimônio diário, começando em 1.
