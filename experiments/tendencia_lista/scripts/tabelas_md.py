# Prints the README tables (markdown, Portuguese number format) from resultados/tl.json and mercados_tl.csv.
import os, json
import pandas as pd
EXP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = json.load(open(f'{EXP}/resultados/tl.json')); R = J['results']; M = J['mix']; C = J['criteria']; I = J['information_only']
CANDS = ['FX_LS', 'FX_LF', 'IDX_LS', 'IDX_LF', 'OUT_LS', 'OUT_LF', 'ALL_LS', 'ALL_LF']
NOME = {'FX_LS': 'Moedas, compra e venda', 'FX_LF': 'Moedas, só compra', 'IDX_LS': 'Índices, compra e venda', 'IDX_LF': 'Índices, só compra',
        'OUT_LS': 'Energia, metais e cripto, compra e venda', 'OUT_LF': 'Energia, metais e cripto, só compra', 'ALL_LS': 'As três abas, compra e venda',
        'ALL_LF': 'As três abas, só compra', 'BH_FX': 'Sempre comprado: moedas', 'BH_IDX': 'Sempre comprado: índices', 'BH_OUT': 'Sempre comprado: energia, metais e cripto',
        'BH_ALL': 'Sempre comprado: as três abas', 'IDX_FUT': 'Segurar o S&P 500 (IDX_FUT)', 'T1': 'S&P 500 só acima da média (T1)'}
pc = lambda x, d=1: ('%+.*f%%' % (d, x * 100)).replace('.', ',')
pp = lambda x, d=1: ('%.*f%%' % (d, x * 100)).replace('.', ',')
nm = lambda x, d=2: ('%.*f' % (d, x)).replace('.', ',')
sn = lambda b: 'sim' if b else '**não**'


def main_table(per):
    print(f'\n| | Retorno ao ano | Sharpe | Queda máxima | Meses positivos | Retorno ao ano no estresse |\n|---|---|---|---|---|---|')
    for c in CANDS + ['BH_FX', 'BH_IDX', 'BH_OUT', 'BH_ALL', 'IDX_FUT', 'T1']:
        x = R[f'{c}|{per}']; b = x['base']; s = x.get('stress'); n = f'**{c}** ({NOME[c]})' if c in CANDS else NOME[c]
        print(f"| {n} | {pc(b['scaled']['ann_return'])} | {nm(b['unscaled']['sharpe'])} | {pp(b['scaled']['max_drawdown'])} | {pp(b['monthly_scaled']['positive_months'], 0)} | "
              f"{pc(s['scaled']['ann_return']) if s else ''} |")


for per in ('P1', 'P2'): print('\n###', per); main_table(per)

print('\n### criterios\n| Critério | ' + ' | '.join(CANDS) + ' |\n|' + '---|' * 9)
g = lambda c, p, cost, k, sc='unscaled': R[f'{c}|{p}'][cost][sc][k]
print('| N1. Retorno acima de zero e Sharpe de 0,30 ou mais, nos dois | ' + ' | '.join(f"{sn(C[c]['N1']['holds'])}: {nm(g(c, 'P1', 'base', 'sharpe'))} e {nm(g(c, 'P2', 'base', 'sharpe'))}" for c in CANDS) + ' |')
print('| N2. Retorno acima de zero no estresse, nos dois | ' + ' | '.join(f"{sn(C[c]['N2']['holds'])}: {pc(g(c, 'P1', 'stress', 'ann_return', 'scaled'))} e {pc(g(c, 'P2', 'stress', 'ann_return', 'scaled'))}" for c in CANDS) + ' |')
print('| N3. Sharpe acima de 90% dos sorteios, nos dois | ' + ' | '.join(
    f"{sn(C[c]['N3']['holds'])}: acima de {pp(R[f'{c}|P1']['null']['share_of_null_below'], 0)} e de {pp(R[f'{c}|P2']['null']['share_of_null_below'], 0)}" for c in CANDS) + ' |')
print('| N4. A mistura melhora o Sharpe e a queda do índice, nos dois | ' + ' | '.join(
    f"{sn(C[c]['N4']['holds'])}: " + ' e '.join(f"{nm(M[f'{c}|{p}']['mix']['sharpe'])} contra {nm(M[f'{c}|{p}']['idx_fut_same_window']['sharpe'])}" for p in ('P1', 'P2')) for c in CANDS) + ' |')
