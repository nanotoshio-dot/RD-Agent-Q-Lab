# Tendência com compra e venda nas listas do robô: resultado

É só pesquisa: nada no robô nem nas ferramentas mudou. O plano está em `plano.json` (sha256 `a28f06c5…3feb`) e `PLANO.md`, escritos antes de qualquer número. Os dados (commit `30c0de1`) e o simulador com seus testes (commit `0772551`) foram enviados ao repositório antes de calcular qualquer resultado.

**Resultado em uma frase:** nenhuma das oito candidatas passa. Vender atrapalhou nas moedas, nos índices e nas três abas juntas, nos dois períodos; em energia, metais e cripto ajudou num período e atrapalhou no outro. As duas versões que só compram e ficaram mais perto (índices e as três abas juntas) não mostram que a regra acrescenta algo: ficar sempre comprado nos mesmos mercados deu resultado igual ou melhor.

## 1. Pergunta e método

**Pergunta.** Nas listas do próprio robô (moedas, índices, e energia, metais e cripto, sem o ouro), uma regra lenta de tendência que compra e vende dá um resultado que vale a pena ligar, depois dos custos, nos dois períodos? O lado vendido ajuda ou atrapalha?

**A regra** (fixada antes; nada foi ajustado aqui)
- Cada mercado é comparado com a média dos seus últimos 200 fechamentos. Acima da média, comprado. Abaixo, vendido (versão "compra e venda", sigla LS) ou fora (versão "só compra", sigla LF).
- Cada mercado recebe um tamanho que dá o mesmo risco a todos, e a aba divide o capital entre os seus mercados.
- A decisão de um fechamento só é executada no fechamento seguinte.

**As oito candidatas.** Cada aba nas duas versões, mais as três abas juntas (um terço para cada) nas duas versões:
- **FX:** os 12 pares de moedas.
- **IDX:** os 10 índices.
- **OUT:** petróleo WTI e Brent, gás natural, prata, cobre, bitcoin e ethereum.
- **ALL:** as três abas juntas.

**Dois períodos**, e a candidata precisa passar nos dois: 2005-2019 (primeiro) e 2020-2026 (segundo, até 27/11/2026). A aba OUT só tem três mercados com histórico suficiente a partir de 29/04/2008, então o primeiro período dela vai de 2008 a 2019. As outras começam em 03/01/2005 e todas em 02/01/2020.

**Termos**
- **Sharpe:** retorno dividido pelo sobe-e-desce do capital. Quanto maior, melhor; perto de zero quer dizer que o resultado não se distingue de sorte.
- **Queda máxima:** a maior perda do pico ao fundo.
- **Segurar o índice (IDX_FUT):** ficar comprado no S&P 500 pelo custo de um CFD de futuro. É a referência, a mesma das pesquisas anteriores.
- **Sempre comprado:** os mesmos mercados, mesmo tamanho e mesmos custos, mas comprado o tempo todo. Mostra o que a regra acrescenta a simplesmente estar comprado.
- **Sorteio:** a mesma rodada com o sinal de cada mercado deslocado no tempo por um número sorteado de pregões. Mantém quanto tempo cada mercado fica comprado ou vendido, mas desfaz a ligação com o que o mercado fez depois. Foram 200 sorteios.
- **Mistura:** metade no índice e metade na candidata, esta ajustada para balançar tanto quanto o índice.

**Escala das tabelas.** As candidatas balançam pouco no tamanho do plano (3% a 6% ao ano). Para comparar, os retornos e as quedas das tabelas estão multiplicados por um fator fixo que leva cada candidata a 10% de volatilidade ao ano no primeiro período (fator de 1,5 a 3,1; está na seção 6). O Sharpe e o sinal do retorno não dependem do fator.

**Custos** (hipóteses; só dois números foram medidos na corretora, numa conta demo)
- Moedas: 0,02% na ida e volta, a diferença de juros dos dois países e 1% ao ano de acréscimo.
- Índices: 0,05% na ida e volta e 0,5% ao ano, como um CFD de futuro.
- Petróleo, gás, prata e cobre: 0,10% na ida e volta e 2% ao ano.
- Cripto: 0,20% na ida e volta; comprado paga 15% ao ano e vendido paga 5%.
- Estresse: tudo bem mais caro (por exemplo, moedas a 0,05% e 2,5% ao ano).

## 2. As duas tabelas principais

Custo base, na escala de 10% de volatilidade. A última coluna é o retorno com os custos de estresse.

**Primeiro período, 2005-2019** (OUT: 2008-2019)

| | Retorno ao ano | Sharpe | Queda máxima | Meses positivos | Retorno ao ano no estresse |
|---|---|---|---|---|---|
| **FX_LS** (Moedas, compra e venda) | -0,4% | 0,01 | -28,7% | 46% | -4,3% |
| **FX_LF** (Moedas, só compra) | +0,2% | 0,07 | -27,8% | 45% | -2,9% |
| **IDX_LS** (Índices, compra e venda) | +1,7% | 0,21 | -28,5% | 55% | -0,8% |
| **IDX_LF** (Índices, só compra) | +5,6% | 0,57 | -20,9% | 55% | +3,6% |
| **OUT_LS** (Energia, metais e cripto, compra e venda) | +2,2% | 0,26 | -36,0% | 49% | -0,2% |
| **OUT_LF** (Energia, metais e cripto, só compra) | -0,7% | -0,02 | -42,9% | 43% | -2,3% |
| **ALL_LS** (As três abas, compra e venda) | +2,0% | 0,24 | -24,4% | 49% | -2,3% |
| **ALL_LF** (As três abas, só compra) | +4,1% | 0,44 | -24,8% | 51% | +0,9% |
| Sempre comprado: moedas | -2,0% | -0,14 | -49,4% | 52% | -5,5% |
| Sempre comprado: índices | +6,1% | 0,62 | -32,0% | 65% | +4,7% |
| Sempre comprado: energia, metais e cripto | -4,7% | -0,42 | -59,2% | 43% | -5,9% |
| Sempre comprado: as três abas | +1,7% | 0,22 | -41,0% | 57% | -1,0% |
| Segurar o S&P 500 (IDX_FUT) | +7,2% | 0,46 | -56,9% | 64% |  |
| S&P 500 só acima da média (T1) | +5,2% | 0,52 | -18,6% | 54% |  |

