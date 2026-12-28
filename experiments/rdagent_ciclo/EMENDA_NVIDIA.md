# Emenda ao plano: o ciclo também roda com a NVIDIA

Escrita em 2026-12-04, **antes de qualquer pedido à NVIDIA** e antes de qualquer ciclo dos 30. Os dois ensaios com o Groq ficam registrados como estão, em `EMENDA_GROQ.md` e em `resultados/`. A versão para máquina está em `plano.json`, na chave `emendas`.

## Por que

Os ensaios com o Groq mostraram que os 30 ciclos não cabem no plano grátis dele: um pedido passaria do limite de 8.000 tokens por minuto, e o limite de 200.000 tokens por dia esticaria a rodada para 9 a 13 dias. O usuário trouxe uma chave grátis do catálogo de APIs da NVIDIA (build.nvidia.com).

## O que muda

- **Fornecedor:** NVIDIA, plano grátis, endereço `https://integrate.api.nvidia.com/v1`.
- **Modelo de conversa: o mesmo dos ensaios do Groq**, `openai/gpt-oss-120b`, agora como `nvidia_nim/openai/gpt-oss-120b`. Assim os ensaios dos dois fornecedores se comparam.
- **A chave** fica no ambiente da sessão; o proxy de rede a coloca em cada chamada. Sem ela a rodada é recusada, e não há troca para outro fornecedor.

## Parâmetros de geração: os mesmos do Groq

- Temperatura 0,5 (o padrão do RD-Agent), nenhum esforço de raciocínio definido, resposta inteira (`CHAT_STREAM=False`), nenhum limite de saída pedido.
- **Modo JSON e janela de entrada:** a tabela do LiteLLM não conhece este modelo na NVIDIA. Sem ajuste, o RD-Agent deixaria de pedir o modo JSON e usaria outra janela para encurtar registros. O lançador copia para a NVIDIA a ficha que o LiteLLM tem deste modelo no Groq (modo JSON ligado, 131.072 tokens de entrada, 65.536 de saída), para que os pedidos saiam iguais.
- **Diferenças possíveis, decididas só pela sondagem e registradas aqui antes do ensaio:**
  - se a NVIDIA recusar o modo JSON, ele é desligado (`RDCICLO_MODO_JSON=nao`);
  - se o limite de saída padrão da NVIDIA cortar respostas, o limite de saída é fixado no máximo que ela permite.

## Embeddings: busca por sentido, com um modelo da NVIDIA

- No lugar do embaralhamento local de palavras, um modelo de embeddings da NVIDIA. A semelhança passa a ser de sentido. Ainda é diferente do artigo, que usa os embeddings da OpenAI.
- **Escolha do modelo, fixada agora e decidida só por disponibilidade:** usa-se `nvidia/llama-3.2-nv-embedqa-1b-v2`, que aceita textos mais longos e por isso corta menos. Se ele não responder na sondagem, usa-se `nvidia/nv-embedqa-e5-v5`. Nenhum resultado de ciclo entra nessa escolha.
- **`input_type=passage` para todos os textos.** A busca do RD-Agent compara textos do mesmo tipo.
- **`truncate=END`:** um texto longo demais tem o fim cortado, em vez de dar erro.
- **Como chega ao RD-Agent:** o servidor local do lançador ganha um modo de encaminhamento. O RD-Agent continua falando com `127.0.0.1`; o servidor repassa à NVIDIA em lotes de até 8 textos, guarda cada vetor em disco para não pedir duas vezes e conta os pedidos. O nome do modelo no RD-Agent é `litellm_proxy/rdciclo-nvidia/<modelo>`, diferente do nome do embaralhamento, para as memórias não se misturarem.

## Ritmo e paradas

O limite mais citado do plano grátis é de cerca de 40 pedidos por minuto. Esse número vem de fórum, não de documento oficial; a NVIDIA não publica limite de tokens.

