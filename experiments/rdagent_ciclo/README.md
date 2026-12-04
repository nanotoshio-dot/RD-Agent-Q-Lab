# Ciclo de fatores do RD-Agent no S&P 500

**Estado em 2026-12-04:** a rodada principal de 30 ciclos com a NVIDIA terminou (30 de 30 ciclos). Ainda não há resultado: a auditoria e a conferência de 2020 em diante não foram feitas aqui, e nenhum dado de 2020 em diante foi aberto.

- **Rodada principal (a que decide):** NVIDIA, plano grátis, com `nvidia/nemotron-3-ultra-550b-a55b` na conversa e `nvidia/nemotron-3.5-embed-1b` nos embeddings. Começou às 12:30 UTC e terminou às 23:22 UTC. Foram 453 pedidos de conversa, todos atendidos, sem nenhuma espera por limite (HTTP 429); cerca de 2,9 milhões de tokens de entrada e 0,8 milhão de saída. O progresso, uma linha por ciclo, está em [`resultados/progresso_nvidia_30ciclos.csv`](resultados/progresso_nvidia_30ciclos.csv), e o registro da rodada em [`resultados/rodada_nvidia_30ciclos.json`](resultados/rodada_nvidia_30ciclos.json).
- **Fatores salvos:** 26 códigos de fator, de 17 ciclos, passaram pela poda e chegaram à simulação. Estão em [`resultados/fatores_nvidia30/`](resultados/fatores_nvidia30/README.md), com a hipótese de cada ciclo e o resultado que o RD-Agent registrou. Os números são de 2018-2019, dados de desenvolvimento: sinal de que o ciclo funciona, não resultado.
- **Uma queda, com retomada:** às 19:13 UTC, no ciclo 25, a NVIDIA recusou um texto de embeddings (HTTP 422, "input rejected by content safety screening"; o texto era o código de um fator). O RD-Agent tentou 10 vezes e encerrou. A rodada foi retomada às 19:16 do ponto salvo pelo RD-Agent, com o mesmo código (commit `740ac93`), e os ciclos 1 a 24 não foram refeitos.
- **Rodadas exploratórias:** canceladas. Não houve rodada com outros modelos.
- **Groq:** fica de reserva. No plano grátis os 30 ciclos não cabem (veja a Parada 1 do Groq, abaixo).

**Nada no robô (`tools/mt5_multi`) nem na tarefa das 07:00 mudou.** A pesquisa roda na nuvem, e tudo o que é dela fica em `experiments/rdagent_ciclo/`.

## Como usar

Para rodar de novo. Se a sessão for nova, prepare antes o ambiente e os dados (cerca de 15 minutos, sem chave): `experiments/rdagent_ciclo/scripts/preparar.sh`.

### NVIDIA, grátis (o caminho atual)

1. **Crie a chave** em build.nvidia.com.
2. **Salve-a como segredo de rede do ambiente** da sessão na nuvem: host `integrate.api.nvidia.com`, cabeçalho `Authorization`, prefixo `Bearer`. A chave não vai para arquivo nem para a conversa.
3. **Rode:**

```
RDCICLO_CHAVE_NO_PROXY=sim experiments/rdagent_ciclo/scripts/rodar_ciclo.sh --ciclos 2 --env experiments/rdagent_ciclo/config/env.nvidia.exemplo
```

Troque `--ciclos 2` por `--ciclos 30` para a rodada inteira. Dois avisos:

- **O crédito do plano grátis é incerto.** A NVIDIA não publica o limite. Se ele acabar, a rodada para sozinha, com mensagem clara, e os ciclos feitos ficam gravados.
- **A NVIDIA retira modelos.** O `openai/gpt-oss-120b` saiu do catálogo em 2026-09-03. Antes de uma rodada, confira com `scripts/sondar_nvidia.py` se os modelos de `config/env.nvidia.exemplo` ainda respondem.

### Groq, de reserva

