# RD-Agent rankings in MetaTrader 5 (demo accounts only)

> **No advantage has been demonstrated.** The ranking now comes from a calibrated model: Alpha20 plus nine price and
> volume features, a 10-day label and a small LightGBM, chosen on 2016-2019 only. In a single test on 2020-2026 it
> returned +30% a year against -4% for the old Alpha20 baseline and +14% for SPY, but it did not pass the
> pre-registered bar: the daily excess over SPY has t = 1.59 (needed 2.0) and the maximum drawdown was -66% (see
> `docs/research/calibration-2026-11-29.md`). The old baseline neither beat the market after costs on the S&P 500
> nor passed an out-of-sample test on China (`docs/research/market-validation-2026-11-26.md`); `RD_MODELO=baseline`
> still selects it. These tools exercise the pipeline on a demo account. They are not investment advice, and the
> experts refuse other account types.

## Files

| File | Purpose |
| --- | --- |
| `gerar_sinais.py` | Trains the calibrated model on the data in use and writes the top 20 of the last day (up to 10 `compra` longs and 10 `venda` shorts, disjoint, with a normalised `lado`/`peso`) |
| `atualizar_sinais.sh` | Runs it and copies the file to MetaTrader's common folder (`Common\Files\RD`) |
| `mql5/Experts/RD/RD_Sombra.mq5`, `RD_Demo.mq5` | Experts in this folder; the main multirule expert `RD_Multi_v2.mq5` lives in `tools/mt5_multi/` |
| `auto_atualizar.sh` | Daily job: rebuilds the US data, audits it, swaps it in, publishes the ranking |
| `auditar_dados.py` | The gate that decides whether rebuilt data may replace the data in use |
| `mql5/Experts/RD/RD_Sombra.mq5` | Records what it would buy or sell (side and weight from the ranking); it has no order code |
| `mql5/Experts/RD/RD_Demo.mq5` | Sends orders on a demo hedging account in USD, both sides of the ranking (on by default; it refuses other accounts) |
| `tests/teste_auto.sh` | Tests the daily job with a fake builder in a temporary folder (about 1 minute) |
| `pesquisa_ia.sh`, `pesquisa_ia.py` | Weekly job: the bot calls the AI (NVIDIA first, then Groq) and judges what it finds ([PESQUISA_IA.md](PESQUISA_IA.md)) |
| `juiz.py` | The judge's fixed rules: an AI factor joins the ranking only after passing twice on days the AI never saw |
| `fatores_ia.py` | Checks and runs the AI's factor code apart from everything else; feeds the approved factors to the ranking |
| `corte.py` | Copies the data in use up to a day: what the AI may see |
| `modelo.py` | The calibrated model, shared by the ranking and the judge |
| `chaves.py`, `gravar_chave.sh` | Keys of the AI providers, kept only on this computer |
| `atualizar_bot.sh` | Brings this computer to the version on GitHub and checks it; local changes go to a branch first |
| `tests/test_pesquisa_ia.py`, `tests/teste_atualizar_bot.sh` | Tests of the AI research and of the update, without calling any provider |

Runs in WSL2 with MetaTrader 5 on Windows. Messages are in Portuguese.

## Set up

1. Install the project (`.venv`), clone microsoft/qlib into `~/qlib-src`, put the original Qlib US data in
   `~/.qlib/qlib_data/us_data` (the daily job rebuilds from it, so keep it) and build the provider:

   ```bash
   python -m rdagent.app.us_market_data build --source ~/.qlib/qlib_data/us_data \
       --target ~/.qlib/qlib_data/us_data_2026
   ```
2. In MetaTrader: *File → Open Data Folder*, copy `mql5/Experts/RD` into `MQL5\Experts`, and compile both experts
   in MetaEditor.
3. Publish a ranking: `tools/rd_mt5/atualizar_sinais.sh`.
4. Attach one expert to any chart of a **demo** account.
   - `RD_Sombra` only writes `Common\Files\RD\rd_diario.csv`, with the side and weight of each signal.
   - `RD_Demo` shows a panel. It sends orders with *Enviar ordens* (`InpOperarDemo`, true by default) and algo
     trading allowed, buying or selling according to the ranking's `lado` and `peso` (`InpVender=true` enables
     shorts; `false` leaves only buys). Defaults: minimum lot, 20% stop against the entry (below a buy, above a
     sell), at most 5 positions, up to 10 entries a day per side, each position at most 50% and all positions at
     most 100% of equity, close a position after 10 days or when its ticker leaves the ranking on that side (so a
     daily update can change positions every day), ignore rankings older than 7 days. It only manages its own
     positions and records orders in `Common\Files\RD\rd_ordens.csv`. Files with 7 columns (old format) still
     work: they are read as `compra` with equal weights. Run it on one computer only. MetaTrader's *Algo Trading*
     button enables every expert: turn it off before logging into another account.
   - A file `Common\Files\RD\PARAR` stops **all** order activity of `RD_Demo`, closes and stop placement
     included; open positions keep only the stops already set at the broker.

