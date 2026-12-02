# Pesquisa da melhor estratégia para o robô dos EUA: resultado

É só pesquisa: nada no robô nem nas ferramentas mudou. O plano está em `plano.json` (sha256 `fe9a758e…a812`), com o resumo em `PLANO.md`.

**Resultado em uma frase:** nenhum dos dois finalistas passa. Com a lista do S&P 500 de cada dia, o robô atual perde dinheiro em 2020-2026 e fica abaixo de um ranking sorteado. O finalista de momentum ganha do robô atual, mas perde para simplesmente segurar o índice.

## 1. Pergunta e método

**Pergunta.** Entre um conjunto pequeno de desenhos fixado antes, qual os dados sustentam? Ele ganha do robô atual, de um ranking sorteado e de segurar o índice, depois dos custos?

**Método.**
- Universo: os membros do S&P 500 em cada dia (`PIT`), e não só os de hoje.
- Cada desenho roda muitas vezes ("sorteios"): as notas levam um ruído pequeno e, no sinal ML, o modelo é treinado de novo com outra semente. Vale a média.
- A escolha usa só os anos até 2019. O arquivo `resultados/selecao.json` foi enviado ao repositório (commit `42dbb0c`) antes de qualquer conta em 2020-2026.
- Conta de US$ 1.000, lote de 0,1 ação, stop de 20%, custo base de 0,15% na ida e volta e financiamento da taxa livre de risco mais 3% ao ano.

**Quanto duas sementes diferem** (`resultados/distancia_sementes.json`, medido antes de qualquer retorno): dois modelos treinados com sementes diferentes trocam em média 1,5 nome do top 5 e 5,7 do top 20. O ruído de 0,06 troca 0,25 e 1,0. A diferença entre sementes persiste de um dia para o outro (correlação 0,60); o ruído é novo a cada dia.

## 2. Quanto a lista do índice em cada dia muda os números antigos (E2)

Mesmas regras dos testes anteriores (lote fracionado, financiamento fixo de 5%, sem ruído).

| Sinal e universo | 2016-2019 | 2020-2026 |
|---|---|---|
| Como antes: só as ações de hoje | +20,8% ao ano, queda máxima -12,2% | +10,6% ao ano, queda máxima -37,1% |
| Membros de cada dia (`PIT`) | +6,2% ao ano, queda máxima -14,4% | **-8,4% ao ano, queda máxima -56,5%** |

- A primeira linha repete o teste anterior (`rdcal_alvo8` V1: +24,2% e +9,9%), dentro da variação conhecida.
- Quase todo o ganho dos testes anteriores vinha de usar só as ações que estão hoje no índice.

## 3. Quanto vale cada sinal (E1)

Retorno dos 10 pregões seguintes, acima da média do universo.

| Sinal | Período | IC médio | Top 20, excesso em 10 pregões | Top 20 trocado por dia |
|---|---|---|---|---|
| ML (média de 10 sementes), `PIT` | 2016-2019 | 0,010 | +0,35% | 29% |
| ML, `PIT` | 2020-2026 | 0,010 | **-0,07%** | 30% |
| ML_ENS, `PIT` | 2016-2019 | 0,011 | +0,39% | 25% |
| ML_ENS, `PIT` | 2020-2026 | 0,010 | -0,08% | 26% |
| MOM_12_1, `PIT` | 2005-2015 | 0,018 | -0,11% | 8% |
| MOM_12_1, `PIT` | 2016-2019 | -0,015 | -0,13% | 7% |
| MOM_12_1, `PIT` | 2020-2026 | 0,007 | +0,27% | 7% |
| ML antigo, só ações de hoje | 2016-2019 | 0,024 | +0,72% | 22% |
| ML antigo, só ações de hoje | 2020-2026 | 0,016 | +0,89% | 23% |

No universo de cada dia, o top 20 do ML não rendeu acima da média em 2020-2026. O sinal é fraco em todos os casos. Detalhes em `resultados/e1_sinais.csv`.

## 4. A seleção (anos até 2019)

Números em `resultados/selecao.json` e `resultados/fatorial_dev.csv`. Sharpe médio de 20 sorteios, custo base.

**Família ML (2016-2019)**

