# RD_Multi_v2: robô para MetaTrader 5

Versão 2.0 (`RD_Multi_v2.mq5`). Long-short: por padrão segura o S&P 500; com as entradas ligadas, também abre compras e vendas pela regra escolhida, usando `lado` e `peso` do ranking.

## Estratégia padrão: segurar o S&P 500
Nos testes corrigidos, nenhuma estratégia ganhou de simplesmente segurar o índice. Por isso, o padrão agora é este:
- compra o S&P 500 e segura. O parâmetro é `US500`, e o robô acha o nome da corretora (`SP500`, `SPX500` e outros);
- não usa alavancagem: as posições somadas, o índice e as outras abertas, valem no máximo 100% do patrimônio;
- quando a conta cresce, compra mais um lote, se couber;
- não tem stop e nunca vende por queda;
- só envia ordens no horário da bolsa dos EUA, das 16:35 às 22:45 do servidor, e com spread de até 0,10% do preço;
- as posições do índice têm identificador próprio (7720263), e as regras das ações não mexem nelas;
- o nome do índice também respeita o parâmetro "Nunca opera ativos com estes trechos no nome", então o ouro não entra por aqui.

Numa conta de US$ 1.000, o lote mínimo do índice (0,1) vale uns US$ 740, ou 74% da conta.

**Filtro opcional, desligado no padrão:** o robô só fica comprado quando o fechamento do dia está acima da média de 200 dias, e vende tudo quando fica abaixo. Rende menos, mas cai bem menos.

O retorno ao ano depende do tipo de CFD, porque o custo de segurar é diferente:

| Período | Estratégia | Pelo CFD de futuro | Pelo CFD à vista | Queda máxima |
|---|---|---|---|---|
| 2020 a 2026 | Segurar o S&P 500 | +10,4% | +8,0% | -34% |
| 2020 a 2026 | Com o filtro | +6,5% | +4,1% | -23% |
| 2005 a 2019 | Segurar o S&P 500 | +7,2% | +4,4% | -57% |
| 2005 a 2019 | Com o filtro | +5,2% | +2,8% | -19% |

**O custo do CFD pesa muito.** O padrão do robô (`US500`) acha o CFD à vista, então vale a coluna dele.
- O teste supôs, para o CFD à vista, um financiamento igual ao juro dos EUA mais 3% ao ano. Em dezembro de 2026, o painel de uma conta demo mostrou 7,8% ao ano, perto disso.
- Com esse custo, sobra pouco de um ano comum do índice. Em 2026, até novembro, o S&P 500 rendeu +7,6% com dividendos, e o mesmo teste pelo CFD à vista ficou em +1,5%.
- Um ETF do índice não paga financiamento: de 2020 a 2026, rendeu +14% ao ano. Para segurar com dinheiro de verdade, o ETF sai mais barato que qualquer CFD.

O custo por noite do ativo escolhido aparece no painel. Não há garantia: em 2008, o índice caiu mais de 50%.

**Travas:** a perda do dia e a queda desde o topo impedem compras novas, também as do índice. Elas nunca vendem nada. A venda do filtro acontece mesmo com o robô travado. Com o filtro ligado, a trava da queda desde o topo não impede a recompra do filtro: no teste, ele volta a comprar quando o fechamento passa da média.

## Entradas pela regra (desligadas no padrão)
Com "Abrir posições pela regra de entrada" desligado, o robô não abre posições novas pelas regras. As posições que já estão abertas continuam com stop e saem pelas regras delas. Na regra do ranking, saem depois de 5 dias ou quando a ação sai do ranking naquele lado. O índice compra quando sobra espaço na conta. Para começar na hora, feche as ações à mão.

