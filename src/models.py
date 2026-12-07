"""Baseline models for the invoice decision, and the measures every model is judged by.

Decision rule: pay an invoice automatically if its predicted risk of needing a correction is at
or below a threshold; otherwise a person looks at it (fail-closed). The threshold is chosen on
validation for a target correction rate among automatically paid invoices, then measured once
on test. The same measures will judge the LLM agent.
"""

from __future__ import annotations

from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = ROOT / "data" / "processed" / "decisions.parquet"
LABEL = "needs_correction"
SPLITS = ("train", "validation", "test")

CATEGORICAL = [
    "item_category", "item_type", "document_type", "spend_area", "sub_spend_area",
    "spend_class", "company", "invoice_user", "po_user",
]
LOW_CARDINALITY = ["item_category", "item_type", "document_type", "spend_area", "spend_class", "company"]
FLAGS = ["gr_based_iv", "goods_receipt_flag", "invoice_user_is_batch"]
# Identifiers, timestamps, the label, and columns with a single value in this log. The raw
# vendor id is left out on purpose: the vendor's history enters through vendor_known_* only.
NOT_FEATURES = {"case_id", "decision_time", "label_known_at", "split", "vendor", "doc_category", "source", LABEL}


def load_splits(path: Path = DECISIONS) -> dict[str, pd.DataFrame]:
    d = pd.read_parquet(path)
    return {name: d[d["split"] == name].reset_index(drop=True) for name in SPLITS}


def numeric_columns(d: pd.DataFrame) -> list[str]:
    """Every remaining column that describes the past; outcome_* columns describe the future."""
    skip = NOT_FEATURES | set(CATEGORICAL) | set(FLAGS)
    cols = [c for c in d.columns if c not in skip and not c.startswith("outcome_")]
    not_numeric = [c for c in cols if not pd.api.types.is_numeric_dtype(d[c])]
    if not_numeric:
        raise ValueError(f"unexpected non-numeric feature columns: {not_numeric}")
    return cols


def _signed_log1p(x):
    return np.sign(x) * np.log1p(np.abs(x))


def _as_float(x):
    return np.asarray(x, dtype=float)


def logistic_model(numeric: list[str]):
    """The simple model: signed-log numerics, one-hot of the low-cardinality attributes."""
    pre = ColumnTransformer(
        [
            ("num", make_pipeline(
                FunctionTransformer(_signed_log1p, feature_names_out="one-to-one"),
                SimpleImputer(strategy="median", add_indicator=True),
                StandardScaler(),
            ), numeric),
            ("flag", FunctionTransformer(_as_float, feature_names_out="one-to-one"), FLAGS),
            ("cat", OneHotEncoder(handle_unknown="infrequent_if_exist", min_frequency=50), LOW_CARDINALITY),
        ]
    )
    return make_pipeline(pre, LogisticRegression(C=0.5, max_iter=5000))


def lightgbm_model(seed: int = 7) -> lgb.LGBMClassifier:
    """Fixed, conservative settings: validation is kept for calibration and the threshold,
    so it is not spent on tuning."""
    return lgb.LGBMClassifier(
        n_estimators=600, learning_rate=0.03, num_leaves=31, min_child_samples=100,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0,
        random_state=seed, verbose=-1,
    )


def lightgbm_frame(df: pd.DataFrame, numeric: list[str], categories: dict[str, list]) -> pd.DataFrame:
    """Features for LightGBM; categories are fixed from training, so unseen values become missing."""
    x = df[numeric].copy()
    for c in FLAGS:
        x[c] = df[c].astype(int)
    for c in CATEGORICAL:
        x[c] = pd.Categorical(df[c], categories=categories[c])
    return x


def fit_isotonic(p_validation: np.ndarray, y_validation: np.ndarray) -> IsotonicRegression:
    """Map raw scores to observed correction rates on validation; keeps the ranking."""
    return IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(p_validation, y_validation)


