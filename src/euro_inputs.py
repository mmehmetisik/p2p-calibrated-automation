"""Writes the inputs for step 6, the euro impact, into data/processed/euro/ (not committed).

The Alteryx workflow (alteryx/euro_impact.yxmd) and its Python twin (src/euro_impact.py) size the
euro impact from the same three tables, so every number is computed twice and the two are compared.
This script only extracts what happened from the log, with the definitions of steps 4 and 9:

- items.csv: one row per purchase item: its value (net worth on the item's first event, in
  anonymized EUR), whether a later event records a different value, and how many invoices were
  recorded for it in the whole log.
- releases.csv: one row per payment-block release (step 4): who released it and when, and the
  latest invoice recorded for the item before the release.
- test_invoices.csv: one row per test invoice (step 7's test split): the decision service's answer
  (step 9) and whether the item needed a correction within 60 days.

Times are written as UTC text in one format, so both tools can join on them.

Run from the repository root: .venv/Scripts/python src/euro_inputs.py
"""

from __future__ import annotations

import sys

import numpy as np
import pandas as pd

import decision as dc
import models as m
import process_analysis as pa

OUT = m.ROOT / "data" / "processed" / "euro"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def as_text(times: pd.Series) -> pd.Series:
    """UTC times as plain text; a missing time stays empty."""
    return times.dt.tz_convert("UTC").dt.strftime(TIME_FORMAT)


def item_table(df: pd.DataFrame) -> pd.DataFrame:
    # load_events sorts each item's events by time, so "first" is the item's earliest event: usually
    # the purchase order item's creation. One value per item keeps "each item once" well defined.
    invoices = df[df[pa.ACT] == "Record Invoice Receipt"].groupby(pa.CASE).size()
    values = df.groupby(pa.CASE)[pa.VALUE]
    items = values.first().rename("item_value").to_frame()
    items["value_changes"] = (values.nunique() > 1).astype(int)
    items["invoices"] = invoices.reindex(items.index, fill_value=0).astype(int)
    return items.rename_axis("case_id").reset_index()


def release_table(df: pd.DataFrame) -> pd.DataFrame:
    r = pa.block_removals(df)
    return pd.DataFrame({
        "case_id": r[pa.CASE],
        "release_time": as_text(r[pa.TS]),
        "resource": r[pa.RES],
        "invoice_time": as_text(r["invoice_time"]),
    })


def test_invoice_table() -> pd.DataFrame:
    # The service's answers, computed for the whole split at once. Step 9's replay asked the service
    # about each of these invoices and stopped unless its answers were exactly these.
    d = dc.Decider()
    test = m.load_splits()["test"]
    risk = d.calibrator.predict(d.model.predict_proba(test)[:, 1])
    return pd.DataFrame({
        "case_id": test["case_id"].to_numpy(),
        "decision_time": as_text(test["decision_time"]).to_numpy(),
        "decision": np.where(risk <= d.threshold, dc.PAY, dc.REVIEW),
        "needs_correction": test[m.LABEL].astype(int).to_numpy(),
    })


def main() -> int:
    df, _ = pa.apply_time_rule(pa.load_events())
    tables = {"items.csv": item_table(df), "releases.csv": release_table(df), "test_invoices.csv": test_invoice_table()}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(OUT / name, index=False)

    items, releases, test = tables.values()
    by_people = ~pa.is_batch(releases["resource"])
    pay = test["decision"] == dc.PAY
    print(f"items.csv: {len(items):,} items, value {items['item_value'].sum():,.0f} (anonymized EUR)")
    print(f"releases.csv: {len(releases):,} releases, {int(by_people.sum()):,} by people "
          f"in {releases.loc[by_people, 'case_id'].nunique():,} items")
    print(f"test_invoices.csv: {len(test):,} invoices, {int(pay.sum()):,} paid automatically, "
          f"{int(test.loc[pay, 'needs_correction'].sum()):,} of those needed a correction")
    print(f"Wrote {OUT.relative_to(m.ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