print('| N5. A mistura ganha do índice em 80% das reamostragens de 2020-2026 | ' + ' | '.join(f"{sn(C[c]['N5']['holds'])}: {pp(C[c]['N5']['P2'], 0)}" for c in CANDS) + ' |')
print('| N6. Sozinha, Sharpe acima do índice, nos dois | ' + ' | '.join(
    f"{sn(C[c]['N6_alone']['holds'])}: " + ' e '.join(f"{nm(g(c, p, 'base', 'sharpe'))} contra {nm(M[f'{c}|{p}']['idx_fut_same_window']['sharpe'])}" for p in ('P1', 'P2')) for c in CANDS) + ' |')
print('| **Veredicto** | ' + ' | '.join('**' + C[c]['verdict'].replace('_', ' ').replace('NAO', 'NÃO') + '**' for c in CANDS) + ' |')
for c in CANDS: print(f"- **{c}:** falham {', '.join(x.replace('_alone', '') for x in C[c]['failed'])}.")

print('\n### mistura\n| | Sharpe da mistura / índice, P1 | Queda da mistura / índice, P1 | Sharpe, P2 | Queda, P2 | N5 em P1 | Correlação com o índice (P1, P2) |\n|---|---|---|---|---|---|---|')
for c in CANDS:
    a, b = M[f'{c}|P1'], M[f'{c}|P2']
    print(f"| {c} | {nm(a['mix']['sharpe'])} / {nm(a['idx_fut_same_window']['sharpe'])} | {pp(a['mix']['max_drawdown'])} / {pp(a['idx_fut_same_window']['max_drawdown'])} | "
          f"{nm(b['mix']['sharpe'])} / {nm(b['idx_fut_same_window']['sharpe'])} | {pp(b['mix']['max_drawdown'])} / {pp(b['idx_fut_same_window']['max_drawdown'])} | {pp(C[c]['N5']['P1_reported'], 0)} | "
          f"{nm(a['correlation_with_idx_fut'])}, {nm(b['correlation_with_idx_fut'])} |")

print('\n### nulo\n| | Sharpe, P1 | Sorteios P1: mediana / 90% | Sharpe, P2 | Sorteios P2: mediana / 90% |\n|---|---|---|---|---|')
for c in CANDS:
    a, b = R[f'{c}|P1'], R[f'{c}|P2']
    print(f"| {c} | {nm(a['base']['unscaled']['sharpe'])} | {nm(a['null']['median'])} / {nm(a['null']['p90'])} | {nm(b['base']['unscaled']['sharpe'])} | {nm(b['null']['median'])} / {nm(b['null']['p90'])} |")

print('\n### lados\n| Aba | Período | Sharpe compra e venda | Sharpe só compra | Lado comprado | Lado vendido | Exposição comprada / vendida |\n|---|---|---|---|---|---|---|')
for t in ('FX', 'IDX', 'OUT', 'ALL'):
    for p in ('P1', 'P2'):
        b = R[f'{t}_LS|{p}']['base']; k = b['k']
        print(f"| {t} | {p} | {nm(b['unscaled']['sharpe'])} | {nm(R[f'{t}_LF|{p}']['base']['unscaled']['sharpe'])} | {pc(k * b['long_legs_return_year'])} | {pc(k * b['short_legs_return_year'])} | "
              f"{pp(k * b['mean_long_exposure'], 0)} / {pp(k * b['mean_short_exposure'], 0)} |")
print({t: J['selling_side'][t]['answer'] for t in J['selling_side']})

print('\n### operacao\n| | Operações por ano (P1, P2) | Exposição média, sem escala | Fator de escala | Custo de operar ao ano | Acréscimos pagos ao ano | Juros e dividendos recebidos ao ano |\n|---|---|---|---|---|---|---|')
for c in CANDS + ['BH_FX', 'BH_IDX', 'BH_OUT', 'BH_ALL']:
    a, b = R[f'{c}|P1']['base'], R[f'{c}|P2']['base']; k = a['k']
    print(f"| {c} | {a['trades_year']:.0f}, {b['trades_year']:.0f} | {nm(a['mean_gross_exposure'])}, {nm(b['mean_gross_exposure'])} | {nm(k)} | {pp(k * a['trade_costs_pct_year'], 2)}, {pp(k * b['trade_costs_pct_year'], 2)} | "
          f"{pp(k * a['charges_paid_pct_year'], 2)}, {pp(k * b['charges_paid_pct_year'], 2)} | {pc(k * a['carry_received_pct_year'], 2)}, {pc(k * b['carry_received_pct_year'], 2)} |")

