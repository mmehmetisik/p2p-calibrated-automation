"""Process discovery helpers for the BPI Challenge 2019 event table.

Each function takes the event table from data/interim/events.parquet (see xes_to_table.py) and
returns plain pandas objects, so the notebook only orchestrates and displays. All durations are
in days.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EVENTS = ROOT / "data" / "interim" / "events.parquet"

CASE, ACT, TS, RES = "case:concept:name", "concept:name", "time:timestamp", "org:resource"
CATEGORY = "case:Item Category"
VALUE = "Cumulative net worth (EUR)"

# These two activities carry the vendor's document date, not a time the system recorded:
# their resource is always NONE, and some of their dates are impossible (1948, 2020).
VENDOR_DATED = ("Vendor creates invoice", "Vendor creates debit memo")
EARLIEST_PLAUSIBLE = pd.Timestamp("2017-01-01", tz="UTC")

# Activities that redo or undo earlier work, or hold up payment.
REWORK = (
    "Change Price",
    "Change Quantity",
    "Remove Payment Block",
    "Cancel Invoice Receipt",
    "Cancel Goods Receipt",
    "Delete Purchase Order Item",
    "Change Approval for Purchase Order",
)

DAY = pd.Timedelta(days=1)


def load_events(path: Path = EVENTS) -> pd.DataFrame:
    """Read the event table in a stable order: case, time, then position in the file."""
    df = pd.read_parquet(path)
    return df.sort_values([CASE, TS, "event_index"], kind="stable").reset_index(drop=True)


def is_batch(resource: pd.Series) -> pd.Series:
    """Batch users are automated jobs; the publisher marks them by name."""
    return resource.str.lower().str.startswith("batch")


@dataclass(frozen=True)
class TimeRule:
    """What apply_time_rule removed, for the record."""

    log_end: pd.Timestamp
    dropped_events: int
    affected_cases: int
    dropped_by_activity: dict = field(default_factory=dict)


def apply_time_rule(df: pd.DataFrame) -> tuple[pd.DataFrame, TimeRule]:
    """Drop vendor-dated events whose date cannot be right; keep every case.

    A vendor date is impossible if it falls before 2017 or after the last moment the system
    recorded anything (the extraction date). System-recorded events are never dropped: if any of
    them is implausible the data is not what we think it is, so this fails instead.
    """
    vendor = df[ACT].isin(VENDOR_DATED)
    log_end = df.loc[~vendor, TS].max()
    early_system = (~vendor) & (df[TS] < EARLIEST_PLAUSIBLE)
    if early_system.any():
        raise ValueError(f"{int(early_system.sum())} system-recorded events are dated before 2017")
    bad = vendor & ((df[TS] < EARLIEST_PLAUSIBLE) | (df[TS] > log_end))
    rule = TimeRule(
        log_end=log_end,
        dropped_events=int(bad.sum()),
        affected_cases=int(df.loc[bad, CASE].nunique()),
        dropped_by_activity=df.loc[bad, ACT].value_counts().to_dict(),
    )
    return df.loc[~bad].reset_index(drop=True), rule


def case_table(df: pd.DataFrame, log_end: pd.Timestamp) -> pd.DataFrame:
    """One row per case, timed on system-recorded events only (vendor document dates excluded)."""
    system = df[~df[ACT].isin(VENDOR_DATED)]
    g = system.groupby(CASE, sort=False)
    cases = pd.DataFrame(
        {
            "category": g[CATEGORY].first(),
            "start": g[TS].min(),
            "end": g[TS].max(),
            "events": df.groupby(CASE, sort=False).size(),
        }
    )
    cases["days"] = (cases["end"] - cases["start"]) / DAY
    cases["follow_up_days"] = (log_end - cases["start"]) / DAY
    return cases


def transitions(df: pd.DataFrame) -> pd.DataFrame:
    """Every directly-follows pair inside a case: activity -> next activity, and the wait between."""
    nxt = df.groupby(CASE, sort=False)
    out = pd.DataFrame(
        {
            CASE: df[CASE],
            "source": df[ACT],
            "target": nxt[ACT].shift(-1),
            "days": (nxt[TS].shift(-1) - df[TS]) / DAY,
        }
    )
    return out.dropna(subset=["target"]).reset_index(drop=True)


def edge_stats(tr: pd.DataFrame) -> pd.DataFrame:
    """Per directly-follows edge: how often, typical and long waits, and total time spent waiting."""
    g = tr.groupby(["source", "target"])["days"]
    stats = pd.DataFrame(
        {
            "count": g.size(),
            "median_days": g.median(),
            "p90_days": g.quantile(0.9),
            "total_days": g.sum(),
        }
    )
    stats["vendor_dated"] = [
        s in VENDOR_DATED or t in VENDOR_DATED for s, t in stats.index
    ]
    return stats.sort_values("total_days", ascending=False).reset_index()


def variants(df: pd.DataFrame) -> pd.Series:
    """Activity sequence of each case -> number of cases, most common first."""
    return df.groupby(CASE, sort=False)[ACT].agg(tuple).value_counts()


def rework_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Per case: True where the case contains the rework activity at least once."""
    present = pd.crosstab(df[CASE], df[ACT]) > 0
    return present.reindex(columns=list(REWORK), fill_value=False)


def _times_of(df: pd.DataFrame, activities: tuple[str, ...], name: str) -> pd.DataFrame:
    """Case and time of every event of the given activities, sorted for merge_asof."""
    return df.loc[df[ACT].isin(activities), [CASE, TS]].rename(columns={TS: name}).sort_values(name)


def block_removals(df: pd.DataFrame) -> pd.DataFrame:
    """Each 'Remove Payment Block' with who did it and how long after the latest invoice receipt
    and goods receipt it came, and how long until the next invoice clearing."""
    removals = df.loc[df[ACT] == "Remove Payment Block", [CASE, TS, RES, CATEGORY, VALUE]]
    removals = removals.sort_values(TS)
    for activity, direction, name in (
        ("Record Invoice Receipt", "backward", "invoice_time"),
        ("Record Goods Receipt", "backward", "goods_receipt_time"),
        ("Clear Invoice", "forward", "clear_time"),
    ):
        removals = pd.merge_asof(
            removals,
            _times_of(df, (activity,), name),
            left_on=TS,
            right_on=name,
            by=CASE,
            direction=direction,
        )
    removals["by"] = is_batch(removals[RES]).map({True: "batch", False: "human"})
    removals["days_after_invoice"] = (removals[TS] - removals["invoice_time"]) / DAY
    removals["days_after_goods_receipt"] = (removals[TS] - removals["goods_receipt_time"]) / DAY
    removals["days_to_clear"] = (removals["clear_time"] - removals[TS]) / DAY
    return removals.reset_index(drop=True)


def changed_before_release(df: pd.DataFrame, removals: pd.DataFrame) -> pd.Series:
    """Per release: was a price or quantity change recorded between the latest invoice receipt
    and the release? Index-aligned with `removals` (the output of block_removals)."""
    changes = _times_of(df, ("Change Price", "Change Quantity"), "change_time")
    merged = pd.merge_asof(
        removals.sort_values(TS).reset_index(),
        changes,
        left_on=TS,
        right_on="change_time",
        by=CASE,
        direction="backward",
    ).set_index("index")
    changed = merged["change_time"].notna() & (merged["change_time"] >= merged["invoice_time"])
    return changed.reindex(removals.index)
