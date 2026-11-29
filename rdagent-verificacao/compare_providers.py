"""Compare the membership of two US providers built from the same data: member days per universe and code.

Usage: python compare_providers.py OLD_PROVIDER NEW_PROVIDER
"""

import bisect
import json
import sys
from collections import defaultdict
from pathlib import Path


def spans(provider: Path, universe: str) -> list[tuple[str, str, str]]:
    rows = []
    for line in (provider / "instruments" / f"{universe}.txt").read_text().splitlines():
        code, start, end = line.split("\t")[:3]
        rows.append((code, start, end))
    return rows


def member_days(provider: Path, universe: str) -> dict[str, int]:
    calendar = (provider / "calendars" / "day.txt").read_text().split()
    days: dict[str, int] = defaultdict(int)
    for code, start, end in spans(provider, universe):
        days[code] += bisect.bisect_right(calendar, end) - bisect.bisect_left(calendar, start)
    return dict(days)


def untrusted(provider: Path, universe: str) -> dict:
    path = provider / "_sources" / f"{universe}_untrusted.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def main() -> None:
    old, new = Path(sys.argv[1]), Path(sys.argv[2])
    for universe in ("sp500", "nasdaq100"):
        before, after = member_days(old, universe), member_days(new, universe)
        total_before, total_after = sum(before.values()), sum(after.values())
        print(f"== {universe}: {total_before} -> {total_after} member days ({total_after - total_before:+d}),"
              f" {len(before)} -> {len(after)} codes")
        changed = sorted(
            (code for code in set(before) | set(after) if before.get(code, 0) != after.get(code, 0)),
            key=lambda code: -abs(after.get(code, 0) - before.get(code, 0)),
        )
        for code in changed[:40]:
            print(f"   {code:8s} {before.get(code, 0):6d} -> {after.get(code, 0):6d}")
        if len(changed) > 40:
            print(f"   ... and {len(changed) - 40} more codes changed")
        print(f"   untrusted before: {untrusted(old, universe)}")
        print(f"   untrusted after:  {untrusted(new, universe)}")


if __name__ == "__main__":
    main()
