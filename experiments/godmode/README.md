# Pesquisa da melhor estratégia para o robô dos EUA: resultado corrigido

É só pesquisa: nada no robô nem nas ferramentas mudou. O plano está em `plano.json` (sha256 `fe9a758e…a812`) e não mudou. A correção está descrita em `CORRECAO.md` (sha256 `7656b067…6389`).

**Resultado em uma frase:** nenhum dos dois finalistas passa. Com os dados corrigidos, o robô atual fica perto de zero em 2020-2026 (antes parecia perder 5% ao ano) e não se distingue de um ranking sorteado. O momentum rende mais que o robô atual, mas menos por risco do que segurar o índice.

**Esta é uma segunda olhada.** Os números de 2020-2026 da primeira rodada já tinham sido vistos quando esta rodada foi feita. A regra de seleção é mecânica e o erro de dados foi achado por outra sessão, de forma independente, por isso esta rodada vale como resultado. A primeira está guardada em `resultados/v1_com_series_alheias/`.

## 1. O que mudou com a correção

**O erro.** O Yahoo reaproveita códigos de ações. Em nove casos, o código de uma empresa que foi do S&P 500 hoje aponta para outra empresa, e a primeira rodada usou os preços dessa outra. Quem achou foi a replicação independente (ramo `claude/godmode-replica`, `experiments/godmode_replica/README.md`). Conferi no código: `build.py` aceitava a série sempre que ela tinha preço dentro do período em que a empresa esteve no índice.

- Só um caso cai em 2020-2026: PARA, que no Yahoo é a Parabolic Technologies, uma ação de centavos, no lugar da Paramount Global (2022-02 a 2025-08).
- Os outros oito caem nos anos de seleção: BBT, EP, CPWR, GENZ, KG, SII, SUN e CCU.

**O que foi corrigido** (`scripts/renames.py`, `scripts/build.py`, `scripts/triagem.py`)
- As nove séries saíram de todos os painéis, universos e linhas de treino. A BB&T passou a usar o histórico da TFC.
- Todas as 724 passagens de empresas pelo índice com preço foram triadas (`resultados/triagem_series.csv`). A regra derruba a passagem com volume diário mediano abaixo de US$ 5 milhões.
  - Caiu mais uma: **WEN de 1996 a 2008** (US$ 0,9 milhão por dia). A série do Yahoo ali é da antiga Triarc, que comprou a Wendy's em 2008.
  - As nove séries alheias também cairiam por essa regra: todas ficam abaixo de US$ 5 milhões.
- As duas trocas de código de 2026 foram juntadas: BK para BNY e MMC para MRSH.
- Dois testes novos em `scripts/test_build.py`: um falha se alguma das nove tiver preço no período antigo; o outro confere a regra de volume em um painel feito à mão.
- Os modelos foram treinados de novo e tudo foi rodado de novo, na ordem do plano. A seleção corrigida foi enviada ao repositório (commit `0758062`) antes de qualquer conta em 2020-2026 com os dados novos.

**Suspeitos que ficaram.** 51 passagens têm algum dia com variação acima de 40% ou fechamento abaixo de US$ 1, mas volume alto. Pelo nome e pela data de início no Yahoo, são as próprias empresas, quase todas em crises conhecidas (AIG, C, FNMA, FMCC, GNW, THC, WMB e outras). Não foram retiradas, como manda a correção. A lista completa está em `resultados/cobertura.json` (`screen.suspects_kept`).

**Seleção: antes e depois**

| Decisão | Primeira rodada | Corrigida |
|---|---|---|
| Sinal da família ML | fica ML (ML_ENS -0,02) | fica ML (ML_ENS +0,08, vence em 69%) |
| Tamanho da família ML | fica 5 de 8% (10 de 4%: +0,11, piora no estresse) | fica 5 de 8% (10 de 4%: -0,02) |
| Saída da família ML | **X2** (+0,10, vence em 79%); X3 ficou a 1 par dos 70% | **X3** (+0,16, vence em 85%); X2 só +0,02 |
| Tamanho do momentum | fica 5 de 8% | fica 5 de 8% |
| Saída do momentum | X2 (+0,23) | X2 (+0,21) |
| Filtro de mercado | nenhum entra | nenhum entra |
| **F_ML** | ML, 5 de 8%, X2 | **ML, 5 de 8%, X3** |
| **F_MOM** | momentum, 5 de 8%, X2 | o mesmo |