# ---- measures -------------------------------------------------------------------------------


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval for a rate of k in n."""
    if n == 0:
        return (0.0, 1.0)
    rate = k / n
    centre = (rate + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def expected_calibration_error(y: np.ndarray, p: np.ndarray, bins: int = 15) -> float:
    """Weighted gap between predicted and observed rates over equal-count bins."""
    table = reliability_table(y, p, bins)
    return float((table["n"] * (table["mean_predicted"] - table["observed"]).abs()).sum() / table["n"].sum())


def reliability_table(y: np.ndarray, p: np.ndarray, bins: int = 15) -> pd.DataFrame:
    """Quantile bins of the predictions: mean prediction, observed rate and its 95% interval.

    Bins are cut on the prediction values, so equal predictions always share a bin (calibrated
    scores have long runs of ties; splitting a tie between bins would invent differences). A
    constant model therefore gets one bin."""
    frame = pd.DataFrame({"y": y, "p": p})
    frame["bin"] = pd.qcut(frame["p"], bins, labels=False, duplicates="drop") if frame["p"].nunique() > 1 else 0
    g = frame.groupby("bin")
    table = pd.DataFrame({"n": g.size(), "mean_predicted": g["p"].mean(), "observed": g["y"].mean(), "k": g["y"].sum()})
    bounds = [wilson(k, n) for k, n in zip(table["k"], table["n"])]
    table["low"], table["high"] = [b[0] for b in bounds], [b[1] for b in bounds]
    return table.reset_index(drop=True)


def scores(y: np.ndarray, p: np.ndarray, reference_rate: float) -> dict:
    """Probability quality. Brier skill is measured against always predicting `reference_rate`
    (the training rate); a constant model has no ranking, so its AUCs are not defined."""
    brier = brier_score_loss(y, p)
    brier_ref = brier_score_loss(y, np.full(len(y), reference_rate))
    ranked = len(np.unique(p)) > 1
    return {
        "brier": brier,
        "brier_skill": 1 - brier / brier_ref,
        "log_loss": log_loss(y, np.clip(p, 1e-6, 1 - 1e-6)),
        "roc_auc": roc_auc_score(y, p) if ranked else np.nan,
        "pr_auc": average_precision_score(y, p) if ranked else np.nan,
        "ece": expected_calibration_error(y, p),
        "mean_predicted": float(np.mean(p)),
        "observed": float(np.mean(y)),
    }


def risk_coverage(y: np.ndarray, p: np.ndarray) -> pd.DataFrame:
    """For every threshold t (each distinct prediction), pay automatically all invoices with
    p <= t: the share paid automatically (coverage) and the correction rate among them (risk)."""
    order = np.argsort(p, kind="stable")
    ps, ys = np.asarray(p)[order], np.asarray(y)[order]
    thresholds, first = np.unique(ps, return_index=True)
    last = np.r_[first[1:] - 1, len(ps) - 1]
    n_auto = last + 1
    corrections = np.cumsum(ys)[last]
    return pd.DataFrame(
        {"threshold": thresholds, "n_auto": n_auto, "corrections": corrections,
         "coverage": n_auto / len(ps), "risk": corrections / n_auto}
    )


def pick_threshold(y: np.ndarray, p: np.ndarray, target: float) -> float | None:
    """The highest-coverage threshold whose risk stays under `target` even at the pessimistic
    end of its 95% interval. None means no threshold qualifies: nothing is paid automatically."""
    rc = risk_coverage(y, p)
    upper = np.array([wilson(k, n)[1] for k, n in zip(rc["corrections"], rc["n_auto"])])
    # A non-finite prediction marks an invalid answer: it is never paid automatically, so it can
    # never be the threshold.
    ok = rc[(upper <= target) & np.isfinite(rc["threshold"])]
    if ok.empty:
        return None
    return float(ok.loc[ok["coverage"].idxmax(), "threshold"])


def operating_point(y: np.ndarray, p: np.ndarray, threshold: float | None) -> dict:
    """What happens on a split when invoices with p <= threshold are paid automatically."""
    auto = np.zeros(len(p), dtype=bool) if threshold is None else np.asarray(p) <= threshold
    n, k = int(auto.sum()), int(np.asarray(y)[auto].sum())
    low, high = wilson(k, n)
    return {
        "threshold": threshold, "auto_paid": n, "coverage": n / len(p), "corrections": k,
        "risk": k / n if n else np.nan, "risk_low": low if n else np.nan, "risk_high": high if n else np.nan,
    }