## Daily update

`auto_atualizar.sh` asks for data up to the last NYSE trading day before today. It builds a new provider (1 to 2
hours, mostly Yahoo downloads), keeps the data in use unless the build finishes and passes the audit, keeps the
previous version as `us_data_2026_anterior`, postpones the swap while another reader is running, and deletes only
folders it created. It needs 6 GB free. Logs are in `~/.rdagent/rd_mt5`. While the weekly AI research is active
(`pesquisa_ia.py`), the daily job does not build or swap the data in use, but it still generates and publishes the
ranking; the research job waits for the daily job to finish before it starts.

Schedule it from PowerShell (replace `<distro>`, `<user>` and `<path>`), at a time before the US market opens.
A running task does not keep Windows awake, so the task runs a small script that asks Windows not to sleep while
the update runs:

```powershell
New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\RD" | Out-Null
@'
# keeps Windows from sleeping while the update runs
Add-Type -Name Energy -Namespace RD -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[RD.Energy]::SetThreadExecutionState([uint32]2147483649) | Out-Null
wsl.exe -d <distro> -u <user> -e <path>/tools/rd_mt5/auto_atualizar.sh
exit $LASTEXITCODE
'@ | Set-Content -Encoding ASCII "$env:LOCALAPPDATA\RD\atualizar.ps1"
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$env:LOCALAPPDATA\RD\atualizar.ps1`""
$t = New-ScheduledTaskTrigger -Daily -At 10:00
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName "RD sinais" -Action $a -Trigger $t -Settings $s
Start-ScheduledTask -TaskName "RD sinais"   # first run now
```

The task runs while the user is logged on (a locked screen counts). Closing the lid or pressing the power button
still suspends the computer, so keep it open and plugged in. A run missed while the computer was off or asleep
starts some minutes after it is available again; after logging off, start it by hand with
`Start-ScheduledTask -TaskName "RD sinais"`. The last result is in `Get-ScheduledTaskInfo -TaskName "RD sinais"`
and in `~/.rdagent/rd_mt5/auto_atualizar.log`. Remove it with
`Unregister-ScheduledTask -TaskName "RD sinais" -Confirm:$false`.

## Weekly AI research

Once a week the bot calls the AI by itself: RD-Agent proposes and codes new factors on data that stops a year
before the last trading day, and a judge with fixed rules decides whether they may join the ranking. A factor must
pass on that hidden year and again on the six months after it was frozen. With nothing approved, the ranking stays
the calibrated model alone. Set up (update, save a key, schedule), rules, kill switches and limits:
[PESQUISA_IA.md](PESQUISA_IA.md) (in Portuguese). The daily update keeps publishing the ranking while the research
runs (it skips building and swapping data); the research waits for the daily update to end.

**Known limit:** the data builder stops when more than a few current index members (1% of those it needs, at least
2) get no data from Yahoo. Three members already get none (KVUE, PSKY, WBD on 2026-11-26), so a few more would
stop the daily updates until the membership list changes. The window and `auto_build.log` name them.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `RD_PROJETO` | two folders above the scripts | Project root |
| `RD_PYTHON` | `$RD_PROJETO/.venv/bin/python` | Python of the project |
| `RD_DADOS` | `~/.qlib/qlib_data` | Qlib data folder |
| `RD_ESTADO` | `~/.rdagent/rd_mt5` | Logs, lock, list of builds, last ranking |
| `RD_MT5_COMUM` | `%APPDATA%\MetaQuotes\Terminal\Common\Files\RD` | Folder the experts read. Found through `cmd.exe`, or, when WSL cannot run Windows programs (after a hibernation), on the Windows disk if only one user has it |
| `RD_MARKET_THREADS` | `2` | Maximum native threads for Qlib, LightGBM and NumPy in the daily ranking, judge and research (also exported as `OMP`, `OPENBLAS`, `MKL`, `NUMEXPR` and `VECLIB` limits) |
| `RD_IA_MEM_MIN_MB` | `512` | Minimum `MemAvailable` (MB) required before and during each research part; below it the research stops cleanly, without falling back to another provider or judging |
| `RD_IA_SWAP_MIN_MB` | `128` | Minimum `SwapFree` (MB) for the same memory guard |
