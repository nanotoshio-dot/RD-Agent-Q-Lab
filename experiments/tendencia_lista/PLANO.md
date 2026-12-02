# Teste de tendência com compra e venda na lista do robô

Escrito em 02/12/2026, antes de calcular qualquer resultado. O plano completo está em `plano.json`. É só um teste: nada no robô muda.

**Pergunta.** Nas listas do próprio robô, uma regra lenta de tendência, que compra e vende, dá um resultado que vale a pena ligar, depois dos custos, nos dois períodos? O lado vendido ajuda ou atrapalha?

## Os mercados

São as três abas do robô, sem o ouro:
- **Moedas:** os 12 pares da lista.
- **Índices:** os 10 índices da lista.
- **Energia, metais e cripto:** petróleo WTI e Brent, gás natural, prata, cobre, bitcoin e ethereum.

As ações ficam de fora, porque o lado vendido delas já foi testado em `experiments/godmode_ls`.

## A regra

É a mesma média de 200 dias do filtro do índice, aplicada a cada mercado:
- acima da média, comprado;
- abaixo da média, vendido (versão compra e venda) ou fora (versão só compra).

Cada mercado recebe um tamanho que dá o mesmo risco a todos. A decisão de um fechamento só é executada no fechamento seguinte.

## Nada é ajustado

A média, o tamanho e os custos estão fixados no plano. Por isso os dois períodos servem de conferência, e cada candidata precisa passar nos dois:
- **Primeiro:** 2005 a 2019.
- **Segundo:** 2020 a 2026.

## As oito candidatas

Cada aba nas duas versões (compra e venda, só compra), mais as três abas juntas nas duas versões.

## Critérios

Para passar como complemento do índice, todos precisam valer:
1. Retorno acima de zero e Sharpe de pelo menos 0,30, nos dois períodos.
2. Retorno acima de zero também com custos altos, nos dois períodos.
3. Ficar acima de 90% de 200 sorteios em que o sinal de cada mercado é deslocado no tempo.
4. Juntar a candidata ao índice melhora o Sharpe e diminui a queda máxima, nos dois períodos.
5. Em 2020-2026, a mistura ganha do índice sozinho em pelo menos 80% de 5.000 reamostragens dos dias.

Para passar sozinha, o Sharpe dela também precisa ser maior que o de segurar o índice, nos dois períodos.

Para cada aba, o relatório diz se vender ajudou ou atrapalhou.

Se alguma passar, ela ainda precisa de uma réplica independente e dos custos reais da corretora antes de qualquer mudança no robô.

## Custos

São hipóteses. Só dois números foram medidos na corretora, numa conta demo: o S&P 500 à vista cobra uns 7,7% ao ano de quem está comprado, e o futuro do S&P 500 não cobra por noite.
- **Moedas:** 0,02% na ida e volta, a diferença de juros dos dois países e 1% ao ano de acréscimo.
- **Índices:** 0,05% na ida e volta e 0,5% ao ano de acréscimo, como um CFD de futuro.
- **Petróleo, gás, prata e cobre:** 0,10% na ida e volta e 2% ao ano.
- **Cripto:** 0,20% na ida e volta; comprado paga 15% ao ano e vendido paga 5%.
- **Estresse:** custos bem mais altos em todos.

## O que vem no relatório

- Os números de cada candidata nos dois períodos e o veredito.
- Quais mercados carregaram o resultado de cada aba.
- A visão por mês.
- O que cabe numa conta de US$ 1.000, US$ 5.000 e US$ 10.000, com os lotes mínimos da corretora.