**2020-2026: antes e depois** (média de 50 sorteios, custo base)

| | Primeira rodada | | | Corrigida | | |
|---|---|---|---|---|---|---|
| | Retorno ao ano | Sharpe | Queda máxima | Retorno ao ano | Sharpe | Queda máxima |
| F_ML | -5,9% (X2) | -0,27 | -49,0% | -0,1% (X3) | 0,07 | -29,9% |
| F_MOM | +6,6% | 0,39 | -41,7% | +6,6% | 0,39 | -42,1% |
| C0, robô atual | -5,3% | -0,23 | -49,6% | -0,0% | 0,08 | -31,0% |
| Ranking sorteado, regras do C0 | -0,4% | 0,00 | -20,9% | -0,7% | -0,03 | -21,3% |
| Ranking sorteado, regras do F_ML | +1,3% | 0,18 | -19,2% | +0,8% | 0,13 | -19,3% |
| Ranking sorteado, regras do F_MOM | +1,3% | 0,18 | -19,2% | +0,8% | 0,13 | -19,2% |
| Índice, CFD de futuro (IDX_FUT) | +10,4% | 0,59 | -33,9% | +10,4% | 0,59 | -33,9% |
| Índice, CFD à vista (SPY_CFD) | +8,0% | 0,48 | -34,2% | +8,0% | 0,48 | -34,2% |
| SPY com dividendos, sem custo | +14,2% | 0,62 | -33,7% | +14,2% | 0,62 | -33,7% |
| Média igual do `PIT`, sem custo | +12,4% | 0,53 | -40,1% | +12,6% | 0,53 | -40,1% |

**Critérios: antes e depois**

| Critério | F_ML, primeira | F_ML, corrigida | F_MOM, primeira | F_MOM, corrigida |
|---|---|---|---|---|
| K1. Sharpe 0,10 acima do C0 | não: -0,04 | não: -0,01 | sim: +0,62 | sim: +0,31 |
| K2. Queda com o mesmo risco do C0 | sim: -49,5% contra -49,6% | sim: -30,0% contra -31,0% | sim: -33,2% contra -49,6% | **não: -32,0% contra -31,0%** |
| K3. Ganha do C0 em 90% das reamostragens | não: 29% | não: 47% | sim: 93% | **não: 78%** |
| K4. Sharpe acima do índice (0,59) | não: -0,27 | não: 0,07 | não: 0,39 | não: 0,39 |
| K5. Retorno acima de zero no estresse | não: -9,2% | não: -3,1% | sim: +5,0% | sim: +4,9% |
| K6. Só com as ações da corretora, melhor que o C0 | sim: 0,02 contra -0,02 | **não: -0,09 contra -0,03** | sim: 0,42 | sim: 0,38 contra -0,03 |
| K7. Acima de 90% dos rankings sorteados | não | não: acima de 43% | sim, por um fio: 0,394 contra 0,387 | sim: 0,394 contra 0,350 |
| **Veredicto** | NÃO PASSA | **NÃO PASSA** | NÃO PASSA (só K4) | **NÃO PASSA** (K2, K3 e K4) |

**Como ler a mudança**
- O momentum quase não mudou. O que mudou foi o robô atual, com quem ele é comparado: o C0 subiu de -5,3% para zero ao ano e sua queda máxima caiu de -49,6% para -31,0%. Por isso o momentum deixou de cumprir K2 e K3.
- Na primeira rodada, o prejuízo do robô atual em 2020-2026 vinha em boa parte de uma série errada. A replicação mediu isso: 47 operações em PARA custaram cerca de 22% do capital inicial. Aqui não isolei o efeito de PARA sozinho; os números antes e depois batem com os da replicação (-5,2% e +0,9% ao ano).
- A conclusão principal fica: o robô atual não ganha do sorteio nem do índice. O que cai é a frase "perde dinheiro".

## 2. Pergunta e método

**Pergunta.** Entre um conjunto pequeno de desenhos fixado antes, qual os dados sustentam? Ele ganha do robô atual, de um ranking sorteado e de segurar o índice, depois dos custos?

