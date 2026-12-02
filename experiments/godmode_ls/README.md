# Teste com venda a descoberto: resultado

É só pesquisa: nada no robô nem nas ferramentas mudou. O plano está em `plano_ls.json` (sha256 `d722c3e1…b66e`) e `PLANO_LS.md`, escritos antes de qualquer número. Os simuladores com o lado vendido e seus testes foram enviados ao repositório (commit `cf1b187`) antes de calcular qualquer resultado.

**Resultado em uma frase:** nenhuma das quatro candidatas passa. Vender a descoberto custou dinheiro nas duas formas testadas e nos dois períodos: vender as ações mais fracas tirou de 5 a 10 pontos ao ano, e vender o índice em queda tirou de 1 a 5 pontos ao ano. Nenhuma candidata teve Sharpe maior que o de segurar o índice em nenhum período.

## 1. Pergunta e método

**Pergunta.** Ganhar também na queda dá uma estratégia que bate segurar o índice nos dois períodos, depois dos custos?

**As quatro candidatas** (regras fixadas antes, nada foi ajustado aqui)
- **LS_MOM:** momentum de 12 meses, comprado nas melhores e vendido nas piores. Até 5 posições de 8% em cada lado, stop de 20%, sai quando a ação deixa a lista de 20.
- **LS_ML:** o robô atual (ranking do modelo, prazo de 10 dias) com o lado vendido espelhado.
- **IDX_LS:** o S&P 500 nos dois sentidos: comprado acima da média de 200 pregões, vendido abaixo.
- **HEDGE_MOM:** o robô de momentum só comprado (F_MOM da pesquisa anterior), mais uma venda do índice do mesmo tamanho enquanto o S&P 500 está abaixo da média de 200 pregões.

**Método**
- Dados, universo e sinais são os da pesquisa corrigida (`experiments/godmode`), refeitos do zero: membros do S&P 500 em cada dia, conta de US$ 1.000, lote de 0,1 ação.
- Cada candidata de ações roda 20 vezes ("sorteios"), com um ruído pequeno nas notas e, no sinal do modelo, outra semente de treino. Vale a média. O IDX_LS não tem ranking e roda uma vez.
- Dois períodos, e a candidata precisa passar nos dois: 2005-2019 (2016-2019 para o ranking do modelo, que só existe desde 2016) e 2020-2026.
- Custos (hipóteses; nada foi medido na corretora):
  - Ações: 0,15% na ida e volta. O comprado paga a taxa livre de risco mais 3% ao ano. O vendido recebe a taxa livre de risco menos 3% ao ano e paga 0,5% ao ano de aluguel.
  - Índice (CFD de futuro): 0,05% na ida e volta e 0,5% ao ano de acréscimo.
  - Estresse: ações 0,4%, 5,5% e aluguel de 1,5%; índice 0,15% e 2%.
- O vendido paga os dividendos: a conta usa preços ajustados.

## 2. As duas tabelas principais

Custo base, média dos 20 sorteios (uma rodada só para as linhas do índice). "Meses positivos" é a parte dos meses que fechou acima de zero.

**Primeiro período**

| | Anos | Retorno ao ano | Sharpe | Queda máxima | Meses positivos |
|---|---|---|---|---|---|
| **LS_MOM** | 2005-2019 | -1,6% | -0,04 | -63,9% | 49% |
| **IDX_LS** | 2005-2019 | +1,1% | 0,15 | -42,1% | 59% |
| **HEDGE_MOM** | 2005-2019 | +2,1% | 0,23 | -39,1% | 55% |
| Segurar o índice (IDX_FUT) | 2005-2019 | +7,2% | 0,46 | -56,9% | 64% |
| T1: índice só acima da média de 200 dias | 2005-2019 | +5,2% | 0,52 | -18,6% | 54% |
| F_MOM: momentum só comprado | 2005-2019 | +3,1% | 0,30 | -43,3% | 59% |
| Ranking sorteado, regras do LS_MOM | 2005-2019 | -3,1% | -0,45 | -43,0% | |
| **LS_ML** | 2016-2019 | -0,7% | -0,04 | -16,7% | 50% |
| Segurar o índice (IDX_FUT) | 2016-2019 | +12,7% | 0,98 | -20,6% | 79% |
| T1 | 2016-2019 | +8,8% | 0,85 | -15,3% | 71% |
| C0: robô atual, só comprado | 2016-2019 | +8,0% | 0,77 | -14,1% | 63% |
| Ranking sorteado, regras do LS_ML | 2016-2019 | -7,6% | -1,42 | -29,5% | |