print('\n### meses\n| | Mês mediano (P1, P2) | Pior mês (P1, P2) | Meses de +10% ou mais (P1, P2) | Volatilidade ao ano (P1, P2) |\n|---|---|---|---|---|')
for c in CANDS + ['BH_ALL', 'IDX_FUT']:
    a, b = R[f'{c}|P1']['base'], R[f'{c}|P2']['base']; x, y = a['monthly_scaled'], b['monthly_scaled']
    print(f"| {c} | {pc(x['median_month'], 2)}, {pc(y['median_month'], 2)} | {pc(x['worst_month'])}, {pc(y['worst_month'])} | {x['months_plus10']}, {y['months_plus10']} | {pp(a['scaled']['vol'])}, {pp(b['scaled']['vol'])} |")

m = pd.read_csv(f'{EXP}/resultados/mercados_tl.csv')
print('\n### mercados\n| Aba | Mercado | Na aba, compra e venda (P1, P2) | Na aba, só compra (P1, P2) | Só o lado vendido (P1, P2) | Sozinho, Sharpe compra e venda (P1, P2) | Sozinho, Sharpe só compra (P1, P2) |\n|---|---|---|---|---|---|---|')
for (t, n), g in m.groupby(['tab', 'market'], sort=False):
    v = lambda mode, per, col: g[(g['mode'] == mode) & (g.period == per)][col].iloc[0]
    f = lambda mode, col, fmt: ', '.join('—' if pd.isna(v(mode, p, 'alone_sharpe')) else fmt(v(mode, p, col)) for p in ('P1', 'P2'))
    print(f"| {t} | {n} | {f('LS', 'contribution_year', lambda x: pc(x, 2))} | {f('LF', 'contribution_year', lambda x: pc(x, 2))} | {f('LS', 'contribution_short_year', lambda x: pc(x, 2))} | "
          f"{f('LS', 'alone_sharpe', nm)} | {f('LF', 'alone_sharpe', nm)} |")

print('\n### variantes (Sharpe P1, P2)\n| | Plano | Média de 100 | Média de 300 | Retorno de 252 pregões | Sem atraso | Moedas sem diferença de juros | Índice à vista | Cripto mais cara |\n|' + '---|' * 9)
for c in CANDS:
    f = lambda k: f"{nm(I[k][f'{c}|P1']['sharpe'])}, {nm(I[k][f'{c}|P2']['sharpe'])}" if f'{c}|P1' in I[k] else ''
    print(f"| {c} | " + ' | '.join(f(k) for k in ['main_for_comparison', 'signal_ma100', 'signal_ma300', 'signal_mom252', 'no_delay', 'fx_rate_difference_zero', 'idx_cash_cfd', 'crypto_financing_30_15']) + ' |')

L = I['account_size']
for sc in ('scaled', 'unscaled'):
    print(f'\n### conta ({sc})\n| | Período | Posições que cabem: US$ 1.000 / 5.000 / 10.000 | Retorno ao ano | Sharpe | Queda máxima |\n|---|---|---|---|---|---|')
    for c in CANDS:
        for p in ('P1', 'P2'):
            x = [L[f'{c}|{p}|{sc}|{e}'] for e in (1000, 5000, 10000)]
            print(f"| {c} | {p} | " + ' / '.join(pp(y['share_of_targets_held'], 0) for y in x) + ' | ' + ' / '.join(pc(y['ann_return']) for y in x) + ' | ' +
                  ' / '.join('—' if y['sharpe'] is None else nm(y['sharpe']) for y in x) + ' | ' + ' / '.join(pp(y['max_drawdown']) for y in x) + ' |')
print(J['tab_start']); print(J['ready_from']); print({k: round(v) for k, v in J['lot_value_usd_last'].items()})