| Passo | Padrão | Alternativa | Ganho | Vence em | Decisão |
|---|---|---|---|---|---|
| Sinal | ML 0,70 | ML_ENS 0,68 | -0,02 | 47% | fica ML |
| Tamanho | 5 de 8%: 0,63 | 10 de 4%: 0,74 | +0,11 | 76% | fica 5 de 8%: piora no custo de estresse (-0,04) e sem lote o ganho é só +0,06 |
| Saída | X1 (10 dias): 0,62 | X2 (sem prazo): 0,72 | +0,10 | 79% | **entra X2**; no estresse +0,29 |
| Saída | X1: 0,62 | X3 (sem prazo, com folga): 0,72 | +0,11 | 69% | não entra: faltou 1 ponto nos 70% |

**Família momentum (2005-2019)**

| Passo | Padrão | Alternativa | Ganho | Vence em | Decisão |
|---|---|---|---|---|---|
| Tamanho | 5 de 8%: 0,10 | 10 de 4%: 0,03 | -0,07 | 20% | fica 5 de 8% |
| Saída | X1: -0,07 | X2: 0,17 | +0,23 | 100% | **entra X2** (maior média que X3) |
| Saída | X1: -0,07 | X3: 0,09 | +0,16 | 95% | qualifica, mas X2 tem média maior |

**Filtro de mercado** (momentum, 5 de 8%, X2, 2005-2019)

| Filtro | Sharpe | Queda máxima | Sharpe 2010-2019 |
|---|---|---|---|
| Nenhum (R0) | 0,23 | -47,6% | 0,50 |
| Não comprar abaixo da média de 200 dias (R1) | 0,34 | -25,2% | 0,39 |
| Também vender tudo (R2) | 0,31 | -22,8% | 0,35 |

Os dois filtros cortam a queda quase pela metade, mas fora de 2008 o Sharpe cai mais de 0,10 (-0,12 e -0,15). Pela regra do plano, nenhum entra.

**Finalistas**
- **F_ML:** sinal ML, 5 posições de 8%, saída sem prazo (X2), sem filtro.
- **F_MOM:** momentum de 12 meses, 5 posições de 8%, saída sem prazo (X2), sem filtro.
- **C0** (robô atual): sinal ML, 5 posições de 8%, saída em 10 dias ou fora da lista (X1), sem filtro.

## 5. A conferência em 2020-2026

Média de 50 sorteios, custo base, universo `PIT`. Tudo em `resultados/holdout.json`; curvas diárias em `resultados/curvas.csv`.

| | Retorno ao ano | Sharpe | Queda máxima | Faixa do retorno (10% a 90% dos sorteios) | Sem ruído |
|---|---|---|---|---|---|
| **F_ML** | -5,9% | -0,27 | -49,0% | -7,6% a -3,7% | -3,9% |
| **F_MOM** | +6,6% | 0,39 | -41,7% | +5,2% a +8,6% | +6,3% |
| **C0, robô atual** | -5,3% | -0,23 | -49,6% | -7,7% a -3,0% | -5,3% |
| Ranking sorteado, regras do C0 (100 rodadas) | -0,4% | 0,00 | -20,9% | 90% abaixo de Sharpe 0,23 | |
| Ranking sorteado, regras dos finalistas | +1,3% | 0,18 | -19,2% | 90% abaixo de Sharpe 0,39 | |
| Índice, CFD de futuro (IDX_FUT) | +10,4% | 0,59 | -33,9% | | |
| Índice, CFD à vista (SPY_CFD) | +8,0% | 0,48 | -34,2% | | |
| SPY com dividendos, sem custo | +14,2% | 0,62 | -33,7% | | |
| Média igual do `PIT`, sem custo | +12,4% | 0,53 | -40,1% | | |

O Sharpe do SPY e da média igual é sobre o retorno acima da taxa livre de risco. Nas rodadas de CFD a taxa livre de risco já está dentro do financiamento.

**No custo de estresse:** F_ML -9,2% ao ano (Sharpe -0,48); F_MOM +5,0% (0,33); C0 -10,7% (-0,57).

**Como cada um opera** (média dos sorteios, custo base)

| | Operações por ano | Pregões por operação | Custo de negociação | Financiamento | Posições | Capital exposto | Compras puladas por ano |
|---|---|---|---|---|---|---|---|
| F_ML | 182 | 6,8 | 2,0% ao ano | 2,0% ao ano | 4,9 | 36% | lote 9, limite de risco 18 |
| F_MOM | 17 | 67 | 0,2% ao ano | 2,8% ao ano | 5,0 | 45% | lote 1,5, limite de risco 3 |
| C0 | 272 | 4,6 | 3,0% ao ano | 2,0% ao ano | 5,0 | 36% | lote 14, limite de risco 16 |

