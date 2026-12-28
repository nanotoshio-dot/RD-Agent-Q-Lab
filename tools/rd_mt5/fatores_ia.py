"""Factors written by the AI (RD-Agent): safety check, isolated execution, the record of candidates and approvals.

The AI writes each factor as a small Python file (factor.py) that reads daily_pv.h5 and writes result.h5. Before
the bot runs one outside the research loop it checks the code (only pandas, numpy and a few standard modules; no
file, network or system access; no other file names) and runs it in a separate process, in an empty folder, with
a time limit and without the keys in its environment.

Layout under the AI folder ($RD_ESTADO/ia):
    candidatos/<id>/candidato.json    one candidate: the factors of one research run, its verdicts and status
    candidatos/<id>/<factor>.py       the code, frozen when the run ended (its sha256 is in candidato.json)
    aprovados.json                    the candidates promoted by the judge; the daily ranking uses their factors
    historico.csv                     one line per event (research run, verdict, promotion)
    DESLIGAR                          if present, the ranking ignores the AI factors (as RD_IA=nao does)
"""

from __future__ import annotations

import ast
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

PROJECT = Path(os.environ.get("RD_PROJETO") or Path(__file__).resolve().parents[2])
GENERATE = PROJECT / "rdagent/scenarios/qlib/experiment/factor_data_template/generate.py"
INPUT, OUTPUT = "daily_pv.h5", "result.h5"
# Modules the AI's factor code may import (the first part of the name).
ALLOWED_MODULES = frozenset(
    {"pandas", "numpy", "math", "statistics", "datetime", "typing", "warnings", "functools", "itertools"}
    | {"collections", "scipy", "dataclasses", "enum", "decimal", "fractions", "numbers", "copy", "sklearn"}
)
# Names that open the door to files, processes or other code.
FORBIDDEN_NAMES = frozenset(
    {"eval", "exec", "compile", "open", "input", "__import__", "globals", "locals", "vars", "getattr", "setattr"}
    | {"delattr", "breakpoint", "exit", "quit", "memoryview", "help", "__builtins__", "__loader__", "__spec__"}
)
# Methods and modules that read or write files, run code, reach the network or touch the system. Names that
# pandas also uses (rename, remove) are left out: the modules that have them (os, pathlib, shutil) are refused.
FORBIDDEN_ATTRIBUTES = frozenset(
    {"to_pickle", "read_pickle", "to_csv", "read_csv", "read_table", "read_fwf", "to_parquet", "read_parquet"}
    | {"to_excel", "read_excel", "to_sql", "read_sql", "read_sql_query", "read_sql_table", "to_json", "read_json"}
    | {"to_feather", "read_feather", "to_html", "read_html", "to_clipboard", "read_clipboard", "to_stata"}
    | {"read_stata", "to_markdown", "to_latex", "to_xml", "read_xml", "read_orc", "to_orc", "read_sas", "read_spss"}
    | {"read_gbq", "to_gbq", "eval", "query", "load", "loads", "save", "savez", "savez_compressed", "fromfile"}
    | {"tofile", "memmap", "loadtxt", "savetxt", "genfromtxt", "fromregex", "system", "popen", "unlink"}
    | {"rmdir", "removedirs", "chmod", "chown", "kill", "fork", "spawn", "spawnv"}
    | {"execv", "execve", "putenv", "environ", "getenv", "walk", "listdir", "scandir", "mkdir", "makedirs"}
    | {"write_text", "write_bytes", "read_text", "read_bytes", "HDFStore", "ctypeslib", "f2py", "testing"}
    | {"open_memmap", "io", "os", "sys", "subprocess", "builtins", "shutil", "pathlib", "socket", "distutils"}
    | {"to_string", "style", "ExcelWriter", "plot", "savefig", "DataSource", "npyio", "datasets", "open"}
    | {"get_type_hints", "ForwardRef", "attrgetter", "methodcaller", "import_module", "ctypes", "pickle"}
)
# Pieces of names that read or write files (read_hdf and to_hdf are checked apart, with their one file each).
FILE_WORDS = ("save", "load", "dump", "pickle", "file", "open", "write", "read")
# The only file functions allowed, each with the only file it may touch, and the arguments they may take.
FILE_CALLS = {"read_hdf": INPUT, "to_hdf": OUTPUT}
FILE_CALL_KEYWORDS = frozenset({"key", "mode", "format", "path_or_buf", "path", "columns", "complevel", "complib"})
RUN_SECONDS = int(os.environ.get("RD_IA_TEMPO_FATOR_S", "3600"))
MIN_LAST_DAY_SHARE = 0.5  # share of the last day's instruments that must have a value
THREAD_VARS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
)


