"""Build the decision dataset: one row per invoice, with what was known at that moment and
whether the invoice needed a correction in the next 60 days.

Usage:
    python src/decision_dataset.py   # -> data/processed/decisions.parquet, docs/decision-point.md

Decision: when an invoice is recorded ("Record Invoice Receipt"), can it be paid as recorded,
or should a person look at it? Label `needs_correction`: 1 if the same purchase item records a
correction within the next 60 days, 0 if not, missing if the 60 days run past the end of the log.

Leakage rules, enforced here and re-checked by brute force on a random sample of decisions:
- features use only system-recorded events strictly before the decision moment;
- events at exactly the decision moment are neither features nor outcomes;
- a vendor's history counts only invoices whose 60-day outcome was known by the decision moment;
- each split's labels are complete before the next split starts.
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

import process_analysis as pa

ROOT = pa.ROOT
OUT = ROOT / "data" / "processed" / "decisions.parquet"
DOC = ROOT / "docs" / "decision-point.md"

HORIZON = pd.Timedelta(days=60)
DECISION = "Record Invoice Receipt"
CORRECTIONS = (
    "Change Price",
    "Change Quantity",
    "Cancel Invoice Receipt",
    "Cancel Subsequent Invoice",
    "Record Subsequent Invoice",
)
CASE, ACT, TS, RES, VALUE, DAY = pa.CASE, pa.ACT, pa.TS, pa.RES, pa.VALUE, pa.DAY

STATIC = {
    "case:Item Category": "item_category",
    "case:Item Type": "item_type",
    "case:Document Type": "document_type",
    "case:Purch. Doc. Category name": "doc_category",
    "case:Spend area text": "spend_area",
    "case:Sub spend area text": "sub_spend_area",
    "case:Spend classification text": "spend_class",
    "case:Company": "company",
    "case:Source": "source",
    "case:Vendor": "vendor",
    "case:GR-Based Inv. Verif.": "gr_based_iv",
    "case:Goods Receipt": "goods_receipt_flag",
}


@dataclass(frozen=True)
class Split:
    name: str
    start: pd.Timestamp  # first decision moment, inclusive
    end: pd.Timestamp  # last decision moment, exclusive


def make_splits(log_end: pd.Timestamp) -> list[Split]:
    """Train and validation are separated by a gap at least as long as the label horizon, and so
    are validation and test, so no split is trained or tuned on outcomes that happen in the next."""
    utc = lambda day: pd.Timestamp(day, tz="UTC")  # noqa: E731
    parts = [
        Split("train", utc("2018-01-01"), utc("2018-04-02")),
        Split("validation", utc("2018-06-01"), utc("2018-08-02")),
        Split("test", utc("2018-10-01"), log_end - HORIZON),
    ]
    for a, b in zip(parts, parts[1:]):
        if a.end + HORIZON > b.start:
            raise ValueError(f"{a.name} labels run into {b.name}: {a.end + HORIZON} > {b.start}")
    return parts


def slug(activity: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", activity.lower()).strip("_")


def _ranked(events: pd.DataFrame) -> pd.DataFrame:
    """Events with n = their running count within the case, in time order."""
    e = events.sort_values([CASE, TS, "event_index"], kind="stable")
    return e.assign(n=e.groupby(CASE, sort=False).cumcount() + 1)


def _asof(left: pd.DataFrame, right: pd.DataFrame, cols: list[str], by: str, direction: str,
          left_on: str = TS, right_on: str = TS) -> pd.DataFrame:
    """For each row of `left`, the nearest row of `right` with the same `by` value strictly before
    (backward) or strictly after (forward) `left_on`. Returns `cols` plus the matched time `_t`,
    aligned to left's index; NaN where nothing matches."""
    l = left[[by, left_on]].reset_index().sort_values(left_on, kind="stable")
    r = right[[by, right_on, *cols]].sort_values(right_on, kind="stable").rename(columns={right_on: "_t"})
    merged = pd.merge_asof(l, r, left_on=left_on, right_on="_t", by=by, direction=direction,
                           allow_exact_matches=False)
    return merged.set_index("index")[["_t", *cols]].reindex(left.index)