- **No plano grátis serve só para ensaios.** Os limites (8.000 tokens por minuto e 200.000 por dia) não comportam os 30 ciclos.
- **Para os 30 ciclos é preciso o plano pago (Developer),** com um limite de gasto posto na conta.
- **O que muda na configuração** (`config/env.exemplo`, copiado para `config/.env`):
  - `RDCICLO_TETO_TOKENS_MINUTO`: hoje 7.777, feito para o plano grátis. Suba para pouco abaixo do limite por minuto do plano pago, ou ponha 0 para desligar o ritmo.
  - A parada no limite diário (`RDCICLO_ESPERA_MAXIMA_DIARIA_S`) deixa de importar se o plano não tiver limite diário de tokens. Se tiver, `RDCICLO_ESPERAR_LIMITE_DIARIO=sim` faz a rodada esperar em vez de encerrar.
- **Preço:** não conferi no site do Groq. Pelas medidas dos ensaios (de 2 a 4 milhões de tokens nos 30 ciclos) e pelos preços de dezembro de 2026 vindos de terceiros, a rodada ficaria abaixo de US$ 2. Esses preços mudam: confira no site do Groq antes de rodar.

## Resumo dos ensaios de 2 ciclos

- **NVIDIA:** terminou em 4 minutos, sem recusa, espera ou erro.
- **Groq:** funciona, mas um pedido passaria do limite de 8.000 tokens por minuto por volta do ciclo 6 ou 7, e o limite de 200.000 tokens por dia esticaria a rodada para 9 a 13 dias. Os ensaios do Groq ficam como estudo de viabilidade.

O plano da pesquisa está em [`PLANO.md`](PLANO.md), publicado antes de qualquer rodada. A troca para o Groq está em [`EMENDA_GROQ.md`](EMENDA_GROQ.md), publicada antes de qualquer ciclo. A tentativa com a NVIDIA está em [`EMENDA_NVIDIA.md`](EMENDA_NVIDIA.md), publicada antes de qualquer pedido a ela.

## Groq: Parada 1, o ensaio de 2 ciclos (2026-12-04)

Comando: `scripts/rodar_ciclo.sh --ciclos 2`, com `groq/openai/gpt-oss-120b` no plano grátis. Os números completos estão em [`resultados/ensaio_2ciclos.json`](resultados/ensaio_2ciclos.json), e cada pedido em [`resultados/ensaio_2ciclos_chamadas.csv`](resultados/ensaio_2ciclos_chamadas.csv).

| Medida | Ciclo 1 | Ciclo 2 | Total |
|---|---|---|---|
| Tempo | 6,1 min | 3,5 min | 10 min |
| Pedidos de conversa atendidos | 15 | 11 | 26 |
| Tokens de entrada | 51.871 | 30.914 | 82.785 |
| Tokens de saída | 7.784 | 3.267 | 11.051 |
| Esperas por limite (HTTP 429) | 14 | 14 | 28 (6,7 min) |
| Fatores propostos | 3 | 3 | 6 |
| Fatores programados e aceitos pelo avaliador do código | 3 | 3 | 6 |
| Fatores que passaram pela poda | 1 | 0 | 1 |
| Fatores simulados | 1 | 0 | 1 |

- **O ciclo 2 foi mais curto** porque propôs de novo os mesmos três fatores do ciclo 1. Os três foram podados e nada chegou à simulação.
- **Maior pedido: 7.146 tokens**, 89% do limite de 8.000 por minuto. Foi na etapa de simulação: o RD-Agent manda ao modelo o registro da simulação do Qlib para limpar. O tamanho desse registro muda de ciclo para ciclo.
- **Todas as 28 esperas foram pelo limite de tokens por minuto.** A maior durou 56 segundos. Nenhuma recusa por limite diário apareceu neste ensaio.
- **Nenhum pedido passou do limite por minuto** (nenhum HTTP 413).
- **Os embeddings locais funcionaram:** o programador de fatores os consultou e a rodada seguiu.
- **Custo: zero.** O RD-Agent registrou US$ 0,03, que é só a conta pela tabela de preços.

**Sinal de que a tubulação funciona, e nada mais.** No ciclo 1, o fator de volume médio de 5 dias foi simulado e deu IC de -0,0012 e 9,5% ao ano abaixo da SPY, com custos, em 2018-2019. São dados de desenvolvimento: isto não é resultado.

