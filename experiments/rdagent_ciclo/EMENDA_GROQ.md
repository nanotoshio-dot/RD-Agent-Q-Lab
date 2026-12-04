# Emenda ao plano: o ciclo roda com o Groq

Escrita em 2026-12-04, **antes de qualquer ciclo**. Até aqui nenhum ciclo rodou e nenhum resultado foi visto. A versão para máquina está em `plano.json`, na chave `emendas`.

## O que muda

- **Provedor do modelo de linguagem:** Groq, no lugar da OpenAI.
- **Modelo de conversa:** `groq/openai/gpt-oss-120b`, um modelo aberto.
- **Motivo:** o usuário pediu o teste com o plano grátis do Groq, que já tem.
- **OpenAI e Ollama continuam documentados** em `config/env.exemplo`, como alternativas. Se faltar a chave do Groq, a rodada é recusada: não há troca escondida para um provedor pago.

## Embeddings: servidor local

A conta do Groq não lista modelo de embeddings. No ciclo de fatores, os embeddings só servem ao programador de fatores (CoSTEER), em dois usos: escolher **um** fator já aceito para servir de exemplo e procurar textos idênticos na memória dele.

- A rodada usa um servidor local de embeddings, escrito só com a biblioteca padrão do Python. Ele atende em `127.0.0.1`, numa porta escolhida pelo sistema, só enquanto a rodada dura.
- Nome do modelo: `litellm_proxy/rdciclo-hash-1024-v1`. O vetor tem 1.024 números e vem de um embaralhamento (hash) das palavras, dos pares de palavras e de pedaços de 3 a 5 letras do texto.
- **Ressalva:** a semelhança é de escrita, não de sentido. Num teste de rascunho, contra um fator de momento de 20 dias, uma paráfrase teve 0,640 e um fator de volatilidade de 20 dias, sem relação, teve 0,630. Ou seja, quase não separa.
- **O que piora:** só a escolha do fator de exemplo dado ao programador. Hipóteses, avaliação, poda, simulação e retorno ao ciclo não usam embeddings.
- É diferente do artigo do RD-Agent, que usa os embeddings da OpenAI.

## Limites medidos no plano grátis (2026-12-04)

Lidos nos cabeçalhos de um pedido mínimo a `openai/gpt-oss-120b`:

| Limite | Valor |
|---|---|
| Pedidos por dia | 1.000 |
| Tokens por minuto | 8.000 |
| Tokens por dia | não aparece nos cabeçalhos; o Groq costuma informá-lo na mensagem de recusa e na página Limits do painel |

Um pedido sozinho acima de 8.000 tokens é recusado (HTTP 413), e esperar não resolve. Num teste, um pedido de 15.084 tokens foi recusado assim. Os pedidos mínimos mostraram que o Groq aceita, para este modelo, `temperature`, `max_tokens`, `max_completion_tokens`, `seed`, `reasoning_effort`, `response_format` em modo JSON, `frequency_penalty`, `presence_penalty` e `stream`.

## Regras de espera e de parada, fixadas agora

- **Recusa por limite (HTTP 429):** o lançador espera o tempo que o Groq informa, mais 2 segundos (no mínimo 5 segundos), e repete o mesmo pedido. Até **40 esperas por pedido**; cada espera pode durar até **25 horas**, para atravessar o limite diário.
- **Pedido grande demais (HTTP 413):** a rodada **para na hora**, com uma mensagem que diz o tamanho do pedido e o limite. Não há nova tentativa e nada é encurtado para caber.
- **Outras falhas:** continuam `MAX_RETRY=10` e `RETRY_WAIT_SECONDS=20`, como antes.
- **Resposta inteira, sem transmissão aos pedaços** (`CHAT_STREAM=False`): assim o lançador lê a contagem de tokens e os cabeçalhos de limite que o Groq devolve.
- **`litellm.drop_params = True`:** se o Groq deixar de aceitar algum parâmetro opcional, ele é retirado em vez de derrubar a rodada.
- **Registro:** cada pedido de conversa vai para um arquivo CSV na pasta da rodada, com hora, tipo de pedido, tokens de entrada, tokens de saída e situação.
- Nenhum limite de tamanho de entrada (`CHAT_TOKEN_LIMIT`) é posto para fazer os pedidos caberem.