def build(df: pd.DataFrame, log_end: pd.Timestamp) -> pd.DataFrame:
    """One row per invoice decision; see the module docstring for the rules."""
    inv = df[df[ACT] == DECISION]
    d = pd.DataFrame(
        {
            "case_id": inv[CASE].to_numpy(),
            "decision_time": inv[TS].to_numpy(),
            "invoice_value": inv[VALUE].to_numpy(),
            "invoice_user": inv[RES].to_numpy(),
        }
    )
    for raw, name in STATIC.items():
        d[name] = inv[raw].to_numpy()
    d["invoice_user_is_batch"] = pa.is_batch(d["invoice_user"])
    keys = d.rename(columns={"case_id": CASE, "decision_time": TS})

    # History of the purchase item: counts of each system-recorded activity strictly before.
    system = df[~df[ACT].isin(pa.VENDOR_DATED)]
    for activity in sorted(system[ACT].unique()):
        found = _asof(keys, _ranked(system[system[ACT] == activity]), ["n"], by=CASE, direction="backward")
        d[f"n_before_{slug(activity)}"] = found["n"].fillna(0).astype(int).to_numpy()
    d["invoice_seq"] = d["n_before_record_invoice_receipt"] + 1

    po = _asof(keys, system[system[ACT] == "Create Purchase Order Item"], [VALUE, RES], by=CASE, direction="backward")
    d["days_since_po"] = ((keys[TS] - po["_t"]) / DAY).to_numpy()
    d["po_value"] = po[VALUE].to_numpy()
    d["po_user"] = po[RES].to_numpy()
    gr = _asof(keys, system[system[ACT] == "Record Goods Receipt"], [], by=CASE, direction="backward")
    d["days_since_last_gr"] = ((keys[TS] - gr["_t"]) / DAY).to_numpy()
    prev = _asof(keys, system[system[ACT] == DECISION], [], by=CASE, direction="backward")
    d["days_since_prev_invoice"] = ((keys[TS] - prev["_t"]) / DAY).to_numpy()

    # Label: the first correction strictly after the decision, if it comes within the horizon.
    corr = _asof(keys, df[df[ACT].isin(CORRECTIONS)], [ACT], by=CASE, direction="forward")
    days_to = (corr["_t"] - keys[TS]) / DAY
    within = days_to <= HORIZON / DAY
    complete = keys[TS] + HORIZON <= log_end
    d["needs_correction"] = pd.array(np.where(within, 1, 0), dtype="Int8")
    d.loc[~complete.to_numpy(), "needs_correction"] = pd.NA
    d["label_known_at"] = (keys[TS] + HORIZON).to_numpy()
    d["outcome_first_correction"] = corr[ACT].where(within).to_numpy()
    d["outcome_days_to_correction"] = days_to.where(within).to_numpy()

    # Vendor history: invoices of the same vendor whose outcome was known by this moment.
    known = d.loc[d["needs_correction"].notna(), ["vendor", "label_known_at", "needs_correction"]]
    # int64 before cumsum: a running sum in Int8 would overflow past 127 corrections.
    known = known.astype({"needs_correction": "int64"}).sort_values("label_known_at", kind="stable")
    known = known.assign(
        cum_invoices=known.groupby("vendor").cumcount() + 1,
        cum_corrections=known.groupby("vendor")["needs_correction"].cumsum().astype(int),
    )
    hist = pd.merge_asof(
        d[["vendor", "decision_time"]].reset_index().sort_values("decision_time", kind="stable"),
        known[["vendor", "label_known_at", "cum_invoices", "cum_corrections"]],
        left_on="decision_time", right_on="label_known_at", by="vendor", direction="backward",
        allow_exact_matches=True,
    ).set_index("index").reindex(d.index)
    d["vendor_known_invoices"] = hist["cum_invoices"].fillna(0).astype(int)
    d["vendor_known_corrections"] = hist["cum_corrections"].fillna(0).astype(int)
    d["vendor_known_correction_rate"] = d["vendor_known_corrections"] / d["vendor_known_invoices"].replace(0, np.nan)

    d["split"] = "unused"
    for part in make_splits(log_end):
        inside = (d["decision_time"] >= part.start) & (d["decision_time"] < part.end)
        d.loc[inside, "split"] = part.name
    if d.loc[d["split"] != "unused", "needs_correction"].isna().any():
        raise ValueError("a decision inside a split has no complete label window")
    return d


