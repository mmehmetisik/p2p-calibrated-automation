"""Sizes the euro impact (step 6) and writes docs/euro-impact.md.

This is the Python twin of the Alteryx workflow alteryx/euro_impact.yxmd. Both read the three tables
src/euro_inputs.py writes to data/processed/euro/ and the assumptions in alteryx/euro_assumptions.csv,
and both write the same named metrics: this script to data/interim/euro/python_metrics.csv, the
workflow to data/interim/euro/alteryx_metrics.csv. When the workflow's file is there, every metric
must match this script's, or the script fails and the page says so.

Definitions, the same in both tools:

- An item's value is its net worth on its first event (items.csv). Where items count once, each
  item adds its value once.
- A release was done by a person unless the user name starts with "batch" (step 4). Its wait runs
  from the latest invoice recorded for the item before the release (step 4) to the release.
- The log records no invoice amount. Per invoice, value is counted two ways: an equal share of the
  item's value across all its invoices in the log, or the item's whole value (an upper bound).
- A release belongs to a test invoice when it is the item's and its latest invoice is that one.

Run from the repository root: .venv/Scripts/python src/euro_impact.py
"""

from __future__ import annotations

import math
import sys

import numpy as np
import pandas as pd

import models as m
import process_analysis as pa

INPUTS = m.ROOT / "data" / "processed" / "euro"
ASSUMPTIONS = m.ROOT / "alteryx" / "euro_assumptions.csv"
RESULTS = m.ROOT / "data" / "interim" / "euro"
PYTHON_METRICS = RESULTS / "python_metrics.csv"
ALTERYX_METRICS = RESULTS / "alteryx_metrics.csv"
DOC = m.ROOT / "docs" / "euro-impact.md"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DAY_SECONDS = 86_400
RTOL = 1e-9  # sums of many values can differ in their last digits when added in another order


def read_inputs() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    text = {"case_id": str, "release_time": str, "resource": str, "invoice_time": str, "decision_time": str}
    items = pd.read_csv(INPUTS / "items.csv", dtype={"case_id": str})
    releases = pd.read_csv(INPUTS / "releases.csv", dtype=text, keep_default_na=False)
    test = pd.read_csv(INPUTS / "test_invoices.csv", dtype=text)
    assumptions = pd.read_csv(ASSUMPTIONS)
    return items, releases, test, assumptions


def to_time(text: pd.Series) -> pd.Series:
    return pd.to_datetime(text, format=TIME_FORMAT)


def each_item_once(rows: pd.DataFrame) -> float:
    return float(rows.drop_duplicates("case_id")["item_value"].sum())