### Segundo ensaio, com o ritmo ligado

Depois do primeiro ensaio, a pedido seu, entrou um ajuste de ritmo: o lançador espera antes de cada pedido para a soma dos últimos 60 segundos ficar em até 7.777 tokens. Rodei o ensaio de novo para conferir o ajuste com pedidos de verdade. Cada pedido está em [`resultados/ensaio_2ciclos_com_ritmo_chamadas.csv`](resultados/ensaio_2ciclos_com_ritmo_chamadas.csv).

- **O ritmo funciona:** 49 pedidos atendidos e nenhuma recusa pelo limite por minuto. No primeiro ensaio, 28 dos 54 envios tinham sido recusados antes de passar.
- **Fica mais lento:** o ciclo 1 levou 13,1 minutos (24 pedidos, 87.210 tokens, duas rodadas do programador de fatores). O limitador espera a janela inteira de 60 segundos; o Groq liberava antes.
- **O limite diário apareceu: 200.000 tokens por dia**, o mesmo número que você leu no painel do Groq (junto com 30 pedidos por minuto, 1.000 por dia e 8.000 tokens por minuto). No ciclo 2, o Groq recusou um pedido por esse limite e pediu 545 segundos de espera.
- **Interrompi o ensaio ali**, no meio do ciclo 2. Os pedidos seguintes também esperariam, terminar levaria horas e nada mais seria medido sobre o ritmo. Este segundo ensaio, portanto, não terminou.
- **A cota do dia ficou quase toda gasta** com os dois ensaios.
- O pedido de hipótese do ciclo 2 teve 5.000 tokens desta vez, e o maior pedido foi de 7.181 tokens.

### Projeção para os 30 ciclos

**Veredito da sonda (`scripts/sondar_groq.py`): "não cabe: um pedido do ciclo passa do limite por minuto".**

- **O pedido de hipótese cresce a cada ciclo**, porque leva o histórico de todos os ciclos anteriores. Teve 2.613 tokens no ciclo 1 e, no ciclo 2, 4.363 no primeiro ensaio e 5.000 no segundo. O bloco de um ciclo passado mediu 751 tokens. Nesse passo ele passa de 8.000 tokens **no ciclo 6 ou 7**, e a rodada pararia ali com a mensagem do HTTP 413.
- **O pedido de limpeza do registro da simulação** já chegou a 90% do limite (7.181 tokens) e pode passar antes disso.
- **O limite diário também pesa.** Um ciclo completo gastou de 60 a 87 mil tokens. Os 30 ciclos pediriam de 1,8 a 2,6 milhões, ou seja, **de 9 a 13 dias** com 200 mil por dia. Isso passa do tempo máximo de 48 horas por rodada do lançador.
- **Os pedidos por dia não são problema:** de 450 a 720 no total, e o limite é de 1.000 por dia.
- **Incerteza:** a projeção vem de 3 ciclos e meio, o custo por ciclo variou de 34 mil a mais de 88 mil tokens, e o crescimento por ciclo vem de um único bloco medido.

## NVIDIA: Parada 1, o ensaio de 2 ciclos (2026-12-04)

Comando: `scripts/rodar_ciclo.sh --ciclos 2 --env experiments/rdagent_ciclo/config/env.nvidia.exemplo`. Os números completos estão em [`resultados/ensaio_2ciclos_nvidia.json`](resultados/ensaio_2ciclos_nvidia.json); cada pedido, em [`ensaio_2ciclos_nvidia_chamadas.csv`](resultados/ensaio_2ciclos_nvidia_chamadas.csv) e [`ensaio_2ciclos_nvidia_embeddings.csv`](resultados/ensaio_2ciclos_nvidia_embeddings.csv).

### Os modelos e por quê

