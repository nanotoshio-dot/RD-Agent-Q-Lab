# Pesquisa de estratégias: fundação (etapa 1)

Especificação em `FUNDACAO.md` (sha256 conferido: `f84cf1e1…ab63`). É só pesquisa: nada no robô nem nas ferramentas muda.

**Etapa 1 pronta.** Dados, sinais e dois simuladores testados. Nenhum número de desempenho com dados reais foi calculado, impresso ou salvo nesta etapa. A etapa 2 roda o plano (`plano.json`) quando ele chegar.

## O que está pronto

### Dados (`scripts/dl.py`, `scripts/build.py`, `scripts/renames.py`)

- Yahoo diário de 1999-01-01 a 2026-11-28, com dividendos e desdobramentos: 1005 tickers pedidos, 730 com série.
- Calendário: pregões do SPY de 2000-01-03 a 2026-11-27 (6767).
- Painéis ajustados (abertura, máxima, mínima, fechamento, volume), como o `build.py` dos testes anteriores.
- Preços nominais (`nominal_open`, `nominal_close`): o preço do Yahoo vezes as razões de todos os desdobramentos posteriores. Conferido em NVDA (2024-06-07: 1208,88), AAPL (2020-08-28: 499,23), AMZN, GOOGL e TSLA em 2022.
- Taxa livre de risco: `^IRX` / 100, preenchida para a frente, mínimo zero.
- Composição do S&P 500 dia a dia (`dados/sp500_ticker_start_end.csv`), com as trocas de ticker juntadas. Foram aplicadas 27 trocas (lista em `resultados/cobertura.json`).

### Cobertura (`resultados/cobertura.json`)

O Yahoo não guarda a série da maioria das empresas que saíram da bolsa. Por isso o universo "do dia" ainda perde parte das empresas antigas:

| 30 de junho | Membros no arquivo | Com preço no dia |
|---|---|---|
| 2005 | 496 | 273 |
| 2010 | 499 | 342 |
| 2016 | 505 | 406 |
| 2020 | 505 | 456 |
| 2026 | 503 | 497 |

O viés de sobrevivência diminui em relação aos testes anteriores, mas não some: quanto mais antigo o ano, maior. Os números exatos de cada ano, as 351 passagens de membros sem dados e as trocas aplicadas estão no JSON.

### Universos

- `PIT`: membro no dia, com fechamento no dia e pelo menos 252 fechamentos até ali.
- `ATUAL`: os membros de hoje em todas as datas, com pelo menos 252 fechamentos.
- `NEGOCIAVEL`: `PIT` e na lista `dados/negociaveis.txt` (348 ações, todas no painel).

### Sinais (`scripts/signals.py`, `scripts/common.py`, `scripts/lib.py`)

- `ML`: o modelo do pré-registro (`rdcal_china/preregistro.json`), treinado nas linhas `PIT` desde 2010, refeito todo ano de 2016 a 2026 com a folga de 1+10 pregões, notas só para linhas `PIT`.
- `ML_ENS`: o mesmo com 10 sementes (42 a 51), média dos z-scores diários.
- `ML_ATUAL`: como em `rdcal_saidas` (dados desde 2009, as 493 ações atuais, treinado e pontuado nelas).
- `MOM_12_1`, e a função `make_score` para montar notas com retornos de 21, 63 e 126 pregões e volatilidade de 20 e 60.
- Regimes do `^GSPC`: `SMA200_ON` e `SMA10M_ON`.

### Simulador 1: `scripts/sim.py`

Parte do `ea_sim.py` de `rdcal_alvo8` (copiado ao lado, sem mudança). Acrescenta: tamanho da lista e posto de venda, tamanho da posição e limites, saídas opcionais, regime, lote mínimo com preço nominal, financiamento pela taxa livre de risco mais um acréscimo, fração investida por dia e contagem de compras puladas por motivo.

Testes, todos passam:
- `test_sim.py`: cada função nova em caminhos de preço feitos à mão, e igualdade com o `ea_sim` de `rdcal_alvo8` num painel sintético (V1, V5 e V7, cenários A e C, dois custos): maior diferença abaixo de 1e-9.
- `old_test_ea_sim.py`, `old_test_saidas.py`, `old_test_alvo8.py`: os testes antigos, copiados, rodando contra o `sim.py`.

### Simulador 2: `scripts/alloc.py`

Carteiras por peso-alvo (ETFs, regras de tendência): pesos decididos no fechamento e negociados na abertura seguinte, custo por ativo, financiamento, faixa de rebalanceamento e lote mínimo. `test_alloc.py` passa (pesos atingidos, custos, financiamento no fim de semana, faixa, lote arredondado para baixo, e igualdade com o `sim.py` para uma posição).

### Rodar em paralelo: `scripts/runner.py`

Recebe uma lista de configurações, roda em 4 processos e grava um CSV. Uma rodada de 7 anos leva cerca de 0,4 s (`test_runner.py`, em painel sintético).

## Leituras que fiz da especificação

- **Troca de ticker.** Vale quando o ticker antigo não tem série própria no Yahoo, ou tem uma série sem nenhum fechamento no período (o ticker hoje é de outra empresa, como FB e LB), e a série do sucessor cobre pelo menos 90% do período.
- **IR.** Os dias de IR antes de 2020-03-03 são a antiga Ingersoll Rand e usam a série de TT, como dizem os comentários de `us_market_data.py`.
- **UA.** As 11 barras antes de 2016-04-08 foram apagadas (`FOREIGN_BARS`). GOOG e GOOGL não precisaram de ajuste: o arquivo já chama as ações classe A de GOOGL.
- **Não acrescentei trocas fora das listas.** Ficam sem histórico de membro, por exemplo, HCP/PEAK (hoje DOC) e WYND (hoje TNL).
- **Sem stop** (`stop=None`): o risco aberto da posição conta como o valor inteiro dela. Com o limite de risco padrão de 8% cabe uma posição só; o plano deve desligar o limite nesse caso.
- **Limites de risco e margem**: quando um deles barra uma compra, o robô para de comprar naquele dia, como no `ea_sim`. O lote pequeno demais pula só aquela ação.
- **`hold_days`** conta dias corridos, como antes. Há também `hold_sessions`, em pregões.
- **`alloc.py`**: uma linha de pesos toda vazia significa "sem decisão"; só há negócio no pregão seguinte a uma decisão. Peso-alvo zero vende tudo, mesmo dentro da faixa. Só posições compradas.
- **`ML_ATUAL`** usa a lista de `rdcal_china/dados/sp500_atual.txt` e dados desde 2009, para repetir `rdcal_saidas`. A máscara `ATUAL` usa os membros atuais do arquivo de composição.

## Arquivos

- `scripts/`: `dl.py`, `renames.py`, `build.py`, `lib.py`, `common.py`, `signals.py`, `sim.py`, `ea_sim.py`, `alloc.py`, `runner.py` e os testes.
- `resultados/cobertura.json` e `resultados/sinais_sanidade.json` (formatos, datas e contagens dos sinais; nenhum desempenho).
- Trabalho em `/tmp/godmode` (não vai para o repositório).
