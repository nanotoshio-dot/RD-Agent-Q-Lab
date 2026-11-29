"""Write the RD model's latest ranking to the signal file the RD_Sombra expert reads.

Usage: python -I exportar_sinais.py PRED_PKL MARKET TOPK OUTPUT_CSV
PRED_PKL is the pred.pkl of an RD/Qlib backtest. The file only lists what the model ranks highest on its
last day; it is no recommendation, and the expert that reads it sends no order.
"""

import sys

import pandas as pd

pred_path, market, topk, output = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
pred = pd.read_pickle(pred_path)
day = pred.index.get_level_values("datetime").max()
scores = pred.xs(day, level="datetime").iloc[:, 0].dropna().sort_values(ascending=False, kind="stable")
top = scores.head(topk)
rows = pd.DataFrame(
    {
        "data_sinal": day.date().isoformat(),
        "mercado": market,
        "posicao": range(1, len(top) + 1),
        "simbolo": top.index,
        "nota": [f"{value:.6f}" for value in top],
        # how many names share this score: above 1 the model does not tell them apart
        "empatados": [int((scores == value).sum()) for value in top],
    }
)
rows.to_csv(output, index=False, encoding="ascii")
print(f"{len(rows)} sinais de {day.date()} gravados em {output}")
