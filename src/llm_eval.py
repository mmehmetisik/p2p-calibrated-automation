"""Join the LLM agent's answers with the outcomes, and compare them with the baseline on the
same decisions. The measures themselves live in models.py, so every model is judged alike."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

import llm_agent as la
import models as m


def load_answers(model: str, variant: str) -> pd.DataFrame:
    rows = [json.loads(line) for line in la.answers_path(model, variant).open(encoding="utf-8")]
    a = pd.DataFrame(rows)
    a["decision_time"] = pd.to_datetime(a["decision_time"], utc=True).dt.as_unit("ns")
    return a


def with_outcomes(answers: pd.DataFrame, n: int) -> pd.DataFrame:
    """The first n decisions of each split's fixed sample order, in that order, with their answers.

    Stops unless the answers cover exactly those decisions, so every model is judged on the same
    set. Joins on the sample rather than the whole split: a few invoices of the same item are
    recorded in the same minute (36 rows over the three splits), which makes (case, time) ambiguous
    there, but no sampled decision shares its key (checked by validate="one_to_one")."""
    parts = []
    for split, a in answers.groupby("split"):
        expected = la.sample(split, n)
        expected["decision_time"] = expected["decision_time"].dt.as_unit("ns")
        if set(zip(a["case_id"], a["decision_time"])) != set(zip(expected["case_id"], expected["decision_time"])):
            raise ValueError(f"{split}: answers are not the first {n} decisions of the fixed sample")
        parts.append(expected.merge(a.drop(columns="split"), on=["case_id", "decision_time"], validate="one_to_one"))
    return pd.concat(parts, ignore_index=True)


def stated(a: pd.DataFrame) -> np.ndarray:
    """The stated probability; an invalid answer becomes +inf, which is never paid automatically."""
    return np.where(a["valid"], a["probability"].astype(float), np.inf)


def rate_echoes(a: pd.DataFrame, base_rate: float) -> pd.DataFrame:
    """Where a valid stated probability equals, as rounded in the prompt, the overall correction
    rate ("overall") or the vendor's own correction rate so far ("vendor"). Both can be true when
    the two rates round alike. The facts variant writes neither rate into the prompt, only the
    vendor's raw counts, so a match on "vendor" there means the model worked the rate out."""
    vendor_rate = (a["vendor_known_corrections"] / a["vendor_known_invoices"].replace(0, np.nan)).round(3)
    p = a["probability"].astype(float)
    return pd.DataFrame({
        "overall": a["valid"] & ((p - round(base_rate, 3)).abs() < 5e-4),
        "vendor": a["valid"] & ((p - vendor_rate).abs() < 5e-4),
    })


def paired_brier_difference(y: np.ndarray, p_a: np.ndarray, p_b: np.ndarray, n: int = 2000, seed: int = 7):
    """Brier(a) - Brier(b) on the same decisions, with a 95% percentile interval from resampling
    decisions. Negative means a is better."""
    diff = (p_a - y) ** 2 - (p_b - y) ** 2
    idx = np.random.default_rng(seed).integers(0, len(y), size=(n, len(y)))
    boots = diff[idx].mean(axis=1)
    return float(diff.mean()), float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))