def metrics(items: pd.DataFrame, releases: pd.DataFrame, test: pd.DataFrame, assumptions: pd.DataFrame) -> dict:
    out: dict[str, float] = {}
    out["log.items"] = len(items)
    out["log.items_value"] = float(items["item_value"].sum())
    out["log.items_value_changes"] = int(items["value_changes"].sum())

    r = releases.merge(items, on="case_id", how="left", validate="many_to_one")
    r["by"] = np.where(pa.is_batch(r["resource"]), "batch", "human")
    r["has_invoice"] = r["invoice_time"] != ""
    waited = r[r["has_invoice"]]
    r.loc[r["has_invoice"], "days"] = (
        to_time(waited["release_time"]) - to_time(waited["invoice_time"])).dt.total_seconds() / DAY_SECONDS
    r["value_equal_share"] = r["item_value"] / r["invoices"].where(r["invoices"] > 0)

    for by in ("human", "batch"):
        s = r[r["by"] == by]
        w = s[s["has_invoice"]]
        span = (to_time(w["release_time"]).max() - to_time(w["invoice_time"]).min()).total_seconds() / DAY_SECONDS
        value_days_share = float((w["value_equal_share"] * w["days"]).sum())
        value_days_whole = float((w["item_value"] * w["days"]).sum())
        out[f"releases.{by}.count"] = len(s)
        out[f"releases.{by}.items"] = s["case_id"].nunique()
        out[f"releases.{by}.items_value"] = each_item_once(s)
        out[f"releases.{by}.items_value_share"] = out[f"releases.{by}.items_value"] / out["log.items_value"]
        out[f"releases.{by}.without_invoice"] = len(s) - len(w)
        out[f"releases.{by}.median_days"] = float(w["days"].median())
        out[f"releases.{by}.value_days_equal_share"] = value_days_share
        out[f"releases.{by}.value_days_whole"] = value_days_whole
        out[f"releases.{by}.span_days"] = span
        out[f"releases.{by}.avg_value_waiting_equal_share"] = value_days_share / span
        out[f"releases.{by}.avg_value_waiting_whole"] = value_days_whole / span

    people = r[(r["by"] == "human") & r["has_invoice"]]
    for _, a in assumptions[assumptions["assumption"] == "payment_term"].iterrows():
        level, term = a["level"], float(a["value"])
        late = people[people["days"] > term]
        out[f"late.{level}.term_days"] = term
        out[f"late.{level}.releases"] = len(late)
        out[f"late.{level}.share"] = len(late) / len(people)
        out[f"late.{level}.items"] = late["case_id"].nunique()
        out[f"late.{level}.value_equal_share"] = float(late["value_equal_share"].sum())
        out[f"late.{level}.items_value"] = each_item_once(late)

    t = test.merge(items, on="case_id", how="left", validate="many_to_one")
    keys = t[["case_id", "decision_time", "decision"]].drop_duplicates()
    if keys.duplicated(["case_id", "decision_time"]).any():
        raise ValueError("an invoice has two different decisions")
    linked = people.merge(keys, left_on=["case_id", "invoice_time"], right_on=["case_id", "decision_time"])
    all_value = each_item_once(t)
    for group in ("pay", "review", "all"):
        tg = t if group == "all" else t[t["decision"] == group]
        lg = linked if group == "all" else linked[linked["decision"] == group]
        corrected = tg[tg["needs_correction"] == 1]
        out[f"test.{group}.invoices"] = len(tg)
        out[f"test.{group}.items"] = tg["case_id"].nunique()
        out[f"test.{group}.items_value"] = each_item_once(tg)
        out[f"test.{group}.items_value_share"] = out[f"test.{group}.items_value"] / all_value
        out[f"test.{group}.corrections"] = len(corrected)
        out[f"test.{group}.correction_items"] = corrected["case_id"].nunique()
        out[f"test.{group}.correction_items_value"] = each_item_once(corrected)
        out[f"test.{group}.largest_item_value"] = float(tg["item_value"].max())
        out[f"test.{group}.correction_largest_item_value"] = float(corrected["item_value"].max())
        out[f"test.{group}.releases_by_people"] = len(lg)
        out[f"test.{group}.release_median_days"] = float(lg["days"].median())

    for _, a in assumptions[assumptions["assumption"] == "minutes_per_release"].iterrows():
        level, minutes = a["level"], float(a["value"])
        out[f"time.{level}.minutes"] = minutes
        out[f"time.{level}.hours_all_people"] = out["releases.human.count"] * minutes / 60
        out[f"time.{level}.hours_rule_pays"] = out["test.pay.releases_by_people"] * minutes / 60
    return out


def compare(ours: dict, path) -> list[str]:
    """Every difference between our metrics and the other tool's; empty when they agree."""
    theirs = pd.read_csv(path, encoding="utf-8-sig")  # Alteryx may start the file with a byte-order mark
    problems = []
    if list(theirs.columns) != ["metric", "value"]:
        return [f"expected the columns metric,value, found {','.join(theirs.columns)}"]
    if theirs["metric"].duplicated().any():
        problems.append(f"metrics listed twice: {sorted(theirs.loc[theirs['metric'].duplicated(), 'metric'])}")
    other = dict(zip(theirs["metric"], pd.to_numeric(theirs["value"], errors="coerce")))
    problems += [f"missing: {k}" for k in ours if k not in other]
    problems += [f"not expected: {k}" for k in other if k not in ours]
    for k in ours.keys() & other.keys():
        a, b = float(ours[k]), float(other[k])
        same = (math.isnan(a) and math.isnan(b)) or (
            not math.isnan(b) and math.isclose(a, b, rel_tol=RTOL, abs_tol=1e-12))
        if not same:
            problems.append(f"{k}: Python {a!r}, Alteryx {b!r}")
    return problems


