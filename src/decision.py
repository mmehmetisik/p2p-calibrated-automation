"""The invoice decision as a service makes it: pay automatically, or let a person review it.

`Decider.decide()` answers for one invoice, identified by its purchase item (`case_id`) and the
moment the invoice was recorded (`decision_time`). It reads the invoice's features as they were
known at that moment, from the decision table that decision_dataset.py builds and checks for
leakage, and scores them with the logistic regression carried forward from notebook 02
(models/baseline.joblib). The invoice is paid automatically only if its calibrated risk of
needing a correction is at or below the threshold chosen on validation for the target
correction rate. That is the rule of models.operating_point, so the service makes the decisions
notebook 02 measured.

Fail-closed: only an explicit "pay" pays. An unknown invoice, two different invoices under one
key, a value missing where training never had one, a model error, a risk that is not a
probability, or a target with no qualifying threshold all give "review", with the cause in
`error`.

Money is computed here, by code, never by a language model. The log records no invoice amount:
`item_value` is the value the log records on the invoice event, which is the purchase item's net
worth and the same on every invoice of the item, in anonymized EUR (the publisher scaled every
amount by the same factor). It is the value at stake, not the sum to pay.
The outcome columns are never loaded, so the service cannot see what happened after a decision.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

import models as m

log = logging.getLogger(__name__)

ARTIFACT = m.ROOT / "models" / "baseline.joblib"
DEFAULT_TARGET = 0.02
PAY, REVIEW = "pay", "review"
KEY = ["case_id", "decision_time"]
CURRENCY = "EUR (anonymized)"
TOP_REASONS = 3

LABELS = {
    "invoice_value": "invoice value",
    "po_value": "order value",
    "invoice_seq": "invoice number for this item",
    "days_since_po": "days since the purchase order",
    "days_since_last_gr": "days since the last goods receipt",
    "days_since_prev_invoice": "days since the previous invoice for this item",
    "vendor_known_invoices": "vendor's invoices with a known outcome",
    "vendor_known_corrections": "vendor's invoices that needed a correction",
    "vendor_known_correction_rate": "vendor's correction rate so far",
    "gr_based_iv": "invoice checked against the goods receipt",
    "goods_receipt_flag": "goods receipt required",
    "invoice_user_is_batch": "invoice recorded by a batch user",
    "item_category": "item category",
    "item_type": "item type",
    "document_type": "document type",
    "spend_area": "spend area",
    "spend_class": "spend class",
    "company": "company",
}
MONEY = {"invoice_value", "po_value"}
RATES = {"vendor_known_correction_rate"}
DAYS = {"days_since_po", "days_since_last_gr", "days_since_prev_invoice"}


def label(column: str) -> str:
    if column in LABELS:
        return LABELS[column]
    if column.startswith("n_before_"):
        return f"earlier '{column.removeprefix('n_before_').replace('_', ' ')}' events on this item"
    return column.replace("_", " ")


def show(column: str, value) -> str:
    if pd.isna(value):
        return "none recorded"
    if column in m.FLAGS:
        return "yes" if bool(value) else "no"
    if column in MONEY:
        return f"{float(value):,.0f} {CURRENCY}"
    if column in RATES:
        return f"{float(value):.1%}"
    if column in DAYS:
        return f"{float(value):,.1f}"
    if isinstance(value, (int, float, np.number)):
        return f"{float(value):,.0f}"
    return str(value)


def parse_time(value) -> pd.Timestamp:
    """A moment as the decision table stores it: UTC, in nanoseconds. A time without a zone is
    read as UTC, the zone of every time in the log."""
    t = pd.Timestamp(value)
    t = t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
    return t.as_unit("ns")


def _source(encoded: str) -> str:
    """The table column behind one column of the model's encoded input."""
    block, name = encoded.split("__", 1)
    if block == "num":
        return name.removeprefix("missingindicator_")
    if block == "flag":
        return name
    if block == "cat":
        for column in sorted(m.LOW_CARDINALITY, key=len, reverse=True):
            if name.startswith(column + "_"):
                return column
    raise ValueError(f"cannot trace encoded column {encoded!r} to a table column")


def _dense(x) -> np.ndarray:
    return x.toarray() if hasattr(x, "toarray") else np.asarray(x, dtype=float)