def _market_threads(default: int = 2) -> int:
    try:
        value = int(str(os.environ.get("RD_MARKET_THREADS", "")).strip() or default)
    except ValueError:
        value = default
    return max(1, value)


def _apply_thread_limits(env: dict) -> dict:
    threads = str(_market_threads())
    env["RD_MARKET_THREADS"] = threads
    for name in THREAD_VARS:
        env[name] = threads
    return env


class FactorError(Exception):
    """A factor that cannot be used: its code was refused, it failed, or its output is wrong."""


class DataError(Exception):
    """The factors' input could not be built: a problem of the data or of the machine, not of a factor."""


def code_problems(source: str) -> list[str]:
    """What keeps this factor code from running outside the research loop; empty when it may run."""
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [f"o código não compila: {error.msg} (linha {error.lineno})"]
    problems = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            problems += [f"importa {alias.name}" for alias in node.names if not _module_allowed(alias.name)]
        if isinstance(node, ast.ImportFrom):
            module = ("." * node.level) + (node.module or "")
            if not _module_allowed(module):
                problems.append(f"importa {module}")
            problems += [f"importa {alias.name} de {module}" for alias in node.names if _risky(alias.name)]
        if isinstance(node, ast.Name) and (node.id in FORBIDDEN_NAMES or _dunder(node.id) and node.id != "__name__"):
            problems.append(f"usa {node.id}")
        if isinstance(node, ast.Attribute) and node.attr not in FILE_CALLS and _risky(node.attr):
            problems.append(f"usa .{node.attr}")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value.strip()
            if text.endswith(".h5") and text not in (INPUT, OUTPUT):
                problems.append(f"usa o arquivo {text}")
            # pandas runs a method named in a string (df.agg("to_csv", ...)): such names are refused as well
            if _risky_text(text):
                problems.append(f"usa o texto {text[:40]!r}")
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name in FILE_CALLS:
                target = (
                    node.args[0]
                    if node.args
                    else next((k.value for k in node.keywords if k.arg in ("path_or_buf", "path")), None)
                )
                if not (isinstance(target, ast.Constant) and target.value == FILE_CALLS[name]):
                    problems.append(f"{name} só pode usar o arquivo {FILE_CALLS[name]}, escrito no próprio código")
                if any(k.arg not in FILE_CALL_KEYWORDS for k in node.keywords):
                    problems.append(f"{name} com argumentos além de {', '.join(sorted(FILE_CALL_KEYWORDS))}")
    if INPUT not in source or OUTPUT not in source:
        problems.append(f"não lê {INPUT} ou não grava {OUTPUT}")
    return sorted(set(problems))


def _dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def _module_allowed(module: str) -> bool:
    parts = module.split(".")
    return parts[0] in ALLOWED_MODULES and not any(_risky(part) for part in parts[1:])


def _risky(name: str) -> bool:
    """A name of a method, module or imported object that may reach files, other code or the system."""
    if name == "*" or name.startswith("_") or name in FORBIDDEN_NAMES or name in FORBIDDEN_ATTRIBUTES:
        return True
    return any(word in name.lower() for word in FILE_WORDS) and name not in FILE_CALLS