def shown(path) -> str:
    """A path for messages: relative to the repository when it is inside it."""
    return str(path.relative_to(m.ROOT)) if path.is_relative_to(m.ROOT) else str(path)


def eur(v: float) -> str:
    return f"{v / 1e6:,.1f}"


def concentration(f: dict) -> str:
    """By count against by value, for the invoices the rule pays: the threshold holds one, not the other."""
    share = f["test.pay.correction_items_value"] / f["test.pay.items_value"]
    largest = f["test.pay.correction_largest_item_value"]
    which = ("the largest item the rule paid automatically" if largest == f["test.pay.largest_item_value"]
             else "the largest of them")
    return (f"By count, {f['test.pay.corrections'] / f['test.pay.invoices']:.1%} of the invoices paid automatically "
            f"needed a correction. By value the picture differs: their {f['test.pay.correction_items']:,} items hold "
            f"{share:.1%} of the value of the items paid automatically, and one of them, {which}, worth "
            f"{eur(largest)}, holds {largest / f['test.pay.correction_items_value']:.0%} of that alone. The rule's "
            "threshold limits how often an automatic payment needs a correction, not how much value it involves.")


def doc(f: dict, assumptions: pd.DataFrame, agreement: str) -> str:
    levels = ("low", "central", "high")
    people_waits = f["releases.human.count"] - f["releases.human.without_invoice"]
    return "\n".join([
        "# Euro impact: the value behind the bottleneck, and what the decision rule touches",
        "",
        "Generated by [`src/euro_impact.py`](../src/euro_impact.py) from the tables "
        "[`src/euro_inputs.py`](../src/euro_inputs.py) extracts from the log. Do not edit by hand.",
        "",
        "Amounts are in **million anonymized EUR**: the publisher scaled every amount by one factor, so shares and "
        "ratios hold, but the totals are not real euros. **Measured** means counted in the log. **Estimated** means it "
        "also depends on an assumption named next to it. A historical log shows where value waited and where people "
        "worked; it cannot show what automation would save.",
        "",
        "## The bottleneck in value (measured)",
        "",
        "| Payment-block releases | By people | By batch jobs |",
        "|---|---:|---:|",
        f"| Releases | {f['releases.human.count']:,} | {f['releases.batch.count']:,} |",
        f"| Purchase items | {f['releases.human.items']:,} | {f['releases.batch.items']:,} |",
        f"| Value of those items, each item once | {eur(f['releases.human.items_value'])} | "
        f"{eur(f['releases.batch.items_value'])} |",
        f"| ... as a share of all items' value in the log | {f['releases.human.items_value_share']:.1%} | "
        f"{f['releases.batch.items_value_share']:.1%} |",
        f"| Median days from the invoice to the release | {f['releases.human.median_days']:.1f} | "
        f"{f['releases.batch.median_days']:.1f} |",
        f"| Releases with no invoice recorded before them | {f['releases.human.without_invoice']:,} | "
        f"{f['releases.batch.without_invoice']:,} |",
        "",
        f"All {f['log.items']:,} items in the log are worth {eur(f['log.items_value'])}.",
        "",
        "## Value waiting for a release (estimated: the invoice amount)",
        "",
        "Each invoice waits from the moment it is recorded until its payment block is released. The log records no "
        "invoice amount, only the item's value, so what an invoice held is counted two ways: an equal share of its "
        "item's value across the item's invoices, or the item's whole value, an upper bound. Value × days, divided by "
        f"the days from the first such invoice to the last release ({f['releases.human.span_days']:.0f} for people, "
        f"{f['releases.batch.span_days']:.0f} for batch jobs), gives the value waiting on an average day:",
        "",
        "| Value waiting for a release on an average day | By people | By batch jobs |",
        "|---|---:|---:|",
        f"| Equal share of the item's value per invoice | {eur(f['releases.human.avg_value_waiting_equal_share'])} | "
        f"{eur(f['releases.batch.avg_value_waiting_equal_share'])} |",
        f"| Whole item value per invoice (upper bound) | {eur(f['releases.human.avg_value_waiting_whole'])} | "
        f"{eur(f['releases.batch.avg_value_waiting_whole'])} |",
        "",
        "This is not a cost to the buyer, whose cash stays in its account while an invoice waits. It is the vendors' "
        "money waiting on people. Blocks still open when the log was extracted are not counted, so the waits are, if "
        "anything, understated.",
        "",
        "## Released after an assumed payment term (estimated: the term)",
        "",
        "If an invoice falls due a fixed number of days after it is recorded, a release after that day came too late "
        "to pay on time. The log records no payment terms, and real terms differ by vendor.",
        "",
        "| Assumed term | Releases by people after it | Share | Items | Value, equal share per invoice | "
        "Value of those items, each once |",
        "|---|---:|---:|---:|---:|---:|",
        *[f"| {f[f'late.{lv}.term_days']:.0f} days | {f[f'late.{lv}.releases']:,} | {f[f'late.{lv}.share']:.1%} | "
          f"{f[f'late.{lv}.items']:,} | {eur(f[f'late.{lv}.value_equal_share'])} | {eur(f[f'late.{lv}.items_value'])} |"
          for lv in levels],
        "",
        f"Shares are of the {people_waits:,} releases by people with an invoice before them.",
        "",
        "## The decision rule in value, test period (measured on the replay)",
        "",
        "The decision service's answers for the test invoices ([step 9](decision-service.md)), next to what "
        "happened to those invoices in the log.",
        "",
        "| Test invoices, 2018-10-01 to 2018-11-19 | Paid automatically | Sent to a person | All |",
        "|---|---:|---:|---:|",
        *[f"| {label} | " + " | ".join(
            fmt(key(g) if callable(key) else f[f"test.{g}.{key}"]) for g in ("pay", "review", "all")) + " |"
          for label, key, fmt in (
              ("Invoices", "invoices", lambda v: f"{v:,}"),
              ("... as a share of all test invoices",
               lambda g: f[f"test.{g}.invoices"] / f["test.all.invoices"], lambda v: f"{v:.1%}"),
              ("Purchase items", "items", lambda v: f"{v:,}"),
              ("Value of those items, each once", "items_value", eur),
              ("... as a share of all test items' value", "items_value_share", lambda v: f"{v:.1%}"),
              ("Invoices whose item needed a correction within 60 days", "corrections", lambda v: f"{v:,}"),
              ("... their items", "correction_items", lambda v: f"{v:,}"),
              ("... value of those items, each once", "correction_items_value", eur),
              ("Payment blocks people released on these invoices", "releases_by_people", lambda v: f"{v:,}"),
              ("... median days from the invoice to the release", "release_median_days", lambda v: f"{v:.1f}"),
          )],
        "",
        "An item can have invoices in both columns, so their items and values do not add up to the last column. For "
        "invoices whose item needed a correction, the item's value is the most a wrong automatic payment could "
        "involve; the log does not record how large each correction was.",
        "",
        concentration(f),
        "",
        "## People's time (estimated: minutes per release)",
        "",
        "| Minutes per release (assumed) | " + " | ".join(f"{f[f'time.{lv}.minutes']:.0f}" for lv in levels) + " |",
        "|---|---:|---:|---:|",
        f"| All {f['releases.human.count']:,} releases by people in the log, hours | "
        + " | ".join(f"{f[f'time.{lv}.hours_all_people']:,.0f}" for lv in levels) + " |",
        f"| The {f['test.pay.releases_by_people']:,} releases by people on test invoices the rule pays, hours | "
        + " | ".join(f"{f[f'time.{lv}.hours_rule_pays']:,.1f}" for lv in levels) + " |",
        "",
        "The log does not record how long a release takes. The second row counts these releases as work the rule "
        "would have made unnecessary; the log does not record why a block was set, so that too is an assumption.",
        "",
        "## Assumptions",
        "",
        "Both tools read them from [`alteryx/euro_assumptions.csv`](../alteryx/euro_assumptions.csv).",
        "",
        "| Assumption | Low | Central | High | Note |",
        "|---|---:|---:|---:|---|",
        *[f"| {name.replace('_', ' ')} ({rows['unit'].iloc[0]}) | "
          + " | ".join(f"{rows.set_index('level').loc[lv, 'value']:g}" for lv in levels)
          + f" | {rows['note'].iloc[0]} |"
          for name, rows in assumptions.groupby("assumption", sort=False)],
        "",
        "## How the numbers were made",
        "",
        "- An item's value is its net worth on its first event in the log, usually the purchase order item's "
        f"creation; a later event records a different value for {f['log.items_value_changes']:,} of the "
        f"{f['log.items']:,} items ({f['log.items_value_changes'] / f['log.items']:.1%}). One value per item keeps "
        "\"each item once\" well defined.",
        "- Releases by people and by batch jobs, and each release's invoice, follow step 4: batch jobs are the "
        "users whose name starts with \"batch\", and a release belongs to the latest invoice recorded for its item "
        "before it.",
        "- Invoices per item are the item's \"Record Invoice Receipt\" events in the whole log.",
        f"- Two tools compute every number here from the same inputs: {agreement}",
        "",
        "## Run it",
        "",
        "```bash",
        ".venv/Scripts/python src/euro_inputs.py   # the three input tables",
        ".venv/Scripts/python src/euro_impact.py   # this page; compares with Alteryx when its output is there",
        "```",
        "",
        "For the Alteryx side, open [`alteryx/euro_impact.yxmd`](../alteryx/euro_impact.yxmd) in Alteryx Designer and run "
        "it after `src/euro_inputs.py`. It reads the same three tables and the assumptions file, and writes "
        "`data/interim/euro/alteryx_metrics.csv`; running `src/euro_impact.py` again then compares every metric.",
        "",
    ])


