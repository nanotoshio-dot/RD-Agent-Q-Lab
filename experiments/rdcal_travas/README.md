# Robô dos EUA com o lote e as travas de verdade, 2020 a 2026

Plano fixo em `plano.json` e `PLANO.md`, escritos antes de rodar (sha256 conferido). Nada foi escolhido nem ajustado.

## Como foi feito

- Dados diários do Yahoo, ações atuais do S&P 500 com 750+ pregões (493) e SPY.
- Modelo e previsões iguais aos de `experiments/rdcal_china`: LightGBM calibrado, retreinado todo ano de 2020 a 2026.
- Robô (`scripts/ea_sim.py`): lista das 20 melhores do fechamento anterior, compra na abertura, até 5 posições e 10 compras por dia, 10 dias corridos, stop de 20%, sai quando deixa a lista.
- Lote: 2% de risco sobre 80% do patrimônio, ou seja, cada posição vale 8% do patrimônio na abertura. Limite de risco de 10% da base e de margem de 30% do patrimônio.
- Trava diária: não compra no dia em que abre 4% abaixo do fechamento anterior. Trava de topo: não compra quando cai 15% desde o topo; as posições abertas seguem até a saída.
- Contas como CFD: financiamento sobre o valor das posições a cada dia corrido. Base: 0,15% ida e volta e 5% ao ano. Estresse: 0,40% e 7,5% ao ano.
- Testes do simulador em `scripts/test_ea_sim.py` (todos passam).

## Conferência

O check do plano deu **+35,3% ao ano**, contra +30,5% no teste anterior (`resultados/check.json`). São 4,8 pontos, mais que o previsto. Investiguei antes de rodar o robô: o código é o mesmo; os dados foram baixados de novo e as versões das bibliotecas podem ser outras. As notas da China refeitas aqui têm correlação de 0,99 com as salvas, com diferença de uns 6% do desvio. Uma diferença desse tamanho nas notas, simulada como ruído, espalha o check entre +24% e +44% (desvio de 5 pontos). IC, acerto e número de operações batem. Uma conferência cruzada do `ea_sim.py` com lote de 20% e sem travas dá +36,6%, correlação diária de 0,994 com o check.

## Resultados, custo base (0,15% e 5% ao ano)

| Cenário | Retorno ao ano | Sharpe | Queda máx. | Pior ano | Operações | Acerto | Dias corridos médios | Investido médio | Financiamento pago | Travas de topo | Dias sem compra: trava diária / de topo |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A, sem travas | +15,5% | 0,87 | -34,5% | 2022: -24,4% | 1423 | 52,2% | 8,0 | 36,5% | 21,7% do capital inicial | 0 | 0 / 0 |
| B, travas sem destravar | -1,9% | -0,51 | -14,8% | 2020: -12,5% | 43 | 34,9% | 7,8 | 1,1% | 0,4% do capital inicial | 1 | 2 / 1686 |
| C, destrava no dia seguinte | +15,0% | 0,84 | -35,1% | 2022: -25,1% | 1424 | 52,2% | 8,0 | 36,5% | 21,3% do capital inicial | 5 | 3 / 3 |
| Check: 5 partes iguais, sem travas, sem financiamento | +35,3% | 0,86 | -69,7% | 2022: -57,4% | | | | | | | |
| SPY com dividendos | +14,2% | 0,76 | -33,7% | 2022: -18,2% | | | | | | | |

## Resultados, custo de estresse (0,40% e 7,5% ao ano)

| Cenário | Retorno ao ano | Sharpe | Queda máx. | Pior ano | Operações | Acerto | Dias corridos médios | Investido médio | Financiamento pago | Travas de topo | Dias sem compra: trava diária / de topo |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A, sem travas | +7,3% | 0,47 | -37,9% | 2022: -29,9% | 1406 | 50,9% | 8,1 | 36,4% | 24,3% do capital inicial | 0 | 0 / 0 |
| B, travas sem destravar | -2,1% | -0,55 | -15,1% | 2020: -13,4% | 43 | 32,6% | 7,8 | 1,1% | 0,6% do capital inicial | 1 | 2 / 1686 |
| C, destrava no dia seguinte | +7,1% | 0,46 | -37,9% | 2022: -29,9% | 1405 | 51,0% | 8,1 | 36,4% | 24,2% do capital inicial | 7 | 3 / 1 |

Investido médio: valor das posições sobre o patrimônio no fechamento. Dias sem compra: pregões em que a trava estava ativa na hora de comprar.

## Datas das travas de topo

- B, base e estresse: 2020-03-16 (abertura). Depois disso o robô não compra mais.
- C, base: 2020-03-16 (abertura), 2022-01-24 (abertura), 2022-04-21 (fechamento), 2022-12-27 (fechamento), 2025-04-07 (abertura).
- C, estresse: 2020-03-16 (abertura), 2022-01-21, 2022-04-21, 2022-06-16, 2022-12-19, 2025-02-24, 2025-04-08 (todas no fechamento).

## Resposta

Com o lote de 8% por posição o robô fica só uns 36% investido, e a queda de -70% do teste anterior vira -35%. Sem travas, ou destravando no dia seguinte, ele faria uns +15% ao ano no custo base, perto do SPY (+14,2%) e com queda parecida; no custo de estresse, uns +7%. Sem destravar, a trava de topo dispara em 16/03/2020 e o robô fica parado o resto do período, com -2% ao ano.

## Ressalvas

- Viés de sobrevivência: só as ações que estão hoje no S&P 500.
- Sem slippage; execução exata na abertura ou no stop.
- Lote fracionado: contas pequenas arredondam para o lote mínimo da corretora.
- O topo do expert também vê o patrimônio durante o dia, então ele pode travar um pouco antes do que aqui.
- A taxa de financiamento é uma hipótese, como em `research/backtest_multimercado`.
- O check ficou 4,8 pontos acima do anterior (ver Conferência): esta estratégia de 5 vagas é muito sensível a pequenas mudanças nas notas, então os números acima têm incerteza de vários pontos ao ano.
- Posições abertas em 27/11/2026 ficam marcadas no fechamento, não fechadas.

## Arquivos

- `scripts/`: `dl.py`, `build.py`, `check.py`, `ea_sim.py`, `test_ea_sim.py`, `run.py`, `cross_check.py`, e os diagnósticos `diag_noise.py` e `diag_china_preds.py`.
- `resultados/`: `check.json`, `final.json`, `tabela.csv`, `curvas_patrimonio.csv` (patrimônio diário de cada cenário e das referências, começando em 1).