**Segundo período, 2020-2026**

| | Retorno ao ano | Sharpe | Queda máxima | Meses positivos | Retorno ao ano no estresse |
|---|---|---|---|---|---|
| **FX_LS** (Moedas, compra e venda) | -3,8% | -0,36 | -34,9% | 41% | -8,2% |
| **FX_LF** (Moedas, só compra) | -0,6% | -0,01 | -18,8% | 47% | -4,4% |
| **IDX_LS** (Índices, compra e venda) | +1,2% | 0,17 | -17,3% | 52% | -1,1% |
| **IDX_LF** (Índices, só compra) | +4,4% | 0,46 | -14,0% | 55% | +2,5% |
| **OUT_LS** (Energia, metais e cripto, compra e venda) | +0,4% | 0,09 | -35,9% | 49% | -2,0% |
| **OUT_LF** (Energia, metais e cripto, só compra) | +5,4% | 0,51 | -21,7% | 58% | +3,1% |
| **ALL_LS** (As três abas, compra e venda) | -0,6% | -0,02 | -32,1% | 46% | -4,8% |
| **ALL_LF** (As três abas, só compra) | +4,9% | 0,54 | -18,7% | 53% | +1,5% |
| Sempre comprado: moedas | +1,0% | 0,15 | -13,1% | 52% | -3,2% |
| Sempre comprado: índices | +4,8% | 0,50 | -23,9% | 59% | +3,5% |
| Sempre comprado: energia, metais e cripto | +4,9% | 0,53 | -19,7% | 66% | +3,5% |
| Sempre comprado: as três abas | +5,5% | 0,60 | -25,3% | 60% | +2,6% |
| Segurar o S&P 500 (IDX_FUT) | +10,4% | 0,59 | -33,9% | 58% |  |
| S&P 500 só acima da média (T1) | +6,5% | 0,56 | -22,7% | 48% |  |

- No primeiro período da aba OUT, o índice na mesma janela (2008-2019) teve Sharpe 0,52.
- As linhas IDX_FUT e T1 vêm de `experiments/godmode_ls/resultados/curvas_ls.csv` e não têm escala.

## 3. Os critérios e os veredictos

Os números depois de "sim" ou "não" são os do primeiro e do segundo período.

| Critério | FX_LS | FX_LF | IDX_LS | IDX_LF | OUT_LS | OUT_LF | ALL_LS | ALL_LF |
|---|---|---|---|---|---|---|---|---|
| N1. Retorno acima de zero e Sharpe de 0,30 ou mais, nos dois | **não**: 0,01 e -0,36 | **não**: 0,07 e -0,01 | **não**: 0,21 e 0,17 | sim: 0,57 e 0,46 | **não**: 0,26 e 0,09 | **não**: -0,02 e 0,51 | **não**: 0,24 e -0,02 | sim: 0,44 e 0,54 |
| N2. Retorno acima de zero no estresse, nos dois | **não**: -4,3% e -8,2% | **não**: -2,9% e -4,4% | **não**: -0,8% e -1,1% | sim: +3,6% e +2,5% | **não**: -0,2% e -2,0% | **não**: -2,3% e +3,1% | **não**: -2,3% e -4,8% | sim: +0,9% e +1,5% |
| N3. Sharpe acima de 90% dos sorteios, nos dois | **não**: acima de 96% e de 55% | **não**: acima de 94% e de 30% | **não**: acima de 24% e de 39% | **não**: acima de 45% e de 54% | **não**: acima de 88% e de 80% | **não**: acima de 91% e de 76% | **não**: acima de 88% e de 74% | **não**: acima de 99% e de 66% |
| N4. A mistura melhora o Sharpe e a queda do índice, nos dois | **não**: 0,36 contra 0,46 e 0,21 contra 0,59 | **não**: 0,37 contra 0,46 e 0,42 contra 0,59 | **não**: 0,48 contra 0,46 e 0,55 contra 0,59 | sim: 0,61 contra 0,46 e 0,62 contra 0,59 | **não**: 0,62 contra 0,52 e 0,55 contra 0,59 | **não**: 0,34 contra 0,52 e 0,71 contra 0,59 | **não**: 0,54 contra 0,46 e 0,46 contra 0,59 | sim: 0,55 contra 0,46 e 0,68 contra 0,59 |
| N5. A mistura ganha do índice em 80% das reamostragens de 2020-2026 | **não**: 6% | **não**: 24% | **não**: 42% | **não**: 54% | **não**: 43% | **não**: 65% | **não**: 33% | **não**: 64% |
| N6. Sozinha, Sharpe acima do índice, nos dois | **não**: 0,01 contra 0,46 e -0,36 contra 0,59 | **não**: 0,07 contra 0,46 e -0,01 contra 0,59 | **não**: 0,21 contra 0,46 e 0,17 contra 0,59 | **não**: 0,57 contra 0,46 e 0,46 contra 0,59 | **não**: 0,26 contra 0,52 e 0,09 contra 0,59 | **não**: -0,02 contra 0,52 e 0,51 contra 0,59 | **não**: 0,24 contra 0,46 e -0,02 contra 0,59 | **não**: 0,44 contra 0,46 e 0,54 contra 0,59 |
| **Veredicto** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** | **NÃO PASSA** |