def main() -> int:
    items, releases, test, assumptions = read_inputs()
    f = metrics(items, releases, test, assumptions)
    RESULTS.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"metric": list(f), "value": list(f.values())}).to_csv(PYTHON_METRICS, index=False)

    problems = compare(f, ALTERYX_METRICS) if ALTERYX_METRICS.exists() else None
    if problems is None:
        agreement = ("this script, and the Alteryx workflow [`alteryx/euro_impact.yxmd`](../alteryx/euro_impact.yxmd), "
                     "which has not been run yet.")
    elif not problems:
        agreement = (f"this script and the Alteryx workflow [`alteryx/euro_impact.yxmd`](../alteryx/euro_impact.yxmd) "
                     f"agree on all {len(f)} metrics (relative tolerance {RTOL:g}).")
    else:
        agreement = (f"**this script and the Alteryx workflow disagree on {len(problems)} of {len(f)} metrics**; "
                     "see the output of `src/euro_impact.py`.")
    DOC.write_text(doc(f, assumptions, agreement), encoding="utf-8")

    print(f"{len(f)} metrics written to {shown(PYTHON_METRICS)}")
    if problems is None:
        print(f"No Alteryx output at {shown(ALTERYX_METRICS)} yet; nothing compared.")
    elif problems:
        print(f"Alteryx and Python disagree on {len(problems)} metric{'' if len(problems) == 1 else 's'}:", *problems[:20], sep="\n  ", file=sys.stderr)
    else:
        print(f"Alteryx and Python agree on all {len(f)} metrics.")
    print(f"Wrote {shown(DOC)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