**Método.**
- Universo: os membros do S&P 500 em cada dia (`PIT`), e não só os de hoje.
- Cada desenho roda muitas vezes ("sorteios"): as notas levam um ruído pequeno e, no sinal ML, o modelo é treinado de novo com outra semente. Vale a média.
- A escolha usa só os anos até 2019.
- Conta de US$ 1.000, lote de 0,1 ação, stop de 20%, custo base de 0,15% na ida e volta e financiamento da taxa livre de risco mais 3% ao ano.

**Quanto duas sementes diferem** (`resultados/distancia_sementes.json`, medido antes de qualquer retorno): dois modelos treinados com sementes diferentes trocam em média 1,8 nome do top 5 e 5,9 do top 20. O ruído de 0,06 troca 0,25 e 1,0. A diferença entre sementes persiste de um dia para o outro (correlação 0,57); o ruído é novo a cada dia.

## 3. Quanto a lista do índice em cada dia muda os números antigos (E2)

Mesmas regras dos testes anteriores (lote fracionado, financiamento fixo de 5%, sem ruído, uma rodada só).

| Sinal e universo | 2016-2019 | 2020-2026 |
|---|---|---|
| Como antes: só as ações de hoje | +16,6% ao ano, queda máxima -11,2% | +11,5% ao ano, queda máxima -36,2% |
| Membros de cada dia (`PIT`) | +1,3% ao ano, queda máxima -18,3% | +2,2% ao ano, queda máxima -25,3% |

- Primeira rodada: +20,8% e +10,6% na primeira linha; +6,2% e **-8,4%** na segunda.
- A primeira linha repete o teste anterior (`rdcal_alvo8` V1: +24,2% e +9,9%). Uma rodada só de um robô de 5 posições varia vários pontos ao ano.
- O ganho dos testes anteriores vinha de usar só as ações que estão hoje no índice: são 9 a 15 pontos ao ano de diferença.

## 4. Quanto vale cada sinal (E1)

Retorno dos 10 pregões seguintes, acima da média do universo.

| Sinal | Período | IC médio | Top 20, excesso em 10 pregões | Top 20 trocado por dia |
|---|---|---|---|---|
| ML (média de 10 sementes), `PIT` | 2016-2019 | 0,008 | +0,30% | 30% |
| ML, `PIT` | 2020-2026 | 0,010 | +0,05% | 29% |
| ML_ENS, `PIT` | 2016-2019 | 0,008 | +0,31% | 25% |
| ML_ENS, `PIT` | 2020-2026 | 0,011 | +0,04% | 26% |
| MOM_12_1, `PIT` | 2005-2015 | 0,018 | -0,09% | 8% |
| MOM_12_1, `PIT` | 2016-2019 | -0,015 | -0,13% | 7% |
| MOM_12_1, `PIT` | 2020-2026 | 0,007 | +0,26% | 7% |
| ML antigo, só ações de hoje | 2016-2019 | 0,024 | +0,68% | 21% |
| ML antigo, só ações de hoje | 2020-2026 | 0,016 | +0,86% | 23% |

No universo de cada dia, o top 20 do ML rendeu quase o mesmo que a média em 2020-2026 (+0,05%; na primeira rodada, -0,07%). O sinal é fraco em todos os casos. Detalhes em `resultados/e1_sinais.csv`.

## 5. A seleção (anos até 2019)

Números em `resultados/selecao.json` e `resultados/fatorial_dev.csv`. Sharpe médio de 20 sorteios, custo base.

**Família ML (2016-2019)**

| Passo | Padrão | Alternativa | Ganho | Vence em | Decisão |
|---|---|---|---|---|---|
| Sinal | ML 0,70 | ML_ENS 0,78 | +0,08 | 69% | fica ML: o ganho ficou 0,02 abaixo de 0,10 e faltou 1 par (83 de 120; precisava de 84) |
| Tamanho | 5 de 8%: 0,75 | 10 de 4%: 0,73 | -0,02 | 54% | fica 5 de 8% |
| Saída | X1 (10 dias): 0,68 | X2 (sem prazo): 0,70 | +0,02 | 60% | não entra |
| Saída | X1: 0,68 | X3 (sem prazo, com folga): 0,84 | +0,16 | 85% | **entra X3**; no estresse +0,43 |

**Família momentum (2005-2019)**