- **FX_LS, FX_LF, IDX_LS, OUT_LS, OUT_LF, ALL_LS: NÃO PASSA.** Falham todos os critérios (N1 a N6).
- **IDX_LF e ALL_LF: NÃO PASSA.** Valem N1, N2 e N4; falham N3, N5 e N6.
- **N3 em detalhe.** O critério pede ficar acima de 90% dos sorteios nos dois períodos. Nenhuma candidata conseguiu no segundo período.

| | Sharpe, P1 | Sorteios P1: mediana / 90% | Sharpe, P2 | Sorteios P2: mediana / 90% |
|---|---|---|---|---|
| FX_LS | 0,01 | -0,43 / -0,14 | -0,36 | -0,40 / 0,03 |
| FX_LF | 0,07 | -0,15 / 0,00 | -0,01 | 0,11 / 0,33 |
| IDX_LS | 0,21 | 0,33 / 0,51 | 0,17 | 0,25 / 0,57 |
| IDX_LF | 0,57 | 0,58 / 0,65 | 0,46 | 0,45 / 0,59 |
| OUT_LS | 0,26 | -0,07 / 0,28 | 0,09 | -0,29 / 0,21 |
| OUT_LF | -0,02 | -0,25 / -0,03 | 0,51 | 0,36 / 0,64 |
| ALL_LS | 0,24 | -0,03 / 0,25 | -0,02 | -0,20 / 0,25 |
| ALL_LF | 0,44 | 0,28 / 0,39 | 0,54 | 0,49 / 0,66 |

  - O IDX_LF fica no meio dos seus sorteios (0,57 contra mediana de 0,58; 0,46 contra 0,45). Ou seja: estar comprado em índices uma parte do tempo rendeu o mesmo, qualquer que fosse o momento escolhido. O ganho veio dos índices, não da média de 200 dias.
  - Nas moedas, os sorteios perdem dinheiro (os custos comem o resultado). Ficar acima de um sorteio que perde, como FX_LS no primeiro período, não é ganhar.
- **N4 e N5 em detalhe** (a mistura contra o índice sozinho):

| | Sharpe da mistura / índice, P1 | Queda da mistura / índice, P1 | Sharpe, P2 | Queda, P2 | N5 em P1 | Correlação com o índice (P1, P2) |
|---|---|---|---|---|---|---|
| FX_LS | 0,36 / 0,46 | -21,7% / -56,9% | 0,21 / 0,59 | -20,2% / -33,9% | 30% | -0,16, 0,01 |
| FX_LF | 0,37 / 0,46 | -37,6% / -56,9% | 0,42 / 0,59 | -21,7% / -33,9% | 27% | 0,07, 0,01 |
| IDX_LS | 0,48 / 0,46 | -23,9% / -56,9% | 0,55 / 0,59 | -20,3% / -33,9% | 52% | -0,00, 0,02 |
| IDX_LF | 0,61 / 0,46 | -41,2% / -56,9% | 0,62 / 0,59 | -28,3% / -33,9% | 83% | 0,46, 0,49 |
| OUT_LS | 0,62 / 0,52 | -19,4% / -52,4% | 0,55 / 0,59 | -27,6% / -33,9% | 60% | -0,19, -0,19 |
| OUT_LF | 0,34 / 0,52 | -37,7% / -52,4% | 0,71 / 0,59 | -25,6% / -33,9% | 16% | 0,14, 0,21 |
| ALL_LS | 0,54 / 0,46 | -20,4% / -56,9% | 0,46 / 0,59 | -23,2% / -33,9% | 60% | -0,13, -0,08 |
| ALL_LF | 0,55 / 0,46 | -43,6% / -56,9% | 0,68 / 0,59 | -27,3% / -33,9% | 67% | 0,38, 0,42 |

  - Misturar qualquer candidata ao índice diminuiu a queda máxima, porque metade do capital sai do índice. Mas só IDX_LF e ALL_LF melhoraram o Sharpe nos dois períodos, e por pouco no segundo (0,62 e 0,68 contra 0,59).
  - Nas reamostragens de 2020-2026 (5.000 sorteios de blocos de dias), a mistura ganhou do índice em 54% e 64% das vezes, longe dos 80% pedidos e abaixo até dos 70% que contariam como indício.
- **N6.** Sozinha, só o IDX_LF teve Sharpe maior que o do índice, e só no primeiro período (0,57 contra 0,46).
- **Oito candidatas** aumentam a chance de uma passar por sorte. Aqui nenhuma passou, então não há o que replicar.

## 4. Vender ajudou ou atrapalhou?

"Lado comprado" e "lado vendido" são a parte do retorno ao ano que veio de cada lado na versão compra e venda, já com custos, na escala das tabelas.

