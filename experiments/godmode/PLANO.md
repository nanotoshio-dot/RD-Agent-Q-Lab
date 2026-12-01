# Pesquisa da melhor estratégia para o robô dos EUA

Escrito em 01/12/2026, depois de montar os dados e os simuladores e antes de calcular qualquer resultado. No mesmo dia, ainda sem nenhum resultado, o plano passou por duas revisões independentes, uma de estatística e uma de custos, e foi corrigido. O plano completo está em `plano.json`. É só pesquisa: nada no robô muda.

**Pergunta.** Entre um conjunto pequeno de desenhos de robô, fixado antes, qual os dados sustentam melhor? Ele ganha do robô atual, de um ranking sorteado e de simplesmente segurar o índice, depois dos custos?

## O que muda de um desenho para outro

- **Sinal:**
  - o ranking atual (ML);
  - o mesmo ranking feito com 10 modelos somados (ML_ENS);
  - momentum de 12 meses (MOM_12_1).
- **Tamanho:** 5 posições de 8% do capital (o atual) ou 10 de 4%. As duas formas expõem o mesmo capital.
- **Saída:**
  - 10 dias ou saiu da lista (a atual);
  - sem prazo, vende quando sai da lista;
  - sem prazo, com folga: só vende quando cai para fora do dobro da lista.
- **Filtro de mercado:**
  - nenhum (o atual);
  - não comprar quando o S&P 500 está abaixo da média de 200 dias;
  - além de não comprar, vender tudo nesse caso.

Tudo o mais fica como no robô: stop de 20%, lote mínimo de 0,1 ação, conta de US$ 1.000.

Desenhos com mais capital exposto (10 posições de 8%, 20 de 5%) rodam só para informação. Expor mais é uma escolha de risco, não um desenho melhor.

## Dados mais honestos

Os testes anteriores usavam só as ações que estão hoje no S&P 500, o que favorece quem subiu. Agora a lista de cada dia é a do índice naquele dia. O Yahoo não guarda as empresas que saíram da bolsa, então o viés diminui, mas não some.

## Como escolher sem se enganar

1. A escolha usa só os anos até 2019.
2. Cada desenho é rodado 20 vezes, com as notas levemente embaralhadas e com modelos treinados de novo. Vale a média.
3. Cada mudança é julgada pela média de todos os desenhos que a usam, e não pelo melhor caso. Ela só entra se:
   - o Sharpe for pelo menos 0,10 maior;
   - ganhar em pelo menos 70% das comparações;
   - não piorar com custos mais altos.
4. O filtro de mercado é julgado em 2005 a 2019, que inclui a crise de 2008. Ele entra se cortar a queda máxima em pelo menos 20% sem piorar o Sharpe, também fora de 2008.
5. Saem dois finalistas: um com o ranking e um com o momentum. O do ranking pode ser o próprio robô atual.
6. Só depois eles são conferidos em 2020 a 2026.

## Critérios em 2020-2026

Cada finalista é comparado com o robô atual.
1. **Mais retorno por risco:** o Sharpe é pelo menos 0,10 maior.
2. **Queda:** com o mesmo risco do robô atual, a queda máxima não é pior.
3. **Não é sorte do período:** em 5.000 reamostragens dos dias, ganha do robô atual em pelo menos 90%.
4. **Ganha do índice:** o Sharpe é maior que o de segurar o S&P 500 da forma mais barata que a corretora oferece.
5. **Custos altos:** no custo de estresse, o retorno ao ano continua acima de zero.
6. **Ações que existem:** só com as ações que a corretora oferece, continua melhor que o robô atual.
7. **Ganha do sorteio:** fica acima de 90% de 100 rankings sorteados, rodados com as mesmas regras.

**Passa** quem cumprir os critérios 2, 4, 5, 6 e 7 e mais um destes caminhos:
- cumprir o 1 e o 3;
- ter Sharpe quase igual ao do robô atual (até 0,05 menor) e queda máxima pelo menos 20% menor.

Se o critério 3 ficar entre 80% e 90%, o resultado é só indicativo.

Com dois finalistas, a chance de um passar por sorte é cerca do dobro.

## Só para informação

- Quanto vale cada sinal, sem o robô no meio.
- Quanto os números antigos mudam com a lista do índice em cada dia.
- A média de cada opção nos 108 desenhos. A tabela completa de 2020-2026 não é impressa, para não tentar ninguém a escolher por ela.
- Travas, conta de US$ 500 e de US$ 5.000, um dia de atraso no sinal e uma grade de custos.
- Regras simples de tendência no índice e em ETFs.

## Custos

São hipóteses: nada foi medido na corretora ainda.
- **Base:** 0,15% na ida e volta e financiamento da taxa livre de risco mais 3% ao ano. É o melhor caso para um robô que opera logo depois da abertura.
- **Estresse:** 0,40% e taxa livre de risco mais 5,5% ao ano.
- **Severo, só para informação:** 0,80% e taxa livre de risco mais 6,5% ao ano.
