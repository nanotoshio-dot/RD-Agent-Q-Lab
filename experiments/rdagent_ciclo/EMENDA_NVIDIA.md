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
