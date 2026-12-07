"""Convert the BPI Challenge 2019 XES log into one event table for analysis.

Usage:
    python src/xes_to_table.py      # data/raw/BPI_Challenge_2019.xes -> data/interim/events.parquet

One row per event. Columns follow pm4py's naming: case attributes carry a "case:" prefix
("case:concept:name" is the case id), and events keep "concept:name" (activity),
"time:timestamp" and "org:resource". "event_index" is the event's position in its trace in the
file, used to break ties between equal timestamps.

Fails closed: the run stops if the row or case count differs from the publisher's figures, or if
a flag column holds anything other than true/false.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd

from data_summary import DEFAULT_XES, PUBLISHED, ROOT
from xes_stream import iter_traces

OUT = ROOT / "data" / "interim" / "events.parquet"
FLAGS = ("case:GR-Based Inv. Verif.", "case:Goods Receipt")
VALUE = "Cumulative net worth (EUR)"


def build_table(xes: Path) -> pd.DataFrame:
    rows = []
    for trace, events in iter_traces(xes):
        case = {f"case:{key}": value for key, value in trace.items()}
        for index, event in enumerate(events):
            rows.append({**case, **event, "event_index": index})
    df = pd.DataFrame(rows)

    df["time:timestamp"] = pd.to_datetime(df["time:timestamp"], utc=True, format="ISO8601")
    df[VALUE] = pd.to_numeric(df[VALUE])
    for flag in FLAGS:
        mapped = df[flag].map({"true": True, "false": False})
        if mapped.isna().any():
            raise ValueError(f"{flag} holds values other than true/false: {sorted(df[flag].unique())}")
        df[flag] = mapped.astype(bool)
    # "User" repeats "org:resource" in this log; keep one copy, and only if they really agree.
    if "User" in df and df["User"].equals(df["org:resource"]):
        df = df.drop(columns="User")
    return df


def check(df: pd.DataFrame) -> None:
    """Stop if the table does not hold exactly the published log."""
    events, cases = len(df), df["case:concept:name"].nunique()
    if events != PUBLISHED["events"] or cases != PUBLISHED["cases (purchase items)"]:
        raise ValueError(
            f"got {events:,} events in {cases:,} cases; the publisher states "
            f"{PUBLISHED['events']:,} events in {PUBLISHED['cases (purchase items)']:,} cases"
        )


def main() -> int:
    started = time.perf_counter()
    df = build_table(DEFAULT_XES)
    try:
        check(df)
    except ValueError as err:
        print(f"FAILED: {err}", file=sys.stderr)
        return 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"OK: {len(df):,} events in {df['case:concept:name'].nunique():,} cases, {df.shape[1]} columns")
    print(f"Wrote {OUT.relative_to(ROOT).as_posix()} ({OUT.stat().st_size / 1e6:,.1f} MB) in {time.perf_counter() - started:,.0f} s")
    print("Columns:", ", ".join(df.columns))
    return 0


if __name__ == "__main__":
    sys.exit(main())