class Decider:
    """Loads the model and the decision table once; answers for one invoice at a time.

    A problem found while loading (a missing file, a target without a validated threshold, an
    encoded column that cannot be traced) stops the service from starting, rather than letting
    it answer with something unchecked."""

    def __init__(self, target: float = DEFAULT_TARGET, artifact_path: Path = ARTIFACT,
                 table_path: Path = m.DECISIONS):
        artifact = joblib.load(artifact_path)
        if artifact["name"] != "Logistic regression":
            raise ValueError(f"expected the logistic regression carried forward, got {artifact['name']!r}")
        if target not in artifact["thresholds"]:
            raise ValueError(f"no threshold was chosen for a {target} target; known targets: {sorted(artifact['thresholds'])}")
        self.target = target
        self.threshold = artifact["thresholds"][target]
        self.model, self.calibrator = artifact["model"], artifact["calibrator"]
        self.pre, self.lr = self.model[0], self.model[-1]
        self.model_name = f"{artifact['name']} ({artifact['trained_on']})"
        self.features = list(artifact["numeric"]) + m.FLAGS + m.LOW_CARDINALITY

        table = pd.read_parquet(table_path, columns=KEY + ["split"] + self.features)
        table["decision_time"] = table["decision_time"].dt.as_unit("ns")
        self.table = table
        self._rows = table.groupby(KEY, sort=False).indices

        train = table[table["split"] == "train"]
        self.never_missing = [c for c in self.features if train[c].notna().all()]
        sources = [_source(name) for name in self.pre.get_feature_names_out()]
        self._columns = list(dict.fromkeys(sources))
        # One row per table column, one 1 per encoded column it became: sums shares by table column.
        self._group = np.array([[s == c for s in sources] for c in self._columns], dtype=float)
        self._mean = _dense(self.pre.transform(train[self.features])).mean(axis=0)
        self._coef = self.lr.coef_[0]

    def describe(self) -> dict:
        return {"status": "ok", "model": self.model_name, "target": self.target, "threshold": self.threshold,
                "pays_automatically": self.threshold is not None, "invoices": int(len(self.table))}

    @property
    def baseline_logit(self) -> float:
        """The score of the average training invoice; contributions are measured from here."""
        return float(self.lr.intercept_[0] + self._coef @ self._mean)

    def contributions(self, x: np.ndarray) -> pd.Series:
        """Each table column's share of one invoice's score (log-odds), against the average
        training invoice. The score of a logistic regression is a sum, so the shares are exact:
        baseline_logit + contributions.sum() is the invoice's score."""
        return pd.Series(self._group @ (self._coef * (x - self._mean)), index=self._columns)

    def _reasons(self, x: np.ndarray, row: pd.Series, decision: str) -> list[str]:
        """The factors that moved the risk most toward the decision: for "pay", those that lowered
        it against the average training invoice; for "review", those that raised it."""
        c = self.contributions(x)
        toward = c[c < 0].sort_values() if decision == PAY else c[c > 0].sort_values(ascending=False)
        return [f"{label(col)}: {show(col, row[col])} ({'lowers' if v < 0 else 'raises'} the risk)"
                for col, v in toward.head(TOP_REASONS).items()]

    def decide(self, case_id: str, decision_time) -> dict:
        out = {"case_id": str(case_id), "decision_time": None, "decision": REVIEW, "risk": None,
               "threshold": self.threshold, "target": self.target, "item_value": None, "currency": CURRENCY,
               "reasons": [], "error": None, "model": self.model_name}
        try:
            t = parse_time(decision_time)
            out["decision_time"] = t.isoformat()
            rows = self._rows.get((str(case_id), t))
            if rows is None:
                out["error"] = "no invoice is recorded for this item at this time"
                return out
            frame = self.table.iloc[rows][self.features]
            if len(frame) > 1 and (frame.nunique(dropna=False) > 1).any():
                out["error"] = "different invoices are recorded for this item at this time"
                return out
            row = frame.iloc[[0]]
            value = row["invoice_value"].iloc[0]
            out["item_value"] = None if pd.isna(value) else round(float(value), 2)
            missing = [c for c, gap in zip(self.never_missing, row[self.never_missing].isna().to_numpy()[0]) if gap]
            if missing:
                out["error"] = f"value missing where training always had one: {', '.join(missing)}"
                return out

            x = _dense(self.pre.transform(row))
            risk = float(self.calibrator.predict(self.lr.predict_proba(x)[:, 1])[0])
            if not (math.isfinite(risk) and 0.0 <= risk <= 1.0):
                out["error"] = f"the risk is not a probability: {risk}"
                return out
            out["risk"] = risk
            if self.threshold is None:
                out["error"] = f"no threshold qualifies for a {self.target:.0%} target on validation"
            elif risk <= self.threshold:
                out["decision"] = PAY
            out["reasons"] = self._reasons(x[0], row.iloc[0], out["decision"])
            return out
        except Exception as exc:  # fail-closed: whatever went wrong, a person reviews the invoice
            log.warning("decision failed for %s at %s: %r", case_id, decision_time, exc)
            out.update(decision=REVIEW, error=f"{type(exc).__name__}: {exc}"[:300])
            return out