- **A primeira sondagem não passou:** a NVIDIA retirou o `openai/gpt-oss-120b` do catálogo em 2026-09-03 (HTTP 410). A comparação direta com os ensaios do Groq se perdeu.
- **A troca seguiu uma ordem fixada na emenda antes de qualquer pedido**, decidida só por disponibilidade e formato. A ordem veio da sessão principal, dentro do seu pedido de fazer o possível para iniciar os testes.
- **Conversa: `nvidia/nemotron-3-ultra-550b-a55b`**, o primeiro da ordem. Passou nos quatro testes: respondeu com a chave, devolveu JSON válido no modo JSON, devolveu Python que compila e levou 5,1 segundos no pedido de código. Os outros dois candidatos não foram testados.
- **Embeddings: `nvidia/nemotron-3.5-embed-1b`**, o primeiro da ordem, com `input_type=passage` e `truncate=END`. A busca passa a ser por sentido, e não por escrita.
- **Janela do modelo usada pelo RD-Agent:** 262.144 tokens, com 16.384 reservados para a saída. A documentação da NVIDIA fala em até 1 milhão; fiquei com os menores valores que achei documentados.

### O que o ensaio mediu

| Medida | Ciclo 1 | Ciclo 2 | Total |
|---|---|---|---|
| Tempo | 3,4 min | 0,6 min | 4 min |
| Pedidos de conversa | 18 | 2 | 20 |
| Tokens de entrada | 48.412 | 9.456 | 57.868 |
| Tokens de saída | 10.948 | 2.395 | 13.343 |
| Fatores propostos | 5 | 2 | 7 |
| Fatores que passaram pela poda e foram simulados | 3 | 0 | 3 |

Por etapa, no ciclo 1: hipótese e fatores, 2 pedidos (6.824 tokens); programação, 15 pedidos (47.934 tokens); simulação, nenhum pedido; retorno, 1 pedido (4.602 tokens). No ciclo 2: só hipótese e fatores, 2 pedidos (11.851 tokens).

- **Recusas e esperas: nenhuma.** Nenhum 429, nenhuma espera de ritmo, nenhum erro. A NVIDIA não devolveu cabeçalhos de limite.
- **Embeddings:** 11 pedidos, um texto por pedido, de 0,2 a 0,3 segundo cada. Nenhum veio do cache e nenhum falhou.
- **Maior pedido: 5.540 tokens**, o pedido de hipótese do ciclo 2 (eram 2.688 no ciclo 1). Ele cresce com o histórico, mas cabe com folga na janela.
- **A etapa de simulação não fez pedidos.** Com a janela maior, o RD-Agent não manda o registro da simulação ao modelo para limpar. No Groq eram 3 pedidos de cerca de 7 mil tokens por ciclo.
- **O ciclo 2 foi curto:** propôs dois fatores que o ciclo 1 já tinha programado e podado. Não houve pedido de programação ao modelo, e os dois foram podados de novo.

**Sinal de que a tubulação funciona, e nada mais.** No ciclo 1, três fatores foram simulados, com IC de -0,0026 e 7,2% ao ano abaixo da SPY, com custos, em 2018-2019. São dados de desenvolvimento: isto não é resultado.

### Os 30 ciclos cabem no plano grátis da NVIDIA?

**Pelo que foi medido, sim; o que não dá para saber antes é o crédito.**

- **Tempo:** de 1 a 3 horas.
- **Pedidos:** cerca de 540 de conversa e 330 de embeddings, bem abaixo do ritmo de 20 e 15 por minuto.
- **Tokens:** de 2 a 4 milhões, contando o crescimento do pedido de hipótese, que chegaria a algo como 90 mil tokens no ciclo 30.
- **Incerteza:** a NVIDIA não publica limite de tokens nem de crédito do plano grátis. Se o crédito acabar no meio, a rodada para na hora, com mensagem clara, e os ciclos feitos ficam gravados. A projeção vem de um ciclo completo e um curto.

## Decisões

A rodada principal com a NVIDIA já começou, com o seu OK. O comando dela:

```
RDCICLO_CHAVE_NO_PROXY=sim experiments/rdagent_ciclo/scripts/rodar_ciclo.sh --ciclos 30 --env experiments/rdagent_ciclo/config/env.nvidia.exemplo
```

O plano exige um modelo só nos 30 ciclos; com a NVIDIA, seria o `nemotron-3-ultra`. Para o Groq, as saídas possíveis continuam sendo:

