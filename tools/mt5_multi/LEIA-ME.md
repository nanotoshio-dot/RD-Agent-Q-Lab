# RD_Multi: robô multi-mercado para MetaTrader 5

Versão 1.05. Opera os sinais do RD e calcula o lote de cada operação pelo risco.

## Regra padrão: Sinais do RD
O robô lê o ranking calibrado que o Linux grava todo dia às 07:00, em `Common\Files\RD\rd_sinais.csv`. Ele opera como no teste que deu +30% ao ano de 2020 a 2026, com queda máxima de -66% e sem garantia:
- compra as ações na ordem da lista, até 5 posições e 10 compras por dia;
- compra só nas 4 primeiras horas do pregão;
- stop de 20% abaixo da compra, sem alvo;
- fecha depois de 10 dias ou quando a ação sai do ranking;
- não recompra uma ação no mesmo ranking depois de um stop;
- não compra as versões 24/7 da corretora, porque o horário delas não é o da bolsa. Quando a ação normal existe com outro nome, como NVIDIA no lugar de NVDA, usa a normal. As outras aparecem no painel como `so existe na versao 24/7`.

A diferença em relação ao RD_Demo está no lote, calculado para arriscar 2% de 80% do patrimônio, e nas travas abaixo.

**Ele substitui o RD_Demo:** deixe só o RD_Multi no gráfico. Ele também fecha, pelas mesmas regras, as posições antigas do RD_Demo.

## Outras regras (não passaram no teste)
- **Leitura do sinal:** a cada barra diária nova, lê o sinal de cada ativo das listas, pela regra de tendência ou pela de reversão.
- **Lote:** calcula o lote para arriscar 2% de 80% do patrimônio até o stop. Numa conta de US$ 1.000, isso dá US$ 16.
- **Entrada:** a mercado, com stop a 2 ATR e alvo do mesmo tamanho (1 para 1).
- **Limites:**
  - o risco somado das posições abertas fica em até 10% da base, o que dá umas 5 operações;
  - a margem usada fica em até 30% do patrimônio;
  - no máximo 2 posições por grupo e 1 por ativo.
- **Descarte:** um sinal que não cabe nos limites é descartado e não fica na fila. Só entram leituras novas. Um sinal descartado não volta depois que o MT5 reinicia.
- **Prazo:** um sinal vale por 4 horas a partir da primeira negociação do dia. Se o robô for ligado depois disso, ele espera a próxima leitura.
- **Travas:**
  - se perder 4% no dia, não abre nada até o dia seguinte, mesmo que o resultado melhore;
  - se cair 15% desde o topo, trava, e a trava fica gravada em arquivo.
- **Conta real:** precisa do interruptor "Permitir conta REAL" ligado e do número da conta digitado nos parâmetros. Na demo, opera direto.
- **Ouro:** fica de fora de propósito, pelo parâmetro "Nunca opera ativos com estes trechos no nome".

## Instalar (uma vez)
1. Baixe o `RD_Multi.mq5`.
2. No MT5, vá em **Arquivo → Abrir pasta de dados → MQL5 → Experts → RD** e cole o arquivo ali.
3. Abra o MetaEditor (F4), abra o `RD_Multi.mq5` e aperte **F7** para compilar. O resultado deve ser `0 errors`.
4. No Navegador do MT5 (Ctrl+N), em **Experts → RD**, arraste o **RD_Multi** para qualquer gráfico da conta demo.
5. Na janela que abrir, na aba **Comum**, marque **Permitir Algo Trading** e clique em OK. Deixe o botão **Algo Trading** verde.

## Atualizar (um comando no Ubuntu)
O comando abaixo faz três coisas:
- baixa a versão mais nova do GitHub;
- copia o robô para o MT5 onde o RD_Demo já está e compila;
- guarda a versão anterior como `RD_Multi.mq5.anterior`.

Ele não mexe na sua pasta do projeto nem nos parâmetros do robô.

```bash
cd ~/Projetos/RD-Agent-Q-Lab && git fetch -q origin feat/ea-multimercado && git show origin/feat/ea-multimercado:tools/mt5_multi/instalar.sh | bash -s origin/feat/ea-multimercado
```

Ele termina com `PRONTO` e o número da versão. No gráfico, o robô recarrega sozinho.

## O painel
- **Status:** `ORDENS: LIGADAS` em verde quer dizer que está operando. `ORDENS PARADAS: motivo` em laranja diz por que parou.
- **Capital:** patrimônio, base e risco por operação.
- **Limites:** risco aberto e margem usada, cada um com o seu limite.
- **Travas:** resultado do dia e queda desde o topo, com os limites das travas.
- **Posições:** cada posição aberta, com o lado, o lote e o resultado.
- **Sinais da barra:**
  - `espera`: o sinal aguarda o mercado abrir ou o spread baixar;
  - `feito`: a ordem foi enviada;
  - `fora`: o sinal foi descartado, e o motivo aparece ao lado.
- **Não achados:** são os nomes da lista que não existem na sua corretora. Corrija esses nomes nas listas. Por exemplo, a corretora pode chamar o US500 de SP500.

## Parar
- Desligue o botão **Algo Trading**, ou
- crie um arquivo chamado `PARAR` na pasta comum do MetaTrader, em `Common\Files\RD`. Ele para este robô e o RD_Demo de uma vez. O arquivo `PARAR_MULTI` para só este robô.

Nos dois casos, as posições abertas continuam com stop e alvo.

## Ajustes principais
| Parâmetro | Padrão | O que é |
|---|---|---|
| Enviar ordens | sim | Desligado, ele só registra o que faria |
| Permitir conta REAL | não | Libera ordens em conta real |
| Número da conta REAL | 0 | O número da conta real liberada. Sem ele, a conta real não opera |
| Base | 80% | Parte do patrimônio usada no cálculo do risco |
| Risco por operação | 2% | Percentual da base |
| Risco somado | 10% | Percentual da base, somando todas as posições abertas |
| Margem máxima | 30% | Percentual do patrimônio |
| Perda no dia | 4% | Para as entradas até o dia seguinte |
| Queda desde o topo | 15% | Trava o robô |
| Destravar | 0 | Para destravar, troque por um número novo (1, depois 2...). Cada número novo vale uma vez |
| Stop | 2 x ATR | Distância do stop |
| Alvo | 1 x o stop | 1 para 1 |
| Regra de entrada | tendência | A outra opção é reversão |
| Listas de ativos | 44 nomes | Use os nomes da corretora. `ATIVO@grupo` define o grupo do ativo |

## Diário
Cada ordem, descarte e trava vai para `Common\Files\RD\rd_multi_ordens.csv`. O arquivo abre no Excel.

## Aviso
As duas regras de entrada foram testadas de 2010 a 2026, em 45 ativos e com custos. Nenhuma passou:

| 2020 a 2026 | Retorno ao ano |
|---|---|
| Tendência | -21% |
| Reversão | -11% |
| S&P 500 comprado | +14% |

O robô serve para testar na demo. Não ligue em conta real sem uma regra que passe no teste.
