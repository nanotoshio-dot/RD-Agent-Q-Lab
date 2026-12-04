"""Copy a Qlib provider up to a day: what the AI's research loop sees, so the judge can test on the days after.

    python -I corte.py SOURCE TARGET YYYY-MM-DD

Nothing after the day is kept: not the calendar, not the prices, not the index membership. The source is only
read. The copy is written next to the target and renamed into place when complete.
"""

from __future__ import annotations

import shutil
import struct
import sys
from datetime import date
from pathlib import Path

FLOAT = struct.Struct("<f")
CUTOVER_FILES = ("_sources/cutover.txt", "_sources/earlier_cutovers.txt")
STAMP = ".corte"


def cut_provider(source: Path, target: Path, day: date) -> dict:
    """Write the copy and return what was kept. Raises ValueError when the day is outside the data."""
    import numpy as np  # noqa: PLC0415

    source, target = Path(source), Path(target)
    calendar = (source / "calendars/day.txt").read_text().split()
    kept_days = [d for d in calendar if date.fromisoformat(d) <= day]
    if not kept_days or len(kept_days) == len(calendar):
        raise ValueError(f"o dia {day} não corta os dados ({calendar[0]} a {calendar[-1]})")
    size = len(kept_days)
    partial = target.with_name(target.name + ".parcial")
    if partial.exists():
        shutil.rmtree(partial)
    (partial / "calendars").mkdir(parents=True)
    (partial / "calendars/day.txt").write_text("\n".join(kept_days) + "\n")
    files = instruments = 0
    for folder in sorted((source / "features").iterdir()):
        if not folder.is_dir():
            continue
        wrote = False
        for path in sorted(folder.glob("*.day.bin")):
            values = np.fromfile(path, dtype="<f4")
            if values.size < 2:
                continue
            start = int(values[0])
            keep = min(values.size - 1, size - start)
            if keep <= 0:
                continue
            (partial / "features" / folder.name).mkdir(parents=True, exist_ok=True)
            values[: keep + 1].tofile(partial / "features" / folder.name / path.name)
            files += 1
            wrote = True
        instruments += wrote
    (partial / "instruments").mkdir()
    for path in sorted((source / "instruments").glob("*.txt")):
        lines = []
        for line in path.read_text().splitlines():
            parts = line.split("\t")
            if len(parts) < 3 or parts[1] > day.isoformat():
                continue
            lines.append("\t".join([parts[0], parts[1], min(parts[2], day.isoformat()), *parts[3:]]))
        (partial / "instruments" / path.name).write_text("\n".join(lines) + ("\n" if lines else ""))
    for name in CUTOVER_FILES:
        if (source / name).is_file():
            days = [d for d in (source / name).read_text().split() if d <= day.isoformat()]
            (partial / name).parent.mkdir(parents=True, exist_ok=True)
            (partial / name).write_text("\n".join(days) + ("\n" if days else ""))
    (partial / STAMP).write_text(f"{source.resolve()} {calendar[-1]} {day.isoformat()}\n")
    if target.exists():
        shutil.rmtree(target)
    partial.rename(target)
    return {"dias": size, "ultimo_dia": kept_days[-1], "acoes": instruments, "arquivos": files}


def is_current(target: Path, source: Path, day: date) -> bool:
    """Was this copy cut from this source, in its present state, at this day?"""
    stamp = Path(target) / STAMP
    if not stamp.is_file():
        return False
    last = (Path(source) / "calendars/day.txt").read_text().split()[-1]
    return stamp.read_text().strip() == f"{Path(source).resolve()} {last} {day.isoformat()}"


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    print(cut_provider(Path(sys.argv[1]), Path(sys.argv[2]), date.fromisoformat(sys.argv[3])))