| Passo | Padrão | Alternativa | Ganho | Vence em | Decisão |
|---|---|---|---|---|---|
| Tamanho | 5 de 8%: 0,18 | 10 de 4%: 0,12 | -0,06 | 18% | fica 5 de 8% |
| Saída | X1: 0,03 | X2: 0,24 | +0,21 | 100% | **entra X2** (maior média que X3) |
| Saída | X1: 0,03 | X3: 0,17 | +0,14 | 100% | qualifica, mas X2 tem média maior |

**Filtro de mercado** (momentum, 5 de 8%, X2, 2005-2019)

| Filtro | Sharpe | Queda máxima | Sharpe 2010-2019 |
|---|---|---|---|
| Nenhum (R0) | 0,30 | -43,3% | 0,57 |
| Não comprar abaixo da média de 200 dias (R1) | 0,41 | -22,6% | 0,45 |
| Também vender tudo (R2) | 0,41 | -17,9% | 0,43 |

Os dois filtros cortam a queda pela metade ou mais, mas fora de 2008 o Sharpe cai mais de 0,10 (-0,13 e -0,14). Pela regra do plano, nenhum entra.

**Quão perto cada decisão ficou** (limite passado ou perdido por menos de 0,02 de Sharpe ou por um par)
- Nesta rodada, só uma: o ML_ENS perdeu o teste dos 70% por um par. O teste do ganho ele perdeu por 0,024.
- Na primeira rodada foram três: o X2 passou o ganho mínimo por 0,002; o X3 perdeu os 70% por um par; o filtro R1 perdeu o limite de 2010-2019 por 0,016. A escolha entre X2 e X3 na família ML dependia de um par, e com os dados corrigidos ela virou.

**Finalistas**
- **F_ML:** sinal ML, 5 posições de 8%, saída sem prazo e com folga (X3: só vende quando a ação cai para fora do top 40), sem filtro.
- **F_MOM:** momentum de 12 meses, 5 posições de 8%, saída sem prazo (X2), sem filtro.
- **C0** (robô atual): sinal ML, 5 posições de 8%, saída em 10 dias ou fora da lista (X1), sem filtro.

## 6. A conferência em 2020-2026

Média de 50 sorteios, custo base, universo `PIT`. Tudo em `resultados/holdout.json`; cada sorteio em `resultados/holdout_por_sorteio.csv`; os 100 valores de cada ranking sorteado em `resultados/nulo_sharpes.csv`; curvas diárias em `resultados/curvas.csv`.

| | Retorno ao ano | Sharpe | Queda máxima | Sem ruído |
|---|---|---|---|---|
| **F_ML** | -0,1% | 0,07 | -29,9% | -0,3% |
| **F_MOM** | +6,6% | 0,39 | -42,1% | +6,3% |
| **C0, robô atual** | -0,0% | 0,08 | -31,0% | +2,0% |
| Ranking sorteado, regras do C0 (100 rodadas) | -0,7% | -0,03 | -21,3% | |
| Ranking sorteado, regras do F_ML | +0,8% | 0,13 | -19,3% | |
| Ranking sorteado, regras do F_MOM | +0,8% | 0,13 | -19,2% | |
| Índice, CFD de futuro (IDX_FUT) | +10,4% | 0,59 | -33,9% | |
| Índice, CFD à vista (SPY_CFD) | +8,0% | 0,48 | -34,2% | |
| SPY com dividendos, sem custo | +14,2% | 0,62 | -33,7% | |
| Média igual do `PIT`, sem custo | +12,6% | 0,53 | -40,1% | |

O Sharpe do SPY e da média igual é sobre o retorno acima da taxa livre de risco. Nas rodadas de CFD a taxa livre de risco já está dentro do financiamento.

**Faixa entre os sorteios** (de 10% a 90% dos 50 sorteios; quem opera roda um sorteio, não a média)

| | Retorno ao ano | Sharpe | Queda máxima |
|---|---|---|---|
| F_ML | -2,0% a +1,7% | -0,04 a 0,18 | -33,2% a -25,8% |
| F_MOM | +4,7% a +8,5% | 0,32 a 0,46 | -44,6% a -39,4% |
| C0 | -2,1% a +1,7% | -0,05 a 0,19 | -33,5% a -28,6% |

**No custo de estresse:** F_ML -3,1% ao ano (Sharpe -0,11); F_MOM +4,9% (0,32); C0 -5,0% (-0,23).