def _risky_text(text: str) -> bool:
    """A string that pandas could turn into a call of a method that is refused by name."""
    if text == "__main__":  # if __name__ == "__main__": in the factor files of RD-Agent
        return False
    if "__" in text or text.startswith(("to_", "read_")):
        return True
    return text != "open" and (text in FORBIDDEN_NAMES or text in FORBIDDEN_ATTRIBUTES)  # "open" is a column


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _no_network_prefix() -> list[str]:
    """unshare -rn runs the factor without network where Linux allows it; elsewhere it runs as is."""
    if shutil.which("unshare") is None:
        return []
    try:
        ok = subprocess.run(["unshare", "-rn", "true"], capture_output=True, timeout=10, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    return ["unshare", "-rn"] if ok else []


def run_factor(source: str, daily_pv: Path, folder: Path, python: str = sys.executable, seconds: int = RUN_SECONDS):
    """Run one factor's code on daily_pv in a fresh folder; return its values as a float Series.

    The values come back indexed by (datetime, instrument). Raises FactorError with the reason in Portuguese.
    """
    import numpy as np  # noqa: PLC0415
    import pandas as pd  # noqa: PLC0415

    problems = code_problems(source)
    if problems:
        raise FactorError("código recusado: " + "; ".join(problems))
    folder.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="fator_", dir=folder))
    try:
        (work / "factor.py").write_text(source)
        (work / INPUT).symlink_to(Path(daily_pv).resolve())
        env = _apply_thread_limits(
            {
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": str(work),
                "LANG": "C.UTF-8",
                "TMPDIR": str(work),
                "PYTHONHASHSEED": "0",
            }
        )
        command = [*_no_network_prefix(), python, "-I", "factor.py"]
        try:
            done = subprocess.run(
                command, cwd=work, env=env, capture_output=True, text=True, timeout=seconds, check=False
            )
        except subprocess.TimeoutExpired as error:
            raise FactorError(f"passou de {seconds} s") from error
        if done.returncode != 0:
            tail = (done.stderr or done.stdout or "").strip().splitlines()[-3:]
            raise FactorError("o código falhou: " + " | ".join(tail)[:400])
        if not (work / OUTPUT).is_file():
            raise FactorError(f"o código não gravou {OUTPUT}")
        try:
            frame = pd.read_hdf(work / OUTPUT)
        except Exception as error:  # noqa: BLE001 - any unreadable output is the factor's fault
            raise FactorError(f"{OUTPUT} ilegível: {type(error).__name__}") from error
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if isinstance(frame, pd.Series):
        frame = frame.to_frame()
    if frame.shape[1] != 1:
        raise FactorError(f"{OUTPUT} tem {frame.shape[1]} colunas; precisa de uma")
    if frame.index.nlevels != 2 or set(frame.index.names) != {"datetime", "instrument"}:
        raise FactorError(f"o índice de {OUTPUT} não é (datetime, instrument): {list(frame.index.names)}")
    values = pd.to_numeric(frame.iloc[:, 0], errors="coerce").astype("float64")
    values = values.replace([np.inf, -np.inf], np.nan)
    if values.index.names[0] != "datetime":
        values = values.swaplevel()
    values = values[~values.index.duplicated(keep="last")].sort_index()
    if not values.notna().any():
        raise FactorError("o fator não tem nenhum valor")
    return values


def check_last_day(values, daily_pv_instruments_last_day: int, last_day) -> None:
    """A factor without values on the last day of the data cannot rank it (and may be reading the future)."""
    import pandas as pd  # noqa: PLC0415

    day = pd.Timestamp(last_day)
    present = values.xs(day, level="datetime").notna().sum() if day in values.index.get_level_values(0) else 0
    if daily_pv_instruments_last_day and present < MIN_LAST_DAY_SHARE * daily_pv_instruments_last_day:
        raise FactorError(
            f"só {present} de {daily_pv_instruments_last_day} ações têm valor no último dia ({day.date()})"
        )


