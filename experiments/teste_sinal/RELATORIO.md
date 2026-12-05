# Relatório — o modelo calibrado tem sinal fora da amostra?

## Situação: **NÃO EXECUTADO — bloqueado na montagem dos dados** (2026-12-05)

Não há veredito PASSA/REPROVA: o teste não rodou sobre os dados reais. Nenhum número do modelo real foi visto.

## A pergunta

O modelo de ranking diário do robô (Alpha20 + 9 fatores de preço e volume, rótulo de 10 dias, LightGBM de 26 árvores,
treino desde 2010) acerta a ordem das ações do S&P 500 melhor que o acaso, ano após ano, em dados que não viu?

## A regra (escrita antes, em `PROTOCOLO.md`, sem mudança)

PASSA se o IC médio diário for positivo com p < 0,05 (bootstrap em blocos de 20 pregões) em pelo menos 10 dos 15
anos de 2012 a 2026 **e** o IC médio agregado for positivo com t de Newey-West (20 defasagens) > 2. Senão, REPROVA.
A checagem econômica (top-20 contra peso igual e SPY, bruto, com 0,10% por lado e com CFD a 7,8% ao ano) é só
informativa.

## Segunda tentativa (2026-12-05, outra sessão na nuvem): bloqueada no Yahoo

Desta vez a rede liberou o que faltava, e estes passos funcionaram:

- ambiente Python 3.11 do projeto (`.venv`, `pip install -e . pyqlib lightgbm` + `yahooquery`);
- `~/qlib-src` clonado do github.com, na tag v0.9.7 (os scripts da v0.9.8/main importam
  `qlib.utils.pickle_utils`, que o pyqlib 0.9.8 do PyPI não tem; o coletor do Yahoo dos EUA é o mesmo nas duas);
- dados originais do Qlib dos EUA baixados (`qlib_data_us_1d_latest.zip`, 8994 ações, calendário até 2020-11-10);
- composição diária do Nasdaq 100 (indexes.nasdaqomx.com): 1523 pregões com membros;
- lista ponto a ponto do S&P 500 (raw.githubusercontent.com).

A montagem parou ao baixar os preços do Yahoo depois de 2020-11-10:

| O que | Endereço | Resultado |
|---|---|---|
| Sessão do Yahoo (o `yahooquery`, usado pelo coletor do Qlib, abre a página antes de pedir preços) | finance.yahoo.com | 403 do proxy: "no rule or network setting allows this host" |
| Preços diários | query2.finance.yahoo.com / query1.finance.yahoo.com | 429 "Too Many Requests" (resposta do próprio Yahoo) |

Sem nova tentativa nem desvio. Para rodar aqui, a rede precisa liberar `finance.yahoo.com` (e o Yahoo precisa
aceitar as consultas); ou então rodar `rodar.sh` no computador do robô. `rodar.sh` agora também funciona sem os
dados em uso (`us_data_2026` vira opcional: só servia de cache do Yahoo e de referência da auditoria).

## Por que não rodou (primeira tentativa)

Para montar os dados "como o robô monta" (`rdagent.app.us_market_data build`), são precisos três coisas que a
rede desta sessão recusou (resposta 403 do proxy, sem nova tentativa nem desvio):

| O que | Endereço | Resultado |
|---|---|---|
| Dados originais do Qlib dos EUA (`~/.qlib/qlib_data/us_data`, com o histórico das empresas que saíram da bolsa) | qlibpublic.blob.core.windows.net e github.com (releases) | 403: "no rule or network setting allows this host" / github.com 403 |
| Clone do microsoft/qlib (`~/qlib-src`, traz o coletor do Yahoo e o `dump_bin.py`) | github.com | 403 |
| Composição diária do Nasdaq 100 (a montagem falha sem ela) | indexes.nasdaqomx.com | 403: "no rule or network setting allows this host" |

Yahoo e a lista ponto a ponto do S&P 500 (raw.githubusercontent.com) estavam liberados. Montar os dados só com o
Yahoo não serve: ele não tem as empresas que saíram da bolsa, e o teste ficaria com viés de sobrevivência — o que o
protocolo proíbe.

## Tabela por ano

| Ano | IC médio | p | Positivo e p<0,05 |
|---|---|---|---|
| 2012 … 2026 | não medido | — | — |

## O que foi feito e está pronto para rodar

- `PROTOCOLO.md`: o protocolo pré-registrado.
- `teste_sinal.py`: o teste inteiro. Usa as funções do próprio robô (`modelo.qlib_config`, `modelo.train`,
  `modelo.predict`), então o modelo é exatamente o do ranking (sem os fatores da IA). Escreve `RELATORIO.md`,
  `ic_por_ano.csv`, `ic_diario.csv`, `economico.csv` (por ano e por período), `carteira_periodos.csv` e `resumo.json`.
- `rodar.sh`: no computador do robô (que já tem `us_data` e `~/qlib-src`), monta um provedor novo até 2026-12-04,
  audita com `auditar_dados.py` e roda o teste, sem mexer nos dados em uso.
- Conferência em dados sintéticos (`provedor_sintetico.py`, resultados em `verificacao_sintetica/`): com um sinal
  plantado o teste o encontra em todos os anos (IC ≈ 0,43, t ≈ 46); sem sinal, 0 de 15 anos aprovados, IC
  agregado 0,001, t = 0,25 → REPROVA. Ou seja, o teste não inventa sinal onde não há.

## O que isso quer dizer (para quem não é técnico)

1. Ainda não sabemos se o modelo tem sinal: o teste está pronto, mas faltaram os dados.
2. Os dados certos (com as empresas que já saíram da bolsa) só existem no seu computador ou em sites que esta sessão não pôde acessar.
3. A regra de aprovação já está escrita e não muda depois do resultado — isso evita "ajustar" a conclusão.
4. Para rodar: no computador do robô, `experiments/teste_sinal/rodar.sh` (leva algumas horas).
5. Até lá, trate o robô como antes: só conta demo.