### Regra Sinais do RD (ranking long-short das ações)
O robô lê o ranking que o Linux grava todo dia às 10:00, em `Common\Files\RD\rd_sinais.csv`. Cada linha traz o `lado` (`compra` ou `venda`) e o `peso` normalizado do sinal; arquivos antigos de 7 colunas, sem essas duas colunas, são lidos como `compra` com peso igual para todos.
- no máximo 20 posições, somando compras e vendas;
- até 10 entradas por dia de cada lado (10 compras e 10 vendas), com `InpVender=true`; com `InpVender=false`, o lado venda fica desligado;
- compra pelo ask e vende pelo bid, nas 4 primeiras horas a partir da primeira negociação do dia;
- stop de 20% contra a entrada (abaixo da compra, acima da venda), sem alvo por padrão (`InpRkAlvoR=0`);
- fecha depois de 5 dias ou quando a ação sai do ranking naquele lado;
- não reabre o mesmo ativo no mesmo lado depois de um stop no mesmo ranking;
- não usa as versões 24/7 da corretora, porque o horário delas não é o da bolsa. Quando a ação normal existe com outro nome, como NVIDIA no lugar de NVDA, usa a normal.

O lote é calculado pelo risco e ponderado pelo peso: no máximo 2% de 80% do patrimônio por entrada e 10% da base somados entre as posições das regras; o peso do sinal reparte o risco total. O robô também fecha, pelas mesmas regras, as posições antigas do RD_Demo (identificador 7720271).

No teste corrigido, que usa a lista do índice de cada dia, essa regra ficou perto de 0% ao ano de 2020 a 2026, com queda máxima de -31%. O resultado antigo, de +30% ao ano, vinha de testar só as ações que estão hoje no S&P 500. O lado venda e o peso por convicção da versão 2.0 ainda não passaram por teste próprio: use só na demo.

### Outras regras (não passaram no teste)
- **Leitura do sinal:** a cada barra diária nova, lê o sinal de cada ativo das listas, pela regra de tendência ou pela de reversão.
- **Lote:** calcula o lote para arriscar 2% de 80% do patrimônio até o stop. Numa conta de US$ 1.000, isso dá US$ 16.
- **Entrada:** a mercado, com stop a 2 ATR e alvo do mesmo tamanho (1 para 1).
- **Limites:**
  - o risco somado das posições abertas fica em até 10% da base, o que dá umas 5 operações;
  - a margem usada fica em até 30% do patrimônio;
  - no máximo 2 posições por grupo e 1 por ativo.
- **Descarte:** um sinal que não cabe nos limites é descartado e não fica na fila. Só entram leituras novas. Um sinal descartado não volta depois que o MT5 reinicia.
- **Prazo:** um sinal vale por 4 horas a partir da primeira negociação do dia. Se o robô for ligado depois disso, ele espera a próxima leitura.
- **Ouro:** fica de fora de propósito, pelo parâmetro "Nunca opera ativos com estes trechos no nome".

## Travas e conta real
- Se perder 4% no dia, não compra nada até o dia seguinte, mesmo que o resultado melhore.
- Se cair 15% desde o topo, trava, e a trava fica gravada em arquivo. Para destravar, troque "Destravar" por um número novo.
- Conta real precisa do interruptor "Permitir conta REAL" ligado e do número da conta digitado nos parâmetros. O padrão é `InpPermitirReal=false` (conta real bloqueada). Na demo, opera direto.

## Instalar (uma vez)
1. Baixe o `RD_Multi_v2.mq5` (em `tools/mt5_multi/mql5/Experts/RD/`).
2. No MT5, vá em **Arquivo → Abrir pasta de dados → MQL5 → Experts → RD** e cole o arquivo ali.
3. Abra o MetaEditor (F4), abra o `RD_Multi_v2.mq5` e aperte **F7** para compilar. O resultado deve ser `0 errors`.
4. No Navegador do MT5 (Ctrl+N), em **Experts → RD**, arraste o **RD_Multi_v2** para qualquer gráfico da conta demo.
5. Na janela que abrir, na aba **Comum**, marque **Permitir Algo Trading** e clique em OK. Deixe o botão **Algo Trading** verde.

## Atualizar (um comando no Ubuntu)
O comando abaixo faz três coisas:
- baixa a versão mais nova do GitHub;
- copia o robô para o MT5 onde o RD_Demo ou o RD_Multi_v2 já está e compila;
- guarda a versão anterior como `RD_Multi_v2.mq5.anterior`.

Ele não mexe na sua pasta do projeto nem nos parâmetros do robô.

```bash
cd ~/Projetos/RD-Agent-Q-Lab && git fetch -q origin main && git show origin/main:tools/mt5_multi/instalar.sh | bash -s origin/main
```