def brute_force_check(df: pd.DataFrame, d: pd.DataFrame, n: int = 300, seed: int = 7) -> tuple[int, int]:
    """Recompute features and labels for `n` random decisions the slow, obvious way and compare
    with the vectorised table. Returns (values compared, mismatches)."""
    sample = d[d["split"] != "unused"].sample(n, random_state=seed)
    events = {c: g for c, g in df[df[CASE].isin(sample["case_id"])].groupby(CASE)}
    activities = sorted(df.loc[~df[ACT].isin(pa.VENDOR_DATED), ACT].unique())
    known = d[d["needs_correction"].notna()]
    compared = mismatches = 0

    def same(a, b) -> bool:
        if pd.isna(a) and pd.isna(b):
            return True
        return not (pd.isna(a) or pd.isna(b)) and abs(float(a) - float(b)) < 1e-6

    for _, row in sample.iterrows():
        t, ev = row["decision_time"], events[row["case_id"]]
        before = ev[(ev[TS] < t) & ~ev[ACT].isin(pa.VENDOR_DATED)]
        expected = {f"n_before_{slug(a)}": int((before[ACT] == a).sum()) for a in activities}
        grs = before.loc[before[ACT] == "Record Goods Receipt", TS]
        expected["days_since_last_gr"] = (t - grs.max()) / DAY if len(grs) else np.nan
        window = ev[(ev[TS] > t) & (ev[TS] <= t + HORIZON)]
        expected["needs_correction"] = int(window[ACT].isin(CORRECTIONS).any())
        vendor = known[(known["vendor"] == row["vendor"]) & (known["label_known_at"] <= t)]
        expected["vendor_known_invoices"] = len(vendor)
        expected["vendor_known_corrections"] = int(vendor["needs_correction"].sum())
        for column, value in expected.items():
            compared += 1
            mismatches += not same(row[column], value)
    return compared, mismatches