**Segundo período, 2020-2026**

| | Retorno ao ano | Sharpe | Queda máxima | Meses positivos |
|---|---|---|---|---|
| **LS_MOM** | +1,0% | 0,16 | -43,7% | 51% |
| **LS_ML** | -8,8% | -0,59 | -53,1% | 40% |
| **IDX_LS** | +0,6% | 0,13 | -32,1% | 52% |
| **HEDGE_MOM** | +5,2% | 0,34 | -39,9% | 54% |
| Segurar o índice (IDX_FUT) | +10,4% | 0,59 | -33,9% | 58% |
| T1: índice só acima da média de 200 dias | +6,5% | 0,56 | -22,7% | 48% |
| F_MOM: momentum só comprado | +6,3% | 0,38 | -42,3% | 56% |
| C0: robô atual, só comprado | +0,1% | 0,09 | -31,6% | 51% |
| Ranking sorteado, regras do LS_MOM | -2,9% | -0,38 | -28,8% | |
| Ranking sorteado, regras do LS_ML | -8,9% | -1,29 | -50,3% | |

- As linhas de referência repetem a pesquisa anterior: IDX_FUT e T1 saem iguais; F_MOM dá +6,3% e Sharpe 0,38 com 20 sorteios (antes +6,6% e 0,39 com 50); C0 dá +0,1% e 0,09 (antes 0,0% e 0,08).
- No T1, os meses fora do mercado fecham em zero e não contam como positivos.

**No custo de estresse** (retorno ao ano, primeiro e segundo período): LS_MOM -4,4% e -2,3%; LS_ML -12,5% e -19,2%; IDX_LS -1,2% e -1,6%; HEDGE_MOM +0,4% e +3,4%.

**Faixa entre os sorteios** (de 10% a 90% dos 20 sorteios; quem opera roda um sorteio, não a média)

| | Período | Retorno ao ano | Sharpe | Queda máxima |
|---|---|---|---|---|
| LS_MOM | 2005-2019 | -2,8% a -0,7% | -0,11 a 0,03 | -70,3% a -59,2% |
| LS_MOM | 2020-2026 | -2,1% a +3,5% | 0,05 a 0,26 | -46,4% a -41,0% |
| LS_ML | 2016-2019 | -3,5% a +2,2% | -0,33 a 0,29 | -23,7% a -11,6% |
| LS_ML | 2020-2026 | -10,9% a -6,0% | -0,75 a -0,37 | -61,1% a -42,9% |
| HEDGE_MOM | 2005-2019 | +1,4% a +2,9% | 0,18 a 0,29 | -42,3% a -36,9% |
| HEDGE_MOM | 2020-2026 | +3,7% a +7,5% | 0,28 a 0,44 | -42,7% a -37,7% |

Nenhum sorteio de nenhuma candidata chegou ao Sharpe do índice no mesmo período.

**Pior ano** (rodada sem ruído): LS_MOM -37,8% em 2008 e -20,0% em 2021; LS_ML -8,5% em 2018 e -15,8% em 2021; IDX_LS -21,7% em 2015 e -18,6% em 2022; HEDGE_MOM -24,3% em 2008 e -5,6% em 2021. O índice: -38,3% em 2008 e -20,5% em 2022.

## 3. Os critérios e os veredictos

