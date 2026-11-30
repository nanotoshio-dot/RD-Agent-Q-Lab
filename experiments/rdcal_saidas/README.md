# Formas de vender do robô dos EUA, 2016 a 2026

Plano fixo em `plano.json` e `PLANO.md`, escritos antes de rodar (sha256 conferido). É só um teste: nada no robô muda.

## Como foi feito

- Mesmos dados e modelo de `experiments/rdcal_travas`: Yahoo diário, 493 ações atuais do S&P 500, LightGBM do pré-registro, retreinado todo ano de 2016 a 2026 (2016 treinado em 2010-2015, e assim por diante).
- Mesmo robô, lote, limites, travas e custos de `rdcal_travas`; só muda a saída (`scripts/ea_sim.py`, variantes em `VARIANTS`).
- Alvo e stop: na abertura, se o preço já passou do stop ou do alvo, vende na abertura; durante o dia, vende no preço do stop ou do alvo; se os dois acontecem no mesmo dia, conta o stop.
- V4: o stop novo vale a partir do pregão seguinte e é recalculado a cada fechamento. No limite de risco, o risco aberto é (entrada − stop atual) × tamanho, nunca abaixo de zero, que é a fórmula de `rdcal_travas`. Só muda alguma coisa depois que o stop do V4 sobe.
- Escolha: maior Sharpe em 2016-2019, cenário A, custo base. Conferência em 2020-2026.
- Testes: `scripts/test_ea_sim.py` (os de `rdcal_travas`) e `scripts/test_saidas.py` (alvo, alvo na abertura, stop e alvo no mesmo dia, stop que sobe, Qlib, 5 dias). Todos passam.

## Seleção, 2016-2019, cenário A, custo base

| Forma | Retorno ao ano | Sharpe | Queda máx. | Pior ano | Operações | Acerto | Dias corridos médios | Ganho médio | Perda média | Saídas: prazo / lista / stop / alvo / stop que sobe |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 atual | +22,3% | 1,84 | -13,6% | 2018: +15,2% | 820 | 58,3% | 8,2 | +5,3% | -4,3% | 486 / 326 / 8 / 0 / 0 |
| **V2 alvo +20%** | +23,1% | **1,96** | -10,6% | 2016: +15,3% | 829 | 58,9% | 8,1 | +5,2% | -4,4% | 471 / 330 / 7 / 21 / 0 |
| V3 alvo +10% | +17,9% | 1,59 | -14,4% | 2018: +14,1% | 866 | 58,0% | 7,6 | +5,0% | -4,6% | 428 / 291 / 10 / 137 / 0 |
| V4 stop que sobe | +19,8% | 1,64 | -12,6% | 2018: +15,4% | 828 | 58,8% | 8,2 | +5,2% | -4,7% | 470 / 322 / 12 / 0 / 24 |
| V5 como o Qlib | +21,5% | 1,72 | -15,0% | 2018: +9,3% | 378 | 63,0% | 18,1 | +7,9% | -6,4% | 0 / 364 / 14 / 0 / 0 |
| V6 5 dias | +17,8% | 1,47 | -12,0% | 2019: +8,0% | 1280 | 55,6% | 5,4 | +4,2% | -3,7% | 957 / 315 / 8 / 0 / 0 |
| SPY com dividendos | +14,3% | 1,11 | -19,4% | 2018: -4,6% | | | | | | |

## Teste, 2020-2026, cenário A, custo base