**Como cada um opera** (média dos sorteios, custo base)

| | Operações por ano | Pregões por operação | Custo de negociação | Financiamento | Posições | Capital exposto | Compras puladas por ano |
|---|---|---|---|---|---|---|---|
| F_ML | 119 | 10,4 | 1,3% ao ano | 2,1% ao ano | 5,0 | 36% | lote 3, limite de risco 14 |
| F_MOM | 17 | 67 | 0,2% ao ano | 2,9% ao ano | 5,0 | 45% | lote 1,4, limite de risco 1,6 |
| C0 | 265 | 4,7 | 2,9% ao ano | 2,1% ao ano | 5,0 | 36% | lote 9, limite de risco 15 |

Saídas por falta de barra: uma em todo o período no F_MOM; uma em 3 dos 50 sorteios do C0; nenhuma no F_ML.

### Os sete critérios

| Critério | F_ML | F_MOM |
|---|---|---|
| K1. Sharpe pelo menos 0,10 acima do C0 (0,08) | **não**: -0,01 | sim: +0,31 |
| K2. Queda, com o mesmo risco do C0, não pior que -31,0% | sim: -30,0% | **não**: -32,0% (sem ajuste -42,1%) |
| K3. Ganha do C0 em 90% das 5.000 reamostragens | **não**: 47% | **não**: 78% |
| K4. Sharpe acima do índice (0,59) | **não**: 0,07 | **não**: 0,39 |
| K5. Retorno acima de zero no custo de estresse | **não**: -3,1% | sim: +4,9% |
| K6. Só com as ações que a corretora oferece, melhor que o C0 (-0,03) | **não**: -0,09 | sim: 0,38 |
| K7. Acima de 90% dos rankings sorteados | **não**: 0,07 contra 0,38 | sim: 0,39 contra 0,35 |

No custo de estresse: K1 dá +0,12 para o F_ML e +0,55 para o F_MOM; K4 falha nos dois.

### Veredictos

- **F_ML: NÃO PASSA.** Falham K1, K3, K4, K5, K6 e K7. A saída X3, que ganhava em 2016-2019, não ganhou nada em 2020-2026: o F_ML e o C0 ficam iguais, perto de zero.
- **F_MOM: NÃO PASSA.** Falham K2, K3 e K4.
  - Rende mais que o robô atual (+6,6% contra zero ao ano), mas com queda maior e sem a segurança pedida: ganha em 78% das reamostragens, abaixo dos 80% que dariam "indicativo".
  - Rende menos por risco do que segurar o índice.
  - O K2 falhou por um ponto de queda (-32,0% contra -31,0%).
  - O gêmeo com saída em 10 dias (X1) mantém a vantagem sobre o C0 (Sharpe 0,44), então a marca "não cego" não se aplica. A vantagem vem do sinal de momentum neste período, não da saída.
- **C0, robô atual:** falha K4 (Sharpe 0,08 contra 0,59), K5 (-5,0% no estresse) e K7 (fica acima de 73% dos rankings sorteados; precisava de 90%).
- Com dois finalistas, a chance de um passar por sorte seria cerca do dobro. Aqui nenhum passou.

### Sorteio com o mesmo giro (só para informação)

O ranking sorteado do plano troca as notas a cada 10 pregões. Um finalista lento gira bem menos e paga menos custo, então a comparação o favorece. Rodei também 100 rankings que trocam a cada N pregões, com N igual ao tempo médio de cada um em posição.

| | N | Sorteio do plano: 90% abaixo de | Fica acima de | Sorteio com o mesmo giro: 90% abaixo de | Fica acima de |
|---|---|---|---|---|---|
| F_ML | 10 | 0,38 | 43% | o mesmo (N já é 10) | 43% |
| F_MOM | 67 | 0,35 | 91% | 0,50 | **74%** |
| C0 | 5 | 0,21 | 73% | 0,26 | 75% |

Contra um sorteio que gira tão devagar quanto ele, o F_MOM não fica acima de 90%. O K7 do plano continua valendo como está; esta linha só mostra que ele é generoso com o momentum.

## 7. O que cada finalista exigiria (nada foi mudado)

Como nenhum passou, a lista é só para registro.