1. **Um plano do Groq com limites maiores, por minuto e por dia.** Nada muda no código: troque a chave e rode a sonda de novo.
2. **Outro provedor**, como a OpenAI do plano original. A configuração está comentada em `config/env.exemplo`.
3. **Rodar assim mesmo.** A rodada para sozinha no primeiro pedido grande demais, com o tamanho e o limite na mensagem. Os ciclos feitos até ali ficam gravados, mas o plano pede 30.
4. **Encurtar os pedidos** com `CHAT_TOKEN_LIMIT`. A emenda diz que isso não é feito, e não achei no código nada que encurte o histórico do pedido de hipótese. Exigiria nova emenda e talvez mudança fora desta pasta.

## O que está pronto

- **Os dados.** Preços diários dos EUA, do Yahoo, de 2005-01-03 a 2019-12-31, no formato do Qlib. Nada depois de 2019-12-31 entra: nem calendário, nem preços, nem lista de membros.
  - Membros do S&P 500 de cada dia, sem as nove séries que pertencem a outra empresa.
  - Referência: SPY com dividendos.
  - Os preços são os que se viam em 2019. O Yahoo entrega tudo na unidade de hoje, o que mostraria ao ciclo quais ações se desdobraram depois; isso foi desfeito.
  - Cada ação leva o código que tinha em 2019 (FB, e não META).
- **A checagem** (`scripts/checar.py`): confere tudo sem chamar modelo.
- **O lançador** (`scripts/rodar_ciclo.sh`): roda 2 ciclos de ensaio ou os 30 do plano, e recusa o resto.
- **O suporte ao Groq:** servidor local de embeddings, esperas nos limites do plano, parada no pedido grande demais, registro de cada pedido e a sonda.
- **Os testes:** 54, todos passam (os 29 de antes e 25 novos). Quatro dos 29 tinham a OpenAI como configuração de fábrica; agora montam essa configuração eles mesmos e conferem o mesmo que antes.

## Resultado da checagem (2026-12-04, com o Groq)

| Item | Resultado |
|---|---|
| 1. rdagent e qlib importam | passou (qlib 0.9.7, Python 3.11) |
| 2. O provedor existe e não tem data depois de 2019-12-31 | passou (3.775 pregões) |
| 3a. A lista de membros tem passagens válidas | passou (520 passagens de 512 ações) |
| 3b. Nenhuma das nove séries alheias aparece | passou |
| 4. O gerador de dados de fatores roda nos dados cortados | passou (499 ações, 2008-12-29 a 2019-12-31) |
| 5. O modelo de base roda e dá o IC do teste | passou: IC = -0,0013 em 2018-2019 |
| 6. As variáveis de ambiente estão definidas | passou |
| 6b. O servidor local de embeddings responde | passou |
| 7. A chave do modelo de linguagem | passou: o Groq aceitou a chave |

O modelo de base (os 20 fatores de fábrica) não prevê nada em 2018-2019: IC perto de zero e 10,1% ao ano abaixo da SPY, com custos. É o ponto de partida que o ciclo tenta melhorar. (Em 2026-12-03 esta conta deu 9,6%. Os dados foram baixados de novo do Yahoo hoje; não investiguei a causa da diferença.)

## Como o Groq entra

- **Modelo de conversa:** `groq/openai/gpt-oss-120b`. É um modelo aberto, e não o do artigo do RD-Agent.
- **A chave** fica no ambiente da sessão na nuvem; o proxy de rede a coloca em cada chamada. Ela não está em arquivo nenhum. No seu computador, ela vai em `config/.env`, que o Git ignora.
- **Sem a chave do Groq a rodada é recusada.** Ter a chave de outro provedor no ambiente não muda isso: não há troca escondida para um provedor pago.
- **Ritmo:** antes de cada pedido, o lançador espera o que for preciso para a soma dos tokens dos últimos 60 segundos ficar em até 7.777 (`RDCICLO_TETO_TOKENS_MINUTO`). O RD-Agent não pede limite de saída, então nenhum teto de saída foi posto.
- **Limite do plano (HTTP 429):** o lançador espera o tempo que o Groq informa, mais 2 segundos, e repete o pedido. Até 40 esperas por pedido, cada uma de até 25 horas.
- **Limite diário:** se o Groq recusar pelo limite de 200.000 tokens por dia e pedir mais de 30 minutos de espera, a rodada é encerrada de forma limpa, sem gastar tentativas. No segundo ensaio a espera pedida foi de 545 segundos; por essa regra a rodada teria esperado, e eu a interrompi à mão antes de a regra existir.
- **Pedido grande demais (HTTP 413):** a rodada para na hora e diz o tamanho do pedido e o limite. Nada é encurtado para caber.
- **Registro:** cada pedido vira uma linha em `chamadas.csv`, na pasta da rodada: hora, etapa do ciclo, tokens de entrada e de saída, situação e espera.
- **Parâmetros:** pedidos mínimos mostraram que o Groq aceita todos os que o RD-Agent manda para este modelo (temperatura, modo JSON, semente, limite de saída). Por garantia, `litellm.drop_params` fica ligado no processo do ciclo.

