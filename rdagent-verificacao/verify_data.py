"""Generate factor data through the new code path for one market and report what was built."""

import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

PROJECT = Path("/home/reina/Projetos/RD-Agent-Q-Lab")
sys.path.insert(0, str(PROJECT))

from rdagent.app.market_launcher import build_child_environment, build_market_context  # noqa: E402

market, provider = sys.argv[1], Path(sys.argv[2]).expanduser()
context = build_market_context(
    market, provider, date(2010, 1, 1), date(2014, 12, 31), date(2015, 1, 1), date(2016, 12, 31),
    date(2017, 1, 1), date(2020, 6, 30),
)
base = {k: v for k, v in os.environ.items() if not k.startswith("RD_MARKET_")}
env = build_child_environment(context, base_env=base)
data_folder = Path(env["FACTOR_CoSTEER_DATA_FOLDER"])
debug_folder = Path(env["FACTOR_CoSTEER_DATA_FOLDER_DEBUG"])
report = {"market": market, "data_folder": str(data_folder), "debug_folder": str(debug_folder)}
if data_folder.exists() or debug_folder.exists():
    report["error"] = "target folders already exist; nothing generated"
    print(json.dumps(report))
    raise SystemExit(3)

code = "from rdagent.scenarios.qlib.experiment.utils import generate_data_folder_from_qlib as g; g()"
start = time.time()
log_path = Path(f"/home/reina/rdagent-verificacao/gen_{market}.log")
with log_path.open("w") as log:
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=PROJECT, env=env, stdout=log, stderr=subprocess.STDOUT)
    min_available = 10**12
    aborted = False
    while proc.poll() is None:
        available = int(next(line for line in open("/proc/meminfo") if line.startswith("MemAvailable")).split()[1])
        min_available = min(min_available, available)
        if available < 700_000:
            aborted = True
            subprocess.run(["pkill", "-TERM", "-P", str(proc.pid)], check=False)
            proc.terminate()
            break
        time.sleep(1)
    proc.wait()
report.update(
    exit_code=proc.returncode,
    aborted_for_memory=aborted,
    seconds=round(time.time() - start),
    min_available_mb=min_available // 1024,
)
report["published"] = {
    str(folder): sorted(p.name for p in folder.iterdir()) if folder.exists() else None
    for folder in (data_folder, debug_folder)
}
leftovers = [p.name for p in data_folder.parent.iterdir() if p.name.startswith(".factor_data_build_")]
report["build_leftovers"] = leftovers
print(json.dumps(report))