**F_ML**
- Robô: desligar o prazo de 10 dias e vender só quando a ação cair para fora do dobro da lista (top 40 no lugar do top 20).
- Código do robô: precisa de um parâmetro separado para o posto de venda, se hoje a venda usa o tamanho da lista de compra.
- Rotina diária: enviar o ranking com pelo menos 40 nomes. Sem prazo, um dia sem lista deixa as posições só com o stop.

**F_MOM**
- Rotina diária: trocar o ranking do modelo pelo momentum de 12 meses (preço ajustado de 21 pregões atrás dividido pelo de 252 pregões atrás), só entre os membros do índice no dia. Não precisa treinar modelo.
- Dados: 253 pregões de preços ajustados por ação e a lista de membros atualizada.
- Robô: desligar o prazo de 10 dias. O resto fica igual (lista de 20, 5 posições de 8%, stop de 20%).
- As posições ficam em média 67 pregões abertas: o financiamento pesa mais que a corretagem.

## 8. Partes só para informação (exploratórias)

Nada aqui serviu para escolher. São 20 sorteios, 2020-2026, custo base, salvo indicação.

**E3. Os 108 desenhos** (`resultados/e3_medias_por_nivel.csv`, `e3_postos.json`)
- Posto em 2020-2026, por Sharpe: F_MOM 3º, C0 38º, F_ML 44º de 108.
- Média por opção em 2020-2026: momentum 0,21; ML 0,00; ML_ENS 0,00. Saídas: X1 0,01, X2 0,11, X3 0,09. Filtros: nenhum 0,15, R1 0,01, R2 0,04.
- Quem ia bem até 2019 não foi quem foi bem depois: a correlação de postos entre os dois períodos é -0,13 nos 108 desenhos (+0,61 só entre os de ML, -0,03 só entre os de momentum).
- Os filtros de mercado pioraram o resultado em 2020-2026.

**E4. Variantes** (`resultados/e4_variantes.csv`)

| Variante | F_ML | F_MOM | C0 |
|---|---|---|---|
| Base | -0,2% | +6,3% | -0,1% |
| Lote fracionado | -0,4% | +7,7% | -0,2% |
| Conta de US$ 500 | -0,0% | +5,9% | +1,0% |
| Conta de US$ 5.000 | -0,1% | +7,1% | -0,1% |
| Só compra o que a corretora oferece | -2,2% | +9,3% | -2,9% |
| Sinal com um dia de atraso | -0,4% | +6,5% | -0,6% |
| Custo severo | -6,4% | +3,8% | -12,4% |
| Só as ações de hoje no índice | +19,9% | +25,8% | +11,8% |
| Travas, cenário C | -0,3% | +6,3% | -0,2% |
| Travas, cenário B | -2,9% | -1,2% | -2,9% |

- Retorno ao ano. A linha "só as ações de hoje" mostra o tamanho do viés de sobrevivência; na família ML ela usa o modelo antigo (`ML_ATUAL`).
- Cenário B: a trava de queda dispara em março de 2020 e o robô nunca mais compra. Cenário C: 5 a 8 travas no período.
- Grade de custos: o F_MOM fica positivo em todas as 12 combinações (de +6,3% a +2,4% ao ano). O F_ML e o C0 ficam negativos em todas (de -0,1% a -19,0%).
- Na primeira rodada, comprar só o que a corretora oferece melhorava o ML (de -5,6% para -1,4% no F_ML). PARA não está na lista da corretora, o que explicaria essa melhora. Com os dados corrigidos, essa restrição piora um pouco o ML.

**E4. Cabe na conta de US$ 1.000 hoje?** (`resultados/e4_viabilidade.csv`, últimos 252 pregões, sem ruído)

| Tamanho (ML, X1) | Nomes da lista recusados pelo lote | Valor comprado sobre o alvo | Posições | Capital exposto (alvo) |
|---|---|---|---|---|
| 5 de 8% | 5% | 90% | 5,0 | 36% (40%) |
| 10 de 4% | 15% | 85% | 10,0 | 34% (40%) |
| 10 de 8% | 6% | 88% | 10,0 | 70% (80%) |
| 20 de 5% | 10% | 86% | 19,8 | 85% (100%) |

- 30% dos nomes da lista do ML não estão entre as ações que a corretora oferece (13% no momentum).
- Nenhuma compra foi barrada pelo limite de margem nesse ano.