Tudo isso está em `scripts/backend_groq.py`, que o RD-Agent carrega pela variável `BACKEND`. Nenhuma linha de `rdagent/` mudou.

### Embeddings: a ressalva

O Groq não tem modelo de embeddings. O lançador liga um servidor local (`scripts/embeddings_locais.py`) só durante a rodada.

- **A semelhança é de escrita, não de sentido.** Num teste de rascunho, contra um fator de momento de 20 dias, uma paráfrase teve 0,640 e um fator de volatilidade sem relação teve 0,630.
- **O que piora:** só a escolha do único fator de exemplo dado ao programador de fatores. Hipóteses, avaliação, poda, simulação e retorno não usam embeddings.
- **É diferente do artigo**, que usa os embeddings da OpenAI.

### A sonda

```
/tmp/rdagent_ciclo/venv/bin/python experiments/rdagent_ciclo/scripts/sondar_groq.py
```

Lista os modelos da conta, faz um pedido mínimo para ler os limites e compara com as medidas do ensaio. Responde "cabe no plano grátis", "cabe, mas os 30 ciclos levam cerca de N dias" ou "não cabe: um pedido do ciclo passa do limite por minuto".

## Alternativas ao Groq

`config/env.exemplo` traz as duas, comentadas. Não rodei nenhuma delas aqui.

- **OpenAI (paga):** a família do artigo do RD-Agent, `gpt-4o` e `text-embedding-3-small`. Antes de rodar, ponha um limite de gasto de US$ 50 no painel do provedor.
- **Modelo local no Ollama** (`qwen2.5-coder:7b-8k` e `nomic-embed-text`):
  - só roda no seu computador, não em sessão na nuvem;
  - não gasta nada com API, mas em novembro levou cerca de 27 minutos por ciclo antes de a simulação começar, e escreveu fatores com o sinal invertido que o avaliador aceitou;
  - um resultado negativo com ele não decide se o método funciona.

## Como rodar

Se a sessão for nova, prepare antes o ambiente e os dados (cerca de 15 minutos; não precisa de chave):

```
experiments/rdagent_ciclo/scripts/preparar.sh
```

Copie `config/env.exemplo` para `config/.env`. Na nuvem, troque `RDCICLO_CHAVE_NO_PROXY` para `sim`; no seu computador, ponha a chave em `GROQ_API_KEY`.

**Passo 1: o ensaio de 2 ciclos** (já feito; veja a Parada 1).

```
experiments/rdagent_ciclo/scripts/rodar_ciclo.sh --ciclos 2
```

**Passo 2: os 30 ciclos do plano.** Só depois da sua decisão.

```
experiments/rdagent_ciclo/scripts/rodar_ciclo.sh --ciclos 30
```

Para ver o que rodaria, sem rodar nada, acrescente `--simular`.

Cada rodada grava seus registros em uma pasta com a data, em `~/.rdagent/rdagent_ciclo/execucoes/`: `saida.log`, `comando.txt`, `chamadas.csv` e `resumo.txt`.

## Proteções