| Critério | LS_MOM | LS_ML | IDX_LS | HEDGE_MOM |
|---|---|---|---|---|
| L1. Sharpe acima do índice, nos dois períodos | **não**: -0,04 contra 0,46; 0,16 contra 0,59 | **não**: -0,04 contra 0,98; -0,59 contra 0,59 | **não**: 0,15 contra 0,46; 0,13 contra 0,59 | **não**: 0,23 contra 0,46; 0,34 contra 0,59 |
| L2. Retorno acima de zero no estresse, nos dois | **não**: -4,4% e -2,3% | **não**: -12,5% e -19,2% | **não**: -1,2% e -1,6% | sim: +0,4% e +3,4% |
| L3. Ganha do índice em 90% das 5.000 reamostragens de 2020-2026 | **não**: 18% | **não**: 0% | **não**: 12% | **não**: 26% |
| L4. Queda máxima menor que a do índice, nos dois | **não**: -63,9% contra -56,9%; -43,7% contra -33,9% | **não**: -16,7% contra -20,6% (sim); -53,1% contra -33,9% (não) | sim: -42,1% contra -56,9%; -32,1% contra -33,9% | **não**: -39,1% contra -56,9% (sim); -39,9% contra -33,9% (não) |
| L5. Acima de 90% dos rankings sorteados, nos dois | sim: acima de 95% e de 94% | sim: acima de 100% e de 96% | não se aplica | não se aplica |
| L6. Só com as ações da corretora, Sharpe acima do índice (0,59) | **não**: 0,23 | **não**: -0,82 | não se aplica | **não**: 0,45 |
| **Veredicto** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** |

- **LS_MOM: NÃO PASSA.** Falham L1, L2, L3, L4 e L6.
- **LS_ML: NÃO PASSA.** Falham L1, L2, L3, L4 e L6.
- **IDX_LS: NÃO PASSA.** Falham L1, L2 e L3.
- **HEDGE_MOM: NÃO PASSA.** Falham L1, L3, L4 e L6.
- O L3 em 2005-2019 (2016-2019 para o LS_ML), só para registro: 6%, 2%, 17% e 15%.
- **Sobre o L5.** As duas candidatas de ações ficam acima de 90% dos rankings sorteados, mas isso diz pouco: o sorteio com as mesmas regras perde dinheiro (Sharpe médio de -0,45 a -1,42), porque o lado vendido perde mesmo com notas ao acaso. Ficar acima de um sorteio que perde não é ganhar.
- Quatro candidatas aumentam a chance de uma passar por sorte. Aqui nenhuma passou, então não há o que replicar.

## 4. O que o lado vendido somou ou custou

Parte do retorno ao ano que veio de cada lado (soma do resultado diário de cada lado sobre o capital do dia anterior, já com custos, financiamento e aluguel). Custo base, média dos sorteios.

| | Período | Lado comprado | Lado vendido | Exposição comprada | Exposição vendida | Operações por ano (comprado / vendido) | Pregões por operação (comprado / vendido) |
|---|---|---|---|---|---|---|---|
| LS_MOM | 2005-2019 | +4,4% | **-4,9%** | 45% | 32% | 19 / 18 | 67 / 66 |
| LS_MOM | 2020-2026 | +8,9% | **-4,8%** | 46% | 32% | 17 / 21 | 66 / 56 |
| LS_ML | 2016-2019 | +7,8% | **-8,2%** | 38% | 38% | 273 / 277 | 4,6 / 4,5 |
| LS_ML | 2020-2026 | +1,8% | **-10,0%** | 36% | 35% | 265 / 315 | 4,7 / 4,0 |
| Ranking sorteado, regras do LS_MOM | 2005-2019 | +2,6% | -5,5% | | | | |
| Ranking sorteado, regras do LS_MOM | 2020-2026 | +2,6% | -5,3% | | | | |
| Ranking sorteado, regras do LS_ML | 2016-2019 | +1,2% | -9,0% | | | | |
| Ranking sorteado, regras do LS_ML | 2020-2026 | -0,5% | -8,6% | | | | |