- **Conversa:** até 20 pedidos por minuto. **Embeddings:** até 15 pedidos por minuto. Somados, 35.
- **Sem limite de tokens por minuto** do lado do lançador (`RDCICLO_TETO_TOKENS_MINUTO=0`), porque a NVIDIA não declara um.
- **HTTP 429:** espera o tempo do cabeçalho Retry-After mais 2 segundos (no mínimo 5; 60 quando o cabeçalho não vem) e repete. Até 40 esperas por pedido.
- **Chave recusada ou crédito esgotado (HTTP 401, 402 ou 403):** a rodada para na hora, com mensagem clara. Não há nova tentativa.
- **Pedido grande demais:** a rodada para, como no Groq. Nada é encurtado para caber.
- **Outras falhas:** `MAX_RETRY=10` e `RETRY_WAIT_SECONDS=20`, como antes.
- **Registro:** `chamadas.csv` para a conversa, como no Groq, e `embeddings.csv` para os embeddings.

## O que muda na leitura dos resultados

- O modelo de conversa é o mesmo dos ensaios do Groq; continua sendo um modelo aberto, e não o do artigo.
- Os embeddings mudam de escrita para sentido. Isso só afeta a escolha do fator de exemplo dado ao programador de fatores.
- A memória do programador de fatores guardada nos ensaios do Groq não é reaproveitada: o lançador a põe de lado quando o modelo de conversa ou o de embeddings muda.
- O plano grátis pode ter créditos que acabam. Se acabarem no meio dos 30 ciclos, a rodada para e isso é relatado.

## O que não muda

Os 30 ciclos, o corte dos dados em 2019-12-31, os períodos, o universo, a referência, os custos, os critérios, as paradas e as conferências.

## Resultado da sondagem (2026-12-04): não passou

- **A NVIDIA não oferece mais o modelo desta emenda.** O pedido mínimo a `openai/gpt-oss-120b` voltou com HTTP 410 e o aviso: "The model 'openai/gpt-oss-120b' has reached its end of life on 2026-09-03T08:00:00Z and is no longer available."
- **Os dois modelos de embeddings candidatos também não estão no catálogo** que a conta enxerga (31 modelos, listados em `resultados/sondagem_nvidia.json`).
- **A chave não foi conferida:** a recusa veio antes de a chave ser examinada, e a lista de modelos é pública.
- **Nenhum outro modelo foi chamado e nenhum ciclo rodou com a NVIDIA.** Trocar o modelo de conversa ou o de embeddings muda o que esta emenda fixou, e é decisão do usuário. Uma nova emenda, escrita antes de qualquer pedido ao modelo novo, deve dizer qual modelo e por quê.
- O código da NVIDIA (ritmo, paradas, encaminhamento de embeddings, sondagem) está pronto e testado sem rede, e serve a qualquer modelo do catálogo.

## Acréscimo de 2026-12-04: troca dos modelos por regra fixa

Escrito **antes de qualquer pedido a um modelo novo**. A decisão de seguir com a NVIDIA e a ordem dos candidatos vieram da sessão principal, dentro do pedido do usuário de fazer o possível para iniciar os testes; o usuário é avisado por ela.

### Por que

O `openai/gpt-oss-120b` saiu do catálogo da NVIDIA (HTTP 410, fim da vida em 2026-09-03). Com isso:

- **A comparação direta com os ensaios do Groq se perde.** Eles ficam registrados como estudo de viabilidade, fora dos 30 ciclos.
- **O que o plano exige continua valendo:** um modelo só nos 30 ciclos.

### Modelo de conversa: ordem fixa

A escolha é só por disponibilidade e formato. Nenhum resultado de ciclo entra nela.

1. `nvidia/nemotron-3-super-120b-a12b` (na ordem original da emenda era o `nemotron-3-ultra-550b-a55b`; a troca veio do commit de 2026-12-21, `ee7912e4`, antes de qualquer pedido a ele)
2. `moonshotai/kimi-k3.1-pro`
3. `mistralai/mistral-large-4-1t-a52b`

Fica o primeiro que passar nos quatro testes. Assim que um passa, os seguintes não são testados. Se nenhum passar, o trabalho para e isso é relatado.

- **(a)** responde com a chave;
- **(b)** no modo JSON, o conteúdo é JSON válido, sem texto de raciocínio misturado (raciocínio num campo separado é aceito);
- **(c)** um pedido curto de código (uma função pandas de um fator simples) volta com Python que compila e termina com `finish_reason` igual a `stop`;
- **(d)** esse pedido de código responde em até 120 segundos.

### Modelo de embeddings: ordem fixa

1. `nvidia/nemotron-3.5-embed-1b`
2. `nvidia/llama-3.2-nv-embedqa-1b-v1`
3. `nvidia/nv-embedqa-mistral-7b-v2`