**E5. Tendência no índice e em ETFs** (`resultados/e5_tendencia.csv`; não depende da correção e saiu igual)

| Regra | 2005-2019, CFD de futuro | 2020-2026, CFD de futuro | 2020-2026, CFD à vista |
|---|---|---|---|
| T0: segurar o SPY | +7,2%, Sharpe 0,46, queda -56,9% | +10,4%, 0,59, -33,9% | +8,0%, 0,48, -34,2% |
| T1: SPY acima da média de 200 dias | +5,2%, 0,52, -18,6% | +6,5%, 0,56, -22,7% | +4,1%, 0,38, -24,4% |
| T2: SPY acima da média de 10 meses | +6,4%, 0,57, -24,2% | +5,3%, 0,45, -26,7% | +3,1%, 0,30, -28,0% |
| G1: SPY, EFA e EEM, cada um com sua média | +4,4%, 0,40, -22,5% | +5,2%, 0,50, -14,4% | +3,3%, 0,34, -17,7% |

- T1 e T2 cabem em US$ 1.000 com uma ação de SPY por vez (0,1 lote do índice): T1 +4,6% ao ano e queda -18,2% em 2020-2026; T2 +5,1% e -23,6%.
- **G1 não cabe em uma conta de US$ 1.000.**
- As regras de tendência cortam a queda, mas não rendem mais que segurar o índice.

## 9. Ressalvas

- **Segunda olhada.** Os anos de 2020-2026 já tinham sido vistos na primeira rodada, além das cinco vezes anteriores para o ranking ML. A saída sem prazo já tinha ido bem ali.
- **Sobrevivência reduzida, não removida.** O Yahoo não guarda empresas que saíram da bolsa. Membros de 2020 em diante sem nenhum dado: SIVB, SBNY, FRC, e também ABMD, AGN, ALXN, ANSS, ATVI, CERN, CTXS, CXO, DFS, DISH, ETFC, HES, JNPR, MRO, PXD, TWTR, WBA, XLNX, e agora a Paramount (PARA), entre outras (lista em `resultados/cobertura.json`). O resultado verdadeiro com todos os membros é desconhecido e pode ser melhor ou pior.
- **A triagem não garante que não haja outra série alheia.** Ela pega séries de pouco volume. Uma empresa grande que herdasse o código de outra passaria.
- **O modelo antigo (`ML_ATUAL`) saiu um pouco diferente** da primeira rodada, embora use as mesmas 493 ações: +16,6% ao ano em 2016-2019 contra +20,8% (seção 3). A qualidade do sinal é quase a mesma (seção 4). Neste ambiente o treino é determinístico (treinei duas vezes e deu igual). Não consegui apurar a causa, porque a pasta de trabalho da primeira rodada não existe mais; a suspeita são versões diferentes das bibliotecas. Fica dentro da variação conhecida de uma rodada só.
- Sem derrapagem: as ordens saem no preço oficial de abertura.
- Os custos são hipóteses; nada foi medido na corretora.
- A rotina real treina o modelo todo dia; a pesquisa, uma vez por ano.
- O robô bloqueia a recompra por um pregão a mais que o simulador.
- Sem prazo de saída, um dia sem lista deixa as posições só com o stop.

## 10. Como li o plano e a correção onde deixavam dúvida

Da correção:
- **As nove séries saem inteiras**, e não só dentro do período antigo de membro: nenhuma delas é de uma empresa que foi do índice.
- **Triagem.** As estatísticas usam os dias de membro com fechamento, do início do calendário (2000) em diante. O retorno diário é contra o fechamento anterior da própria série. As nove séries alheias aparecem no arquivo com a ação "dropped: series of another security".
- **WEN.** Caiu pela regra de volume, não por eu ter conferido a história da empresa antes. Depois de cair, não foi procurada outra série para a Wendy's de antes de 2008.
- **"Um par".** Marquei como decisão apertada quando o número de pares ganhos ficou a no máximo 1 do necessário (70% dos pares, arredondado para cima).
- **Sorteio com o mesmo giro.** N é o tempo médio em posição de cada desenho nos 50 sorteios, arredondado (10, 67 e 5). As sementes são as mesmas do sorteio do plano. Para o F_ML, N já é 10 e as rodadas são as mesmas.
- **Sorteio do F_ML e do F_MOM.** Agora as regras são diferentes (X3 e X2), então cada um tem suas 100 rodadas.