Saídas por falta de barra: uma em todo o período no F_MOM; nenhuma nos outros.

### Os sete critérios

| Critério | F_ML | F_MOM |
|---|---|---|
| K1. Sharpe pelo menos 0,10 acima do C0 | **não**: -0,04 | sim: +0,62 |
| K2. Queda, com o mesmo risco do C0, não pior que -49,6% | sim, por pouco: -49,5% | sim: -33,2% (sem ajuste -41,7%) |
| K3. Ganha do C0 em 90% das 5.000 reamostragens | **não**: 29% | sim: 93% |
| K4. Sharpe acima do índice (0,59) | **não**: -0,27 | **não**: 0,39 |
| K5. Retorno acima de zero no custo de estresse | **não**: -9,2% | sim: +5,0% |
| K6. Só com as ações que a corretora oferece, melhor que o C0 (-0,02) | sim: 0,02 | sim: 0,42 |
| K7. Acima de 90% dos rankings sorteados (0,39) | **não**: -0,27 | sim, por um fio: 0,394 contra 0,387 |

No custo de estresse: K1 dá +0,09 para o F_ML e +0,90 para o F_MOM; K4 falha nos dois.

### Veredictos

- **F_ML: NÃO PASSA.** Falham K1, K3, K4, K5 e K7. A saída sem prazo, que ganhava em 2016-2019, não ganhou nada em 2020-2026.
- **F_MOM: NÃO PASSA.** Falha só o K4: ganha com folga do robô atual, mas rende menos por risco do que segurar o índice.
  - O gêmeo com saída em 10 dias (X1) mantém toda a vantagem sobre o C0 (Sharpe 0,41), então a marca "não cego" não se aplica.
  - A vantagem vem do sinal de momentum neste período, não da saída.
- **C0, robô atual:** falha K4 (Sharpe -0,23 contra 0,59), K5 (-10,7% no estresse) e K7 (fica acima de só 9% dos rankings sorteados).
- Com dois finalistas, a chance de um passar por sorte seria cerca do dobro. Aqui nenhum passou.

## 6. O que cada finalista exigiria (nada foi mudado)

Como nenhum passou, a lista é só para registro.

**F_ML**
- Robô: desligar o prazo de 10 dias. A venda por sair da lista continua.
- Código do robô: nenhuma mudança além desse parâmetro, se o prazo já puder ser desligado.
- Rotina diária: a mesma. Sem prazo, um dia sem lista deixa as posições só com o stop.

**F_MOM**
- Rotina diária: trocar o ranking do modelo pelo momentum de 12 meses (preço ajustado de 21 pregões atrás dividido pelo de 252 pregões atrás), só entre os membros do índice no dia. Não precisa treinar modelo.
- Dados: 253 pregões de preços ajustados por ação e a lista de membros atualizada.
- Robô: desligar o prazo de 10 dias. O resto fica igual (lista de 20, 5 posições de 8%, stop de 20%).
- As posições ficam em média 67 pregões abertas: o financiamento pesa mais que a corretagem.

## 7. Partes só para informação (exploratórias)

Nada aqui serviu para escolher. São 20 sorteios, 2020-2026, custo base, salvo indicação.

**E3. Os 108 desenhos** (`resultados/e3_medias_por_nivel.csv`, `e3_postos.json`)
- Posto em 2020-2026, por Sharpe: F_MOM 3º, F_ML 68º, C0 69º de 108.
- Média por opção em 2020-2026: momentum 0,20; ML -0,26; ML_ENS -0,27. Saídas: X1 -0,14, X2 -0,07, X3 -0,12. Filtros: nenhum +0,03, R1 -0,20, R2 -0,17.
- Quem ia bem até 2019 não foi quem foi bem depois: a correlação de postos entre os dois períodos é -0,46 nos 108 desenhos (+0,61 só entre os de ML, +0,09 só entre os de momentum).
- Os filtros de mercado pioraram o resultado em 2020-2026.

**E4. Variantes** (`resultados/e4_variantes.csv`)