Fica o primeiro que devolver vetores para 2 textos com `input_type=passage` e `truncate=END`. Se o modelo não aceitar um desses dois parâmetros, isso é registrado e ele é usado sem o parâmetro recusado.

### Geração

- Os mesmos parâmetros do Groq quando o modelo aceitar: temperatura 0,5, nenhum esforço de raciocínio definido, resposta inteira, nenhum limite de saída pedido, modo JSON ligado.
- **Ficha do modelo no LiteLLM:** a janela de contexto documentada do modelo escolhido, e não a do gpt-oss. Se eu não achar a documentação, vale um valor conservador: 32.768 tokens de janela, dos quais 8.192 reservados para a saída. O valor usado fica registrado abaixo, antes do ensaio.

### O que não muda

Ritmo, paradas e todo o resto desta emenda e do plano.

## Resultado da segunda sondagem (2026-12-04), registrado antes do ensaio

- **A chave funciona nesta sessão.**
- **Conversa: `nvidia/nemotron-3-super-120b-a12b`** (na sondagem original de 2026-12-04 foi o `nemotron-3-ultra-550b-a55b`, depois trocado pelo commit `ee7912e4`). Passou nos quatro testes: respondeu; devolveu JSON válido no modo JSON, com o raciocínio num campo separado; devolveu Python que compila, com `finish_reason` igual a `stop`; e o pedido de código levou 5,1 segundos. Os outros dois candidatos não foram testados.
- **Embeddings: `nvidia/nemotron-3.5-embed-1b`**, o primeiro da ordem. Devolveu vetores de 2.048 números para os 2 textos, aceitando `input_type=passage` e `truncate=END`. Os outros dois não foram testados.
- **Limite de saída:** o padrão da NVIDIA não cortou a resposta de código, então nenhum limite de saída é pedido.
- **Cabeçalhos de limite:** a NVIDIA não devolveu nenhum.
- **Ficha do modelo no LiteLLM: janela de 262.144 tokens, com 16.384 reservados para a saída.** A documentação da NVIDIA fala em até 1 milhão de tokens de contexto, mas a ficha do modelo no catálogo mostra o serviço configurado com 262.144, e não achei número oficial para a saída (terceiros dizem 16.384 e 65.000). Fiquei com os menores valores documentados. Com isso o RD-Agent só encurta um registro de simulação acima de cerca de 147 mil tokens; nos ensaios do Groq esse corte ficava em cerca de 39 mil.
- As medidas estão em `resultados/sondagem_nvidia.json`.

## Acréscimo de 2026-12-04: a rodada dos 30 ciclos com a NVIDIA é a que decide

Escrito depois do ensaio de 2 ciclos com a NVIDIA e **antes de iniciar os 30 ciclos**.

- **Esta é a rodada que decide:** os 30 ciclos do plano, com `nvidia/nemotron-3-super-120b-a12b` (na emenda original, `nemotron-3-ultra-550b-a55b`; trocado pelo commit `ee7912e4` antes de qualquer pedido ao modelo novo) e os embeddings `nvidia/nemotron-3.5-embed-1b`. Um modelo só nos 30 ciclos.
- **Uma rodada com o Groq grátis, se acontecer, será exploratória** e não decide nada sozinha.
- **A Parada 1 foi cumprida:** o ensaio de 2 ciclos passou sem recusa, espera ou erro, e a projeção cabe nas 48 horas do lançador (de 1 a 3 horas). O OK do usuário para seguir aos 30 ciclos nessas condições me chegou pela sessão principal.
- **A rodada começa do zero,** em pasta própria (`~/.rdagent/rdagent_ciclo_nvidia30`): a memória do programador de fatores, o cache e as pastas de trabalho dos ensaios não são reaproveitados.
- **Código fixo:** a rodada usa uma cópia do código no commit em que começou; o commit fica registrado em `resultados/`.
- **Progresso:** ao fim de cada ciclo, uma linha em `resultados/progresso_nvidia_30ciclos.csv` (pedidos, tokens, esperas e contagem de fatores; nenhuma métrica de resultado).
- **Se o processo morrer,** a rodada é retomada do último ponto salvo pelo RD-Agent, sem recomeçar, e isso é relatado.
- **Depois dos 30 ciclos vem a Parada 2 do plano** (a auditoria dos fatores). A conferência de 2020 em diante não é feita agora.