## O que muda na leitura dos resultados

- **O modelo é aberto, e não o do artigo.** Um resultado negativo aqui não decide se o método funciona com um modelo mais capaz. Um resultado positivo continua dependendo das conferências do plano.
- **A rodada pode se estender por dias**, por causa dos limites por minuto e por dia. O tempo máximo de 48 horas por rodada continua valendo; se os 30 ciclos não couberem nele, isso será informado na Parada 1, antes de qualquer decisão.
- **O custo é zero.** O valor em dólares que o RD-Agent registra passa a ser só uma conta pela tabela de preços, não um gasto. O limite de US$ 50 no provedor deixa de ser necessário enquanto o plano for o grátis.
- A Parada 1 passa a informar, além do tempo por ciclo: pedidos e tokens por ciclo, o maior pedido, as esperas e a duração estimada dos 30 ciclos.

## O que não muda

Todo o resto do plano: os 30 ciclos, os períodos, o universo, a referência, os custos, os critérios, as paradas e as conferências.

## Acréscimo de 2026-12-04: ritmo abaixo do limite por minuto

Escrito **depois do primeiro ensaio de 2 ciclos** e antes de qualquer ciclo dos 30, a pedido do usuário. É um ajuste de ritmo: não muda nenhuma regra do plano nem o que o modelo lê.

- **O que faz:** antes de cada pedido de conversa, o lançador espera o que for preciso para que a soma dos tokens dos últimos 60 segundos fique em até **7.777** (`RDCICLO_TETO_TOKENS_MINUTO`), abaixo do limite de 8.000 por minuto.
- **Como conta:** reserva os tokens de entrada estimados (contador do LiteLLM) mais o limite de saída pedido, se houver. Quando a resposta chega, troca a reserva pelo que o Groq contou, entrada mais saída. Um pedido recusado não conta.
- **Limite de saída:** o RD-Agent não pede limite de saída (`CHAT_MAX_TOKENS` não é definido), então **nenhum teto de saída foi posto**. No primeiro ensaio, um pedido de 7.146 tokens de entrada com 1.713 de saída foi aceito; logo o Groq não reserva saída quando ela não é pedida.
- **O que não resolve:** um pedido que sozinho passa do limite. A parada do HTTP 413 continua igual.
- **As esperas do HTTP 429 continuam**, como reserva: a estimativa de tokens pode errar um pouco.
- **Por que agora:** no primeiro ensaio, sem este ajuste, 28 dos 54 envios foram recusados com 429 antes de passar. Com o ritmo, o lançador espera antes de enviar em vez de bater no limite.

## Acréscimo de 2026-12-04: os limites do painel e a parada pelo limite diário

Escrito depois dos dois ensaios de 2 ciclos e antes de qualquer ciclo dos 30. Não muda nenhuma regra do plano.

- **Limites da conta, lidos pelo usuário no painel do Groq**, para `openai/gpt-oss-120b`: 30 pedidos por minuto, 1.000 pedidos por dia, 8.000 tokens por minuto e **200.000 tokens por dia**. O segundo ensaio viu o mesmo número numa recusa do Groq (TPD: Limit 200000).
- **Parada pelo limite diário:** quando o Groq recusa um pedido pelo limite de tokens por dia e pede uma espera maior que **30 minutos** (`RDCICLO_ESPERA_MAXIMA_DIARIA_S=1800`), a rodada é encerrada de forma limpa, sem gastar tentativas. Com espera de até 30 minutos, o lançador espera e segue.
- **Isto substitui**, só para o limite diário, a espera de até 25 horas fixada acima. Para os outros limites nada muda.
- **Nota honesta:** no segundo ensaio a espera pedida foi de 545 segundos, abaixo dos 30 minutos. Por esta regra a rodada teria esperado; eu a interrompi à mão, antes de a regra existir.
- Não há troca de modelo nem de provedor para contornar o limite.