def render(d: pd.DataFrame, log_end: pd.Timestamp, compared: int, mismatches: int, ties: dict) -> str:
    used = d[d["split"] != "unused"]
    rows = []
    for part in make_splits(log_end):
        s = d[d["split"] == part.name]
        rows.append(
            f"| {part.name} | {part.start:%Y-%m-%d} | {part.end:%Y-%m-%d %H:%M} | {len(s):,} | "
            f"{s['needs_correction'].mean():.2%} ({int(s['needs_correction'].sum()):,}) | "
            f"{(part.end + HORIZON):%Y-%m-%d %H:%M} |"
        )
    first = used["outcome_first_correction"].value_counts()
    counts = [c for c in d.columns if c.startswith("n_before_")]
    return "\n".join(
        [
            "# Decision point: pay as recorded, or ask a person?",
            "",
            "Generated by `python src/decision_dataset.py`. Do not edit by hand.",
            "",
            "## Definition",
            "",
            f"- **Decision moment:** an invoice is recorded (`{DECISION}`). The log holds {len(d):,} of them.",
            "- **Question:** can this invoice be paid as recorded, or should a person look at it?",
            "- **Label `needs_correction`:** 1 if the same purchase item records a correction within "
            f"{HORIZON.days} days after the decision: {', '.join(CORRECTIONS)}.",
            f"- Events at exactly the decision moment are neither features nor outcomes "
            f"({ties['features']:,} history events and {ties['label']:,} corrections share a decision's timestamp).",
            "",
            "## Splits",
            "",
            "| Split | Decisions from | to (exclusive) | Decisions | needs_correction | Labels complete by |",
            "|---|---|---|---:|---:|---|",
            *rows,
            "",
            f"Each split's labels are complete before the next split starts. The other {int((d['split'] == 'unused').sum()):,} "
            "decisions (in the gaps, or with a window that runs past the end of the log) are not used for training or "
            "evaluation; vendor history still counts them once their outcome is known.",
            "",
            "## What the positives are",
            "",
            "First correction inside the window, all three splits:",
            "",
            "| Correction | Decisions | Share of positives |",
            "|---|---:|---:|",
            *[f"| {a} | {n:,} | {n / first.sum():.1%} |" for a, n in first.items()],
            "",
            "## Features known at the decision moment",
            "",
            "| Feature | Meaning |",
            "|---|---|",
            "| " + ", ".join(f"`{c}`" for c in STATIC.values()) + " | Attributes of the purchase item |",
            "| `invoice_value` | Value on the invoice event (anonymized EUR) |",
            "| `invoice_user`, `invoice_user_is_batch` | Who recorded the invoice |",
            f"| `n_before_*` ({len(counts)} columns) | Count of each system-recorded activity in the item before the decision |",
            "| `invoice_seq` | 1 for the item's first invoice, 2 for the second, and so on |",
            "| `days_since_po`, `po_value`, `po_user` | Purchase order item: age, value, creator |",
            "| `days_since_last_gr`, `days_since_prev_invoice` | Time since the latest goods receipt and the previous invoice |",
            "| `vendor_known_invoices`, `vendor_known_corrections`, `vendor_known_correction_rate` | "
            "The vendor's invoices whose outcome was already known, and how many needed a correction |",
            "",
            "Columns starting with `outcome_`, `needs_correction` and `label_known_at` describe the future and are never features.",
            "",
            "## Leakage checks",
            "",
            f"- Splits: each split ends at least {HORIZON.days} days before the next one starts (checked in `make_splits`).",
            f"- Brute force: for 300 random decisions, every count feature, the goods-receipt timing, the label and the "
            f"vendor history were recomputed directly from the events. **{mismatches} mismatches in {compared:,} values.**",
            "",
        ]
    )


def main() -> int:
    started = time.perf_counter()
    df, rule = pa.apply_time_rule(pa.load_events())
    d = build(df, rule.log_end)

    # Events that share a decision's exact timestamp: reported, never used.
    stamps = d[["case_id", "decision_time"]].rename(columns={"case_id": CASE, "decision_time": TS}).drop_duplicates()
    same_time = df.merge(stamps, on=[CASE, TS])
    ties = {
        "features": int(((same_time[ACT] != DECISION) & ~same_time[ACT].isin(pa.VENDOR_DATED)).sum()),
        "label": int(same_time[ACT].isin(CORRECTIONS).sum()),
    }

    compared, mismatches = brute_force_check(df, d)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(OUT, index=False)
    DOC.write_text(render(d, rule.log_end, compared, mismatches, ties), encoding="utf-8")

    for name, s in d.groupby("split", sort=False):
        print(f"{name:<11} {len(s):>7,} decisions  needs_correction {s['needs_correction'].mean():.2%}")
    print(f"Brute-force check: {mismatches} mismatches in {compared:,} values")
    print(f"Wrote {OUT.relative_to(ROOT).as_posix()} ({d.shape[1]} columns) and {DOC.relative_to(ROOT).as_posix()} "
          f"in {time.perf_counter() - started:,.0f} s")
    if mismatches:
        print("FAILED: the vectorised features disagree with the brute-force recomputation", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
