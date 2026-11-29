"""Judge the old provider's S&P 500 and Nasdaq-100 members with the working tree's broken-series rules.

The pre-cutover spans are rebuilt in memory the way write_membership does; nothing is written. For each
untrusted code it prints the verdict and the kept spans, then checks the kept member days: no impossible
move and no impossible label (the move two days ahead) may be left.
"""

from pathlib import Path

import numpy as np

from rdagent.app import us_market_data as m

provider = Path("~/.qlib/qlib_data/us_data").expanduser()
sources = Path("~/.qlib/qlib_data/us_data_2026/_sources").expanduser()
calendar = (provider / "calendars" / "day.txt").read_text().split()
cutover = calendar[-1]
source = m.last_member_days(m.sp500_spans((sources / "sp500_ticker_start_end.csv").read_text()), calendar)
universes = {
    "sp500": m.move_to_data_codes(
        m.replace_placeholder_spans(m.read_instruments(provider / "instruments" / "sp500.txt"), source, calendar, cutover),
        calendar,
    ),
    "nasdaq100": m.read_instruments(provider / "instruments" / "nasdaq100.txt"),
}


def closes(code: str) -> tuple[int, np.ndarray]:
    values = np.fromfile(provider / "features" / code.lower() / "close.day.bin", dtype="<f4")
    return int(values[0]), values[1:].astype("float64")


def bad_labels(code: str, spans: list[tuple[str, str, str]]) -> list[str]:
    """Kept member days whose label, close[t+2] / close[t+1] - 1 on calendar positions, is impossible."""
    start, close = closes(code)
    days = []
    for _, first, last in spans:
        for index in range(m.bisect.bisect_left(calendar, first), m.bisect.bisect_right(calendar, last)):
            ahead, next_day = index + 2 - start, index + 1 - start
            if 0 <= next_day and ahead < len(close):
                label = close[ahead] / close[next_day] - 1
                if np.isfinite(label) and not m.IMPOSSIBLE_FALL < label < m.IMPOSSIBLE_RISE:
                    days.append(f"{calendar[index]}:{label:+.2f}")
    return days


for universe, spans in universes.items():
    untrusted = m.untrusted_members(provider, spans)
    kept = m.trim_untrusted(spans, untrusted, calendar)
    print(f"== {universe}: {len(untrusted)} untrusted")
    for code, verdict in sorted(untrusted.items()):
        before = [span for span in spans if span[0] == code]
        after = [span for span in kept if span[0] == code]
        print(f"  {code:6s} {verdict}")
        print(f"         spans {before[:3]}{' ...' if len(before) > 3 else ''} -> {after[:3]}")
        labels = bad_labels(code, after)
        if labels:
            print(f"         IMPOSSIBLE LABELS LEFT: {labels[:6]}")
    again = m.untrusted_members(provider, kept)
    print(f"  judged again after the cut: {again or 'nothing untrusted'}")