- **Número fixo de ciclos:** o lançador só aceita 2 ou 30. Outro número exige `--forcar`.
- **Tempo máximo:** 48 horas por rodada; 1 hora para o código de cada fator.
- **Sem chave, não começa.** Com dados depois de 2019, também não.
- **Pedido grande demais para a rodada**, em vez de tentar para sempre.
- **Custo:** no plano grátis do Groq nada é cobrado. O teto de US$ 50 do lançador (`RDCICLO_TETO_USD`) continua ligado e vale para um provedor pago; ele cobre só as conversas, por isso o limite no painel do provedor continua necessário nesse caso.
- Antes de começar, o lançador confere a chave com uma consulta gratuita à lista de modelos. Essa consulta não chama modelo.

## Diferenças em relação ao pedido

| Pedido | O que ficou | Motivo |
|---|---|---|
| Modelo da família OpenAI | **Groq**, `groq/openai/gpt-oss-120b`, com embeddings locais | você pediu o teste com o plano grátis do Groq; está em `EMENDA_GROQ.md` |
| Treino desde 2008-01-01 | desde **2008-12-29** | os dados de fatores do RD-Agent começam nesse dia e o lançador recusa data anterior |
| Teste até 2019-12-31 | até **2019-12-30** | a simulação precisa do pregão seguinte, e não pode haver data depois de 2019-12-31 |
| Comando `fin_factor` | o lançador de mercados, com a ação presa em "fator" | o `fin_factor` puro descreve a China ao modelo; o lançador roda o mesmo ciclo de fatores com o aviso do mercado americano, a poda e a trava de retorno |
| Docker ou conda | ambiente **local** (Python 3.11, criado com `uv`) | o Docker não está ligado aqui, o lançador recusa Docker para os EUA e não há conda |
| Referência SPY | SPY, trocada só na memória do processo (`scripts/lancador_spy.py`) | o perfil do lançador usa o índice de preços `^GSPC` |
| Preço médio do dia (vwap) | não existe | o Yahoo não dá, e nenhum modelo de fator daqui o usa |

Os dois ajustes de data já estavam no plano publicado.

## Limites que você precisa conhecer

- **Faltam as empresas que saíram da bolsa.** O Yahoo não guarda o histórico delas. Dos cerca de 500 membros de cada dia, os dados têm 312 em 2008, 386 em 2015 e 443 em 2019. As que faltam são, em geral, as compradas ou falidas, o que favorece qualquer estratégia testada aqui. Vale para a referência e para os fatores do mesmo jeito.
- **O modelo é aberto, e não o do artigo.** Um resultado negativo com ele não decide se o método funciona com um modelo mais capaz.
- **O modelo de linguagem conhece 2008-2019.** O corte nos dados impede o ciclo de ver preços futuros, mas não apaga o que o modelo leu. Por isso a conferência que decide é a de dados futuros, aos 6 e 12 meses.
- **O avaliador do RD-Agent já aceitou código de fator errado** (nota de 2026-11-26). É por isso que o plano exige a auditoria depois dos 30 ciclos.

## Pendente

- **Recusa de embeddings pelo filtro de conteúdo da NVIDIA (HTTP 422).** Hoje o repassador devolve erro, o RD-Agent tenta 10 vezes o mesmo texto e a rodada cai. Aconteceu uma vez nos 30 ciclos. Falta decidir o que fazer com um texto recusado (por exemplo, pular só esse texto) e registrar a decisão antes de outra rodada.
- **Relatório depois de uma retomada.** `rdagent/app/market_report.py` só lê os registros do último processo; depois de uma retomada, o `report.md` do RD-Agent mostra só os ciclos da segunda parte. Os arquivos desta pasta foram feitos com uma vista que junta as duas partes. A correção seria em `rdagent/`, fora desta pasta.

- **Pedidos que crescem.** O pedido de hipótese leva o histórico de todos os ciclos, sem corte (`rdagent/scenarios/qlib/prompts.yaml`, bloco `hypothesis_and_feedback`). O pedido de limpeza do registro da simulação só é encurtado acima de 60% da janela do modelo (`rdagent/utils/__init__.py`, `filter_redundant_text`). Limitar os dois exigiria mudar `rdagent/`. Não foi feito: está fora desta pasta e mudaria o que o modelo lê.
- **`scripts/` é ignorado pelo `.gitignore` da raiz.** Arquivos novos desta pasta só entram com `git add -f`. Não mexi no `.gitignore`.