| Aba | Período | Sharpe compra e venda | Sharpe só compra | Lado comprado | Lado vendido | Exposição comprada / vendida |
|---|---|---|---|---|---|---|
| FX | P1 | 0,01 | 0,07 | +0,5% | -0,4% | 115% / 106% |
| FX | P2 | -0,36 | -0,01 | -0,0% | -3,4% | 138% / 115% |
| IDX | P1 | 0,21 | 0,57 | +5,3% | -3,1% | 83% / 23% |
| IDX | P2 | 0,17 | 0,46 | +4,2% | -2,5% | 79% / 22% |
| OUT | P1 | 0,26 | -0,02 | -0,1% | +2,8% | 27% / 33% |
| OUT | P2 | 0,09 | 0,51 | +4,0% | -3,1% | 29% / 18% |
| ALL | P1 | 0,24 | 0,44 | +3,6% | -1,1% | 117% / 75% |
| ALL | P2 | -0,02 | 0,54 | +4,1% | -4,3% | 115% / 69% |

- **Moedas: atrapalhou.** O Sharpe com venda foi menor nos dois períodos. O lado vendido perdeu 0,4% e 3,4% ao ano.
- **Índices: atrapalhou.** O lado vendido perdeu 3,1% e 2,5% ao ano e levou mais da metade do ganho do lado comprado. É o mesmo que a pesquisa anterior achou para o S&P 500, agora nos dez índices.
- **Energia, metais e cripto: misto.** Em 2008-2019 vender ajudou (+2,8% ao ano), quase tudo por vender gás natural, que caiu por anos. Em 2020-2026 vender perdeu 3,1% ao ano.
- **As três abas juntas: atrapalhou** nos dois períodos (-1,1% e -4,3% ao ano).

## 5. Quais mercados carregaram cada aba

Contribuição ao retorno da aba, em pontos ao ano e sem a escala das tabelas (por isso os números são pequenos). As duas últimas colunas mostram cada mercado operado sozinho. O traço marca mercado sem histórico no período.

| Aba | Mercado | Na aba, compra e venda (P1, P2) | Na aba, só compra (P1, P2) | Só o lado vendido (P1, P2) | Sozinho, Sharpe compra e venda (P1, P2) | Sozinho, Sharpe só compra (P1, P2) |
|---|---|---|---|---|---|---|
| FX | EURUSD | +0,25%, +0,00% | +0,03%, -0,17% | +0,21%, +0,16% | 0,31, -0,02 | 0,07, -0,28 |
| FX | GBPUSD | +0,15%, -0,23% | -0,03%, -0,21% | +0,16%, -0,05% | 0,16, -0,30 | -0,04, -0,33 |
| FX | USDJPY | -0,08%, +0,07% | +0,12%, +0,45% | -0,21%, -0,38% | -0,07, 0,06 | 0,20, 0,59 |
| FX | AUDUSD | +0,26%, +0,01% | +0,08%, -0,10% | +0,17%, +0,11% | 0,32, -0,04 | 0,17, -0,22 |
| FX | USDCAD | -0,13%, -0,42% | -0,03%, +0,04% | -0,11%, -0,43% | -0,16, -0,47 | -0,03, 0,01 |
| FX | USDCHF | -0,38%, -0,27% | -0,21%, -0,09% | -0,18%, -0,19% | -0,40, -0,31 | -0,28, -0,14 |
| FX | NZDUSD | -0,16%, -0,46% | -0,04%, -0,44% | -0,13%, -0,02% | -0,19, -0,53 | -0,04, -0,79 |
| FX | EURJPY | +0,07%, +0,06% | +0,12%, +0,30% | -0,05%, -0,25% | 0,06, 0,13 | 0,15, 0,47 |
| FX | GBPJPY | +0,12%, +0,03% | +0,17%, +0,41% | -0,05%, -0,36% | 0,09, 0,08 | 0,20, 0,55 |
| FX | EURGBP | -0,21%, -0,33% | -0,10%, -0,26% | -0,11%, -0,07% | -0,20, -0,43 | -0,11, -0,48 |
| FX | AUDJPY | +0,05%, +0,27% | +0,19%, +0,37% | -0,14%, -0,12% | 0,02, 0,27 | 0,23, 0,53 |
| FX | EURCHF | +0,12%, -0,55% | -0,07%, -0,33% | +0,19%, -0,22% | 0,13, -0,69 | -0,15, -0,75 |
| IDX | US500 | +0,30%, +0,39% | +0,45%, +0,50% | -0,15%, -0,10% | 0,28, 0,34 | 0,48, 0,53 |
| IDX | NAS100 | +0,40%, +0,64% | +0,56%, +0,68% | -0,20%, -0,03% | 0,32, 0,56 | 0,56, 0,67 |
| IDX | US30 | +0,20%, +0,03% | +0,48%, +0,21% | -0,27%, -0,19% | 0,17, -0,00 | 0,47, 0,22 |
| IDX | GER40 | +0,44%, +0,33% | +0,47%, +0,37% | -0,03%, -0,06% | 0,38, 0,25 | 0,51, 0,36 |
| IDX | UK100 | -0,43%, -0,36% | -0,00%, +0,07% | -0,42%, -0,42% | -0,39, -0,31 | -0,01, 0,07 |
| IDX | FRA40 | +0,12%, +0,04% | +0,30%, +0,17% | -0,17%, -0,13% | 0,11, 0,05 | 0,32, 0,21 |
| IDX | EU50 | -0,05%, -0,06% | +0,09%, +0,20% | -0,13%, -0,26% | -0,04, -0,05 | 0,16, 0,20 |
| IDX | JPN225 | +0,13%, +0,13% | +0,31%, +0,42% | -0,19%, -0,29% | 0,10, 0,11 | 0,36, 0,43 |
| IDX | HK50 | +0,01%, +0,20% | +0,32%, +0,09% | -0,32%, +0,11% | -0,00, 0,24 | 0,37, 0,12 |
| IDX | AUS200 | +0,30%, -0,22% | +0,40%, +0,01% | -0,08%, -0,23% | 0,29, -0,19 | 0,44, 0,02 |
| OUT | USOIL | -0,11%, -0,04% | -0,55%, +0,18% | +0,44%, -0,22% | 0,02, -0,05 | -0,12, 0,11 |
| OUT | UKOIL | -0,15%, +0,02% | -0,35%, +0,30% | +0,20%, -0,27% | -0,07, 0,04 | -0,33, 0,26 |
| OUT | NGAS | +0,72%, +0,01% | -0,46%, +0,02% | +1,18%, -0,01% | 0,21, -0,02 | -0,31, -0,01 |
| OUT | XAGUSD | +0,25%, +0,26% | +0,41%, +0,48% | -0,15%, -0,20% | -0,03, 0,20 | 0,10, 0,39 |
| OUT | COPPER | -0,31%, -0,18% | -0,27%, +0,15% | -0,02%, -0,34% | -0,26, -0,15 | -0,36, 0,09 |
| OUT | BTCUSD | +1,24%, +0,53% | +1,17%, +0,76% | +0,04%, -0,24% | 1,72, 0,34 | 1,85, 0,58 |
| OUT | ETHUSD | -0,07%, -0,12% | -0,04%, +0,48% | -0,04%, -0,58% | -0,64, -0,07 | -0,46, 0,39 |

