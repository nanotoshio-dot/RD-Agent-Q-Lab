"""Run one Qlib factor template of a given project checkout for one market, as the factor runner does.

Usage: python -I run_template.py LABEL MARKET PROVIDER DATES TEMPLATE [COMBINED_PARQUET]
DATES: train_start,train_end,valid_start,valid_end,test_start,test_end
The templates come from RD_PROJECT (default: the fix worktree). Writes exp_<LABEL>/ next to this script.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = Path(os.environ.get("RD_PROJECT", "/home/reina/Projetos/RD-Agent-Q-Lab-fix"))
VENV = Path("/home/reina/Projetos/RD-Agent-Q-Lab/.venv")
sys.path.insert(0, str(PROJECT))
label, market, provider, dates, template = sys.argv[1:6]
parquet = Path(sys.argv[6]).expanduser() if len(sys.argv) > 6 else None
dates = dates.split(",")
scratch = HERE / f"exp_{label}"
if scratch.exists():
    sys.exit(f"{scratch} already exists; choose another label")
os.environ.update(WORKSPACE_PATH=str(scratch / "rd_ws"), LOG_TRACE_PATH=str(scratch / "rd_log"),
                  PICKLE_CACHE_FOLDER_PATH_STR=str(scratch / "rd_cache"))

from rdagent.app.market_launcher import build_child_environment, build_market_context  # noqa: E402
from rdagent.utils.qlib import ALPHA20  # noqa: E402

periods = [date.fromisoformat(d) for d in dates]
context = build_market_context(market, Path(provider).expanduser(), *periods)
base = {k: v for k, v in os.environ.items() if not k.startswith("RD_MARKET_")}
env = build_child_environment(context, base_env=base)
names = ("train_start", "train_end", "valid_start", "valid_end", "test_start", "test_end")
env.update({name: value.isoformat() for name, value in zip(names, periods)})
env.update(PYTHONPATH="./", feature_names=str(list(ALPHA20)), feature_expressions=str(list(ALPHA20.values())),
           PATH=f"{VENV / 'bin'}:{os.environ['PATH']}")

workspace = scratch / "qlib_workspace"
shutil.copytree(PROJECT / "rdagent/scenarios/qlib/experiment/factor_template", workspace,
                ignore=shutil.ignore_patterns("__pycache__"))
if parquet is not None:
    shutil.copy(parquet, workspace / "combined_factors_df.parquet")
report = {"label": label, "market": market, "template": template, "project": str(PROJECT),
          "parquet": str(parquet) if parquet else None, "periods": dates}
min_available = 10**12
for step, command in (("qrun", ["qrun", template]), ("read_exp_res", ["python", "read_exp_res.py"])):
    start = time.time()
    with (scratch / f"{step}.log").open("w") as log:
        proc = subprocess.Popen(command, cwd=workspace, env=env, stdout=log, stderr=subprocess.STDOUT)
        while proc.poll() is None:
            available = int(next(l for l in open("/proc/meminfo") if l.startswith("MemAvailable")).split()[1])
            min_available = min(min_available, available)
            if available < 700_000:
                subprocess.run(["pkill", "-TERM", "-P", str(proc.pid)], check=False)
                proc.terminate()
                report["aborted_for_memory"] = step
                break
            time.sleep(1)
        proc.wait()
    report[step] = {"exit_code": proc.returncode, "seconds": round(time.time() - start)}
    if proc.returncode != 0:
        break
report["min_available_mb"] = min_available // 1024
result = workspace / "qlib_res.csv"
if result.exists():
    rows = dict(line.split(",", 1) for line in result.read_text().strip().splitlines()[1:])
    keep = ("IC", "Rank IC", "1day.excess_return_with_cost.annualized_return",
            "1day.excess_return_with_cost.max_drawdown", "1day.excess_return_without_cost.annualized_return",
            "model.best_iteration", "signal.median_distinct_scores", "signal.median_names",
            "signal.topk_share_in_ties")
    report["figures"] = {name: float(rows[name]) for name in keep if name in rows}
(scratch / "report.json").write_text(json.dumps(report, indent=1))
print(json.dumps(report))