- **Treino desde 2008-01-01.** Exigiria mudar `DATA_START` em `rdagent/scenarios/qlib/experiment/factor_data_template/generate.py` e `FACTOR_DATA_START` em `rdagent/app/market_launcher.py`, de `2008-12-29` para uma data anterior. Não foi feito: está fora desta pasta.
- **SPY no perfil do mercado.** A troca permanente seria `benchmark="SPY"` no perfil `us-sp500` de `rdagent/app/market_launcher.py`. Não foi feita; a troca na memória dá o mesmo resultado.
- **A conferência de 2020-2026.** Falta escrever a ponte entre os fatores aceitos e o simulador de `experiments/godmode`. É trabalho para depois dos 30 ciclos, como diz o plano.
- **A nota `docs/research/docker-run-2026-11-28.md`** não existe no `main`. Li no lugar `market-validation-2026-11-26.md` e `calibration-2026-11-29.md`.

## Como os dados são montados

`scripts/preparar.sh` faz tudo. Os passos, um a um:

1. Cria o Python 3.11 com `uv` em `/tmp/rdagent_ciclo/venv` e instala o RD-Agent deste repositório, `pyqlib`, `lightgbm` e `pytest`.
2. `scripts/montar_dados.py` baixa do Yahoo as ações que foram do S&P 500 e a SPY (`scripts/dl.py`, cerca de 8 minutos).
3. Aplica as trocas de código e retira as nove séries alheias (`scripts/renames.py`), e derruba as passagens com volume diário abaixo de US$ 5 milhões (`scripts/triagem.py`). Esses três arquivos vieram de `experiments/godmode`.
4. Corta tudo em 2019-12-31 e refaz o ajuste dos preços como em 2019.
5. Clona `microsoft/qlib` e grava o binário com a ferramenta do próprio Qlib, `scripts/dump_bin.py dump_all`.
6. Escreve `instruments/sp500.txt` e confere o resultado. Se a conferência falha, nada é instalado.

O resultado fica em `~/.qlib/qlib_data/us_pit_2019`. O relatório da montagem fica dentro dele, em `_sources/relatorio.json`. Dados e downloads não vão para o repositório.

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `PLANO.md`, `plano.json` | o plano, fixado antes |
| `config/env.exemplo` | a configuração da rodada, sem segredo |
| `dados/sp500_ticker_start_end.csv` | a história de membros do S&P 500 (fonte fja05680) |
| `scripts/preparar.sh` | cria o ambiente e monta os dados |
| `scripts/montar_dados.py` | monta os dados cortados |
| `scripts/checar.py` | a checagem |
| `scripts/rodar_ciclo.sh`, `ciclo.py`, `lancador_spy.py` | o lançador |
| `scripts/provedor.py`, `ambiente.py` | as conferências dos dados e da configuração |
| `EMENDA_GROQ.md` | a troca para o Groq, fixada antes de qualquer ciclo |
| `scripts/backend_groq.py` | esperas do limite, parada do pedido grande demais e registro dos pedidos |
| `scripts/embeddings_locais.py` | o servidor local de embeddings |
| `scripts/sondar_groq.py` | a sonda dos limites do plano |
| `EMENDA_NVIDIA.md`, `config/env.nvidia.exemplo` | a tentativa com a NVIDIA e a configuração dela |
| `scripts/sondar_nvidia.py`, `resultados/sondagem_nvidia.json` | a sondagem da NVIDIA e o que ela achou |
| `resultados/ensaio_2ciclos_nvidia.json` e os dois CSV | a Parada 1 da NVIDIA |
| `scripts/ritmo.py` | o limitador de tokens e de pedidos por minuto |
| `resultados/ensaio_2ciclos.json`, `ensaio_2ciclos_chamadas.csv`, `ensaio_2ciclos_com_ritmo_chamadas.csv` | a Parada 1 |
| `scripts/test_*.py`, `falso.py` | os testes |

Para rodar os testes:

```
/tmp/rdagent_ciclo/venv/bin/python -m pytest experiments/rdagent_ciclo/scripts -p no:cacheprovider
```
