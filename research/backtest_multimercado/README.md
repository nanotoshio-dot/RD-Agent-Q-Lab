# Backtest multi-mercado (pré-registrado)

Teste de 2 regras de entrada (R1 tendência: rompimento de 20 dias + SMA50/200; R2 reversão: RSI(2) + SMA200) com a gestão de risco do robô multi-mercado, em 45 ativos (Yahoo, diário, 2010-01-01 a 2026-11-27).

Resultado: **nenhuma regra passou** nos critérios pré-registrados (retorno > 0 nos dois períodos, Sharpe >= 0,5, vencer >= 95/100 aleatórias, MDD <= 25%, estresse > 0).

## Arquivos
- `code/dl.py` — baixa os dados (API v8 chart do Yahoo) para `/tmp/rdmulti/data`.
- `code/prep.py` — limpeza dos preços (gera `clean.pkl`, `limpeza.csv`, `limpeza_log.txt`).
- `code/bt.py` — indicadores, motor de simulação e controle aleatório.
- `code/run.py` — roda tudo (períodos 2010-2019, 2020-2026, 2010-2026; custo base e estresse x2; com e sem trava; 100 aleatórias por regra, seeds R1 1000-1099, R2 2000-2099) e grava `resultados.json`.
- `resultados.json` — números completos, incluindo resultado por grupo e SPY comprar-e-segurar.

## Como reproduzir
Os scripts usam caminhos fixos em `/tmp/rdmulti`:
```
mkdir -p /tmp/rdmulti/data && python3 code/dl.py && python3 code/prep.py && python3 code/run.py
```
Os dados brutos não estão no repositório. Baixar de novo pode dar números um pouco diferentes se o Yahoo revisar o histórico.