- **O lado vendido perdeu nos dois períodos e nas duas candidatas.** Ele levou embora todo o ganho do lado comprado no primeiro período e mais da metade no segundo.
- **As piores ações do ranking não foram melhores para vender do que ações ao acaso.** No momentum, o lado vendido perdeu 4,9% e 4,8% ao ano; com notas sorteadas, 5,5% e 5,3%. No modelo, 8,2% e 10,0% contra 9,0% e 8,6%. O ranking não acha o que vender.
- **O stop pesa contra o vendido.** No LS_MOM sem ruído, de 2005 a 2019, 105 de 258 vendas saíram pelo stop com perda média de 20% a 24%; as 153 que saíram pela lista ganharam 7% em média. As ações mais fracas são as que mais saltam nas viradas: em 2009 o lado vendido perdeu 29% do capital, e em 2016, 32%.
- **Em 2008 o lado vendido não protegeu.** Ele fechou o ano perto de zero (-0,2%), e o LS_MOM caiu 37,8%, quase o mesmo que o momentum só comprado.
- **Os custos do vendido** (ao ano, sobre o capital):
  - LS_MOM: corretagem dos dois lados 0,4%; o vendido pagou 0,4% de financiamento no primeiro período e 0,05% no segundo, mais 0,16% de aluguel.
  - LS_ML: corretagem dos dois lados 6,3% a 6,4% (o robô só comprado paga 2,9% a 3,2%); financiamento do vendido 0,65% e 0,19%; aluguel 0,19%.
  - No LS_ML, cerca de um terço da perda do lado vendido é corretagem. O resto é o preço das ações vendidas subindo.
- **Posições recusadas.** No LS_MOM de 2005 a 2019 o limite de risco de 16% barrou em média 129 compras e 227 vendas por ano (cada nome da lista tentado conta uma vez). Depois de uma queda, o risco das posições abertas passa de 16% do capital e nada novo entra. No LS_ML de 2020 a 2026, o lote de 0,1 ação recusou 26 compras e 29 vendas por ano.
- **Soma dos dois lados.** O LS_MOM ficou com 77% do capital em posições (soma dos dois lados) e 12% a 14% de exposição líquida comprada. O LS_ML ficou com 71% a 76% e exposição líquida perto de zero.

**HEDGE_MOM: a venda do índice**

| | Período | Ações | Venda do índice | Dias com a venda aberta | Queda máxima sem a venda (F_MOM) | Queda máxima com a venda |
|---|---|---|---|---|---|---|
| HEDGE_MOM | 2005-2019 | +3,9% | **-1,1%** | 22% | -43,3% | -39,1% |
| HEDGE_MOM | 2020-2026 | +9,0% | **-1,6%** | 21% | -42,3% | -39,9% |

- A venda do índice custou de 1,1 a 1,6 ponto ao ano e cortou a queda máxima em 2 a 4 pontos. O Sharpe caiu de 0,30 para 0,23 e de 0,38 para 0,34.
- O filtro que só deixa de comprar (R1 da pesquisa anterior) cortava a queda de 2005-2019 para -22,6%. A venda do índice protege bem menos: as ações de momentum caem mais que o índice nas quedas e a venda entra depois que a queda já começou.
- A venda é ajustada em 55 a 59 pregões por ano; a corretagem dela é pequena (0,07% a 0,09% ao ano).
- Com a venda em ações inteiras de SPY (0,1 lote do índice), o resultado fica parecido: +2,4% e Sharpe 0,26 em 2005-2019; +6,4% e 0,39 em 2020-2026.

**IDX_LS: o índice vendido abaixo da média**

| Ano | IDX_LS | Segurar o índice | T1 (sai do mercado) |
|---|---|---|---|
| 2008 | +34,6% | -38,3% | 0,0% |
| 2020 | -6,8% | +16,9% | +7,1% |
| 2022 | -18,6% | -20,5% | -17,0% |