Do plano, como na primeira rodada:
- **ML é a semente 42.** Os 10 painéis de semente única foram salvos (`ML_s42` a `ML_s51`).
- **Ruído.** O painel sorteado tem o tamanho do calendário inteiro por todas as ações (agora 6.767 por 669; antes eram 679 colunas, então o ruído de cada sorteio não é o mesmo da primeira rodada). Empates nas notas recebem o posto médio.
- **Saída por falta de barra.** No quinto pregão seguido sem barra, a posição fecha no último fechamento e paga o custo de saída.
- **Atraso do sinal.** Vale só para a lista; o filtro de mercado continua com um pregão.
- **Ranking sorteado.** Notas novas a cada 10 pregões, contados do primeiro dia do período.
- **Filtro fora de 2008.** O Sharpe de 2010-2019 sai dos retornos diários das mesmas rodadas de 2005-2019.
- **Reamostragem do K3.** Semente 20261201, guardada em `holdout.json`.
- **K4 no estresse.** Comparado com o mesmo índice, que mantém o custo próprio.
- **Custo "por ano".** Total pago dividido pelo capital médio e pelos anos.
- **E1.** "ML" é a média das estatísticas dos 10 painéis.
- **E2.** Nesta rodada foi tudo rodado depois de enviar a seleção.
- **E4, universo de hoje.** Os sinais ML só têm nota para membros do dia, então a família ML usa ali o modelo antigo, sem troca de semente.
- **E4, travas.** Média dos sorteios 1 a 20; as datas das travas são as da rodada sem ruído.
- **E5.** T0, T1 e T2 usam a mesma faixa de 5% dos índices de comparação. O G1 decide no fim do mês com o fechamento cotado (sem dividendos) e rebalanceia para um terço.
- **Prazo de 10 dias** conta dias corridos, como no robô.
- E3 e E4 rodaram com os 20 sorteios; nada foi cortado por tempo.

## 11. Dados

- Yahoo diário de 1999 a 2026-11-27, baixado de novo em 02/12/2026; 1.005 tickers pedidos, 731 com série. Calendário do SPY, 6.767 pregões. Depois de tirar as nove séries, ficam 669 ações nos painéis.
- Cobertura do universo de cada dia: 272 de 496 membros com preço em 2005; 408 de 505 em 2016; 458 de 505 em 2020; 497 de 503 em 2026.
- Foram aplicadas 30 trocas de ticker (as 27 de antes, mais BBT para TFC, BK para BNY e MMC para MRSH).
- Preços nominais conferidos em NVDA, AAPL, AMZN, GOOGL e TSLA.
- Sem stop, o risco aberto de uma posição conta como o valor inteiro dela.
- `alloc.py`: só posições compradas; peso-alvo zero vende tudo, mesmo dentro da faixa.

## Arquivos

- `CORRECAO.md`: o que foi achado e o que foi pedido. `plano.json` e `PLANO.md`: o plano, sem mudança.
- `scripts/`: dados (`dl.py`, `build.py`, `renames.py`, `triagem.py`), sinais (`signals.py`, `common.py`, `lib.py`), simuladores (`sim.py`, `alloc.py`, `ea_sim.py`), as rodadas do plano (`p_lib.py`, `s2_distancia.py`, `s3_selecao.py`, `s5_holdout.py`, `s6_info.py`) e os testes (`test_build.py` para a correção, `test_plano.py` para as mudanças do plano; os demais da etapa 1). Todos passam.
- `resultados/`: `triagem_series.csv`, `cobertura.json`, `sinais_sanidade.json`, `distancia_sementes.json`, `fatorial_dev.csv`, `selecao.json`, `holdout.json`, `holdout_por_sorteio.csv`, `nulo_sharpes.csv`, `curvas.csv`, `e1_sinais.csv`, `e2_sobrevivencia.csv`, `e3_medias_por_nivel.csv`, `e3_postos.json`, `e4_variantes.csv`, `e4_viabilidade.csv`, `e5_tendencia.csv`.
- `resultados/v1_com_series_alheias/`: os mesmos arquivos da primeira rodada, com as séries alheias.
- Trabalho em `/tmp/godmode` (não vai para o repositório).