- **Moedas:** não há um mercado que carregue. No segundo período, o que deu certo foi estar comprado nos pares contra o iene (USDJPY, EURJPY, GBPJPY, AUDJPY); o resto perdeu. Vender perdeu em quase todos os pares.
- **Índices:** o ganho veio do lado comprado de quase todos, com NAS100, US500 e GER40 à frente. O lado vendido perdeu em todos os índices no primeiro período e em nove de dez no segundo. O UK100 foi o pior nos dois.
- **Energia, metais e cripto:** o bitcoin é a maior parcela nos dois períodos, e ele só entra em setembro de 2015. No primeiro período, a outra parcela grande é a venda de gás natural. Tirando esses dois, sobra pouco.

## 6. Como as candidatas operam

| | Operações por ano (P1, P2) | Exposição média, sem escala | Fator de escala | Custo de operar ao ano | Acréscimos pagos ao ano | Juros e dividendos recebidos ao ano |
|---|---|---|---|---|---|---|
| FX_LS | 129, 145 | 1,17, 1,33 | 1,89 | 0,40%, 0,53% | 2,21%, 2,53% | +0,55%, +0,61% |
| FX_LF | 114, 135 | 0,60, 0,73 | 2,96 | 0,31%, 0,41% | 1,79%, 2,16% | +1,84%, +1,96% |
| IDX_LS | 116, 118 | 0,69, 0,65 | 1,55 | 0,44%, 0,41% | 0,53%, 0,50% | +0,42%, -0,24% |
| IDX_LF | 102, 103 | 0,53, 0,51 | 1,76 | 0,26%, 0,24% | 0,47%, 0,45% | +0,81%, -0,10% |
| OUT_LS | 64, 106 | 0,35, 0,27 | 1,70 | 0,64%, 0,60% | 1,40%, 1,72% | -0,05%, -0,14% |
| OUT_LF | 51, 90 | 0,16, 0,17 | 2,50 | 0,46%, 0,44% | 1,06%, 1,85% | +0,06%, -0,70% |
| ALL_LS | 106, 123 | 0,79, 0,75 | 2,45 | 0,69%, 0,73% | 1,91%, 2,18% | +0,45%, +0,07% |
| ALL_LF | 93, 109 | 0,48, 0,47 | 3,12 | 0,44%, 0,47% | 1,39%, 1,80% | +1,22%, +0,34% |
| BH_FX | 34, 33 | 1,15, 1,32 | 2,08 | 0,02%, 0,02% | 2,39%, 2,75% | +1,97%, +2,04% |
| BH_IDX | 40, 43 | 0,69, 0,65 | 1,29 | 0,03%, 0,03% | 0,44%, 0,42% | +0,85%, +0,07% |
| BH_OUT | 23, 48 | 0,35, 0,27 | 1,51 | 0,04%, 0,05% | 1,30%, 1,79% | +0,11%, -0,72% |
| BH_ALL | 33, 41 | 0,78, 0,75 | 2,15 | 0,04%, 0,05% | 1,68%, 2,03% | +1,27%, +0,40% |

- "Acréscimos" são o que a corretora cobra por noite (o acréscimo sobre os juros, e o financiamento da cripto). Nas moedas eles custam uns 2% ao ano na escala das tabelas, mais do que a regra ganha.
- São cerca de 100 a 150 operações por ano na aba inteira, contando os ajustes de tamanho.

**Visão por mês** (na escala das tabelas)

| | Mês mediano (P1, P2) | Pior mês (P1, P2) | Meses de +10% ou mais (P1, P2) | Volatilidade ao ano (P1, P2) |
|---|---|---|---|---|
| FX_LS | -0,15%, -0,67% | -7,4%, -5,8% | 1, 0 | 10,0%, 9,3% |
| FX_LF | -0,11%, -0,27% | -9,1%, -6,6% | 1, 0 | 10,0%, 10,0% |
| IDX_LS | +0,23%, +0,37% | -7,5%, -7,3% | 0, 1 | 10,0%, 9,8% |
| IDX_LF | +0,36%, +0,27% | -8,2%, -9,3% | 0, 0 | 10,0%, 10,0% |
| OUT_LS | -0,05%, -0,11% | -8,8%, -6,8% | 1, 0 | 10,0%, 9,2% |
| OUT_LF | +0,00%, +0,38% | -10,8%, -9,1% | 0, 0 | 10,0%, 11,1% |
| ALL_LS | -0,02%, -0,52% | -7,1%, -5,8% | 1, 1 | 10,0%, 8,8% |
| ALL_LF | +0,07%, +0,42% | -8,5%, -6,9% | 0, 1 | 10,0%, 9,4% |
| BH_ALL | +0,67%, +1,02% | -10,0%, -12,4% | 0, 0 | 10,0%, 9,5% |
| IDX_FUT | +1,08%, +1,70% | -16,7%, -12,6% | 2, 3 | 18,7%, 20,4% |