def _file_hash(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return "ausente"


def _provider_state(provider: Path, market: str) -> str:
    """Cheap fingerprint of what changes the factors' input: generator, market, calendar, members, build and data."""
    root = Path(provider).resolve()
    digest = hashlib.sha256()
    digest.update(json.dumps({"v": 2, "provider": str(root), "market": market}, sort_keys=True).encode())
    digest.update(b"\0generator\0" + _file_hash(GENERATE).encode())
    for folder in ("calendars", "instruments"):
        base = root / folder
        names = sorted(entry.name for entry in base.iterdir()) if base.is_dir() else []
        for name in names:
            path = base / name
            if path.is_file():
                digest.update(f"\0{folder}/{name}\0".encode())
                digest.update(_file_hash(path).encode())
    for name in ("build_id.txt", "cutover.txt", "earlier_cutovers.txt", "plan.json"):
        path = root / "_sources" / name
        digest.update(f"\0_sources/{name}\0".encode())
        digest.update(_file_hash(path).encode())
    features = root / "features"
    digest.update(b"\0features\0")
    try:
        with os.scandir(features) as iterator:
            entries = sorted(iterator, key=lambda entry: entry.name)
    except OSError:
        entries = []
    for entry in entries:
        if not entry.is_dir():
            continue
        digest.update(entry.name.encode())
        try:
            with os.scandir(entry.path) as files:
                for item in sorted(files, key=lambda item: item.name):
                    stat_value = item.stat()
                    digest.update(f"{item.name}:{stat_value.st_size}:{stat_value.st_mtime_ns}\n".encode())
        except OSError:
            continue
    return digest.hexdigest()


def build_daily_pv(provider: Path, folder: Path, python: str = sys.executable, market: str = "sp500") -> Path:
    """The factors' input (daily_pv.h5) for a Qlib provider, made by RD-Agent's own generator.

    It is kept in the folder with a stamp of provider, market, last day, generator code, calendar, members,
    build record and data state; it is reused only while all of them stay the same.
    """
    folder.mkdir(parents=True, exist_ok=True)
    target, stamp = folder / INPUT, folder / "daily_pv.carimbo"
    last_day = (Path(provider) / "calendars/day.txt").read_text().split()[-1]
    if target.is_file() and stamp.is_file():
        expected = json.dumps({"last_day": last_day, "state": _provider_state(provider, market)}, sort_keys=True)
        try:
            if stamp.read_text().strip() == expected:
                return target
        except OSError:
            pass
    for name in (INPUT, "daily_pv_all.h5", "daily_pv_debug.h5", stamp.name):
        (folder / name).unlink(missing_ok=True)
    expected = json.dumps({"last_day": last_day, "state": _provider_state(provider, market)}, sort_keys=True)
    import chaves  # noqa: PLC0415

    env = _apply_thread_limits(chaves.without_keys(os.environ))
    env.update(
        RD_MARKET_PROVIDER_URI=str(Path(provider).resolve()), RD_MARKET_REGION="us", RD_MARKET_QLIB_MARKET=market
    )
    done = subprocess.run(
        [python, "-I", str(GENERATE)], cwd=folder, env=env, capture_output=True, text=True, check=False
    )
    if done.returncode != 0 or not (folder / "daily_pv_all.h5").is_file():
        tail = (done.stderr or done.stdout or "").strip().splitlines()[-2:]
        raise DataError("não consegui montar os dados dos fatores: " + " | ".join(tail)[:300])
    (folder / "daily_pv_all.h5").rename(target)
    (folder / "daily_pv_debug.h5").unlink(missing_ok=True)
    target.chmod(0o444)  # the factors only read it
    stamp.write_text(expected + "\n")
    return target


def truncate_daily_pv(full: Path, last_day, folder: Path) -> Path:
    """The same input with no row after last_day: to see whether a factor reads later days."""
    import pandas as pd  # noqa: PLC0415

    folder.mkdir(parents=True, exist_ok=True)
    target = folder / INPUT
    target.unlink(missing_ok=True)
    data = pd.read_hdf(full)
    dates = data.index.get_level_values("datetime")
    data[dates <= pd.Timestamp(last_day)].to_hdf(target, key="data")
    target.chmod(0o444)
    return target


def feature_frame(columns: dict):
    """Factor values as Qlib's StaticDataLoader reads them: float64 columns under "feature"."""
    import pandas as pd  # noqa: PLC0415

    frame = pd.concat(columns, axis=1).sort_index()
    frame.index.names = ["datetime", "instrument"]
    frame.columns = pd.MultiIndex.from_product([["feature"], list(frame.columns)])
    return frame.astype("float64")


def columns_of(path) -> int:
    import pandas as pd  # noqa: PLC0415

    return len(pd.read_parquet(path).columns)


colunas = columns_of  # the name used in gerar_sinais.py


# ---------- record of candidates and approvals ----------


def ai_folder(state: Path | None = None) -> Path:
    if state is not None:
        return Path(state)
    return Path(os.environ.get("RD_ESTADO", Path.home() / ".rdagent/rd_mt5")) / "ia"


def read_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n")
    temporary.replace(path)


def candidates(folder: Path) -> list[dict]:
    """Every candidate on record, oldest first."""
    found = [read_json(path, None) for path in sorted((folder / "candidatos").glob("*/candidato.json"))]
    return [item for item in found if item]


def save_candidate(folder: Path, candidate: dict) -> None:
    write_json(folder / "candidatos" / candidate["id"] / "candidato.json", candidate)


def factor_sources(folder: Path, candidate: dict) -> dict[str, str]:
    """The frozen code of a candidate's factors, checked against the sha256 recorded when it was frozen."""
    sources = {}
    for factor in candidate["fatores"]:
        try:
            source = (folder / "candidatos" / candidate["id"] / factor["arquivo"]).read_text()
        except OSError as error:
            raise FactorError(f"o código do fator {factor['nome']} sumiu ({type(error).__name__})") from error
        if sha256(source) != factor["sha256"]:
            raise FactorError(f"o código do fator {factor['nome']} mudou depois de congelado")
        sources[factor["coluna"]] = source
    return sources


def approved(folder: Path) -> list[dict]:
    """The promoted candidates, in the order they were promoted."""
    record = read_json(folder / "aprovados.json", {"candidatos": []})
    by_id = {item["id"]: item for item in candidates(folder)}
    return [by_id[i] for i in record.get("candidatos", []) if i in by_id]


def approve(folder: Path, candidate_id: str) -> None:
    record = read_json(folder / "aprovados.json", {"candidatos": []})
    if candidate_id not in record["candidatos"]:
        record["candidatos"].append(candidate_id)
    record["atualizado"] = datetime.now().isoformat(timespec="seconds")
    write_json(folder / "aprovados.json", record)


HISTORY_FIELDS = ("quando", "evento", "candidato", "detalhe")


def history(folder: Path, event: str, candidate_id: str = "", detail: str = "") -> None:
    path = folder / "historico.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.is_file()
    with path.open("a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=HISTORY_FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(
            {"quando": datetime.now().isoformat(timespec="seconds"), "evento": event, "candidato": candidate_id}
            | {"detalhe": " ".join(str(detail).split())[:500]}
        )


def switched_off(folder: Path) -> bool:
    return (
        os.environ.get("RD_IA", "").strip().lower() in ("nao", "não", "0", "off", "no")
        or (folder / "DESLIGAR").exists()
    )


def compute(sources: dict[str, str], provider: Path, work: Path, python: str = sys.executable):
    """Values of these factors on the provider's data, as one feature frame; raises FactorError."""
    return _compute(sources, provider, work, python, keep_going=False)[0]


def compute_each(sources: dict[str, str], provider: Path, work: Path, python: str = sys.executable):
    """(feature frame of the factors that work, or None; {column: reason} of those that do not).

    Each factor stands on its own: one refused or failing factor leaves the others in.
    """
    return _compute(sources, provider, work, python, keep_going=True)


def _compute(sources, provider, work, python, keep_going: bool):
    import pandas as pd  # noqa: PLC0415

    daily_pv = build_daily_pv(provider, work, python)
    last_day = (Path(provider) / "calendars/day.txt").read_text().split()[-1]
    data = pd.read_hdf(daily_pv)
    day = pd.Timestamp(last_day)
    present = int(data.xs(day, level="datetime").shape[0]) if day in data.index.get_level_values(0) else 0
    del data
    columns, dropped = {}, {}
    for column, source in sources.items():
        try:
            values = run_factor(source, daily_pv, work, python)
            check_last_day(values, present, last_day)
        except FactorError as error:
            if not keep_going:
                raise FactorError(f"{column}: {error}") from error
            dropped[column] = str(error)
            continue
        columns[column] = values
    return (feature_frame(columns) if columns else None), dropped


def in_use(promoted: list[dict], folder: Path, provider: Path, work: Path, python: str = sys.executable):
    """The values of the approved factors that still work: (frame or None, the columns used, the notes).

    A candidate whose code changed, went missing or fails is left out on its own, with a note; the others stay.
    A problem with the data itself (DataError) is raised.
    """
    import pandas as pd  # noqa: PLC0415

    frames, used, notes = [], [], []
    for candidate in promoted:
        try:
            sources = factor_sources(folder, candidate)
            frames.append(compute(sources, provider, work, python))
        except FactorError as error:
            notes.append(f"candidato {candidate['id']} fora: {error}")
            continue
        used += list(sources)
    if not frames:
        return None, used, notes
    return pd.concat(frames, axis=1).sort_index(), used, notes  # Qlib needs the joined index sorted


def para_o_ranking(folder: Path, provider: Path, work: Path):
    """The parquet of approved AI factors for today's ranking, and a note; (None, note) when there are none.

    An approved candidate that fails today is left out, with a warning in the note. Any other problem means
    (None, the reason): the ranking then comes out of the calibrated model alone.
    """
    try:
        promoted = approved(folder)
        if not promoted:
            return None, ""
        if switched_off(folder):
            return None, "fatores da IA desligados (RD_IA=nao ou arquivo DESLIGAR): ranking sem eles"
        frame, used, notes = in_use(promoted, folder, provider, work)
        if frame is None:
            return None, f"AVISO: fatores da IA ignorados hoje ({'; '.join(notes)})"[:600]
        target = work / "fatores_ia.parquet"
        frame.to_parquet(target, engine="pyarrow")
        warning = f" | AVISO: {'; '.join(notes)}" if notes else ""
        return target, f"fatores da IA no ranking: {len(used)} ({', '.join(used)}){warning}"[:900]
    except Exception as error:  # noqa: BLE001 - the ranking must come out even when the AI factors fail
        return None, f"AVISO: fatores da IA ignorados hoje ({type(error).__name__}: {error})"[:600]