- A regra ganhou muito em 2008 e perdeu nas quedas curtas: vende depois da queda e recompra depois da alta. São 7,3 viradas por ano em 2005-2019 e 6,0 em 2020-2026, e ela fica vendida em 21% a 22% dos pregões.
- Ficar fora do mercado abaixo da média (T1) rendeu mais que ficar vendido nos dois períodos: +5,2% contra +1,1%, e +6,5% contra +0,6%. A parte vendida, sozinha, perdeu.
- Com uma ação de SPY por vez na conta de US$ 1.000: +0,9% ao ano e queda de -40,8% em 2005-2019; -0,7% e -31,3% em 2020-2026.

## 5. A visão por mês

Custo base, média dos sorteios.

| | Período | Meses positivos | Mês típico (mediana) | Melhor mês | Pior mês | Meses de +10% ou mais |
|---|---|---|---|---|---|---|
| LS_MOM | 2005-2019 | 49% | -0,05% | +13,4% | -14,6% | 2,6 de 180 |
| LS_MOM | 2020-2026 | 51% | +0,16% | +21,8% | -18,8% | 4,6 de 83 |
| LS_ML | 2016-2019 | 50% | +0,04% | +5,4% | -6,9% | 0 de 48 |
| LS_ML | 2020-2026 | 40% | -0,84% | +8,6% | -8,6% | 0,2 de 83 |
| IDX_LS | 2005-2019 | 59% | +0,90% | +11,7% | -14,2% | 2 de 180 |
| IDX_LS | 2020-2026 | 52% | +0,71% | +10,9% | -13,0% | 1 de 83 |
| HEDGE_MOM | 2005-2019 | 55% | +0,32% | +10,2% | -10,7% | 0,7 de 180 |
| HEDGE_MOM | 2020-2026 | 54% | +0,29% | +23,0% | -17,3% | 3,1 de 83 |
| Segurar o índice | 2005-2019 | 64% | +1,08% | +11,1% | -16,7% | 2 de 180 |
| Segurar o índice | 2020-2026 | 58% | +1,70% | +12,7% | -12,6% | 3 de 83 |
| F_MOM | 2005-2019 | 59% | +0,51% | +10,2% | -12,4% | 0,5 de 180 |
| F_MOM | 2020-2026 | 56% | +0,70% | +24,5% | -17,6% | 4,0 de 83 |

- Nenhuma candidata fecha mais meses no positivo que o índice, e o mês típico de todas é menor que o do índice.
- Um mês de +10% é raro em todas: de nenhum a 5 em quase sete anos. Vem junto com meses de -13% a -19%.
- Os meses de cada rodada sem ruído estão em `resultados/meses_ls.csv`.

## 6. O que cada candidata exigiria (nada foi mudado)

Como nenhuma passou, a lista é só para registro.

**LS_MOM e LS_ML**
- Robô: abrir e gerir vendas a descoberto. Hoje ele só compra. Precisa de lista de venda, stop acima da entrada, saída quando a ação deixa a lista de venda, e limites de risco e de margem somando os dois lados.
- Rotina diária: enviar também o fim do ranking (as 20 piores), e não só o topo.
- Corretora: saber quais ações podem ser vendidas, quanto custa o aluguel e se o financiamento do vendido é mesmo um crédito. Nada disso foi medido.
- LS_MOM: trocar o ranking do modelo pelo momentum de 12 meses e desligar o prazo de 10 dias, como no F_MOM.

**IDX_LS**
- Um robô novo e simples, de um instrumento só: o CFD do índice. Compra ou vende conforme o fechamento do S&P 500 contra a média de 200 pregões.
- Rotina diária: calcular a média de 200 pregões e enviar o lado do dia.
- Na conta de US$ 1.000 cabe com 0,1 lote do índice.