## 7. O que cabe numa conta de US$ 1.000, 5.000 e 10.000

Com os lotes mínimos da corretora, cada posição é arredondada para baixo. A tabela usa os tamanhos na escala das tabelas (10% de volatilidade). "Posições que cabem" é a parte das posições pedidas pela regra em que cabe pelo menos um lote mínimo.

| | Período | Posições que cabem: US$ 1.000 / 5.000 / 10.000 | Retorno ao ano | Sharpe | Queda máxima |
|---|---|---|---|---|---|
| FX_LS | P1 | 0% / 40% / 88% | +0,0% / +0,3% / -0,2% | — / 0,09 / 0,02 | 0,0% / -16,8% / -23,9% |
| FX_LS | P2 | 0% / 54% / 98% | +0,0% / -2,3% / -3,1% | — / -0,35 / -0,35 | 0,0% / -24,0% / -30,2% |
| FX_LF | P1 | 0% / 82% / 99% | +0,0% / +0,4% / +0,1% | — / 0,08 / 0,06 | 0,0% / -24,5% / -26,4% |
| FX_LF | P2 | 0% / 94% / 100% | +0,0% / +0,3% / -0,3% | — / 0,07 / 0,02 | 0,0% / -14,2% / -17,4% |
| IDX_LS | P1 | 4% / 63% / 91% | +0,5% / +1,3% / +1,8% | 0,36 / 0,23 / 0,25 | -6,1% / -16,8% / -22,6% |
| IDX_LS | P2 | 0% / 38% / 66% | +0,0% / +1,0% / +0,7% | — / 0,24 / 0,14 | 0,0% / -7,4% / -12,3% |
| IDX_LF | P1 | 8% / 77% / 98% | +0,6% / +3,9% / +5,1% | 0,31 / 0,51 / 0,56 | -5,8% / -18,1% / -18,7% |
| IDX_LF | P2 | 0% / 48% / 67% | +0,0% / +1,8% / +2,0% | — / 0,36 / 0,32 | 0,0% / -9,2% / -11,3% |
| OUT_LS | P1 | 6% / 34% / 64% | +1,6% / +2,5% / +1,7% | 0,81 / 0,43 / 0,26 | -5,5% / -18,4% / -27,4% |
| OUT_LS | P2 | 12% / 19% / 48% | +0,1% / +0,8% / +0,8% | 0,04 / 0,23 / 0,17 | -7,8% / -10,5% / -26,0% |
| OUT_LF | P1 | 10% / 70% / 78% | +2,5% / +2,5% / +1,3% | 0,99 / 0,37 / 0,19 | -4,3% / -22,6% / -29,3% |
| OUT_LF | P2 | 15% / 35% / 63% | +1,5% / +3,8% / +5,2% | 0,56 / 0,66 / 0,65 | -5,2% / -16,5% / -15,9% |
| ALL_LS | P1 | 1% / 17% / 55% | +0,5% / +1,9% / +2,1% | 0,55 / 0,58 / 0,36 | -2,4% / -6,9% / -12,2% |
| ALL_LS | P2 | 1% / 5% / 39% | -0,1% / +0,3% / -0,1% | -0,08 / 0,21 / -0,00 | -2,2% / -3,3% / -14,9% |
| ALL_LF | P1 | 3% / 43% / 83% | +1,0% / +4,0% / +4,2% | 0,84 / 0,68 / 0,53 | -1,9% / -11,6% / -17,9% |
| ALL_LF | P2 | 2% / 12% / 56% | +0,7% / +1,4% / +1,6% | 0,77 / 0,56 / 0,32 | -1,4% / -5,0% / -12,9% |

- **Com US$ 1.000 quase nada cabe.** Um lote mínimo de moeda vale uns US$ 1.000 e a regra pede uns US$ 200 a 300 por par: nenhuma posição de moeda cabe. Nos índices cabem de 0% a 8% das posições. O que sobra são umas poucas posições de cripto e de índices pequenos, e o resultado dessas linhas é o de dois ou três mercados, não o da regra.
- **Com US$ 5.000** cabe perto da metade das posições de moedas e índices; com **US$ 10.000**, a maior parte. Nas três abas juntas cada mercado recebe um terço do tamanho, e mesmo com US$ 10.000 só cabem de 39% a 83%.
- No tamanho original do plano (sem a escala) cabe ainda menos: com US$ 10.000, de 4% a 16% das posições das três abas juntas. Esses números estão em `resultados/tl.json`.
- Valor de um lote mínimo no fim dos dados, em dólares: moedas de 550 a 1.300; US500 730, NAS100 2.670, US30 5.080, GER40 2.790, JPN225 370, HK50 290; petróleo 830 e 950; gás 3.490; prata 2.160; cobre 13.790; bitcoin 600; ethereum 17.

## 8. Variantes, só para informação