| Variante | F_ML | F_MOM | C0 |
|---|---|---|---|
| Base | -5,6% | +6,5% | -5,8% |
| Lote fracionado | -5,1% | +7,8% | -6,7% |
| Conta de US$ 500 | -5,0% | +6,4% | -5,0% |
| Conta de US$ 5.000 | -5,0% | +7,6% | -5,8% |
| Só compra o que a corretora oferece | -1,4% | +9,5% | -2,0% |
| Sinal com um dia de atraso | -6,1% | +6,5% | -5,9% |
| Custo severo | -14,1% | +3,9% | -17,8% |
| Só as ações de hoje no índice | +13,8% | +25,8% | +10,7% |
| Travas, cenário C | -6,1% | +6,7% | -6,1% |
| Travas, cenário B | -2,9% | -1,3% | -2,9% |

- Retorno ao ano. A linha "só as ações de hoje" mostra o tamanho do viés de sobrevivência; na família ML ela usa o modelo antigo (`ML_ATUAL`).
- Cenário B: a trava de queda dispara em março de 2020 e o robô nunca mais compra. Cenário C: 8 a 9 travas no período.
- Grade de custos: o F_MOM fica positivo em todas as 12 combinações (de +6,5% a +2,4% ao ano). O F_ML e o C0 ficam negativos em todas.
- A lista de ações da corretora melhora o resultado do ML. Ela é a lista de hoje, então também carrega viés de sobrevivência.

**E4. Cabe na conta de US$ 1.000 hoje?** (`resultados/e4_viabilidade.csv`, últimos 252 pregões, sem ruído)

| Tamanho (ML, X1) | Nomes da lista recusados pelo lote | Valor comprado sobre o alvo | Posições | Capital exposto (alvo) |
|---|---|---|---|---|
| 5 de 8% | 6% | 88% | 5,0 | 35% (40%) |
| 10 de 4% | 15% | 85% | 10,0 | 34% (40%) |
| 10 de 8% | 5% | 89% | 10,0 | 71% (80%) |
| 20 de 5% | 11% | 85% | 19,9 | 85% (100%) |

- 31% dos nomes da lista do ML não estão entre as ações que a corretora oferece (13% no momentum).
- Nenhuma compra foi barrada pelo limite de margem nesse ano.

**E5. Tendência no índice e em ETFs** (`resultados/e5_tendencia.csv`)

| Regra | 2005-2019, CFD de futuro | 2020-2026, CFD de futuro | 2020-2026, CFD à vista |
|---|---|---|---|
| T0: segurar o SPY | +7,2%, Sharpe 0,46, queda -56,9% | +10,4%, 0,59, -33,9% | +8,0%, 0,48, -34,2% |
| T1: SPY acima da média de 200 dias | +5,2%, 0,52, -18,6% | +6,5%, 0,56, -22,7% | +4,1%, 0,38, -24,4% |
| T2: SPY acima da média de 10 meses | +6,4%, 0,57, -24,2% | +5,3%, 0,45, -26,7% | +3,1%, 0,30, -28,0% |
| G1: SPY, EFA e EEM, cada um com sua média | +4,4%, 0,40, -22,5% | +5,2%, 0,50, -14,4% | +3,3%, 0,34, -17,7% |

- T1 e T2 cabem em US$ 1.000 com uma ação de SPY por vez (0,1 lote do índice): T1 +4,6% ao ano e queda -18,2% em 2020-2026; T2 +5,1% e -23,6%.
- **G1 não cabe em uma conta de US$ 1.000.**
- As regras de tendência cortam a queda, mas não rendem mais que segurar o índice.

## 8. Ressalvas

- **Sobrevivência reduzida, não removida.** O Yahoo não guarda empresas que saíram da bolsa. Membros de 2020 em diante sem nenhum dado: SIVB, SBNY, FRC, e também ABMD, AGN, ALXN, ANSS, ATVI, CERN, CTXS, CXO, DFS, DISH, ETFC, HES, JNPR, MRO, PXD, TWTR, WBA, XLNX, entre 64 passagens (lista em `resultados/cobertura.json`).
- **Duas trocas de ticker de 2026 não foram juntadas** (BK para BNY, MMC para MRSH): essas empresas só entram no universo do dia depois da troca. As listas de trocas foram fixadas na etapa 1 e o plano foi escrito sobre esse universo, por isso não mexi depois de ver resultados. São 2 nomes em cerca de 450.
- Sem derrapagem: as ordens saem no preço oficial de abertura.
- Os anos de 2020-2026 já tinham sido olhados cinco vezes para o ranking ML, e a saída sem prazo já tinha ido bem ali.
- Os custos são hipóteses; nada foi medido na corretora.
- A rotina real treina o modelo todo dia; a pesquisa, uma vez por ano.
- O robô bloqueia a recompra por um pregão a mais que o simulador.
- Sem prazo de saída, um dia sem lista deixa as posições só com o stop.
- O K7 do F_MOM passou por 0,007 de Sharpe; com outras 100 rodadas sorteadas poderia não passar.