**HEDGE_MOM**
- O que o F_MOM exige (momentum de 12 meses, sem prazo), mais uma venda do CFD do índice gerida pelo mesmo robô ou por um segundo.
- Rotina diária: enviar o estado da média de 200 pregões.
- Robô: ajustar o tamanho da venda a cada abertura para igualar o valor comprado em ações.

## 7. Partes só para informação

- **IDX_LS com custo de CFD à vista** (0,15% e 3% ao ano): -2,1% ao ano em 2005-2019 e -2,5% em 2020-2026, Sharpe -0,02 nos dois.
- **Custo severo** (0,8% na ida e volta, 6,5% de acréscimo, 2% de aluguel): LS_MOM -6,2% e -4,1% ao ano; LS_ML -26,6% e -32,8%.
- **Travas do robô, cenário C** (trava destravada no pregão seguinte), retorno ao ano e queda máxima:

| | Primeiro período | 2020-2026 |
|---|---|---|
| LS_MOM | -1,7%, -64,1% | +1,2%, -43,3% |
| LS_ML | -0,8%, -16,7% | -8,7%, -53,3% |
| HEDGE_MOM | +2,1%, -39,6% | +5,2%, -39,9% |
| F_MOM | +3,1%, -43,4% | +6,3%, -42,1% |
| C0 | +8,1%, -14,1% | 0,0%, -31,2% |

  As travas quase não mudam nada. Elas são do robô de ações; as rodadas do índice (IDX_LS, IDX_FUT, T1) não têm travas.
- **Só com as ações da corretora** (2020-2026): LS_MOM +2,7% ao ano e Sharpe 0,23; LS_ML -11,2% e -0,82; HEDGE_MOM +8,0% e 0,45.

## 8. Ressalvas

- **Sobrevivência reduzida, não removida.** O Yahoo não guarda empresas que saíram da bolsa. O lado vendido também não vê as que quebraram. Isso não favorece nenhum lado em particular, mas esconde os melhores alvos de venda: Lehman, Washington Mutual, SIVB e outras não estão nos dados. O resultado verdadeiro do lado vendido pode ser melhor que o medido aqui.
- **Aluguel e disponibilidade para vender são hipóteses.** As ações mais fracas costumam ser as mais caras de alugar e as que a corretora menos oferece para venda. O teste supõe 0,5% ao ano e venda sempre disponível.
- **Sem derrapagem:** as ordens saem no preço oficial de abertura, e o stop sai no preço do stop.
- **2020-2026 já tinha sido visto para o lado comprado** (o robô atual e o momentum). O lado vendido e a venda do índice são novos.
- **Os níveis de custo são hipóteses;** nada foi medido na corretora. O crédito do vendido (taxa livre de risco menos 3%) pode não existir na prática.
- A rotina real treina o modelo todo dia; a pesquisa, uma vez por ano.

## 9. Como li o plano onde ele deixava dúvida

- **Ordem das entradas no dia.** Os candidatos entram alternados: a melhor para comprar, a pior para vender, a segunda melhor, e assim por diante. O limite de 10 entradas por dia conta os dois lados juntos. Assim nenhum lado tem preferência quando um limite aperta.
- **Limites.** O limite de risco de 16% soma o risco aberto dos dois lados (posição vezes a distância do stop). O limite de margem usa a soma dos dois lados dividida por 5.
- **Mesma ação nos dois lados.** Não acontece: uma ação em carteira de um lado não entra no outro, e uma ação fechada no pregão não reabre nele em nenhum lado.
- **Lista de venda.** O posto de baixo conta só as ações com nota no dia. Sem nota, a posição vendida é recomprada na abertura.
- **HEDGE_MOM.**
  - O robô de ações mantém as regras do F_MOM (limite de risco de 8%); a venda do índice fica fora dos limites dele, mas o resultado dela entra no capital que dimensiona as compras.
  - O tamanho da venda é o valor comprado logo depois das saídas e compras da abertura. Ela é ajustada em toda abertura, sem faixa de tolerância, e fechada na primeira abertura depois que o índice volta para cima da média.
  - Lote fracionado na venda; a versão com ações inteiras de SPY está na seção 4.
  - No estresse, ações e índice usam cada um o seu custo de estresse.