Estas variantes não entram em nenhum veredicto. A tabela mostra o Sharpe no primeiro e no segundo período, custo base.

| | Plano | Média de 100 | Média de 300 | Retorno de 252 pregões | Sem atraso | Moedas sem diferença de juros | Índice à vista | Cripto mais cara |
|---|---|---|---|---|---|---|---|---|
| FX_LS | 0,01, -0,36 | 0,03, -0,51 | 0,02, -0,31 | -0,10, -0,09 | 0,05, -0,39 | -0,05, -0,42 |  |  |
| FX_LF | 0,07, -0,01 | 0,09, -0,12 | 0,08, 0,04 | -0,02, 0,19 | 0,12, -0,04 | -0,10, -0,20 |  |  |
| IDX_LS | 0,21, 0,17 | -0,08, -0,21 | 0,23, 0,09 | 0,40, 0,24 | 0,21, 0,23 |  | -0,12, -0,15 |  |
| IDX_LF | 0,57, 0,46 | 0,45, 0,26 | 0,56, 0,38 | 0,64, 0,44 | 0,58, 0,51 |  | 0,29, 0,19 |  |
| OUT_LS | 0,26, 0,09 | 0,44, 0,05 | 0,37, 0,21 | 0,52, 0,44 | 0,38, 0,29 |  |  | 0,23, -0,03 |
| OUT_LF | -0,02, 0,51 | 0,09, 0,49 | -0,00, 0,58 | 0,18, 0,71 | 0,08, 0,64 |  |  | -0,05, 0,41 |
| ALL_LS | 0,24, -0,02 | 0,14, -0,33 | 0,32, 0,02 | 0,41, 0,32 | 0,29, 0,10 | 0,20, -0,05 | 0,04, -0,21 | 0,23, -0,08 |
| ALL_LF | 0,44, 0,54 | 0,39, 0,37 | 0,45, 0,54 | 0,51, 0,68 | 0,48, 0,62 | 0,36, 0,47 | 0,25, 0,37 | 0,43, 0,49 |

- **Outra medida de tendência.** A média de 100 dias foi pior quase sempre. A de 300 foi parecida. O sinal do retorno de 252 pregões foi melhor em várias linhas, mas é uma de três variantes olhadas depois do resultado: não vale como achado, e mesmo ela não faria as moedas passarem.
- **Sem o atraso de um pregão** o resultado muda pouco. A regra não depende de executar no mesmo fechamento.
- **Moedas sem a diferença de juros:** piora um pouco. Os juros ajudam a regra, não explicam a falha.
- **Índice como CFD à vista** (comprado paga os juros mais 3,7% ao ano): o Sharpe do IDX_LF cai de 0,57 e 0,46 para 0,29 e 0,19. A regra só faz sentido no CFD de futuro.
- **Cripto mais cara** (30% e 15% ao ano): o OUT_LF do segundo período cai de 0,51 para 0,41.

## 9. O que o robô precisaria para operar uma aba, se alguma tivesse passado

Nenhuma passou, então a lista fica só como registro. Nenhum código foi mudado.
- Operar os símbolos de CFD de futuro dos índices, não os à vista.
- Calcular a média de 200 fechamentos e a volatilidade de 60 dias de cada mercado, uma vez por dia.
- Dimensionar cada posição pelo risco do mercado e dividir entre os mercados da aba, com a faixa de 25% antes de ajustar.
- Abrir posições vendidas, se a versão fosse a de compra e venda.
- Uma conta de pelo menos uns US$ 10.000, pelos lotes mínimos.
- Medir na corretora o custo por noite de cada símbolo, dos dois lados, antes de qualquer decisão.
- Uma réplica independente do resultado.

## 10. Ressalvas

- **Os custos são hipóteses.** Só dois foram medidos (o S&P 500 à vista cobra uns 7,7% ao ano do comprado; o futuro do S&P 500 não cobra por noite). O financiamento de cripto varia muito entre corretoras.
- **Os fundos fazem o papel dos CFDs de matéria-prima.** Petróleo, gás, prata e cobre usam fundos negociados em bolsa (USO, BNO, UNG, SLV, CPER). O CFD da corretora pode se comportar de outro jeito.
- **Dividendos e juros são aproximações.** Os dividendos são um número fixo por índice. Os juros são uma tabela digitada (ver abaixo).
- **Fechamentos diários, um pregão de atraso, sem derrapagem** na execução.
- **A lista de moedas repete as mesmas poucas moedas** (quatro pares têm o iene, cinco têm o euro). São menos apostas independentes do que 12.
- **A cripto tem história curta:** bitcoin desde 2015 na regra, ethereum desde o fim de 2018.
- **Oito candidatas** e várias variantes: qualquer número isolado que pareça bom pode ser sorte.

## 11. Dados, e como li o plano onde ele deixava dúvida

**Dados**
- Yahoo diário de 2002 a 27/11/2026, baixado em 02/12/2026. Primeira data, última data, dias sem fechamento e correções de cada série estão em `resultados/cobertura_tl.json`.
- **O stooq recusou o download** (devolveu uma página de verificação de navegador em vez de dados). Por isso:
  - **Não há segunda fonte para as moedas.** A regra de limpeza do plano foi aplicada só com o Yahoo: 29 fechamentos trocados pelo anterior (AUDJPY 9, EURUSD 5, USDJPY 4, AUDUSD 3, GBPJPY 3 e um em cada um de USDCAD, USDCHF, NZDUSD, EURGBP e EURCHF; nenhum em GBPUSD e EURJPY). Quase todos são de 2008. Alguns são erros claros do Yahoo; outros, de setembro a novembro de 2008, podem ser movimentos reais que a segunda fonte teria confirmado. O salto do franco suíço de janeiro de 2015 ficou nos dados.
  - **Os juros são uma tabela digitada** em `scripts/taxas.py`, a partir das decisões publicadas pelos bancos centrais, escrita de memória. O ano de 2026 é a parte menos segura: o último valor conhecido foi mantido até o fim.