| Forma | Retorno ao ano | Sharpe | Queda máx. | Pior ano | Operações | Acerto | Dias corridos médios | Ganho médio | Perda média | Saídas: prazo / lista / stop / alvo / stop que sobe |
|---|---|---|---|---|---|---|---|---|---|---|
| V1 atual | +9,1% | 0,56 | -35,3% | 2022: -23,3% | 1431 | 52,2% | 8,0 | +7,7% | -7,1% | 805 / 567 / 59 / 0 / 0 |
| **V2 alvo +20%** | +8,8% | 0,57 | -33,8% | 2022: -22,8% | 1464 | 51,7% | 7,8 | +7,7% | -7,1% | 768 / 540 / 61 / 95 / 0 |
| V3 alvo +10% | +4,8% | 0,36 | -32,8% | 2022: -22,9% | 1635 | 55,6% | 6,7 | +6,7% | -7,7% | 620 / 511 / 84 / 420 / 0 |
| V4 stop que sobe | +9,9% | 0,62 | -32,2% | 2022: -20,2% | 1488 | 53,4% | 7,7 | +7,3% | -7,0% | 736 / 564 / 65 / 0 / 123 |
| V5 como o Qlib | +15,9% | 0,84 | -39,2% | 2022: -22,6% | 773 | 56,1% | 15,2 | +11,0% | -9,9% | 0 / 687 / 86 / 0 / 0 |
| V6 5 dias | +10,6% | 0,64 | -33,0% | 2022: -21,6% | 2235 | 52,0% | 5,3 | +6,1% | -5,7% | 1623 / 563 / 49 / 0 / 0 |
| SPY com dividendos | +14,2% | 0,76 | -33,7% | 2022: -18,2% | | | | | | |

Ganho e perda médios: resultado líquido (custos e financiamento) sobre o valor da posição. Cenário C, custo de estresse e o resto estão em `resultados/tabela.csv`.

## Resposta

- **A regra escolhe o V2, alvo de +20%** (Sharpe 1,96 contra 1,84 do atual em 2016-2019).
- Em 2020-2026 o V2 fez **+8,8% ao ano com queda máxima de -33,8%**, contra **+9,1% e -35,3%** do atual. A queda é um pouco menor e o retorno um pouco menor, então o V2 **não ganha do atual nas duas coisas**. A diferença é pequena e está dentro do ruído.
- Só 0,1% das operações do V1 (1 de 820) em 2016-2019 e 1,1% (16 de 1431) em 2020-2026 chegaram a +10% num fechamento e terminaram no prejuízo. Das que chegaram a +10%, foram 1,2% e 6,6%. Por isso garantir o lucro quase não muda nada.
- O alvo de +10% (V3) piora bastante: corta os ganhos e não reduz as perdas. Sem prazo (V5) foi a melhor no teste (+15,9%, mas com queda de -39%), e também ganha no custo de estresse. Não foi a escolhida em 2016-2019, e comparar as seis no período de teste favorece a que parece melhor.

## Conferência

- O check de `rdcal_travas` (5 partes iguais, `lib.simulate`, 2020-2026) deu +35,2% ao ano aqui, contra +35,3% lá (`resultados/check_previsoes.json`).
- O V1, cenário A, custo base, 2020-2026 deu **+9,1% ao ano, contra +15,5% em `rdcal_travas`** (queda -35,3% contra -34,5%, 1431 operações contra 1423). Rodei o `ea_sim.py` original de `rdcal_travas` com estas previsões e ele dá exatamente o mesmo +9,07%. A diferença vem dos dados baixados de novo e do modelo retreinado, não das mudanças no simulador. É a sensibilidade já descrita em `rdcal_travas`: com lote de 8% e 5 vagas, mudanças pequenas nas notas mexem vários pontos no retorno ao ano. Todas as formas aqui usam as mesmas previsões, então a comparação entre elas continua valendo. O nível absoluto tem incerteza de vários pontos.

## Ressalvas

- Viés de sobrevivência: só as ações que estão hoje no S&P 500. Isso pesa mais em 2016-2019, que fica bom demais (+22% ao ano e nenhum ano negativo).
- Sem slippage. Com barras diárias não dá para saber se o stop ou o alvo veio primeiro, então conta o stop.
- Lote fracionado.
- Comparar as seis formas no teste é otimista para a que parece melhor. Só a forma escolhida em 2016-2019 é um teste justo.
- Posições abertas no fim de cada período ficam marcadas no fechamento, não fechadas. Cada período começa do zero.

## Arquivos

- `scripts/`: `dl.py`, `build.py`, `lib.py` e `common.py` (copiados, com o walk-forward 2016-2026), `pred.py` (previsões e check), `ea_sim.py`, `test_ea_sim.py`, `test_saidas.py`, `run.py`.
- `resultados/`: `final.json` (tudo, mais a escolha e a conferência), `tabela.csv` (forma × cenário × custo × período), `check_previsoes.json`, `curvas_patrimonio_selection.csv` e `curvas_patrimonio_test.csv` (patrimônio diário, começando em 1).