- **IDX_LS.** O sinal é o do S&P 500 (`^GSPC`), como na pesquisa anterior; o preço negociado é o do SPY. Os critérios usam o lote fracionado.
- **Média dos sorteios.** Sorteios 1 a 20; o sorteio 0 (sem ruído) é relatado ao lado.
- **L3.** Em cada reamostragem, o Sharpe da candidata é a média dos 20 sorteios, e a conta é esse valor menos o Sharpe do índice. O gerador recomeça da semente 20261202 em cada período, e os mesmos pregões sorteados valem para todas as rodadas do período.
- **Ranking sorteado.** N é o tempo médio em posição da candidata em cada período, com os dois lados juntos: 67 e 60 pregões no LS_MOM, 5 e 4 no LS_ML. Custo base.
- **L6.** A restrição vale para comprar e para vender. A venda do índice no HEDGE_MOM não é restrita.
- **Retorno de cada lado.** É a contribuição: soma do resultado diário do lado sobre o capital do dia anterior, vezes 252 sobre o número de pregões. Os lados somam o retorno médio diário vezes 252, não o retorno composto.
- **Mês.** As estatísticas são calculadas em cada sorteio e depois tiradas as médias. O "pior mês" é a média do pior mês de cada sorteio.
- **Pior ano.** A tabela (`tabela_ls.csv`) traz a média do pior ano de cada sorteio; o texto cita o da rodada sem ruído.
- **Travas (cenário C).** Bloqueiam compras e vendas novas.
- **O índice de comparação do LS_ML no primeiro período** é o de 2016-2019.

## 10. Dados

- Yahoo diário de 1999 a 2026-11-27, baixado de novo em 02/12/2026 com os scripts de `experiments/godmode/scripts`, rodados a partir de uma cópia fora do repositório para não tocar naquela pasta. Calendário de 6.767 pregões, 669 ações nos painéis.
- **Conferência contra a pesquisa anterior.** Os universos saíram iguais aos de `experiments/godmode/resultados/cobertura.json`, e o resumo dos sinais (`sinais_sanidade.json`) saiu idêntico. Duas diferenças na baixa, sem efeito:
  - O arquivo da KMB veio vazio na primeira tentativa e foi baixado de novo.
  - O Yahoo agora devolve uma série para o código GR (antes dava erro). Ela tem volume diário mediano de US$ 1,9 mil e caiu na triagem, como as outras séries alheias.
- Todos os testes da pesquisa anterior passaram nos dados refeitos, antes de qualquer rodada.

## Arquivos

- `plano_ls.json`, `PLANO_LS.md`: o plano, sem mudança.
- `scripts/sim.py`, `scripts/alloc.py`: cópias dos simuladores de `experiments/godmode/scripts` com o lado vendido, a venda do índice e os pesos negativos.
- `scripts/test_ls.py`: os testes do lado vendido em caminhos feitos à mão, e a igualdade com os simuladores originais (até 1e-9) com o lado vendido desligado. `scripts/test_dry.py`: o roteiro inteiro em dados sintéticos. Todos passam.
- `scripts/ls_lib.py`, `scripts/s_ls.py`: as rodadas. `scripts/signals.py`: cópia sem mudança.
- `resultados/ls.json`: tudo, com os critérios e os veredictos. `tabela_ls.csv`: uma linha por candidata, período e variante. `meses_ls.csv`: retorno de cada mês. `curvas_ls.csv`: capital diário da rodada sem ruído. `por_sorteio_ls.csv`: cada sorteio. `nulo_ls.csv`: cada ranking sorteado.
- Trabalho em `/tmp/godmode` (não vai para o repositório).