- **Juros de cada moeda** (% ao ano):

| | USD | EUR | GBP | JPY | AUD | CAD | CHF | NZD |
|---|---|---|---|---|---|---|---|---|
| Junho de 2007 | 5,25 | 4,00 | 5,50 | 0,50 | 6,25 | 4,25 | 2,50 | 8,00 |
| Junho de 2012 | 0,125 | 0,25 | 0,50 | 0,05 | 3,50 | 1,00 | 0,00 | 2,50 |
| Junho de 2019 | 2,375 | -0,40 | 0,75 | -0,10 | 1,25 | 1,75 | -0,75 | 1,50 |
| Junho de 2023 | 5,125 | 3,50 | 5,00 | -0,10 | 4,10 | 4,75 | 1,75 | 5,50 |
| Novembro de 2026 | 3,625 | 2,00 | 3,75 | 0,75 | 3,85 | 2,25 | 0,00 | 2,25 |

- **Conferência do dólar** contra a taxa de três meses do Tesouro americano no Yahoo (`^IRX`), média do mês: 4,59 em junho de 2007 (tabela 5,25), 0,08 em junho de 2012 (0,125), 2,16 em junho de 2019 (2,375), 5,13 em junho de 2023 (5,125) e 4,10 em novembro de 2026 (3,625). A diferença média no período todo é de 0,15 ponto. No fim de 2026 a taxa do Tesouro subiu meio ponto e a tabela não acompanha: o juro do dólar pode estar meio ponto baixo nos últimos meses, o que pesa muito pouco no resultado.
- **Dois fechamentos do fundo de cobre** (04/12/2014 e 02/02/2015) aparecem no Yahoo uns 30% abaixo dos dias vizinhos, enquanto o futuro do cobre quase não se mexeu. Foram trocados pelo fechamento anterior. Isso está fora da regra de limpeza do plano, que só fala das moedas.
- As datas das moedas no Yahoo vêm no horário de Londres; foram convertidas antes de montar o calendário, senão as barras do verão cairiam um dia antes.

**Leituras do plano**
- **Início.** A primeira decisão de uma aba é a do fechamento do seu primeiro pregão no período. Ela é executada no fechamento seguinte e só rende a partir do terceiro pregão.
- **Feriados.** Num dia útil sem fechamento próprio, o mercado mantém o último preço, como diz o plano, e não opera: a ordem espera o próximo fechamento dele. Assim nenhuma decisão é executada ao mesmo preço em que foi tomada.
- **Média e volatilidade** são calculadas na série já posta no calendário de dias úteis. "Pronto" conta 260 fechamentos próprios.
- **Retorno ao ano** usa os anos de calendário da janela. **Sharpe e volatilidade** usam raiz de 252, como o plano escreve para a volatilidade.
- **Custo de operar.** Sai do retorno do dia, sobre o tamanho negociado. Os pesos derivam pelo retorno do dia antes do custo.
- **As três abas juntas.** É a média diária dos retornos das abas já iniciadas. No primeiro período, moedas e índices dividem meio a meio até a aba OUT começar, em abril de 2008.
- **Sorteio.** A série de sinais de cada mercado vai do seu primeiro pregão pronto (ou de 02/01/2004, se já estava pronto) até o fim. O tamanho das posições não é deslocado, só o lado.
- **Aba OUT no primeiro período.** Todos os números dela, os da mistura e os do índice ao lado, são de 29/04/2008 em diante. A escala e a proporção da mistura também.
- **Mistura e N6.** A mistura é calculada nos pregões do índice. O N6 compara o Sharpe da candidata no seu próprio calendário; calculado nos pregões do índice, a resposta é a mesma para as oito.
- **Lado de cada custo.** O custo de uma operação entra no lado da posição que fica depois dela.
- **Conta pequena.** Uma conta por candidata, começando com o valor cheio em cada período. A posição é um número inteiro de lotes; o HK50 foi convertido a 7,8 dólares de Hong Kong por dólar; os preços dos lotes de matéria-prima são os futuros do Yahoo.
- **Variante da média de 300:** o mercado fica pronto com 300 fechamentos em vez de 260.

## Arquivos

- `plano.json`, `PLANO.md`: o plano, sem mudança.
- `dados/taxas.csv`: os juros de cada moeda, mês a mês.
- `scripts/dl_tl.py`, `scripts/taxas.py`, `scripts/dados_tl.py`: download, tabela de juros, limpeza e calendário.
- `scripts/tl_sim.py`, `scripts/test_tl.py`: o simulador e seus 15 testes em caminhos feitos à mão. Todos passam.
- `scripts/s_tl.py`: as rodadas. `scripts/tabelas_md.py`: monta as tabelas deste relatório.
- `resultados/tl.json`: tudo, com os critérios e os veredictos. `tabela_tl.csv`: uma linha por candidata, período e custo. `mercados_tl.csv`: cada mercado. `curvas_tl.csv`: capital diário no custo base, na escala das tabelas. `nulo_tl.csv`: o Sharpe de cada sorteio. `cobertura_tl.json`: a cobertura dos dados.
- Trabalho em `/tmp/tendencia_lista` (não vai para o repositório).