Ele termina com `PRONTO` e o número da versão. Depois, tire o robô do gráfico e coloque de novo, para os parâmetros novos entrarem com o valor padrão.

## O painel
- **Índice:** o que o robô está fazendo com o índice, a posição, a parte da conta que ela usa, o alvo e o resultado. Mostra também o preço, quanto vale 1 lote e o custo de segurar por uma noite. Com o filtro ligado, mostra a média, o último fechamento e se está comprado ou fora.
- **Entradas:** se as entradas pela regra estão ligadas. Quando estão paradas, mostra o motivo.
- **Capital e travas:** patrimônio, margem usada, resultado do dia e queda desde o topo, com os limites das travas.
- **Posições:** cada posição do robô, das regras e do índice, com o lado, o lote e o resultado.
- **Ranking:** aparece com as entradas ligadas ou enquanto houver ações abertas; mostra posição, ação, lado, peso, corretora e situação.

## Parar
- Desligue o botão **Algo Trading**, ou
- crie um arquivo chamado `PARAR` na pasta comum do MetaTrader, em `Common\Files\RD`. Ele para este robô e o RD_Demo de uma vez. O arquivo `PARAR_MULTI_v2` (padrão de `InpArquivoParar`) para só este robô.

Nos dois casos, o robô não envia ordens novas. As posições abertas continuam com os stops que já têm, e o índice continua comprado.

## Ajustes principais
| Parâmetro | Padrão | O que é |
|---|---|---|
| Enviar ordens | sim | Desligado, ele não envia ordens e só registra o que as regras fariam |
| Permitir conta REAL | não | Libera ordens em conta real |
| Número da conta REAL | 0 | O número da conta real liberada. Sem ele, a conta real não opera |
| Segurar o índice | sim | Compra e segura o S&P 500 |
| Índice | US500 | Nome comum ou o da corretora. Para usar o CFD de futuro, digite o nome dele na corretora |
| Filtro | não | Só comprado acima da média diária de 200 dias |
| Valor máximo em posições | 100% | Percentual do patrimônio, somando o índice e as outras posições |
| Horário do índice | 16:35 às 22:45 | Hora do servidor |
| Abrir posições pela regra | não | Liga as entradas pela regra de entrada |
| Regra de entrada | Sinais do RD | As outras opções são tendência e reversão |
| Permitir vendas | sim | Habilita o lado venda do ranking e das regras |
| Máximo de posições (ranking) | 20 | Compras e vendas somadas |
| Entradas por dia (ranking) | 10 | Por lado (até 10 compras e 10 vendas por dia) |
| Stop do ranking | 20% | A favor da entrada: abaixo da compra, acima da venda |
| Dias no ranking | 5 | Fecha a posição depois de N dias |
| Sair da lista | sim | Fecha quando a ação sai do ranking naquele lado |
| Base | 80% | Parte do patrimônio usada no cálculo do risco das regras |
| Risco por operação | 2% | Percentual da base |
| Risco somado | 10% | Percentual da base, somando as posições abertas das regras |
| Margem máxima | 30% | Percentual do patrimônio, para as regras |
| Perda no dia | 4% | Para as compras até o dia seguinte |
| Queda desde o topo | 15% | Trava as compras |
| Destravar | 0 | Para destravar, troque por um número novo (1, depois 2...). Cada número novo vale uma vez |

## Diário
Cada ordem, descarte e trava vai para `Common\Files\RD\rd_multi_v2_ordens.csv`. As compras e vendas do ranking aparecem como `COMPRAR`/`VENDER` (ou `SOMBRA_COMPRA`/`SOMBRA_VENDA` com as ordens desligadas), com lado e peso; as ordens do índice aparecem com o grupo `indice`. O arquivo abre no Excel.

## Aviso
Segurar o índice foi o melhor resultado nos testes, mas o índice pode cair muito e ficar anos abaixo do topo. Pelo CFD à vista, o financiamento come boa parte do retorno. A versão 2.0 é long-short e reparte o risco pelo peso do ranking; teste na demo antes de pensar em conta real, e compare antes com um ETF do índice.
