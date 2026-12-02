# Teste com venda a descoberto

Escrito em 02/12/2026, antes de calcular qualquer resultado com venda. O plano completo está em `plano_ls.json`. É só um teste: nada no robô muda.

**Pergunta.** Ganhar também na queda dá uma estratégia que bate segurar o índice nos dois períodos, depois dos custos? Há duas formas de ganhar na queda: vender a descoberto as ações mais fracas, ou vender o índice quando ele está em queda.

## As quatro candidatas

1. **LS_MOM, momentum comprado e vendido.** Compra até 5 das 20 ações que mais subiram nos últimos 12 meses e vende até 5 das 20 que mais caíram. Cada posição tem 8% do capital e stop de 20%. Fica na posição enquanto a ação continuar na sua lista.
2. **LS_ML, robô atual comprado e vendido.** O robô de hoje, com o ranking do modelo, mais o lado vendido espelhado: vende as piores do ranking, com prazo de 10 dias.
3. **IDX_LS, índice nos dois sentidos.** Fica comprado no S&P 500 quando ele está acima da média de 200 dias e vendido quando está abaixo.
4. **HEDGE_MOM, momentum com proteção.** O robô de momentum só comprado, mais uma venda do índice do mesmo tamanho sempre que o S&P 500 cai abaixo da média de 200 dias.

## Nada é ajustado

As regras vêm das escolhas anteriores: o tamanho do robô, as saídas escolhidas na pesquisa e a regra clássica dos 200 dias. Por isso os dois períodos servem de conferência, e cada candidata precisa passar nos dois.

**Períodos.**
- **Primeiro:** 2005 a 2019 para momentum e índice, com a crise de 2008. O ranking do modelo só existe de 2016 a 2019.
- **Segundo:** 2020 a 2026.

## Critérios

Todos precisam valer:
1. Sharpe maior que o de segurar o índice, nos dois períodos.
2. Retorno acima de zero com custos altos, nos dois períodos.
3. Em 2020-2026, ganhar do índice em pelo menos 90% de 5.000 reamostragens dos dias.
4. Queda máxima menor que a do índice, nos dois períodos.
5. Para as duas de ações: ficar acima de 90% de 100 rankings sorteados com as mesmas regras.
6. Para as de ações: continuar melhor que o índice só com as ações que a corretora oferece.

Se alguma passar, ela ainda precisa de uma réplica independente antes de ser apresentada como resultado.

## Custos

São hipóteses; nada foi medido na corretora.
- **Ações:** 0,15% na ida e volta.
  - Comprado paga a taxa livre de risco mais 3% ao ano.
  - Vendido recebe a taxa livre de risco menos 3% ao ano e paga 0,5% ao ano de aluguel da ação.
- **Índice (CFD de futuro):** 0,05% na ida e volta e 0,5% ao ano de acréscimo.
- **Estresse:** custos bem mais altos nos dois casos.

## O que vem no relatório

- Os números de cada candidata e das referências nos dois períodos.
- A visão por mês: quantos meses fecharam no positivo, o mês típico e o pior mês.