## 9. Como li o plano onde ele deixava dúvida

- **ML é a semente 42.** Os 10 painéis de semente única foram salvos (`ML_s42` a `ML_s51`). O ajuste separado que a etapa 1 chamava de ML deixou de ser feito.
- **Ruído.** O painel sorteado tem o tamanho do calendário inteiro por todas as ações (6.767 por 679). Empates nas notas recebem o posto médio.
- **Saída por falta de barra.** No quinto pregão seguido sem barra, a posição fecha no último fechamento e paga o custo de saída.
- **Atraso do sinal.** Vale só para a lista; o filtro de mercado continua com um pregão.
- **Ranking sorteado.** Notas novas a cada 10 pregões, contados do primeiro dia do período. Os dois finalistas têm as mesmas regras, então usam as mesmas 100 rodadas.
- **Filtro fora de 2008.** O Sharpe de 2010-2019 sai dos retornos diários das mesmas rodadas de 2005-2019.
- **Reamostragem do K3.** Semente 20261201, guardada em `holdout.json`.
- **K4 no estresse.** Comparado com o mesmo índice, que mantém o custo próprio.
- **Custo "por ano".** Total pago dividido pelo capital médio e pelos anos.
- **E1.** "ML" é a média das estatísticas dos 10 painéis.
- **E2.** A parte de 2016-2019 foi rodada antes de enviar a seleção, para conferir o simulador com o teste anterior. A parte de 2020-2026 só depois.
- **E4, universo de hoje.** Os sinais ML só têm nota para membros do dia, então a família ML usa ali o modelo antigo, sem troca de semente.
- **E4, travas.** Média dos sorteios 1 a 20; as datas das travas são as da rodada sem ruído.
- **E5.** T0, T1 e T2 usam a mesma faixa de 5% dos índices de comparação. O G1 decide no fim do mês com o fechamento cotado (sem dividendos) e rebalanceia para um terço.
- **Prazo de 10 dias** conta dias corridos, como no robô.
- E3 e E4 rodaram com os 20 sorteios; nada foi cortado por tempo.

## 10. Da etapa 1, o que ainda importa

- Dados: Yahoo diário de 1999 a 2026-11-27; 1.005 tickers pedidos, 731 com série. Calendário do SPY, 6.767 pregões.
- Cobertura do universo de cada dia: 273 de 496 membros com preço em 2005; 406 de 505 em 2016; 456 de 505 em 2020; 497 de 503 em 2026.
- Foram aplicadas 27 trocas de ticker (lista em `resultados/cobertura.json`). Trocas fora das listas não foram acrescentadas.
- Preços nominais conferidos em NVDA, AAPL, AMZN, GOOGL e TSLA.
- Sem stop, o risco aberto de uma posição conta como o valor inteiro dela.
- `alloc.py`: só posições compradas; peso-alvo zero vende tudo, mesmo dentro da faixa.
- A reconstrução dos dados nesta etapa deu a mesma `cobertura.json` da etapa 1.

## Arquivos

- `scripts/`: dados (`dl.py`, `build.py`, `renames.py`), sinais (`signals.py`, `common.py`, `lib.py`), simuladores (`sim.py`, `alloc.py`, `ea_sim.py`), as rodadas do plano (`p_lib.py`, `s2_distancia.py`, `s3_selecao.py`, `s5_holdout.py`, `s6_info.py`) e os testes (`test_plano.py` para as mudanças do plano; os demais da etapa 1). Todos passam.
- `resultados/`: `distancia_sementes.json`, `fatorial_dev.csv`, `selecao.json`, `holdout.json`, `curvas.csv`, `e1_sinais.csv`, `e2_sobrevivencia.csv`, `e3_medias_por_nivel.csv`, `e3_postos.json`, `e4_variantes.csv`, `e4_viabilidade.csv`, `e5_tendencia.csv`, `cobertura.json`, `sinais_sanidade.json`.
- Trabalho em `/tmp/godmode` (não vai para o repositório).
