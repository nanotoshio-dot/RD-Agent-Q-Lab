"""Module 4 preparation that needs no new package: copy the provider and cache the membership sources."""
import shutil, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
import pandas as pd
sys.path.insert(0, "/home/reina/Projetos/RD-Agent-Q-Lab")
from rdagent.app.us_market_data import SP500_URL, fetch, fetch_ndx_members, sp500_spans, spans_from_daily_members

source, target = Path.home() / ".qlib/qlib_data/us_data", Path.home() / ".qlib/qlib_data/us_data_2026"
sources = target / "_sources"
t0 = time.time()
if not target.exists():
    shutil.copytree(source, target)
    sources.mkdir()
    print(f"copiado em {time.time()-t0:.0f}s", flush=True)
cutover = (target / "calendars" / "day.txt").read_text().split()[-1]
(sources / "cutover.txt").write_text(cutover + "\n")
csv_text = fetch(SP500_URL).decode()
(sources / "sp500_ticker_start_end.csv").write_text(csv_text)
print("S&P 500 periodos:", len(sp500_spans(csv_text)), flush=True)
cache = sources / "ndx_daily"; cache.mkdir(exist_ok=True)
days = [d.date().isoformat() for d in pd.bdate_range(pd.Timestamp(cutover) + pd.Timedelta(days=1), date.today().isoformat())]
with ThreadPoolExecutor(max_workers=4) as pool:
    daily = dict(zip(days, pool.map(lambda d: fetch_ndx_members(d, cache), days)))
trading = {d: m for d, m in daily.items() if m}
spans = spans_from_daily_members(trading)
print(f"Nasdaq 100: {len(days)} dias uteis consultados, {len(trading)} com membros, {len(spans)} periodos, {len({s[0] for s in spans})} ativos", flush=True)
print(f"primeiro/ultimo dia com membros: {min(trading)} / {max(trading)} | membros no ultimo dia: {len(trading[max(trading)])}", flush=True)
print(f"FIM em {time.time()-t0:.0f}s", flush=True)
