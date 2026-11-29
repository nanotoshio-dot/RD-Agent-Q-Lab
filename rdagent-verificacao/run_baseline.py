"""Run the Qlib baseline backtest (conf_baseline.yaml) for one market, the way the factor runner does."""

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

PROJECT = Path("/home/reina/Projetos/RD-Agent-Q-Lab")
sys.path.insert(0, str(PROJECT))
market, provider, dates = sys.argv[1], Path(sys.argv[2]).expanduser(), sys.argv[3].split(",")
scratch = Path(f"/home/reina/rdagent-verificacao/baseline_{market}")
os.environ.update(WORKSPACE_PATH=str(scratch / "rd_ws"), LOG_TRACE_PATH=str(scratch / "rd_log"),
                  PICKLE_CACHE_FOLDER_PATH_STR=str(scratch / "rd_cache"))

from rdagent.app.market_launcher import build_child_environment, build_market_context  # noqa: E402
from rdagent.utils.qlib import ALPHA20  # noqa: E402

periods = [date.fromisoformat(d) for d in dates]
context = build_market_context(market, provider, *periods)
base = {k: v for k, v in os.environ.items() if not k.startswith("RD_MARKET_")}
env = build_child_environment(context, base_env=base)
names = ("train_start", "train_end", "valid_start", "valid_end", "test_start", "test_end")
env.update({name: value.isoformat() for name, value in zip(names, periods)})
env.update(PYTHONPATH="./", feature_names=str(list(ALPHA20)), feature_expressions=str(list(ALPHA20.values())),
           PATH=f"{PROJECT / '.venv' / 'bin'}:{os.environ['PATH']}")

workspace = scratch / "qlib_workspace"
shutil.copytree(PROJECT / "rdagent/scenarios/qlib/experiment/factor_template", workspace)
report = {"market": market, "periods": dates}
min_available = 10**12
for step, command in (("qrun", ["qrun", "conf_baseline.yaml"]), ("read_exp_res", ["python", "read_exp_res.py"])):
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
report["qlib_res"] = result.read_text().strip().splitlines() if result.exists() else None
report["ret_parquet"] = (workspace / "ret.parquet").exists()
rendered = [l for l in (scratch / "qrun.log").read_text().splitlines() if "Render the template with the context" in l]
report["render_context_seen"] = bool(rendered)
print(json.dumps(report))
