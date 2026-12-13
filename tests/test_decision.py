"""Behaviour of the decision core (step 9). Run from the repository root:

    .venv/Scripts/python -m unittest discover -s tests -v

Each test protects one behaviour and says what would go wrong if it broke.
tests/break_check.py breaks each behaviour once, in a copy of the code, and checks that its test fails.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, os.environ.get("DECISION_SRC", str(ROOT / "src")))
import decision as dc  # noqa: E402
import models as m  # noqa: E402


class DecisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = dc.Decider()
        test = m.load_splits()["test"]
        cls.test = test.assign(batch_risk=cls.d.calibrator.predict(cls.d.model.predict_proba(test)[:, 1]))
        pool = cls.test[~cls.test.duplicated(dc.KEY, keep=False)]  # invoices with a key of their own
        cls.pool = pool
        cls.below = pool[pool["batch_risk"] < cls.d.threshold].iloc[0]
        cls.at = pool[pool["batch_risk"] == cls.d.threshold].iloc[0]
        cls.above = pool[pool["batch_risk"] > cls.d.threshold].iloc[0]

    def ask(self, row):
        return self.d.decide(row["case_id"], row["decision_time"])

    def test_invoice_at_or_below_the_threshold_is_paid(self):
        """If this breaks, invoices the validated rule would pay go to a person, and the service
        no longer delivers the automation notebook 02 measured."""
        for row in (self.below, self.at):
            out = self.ask(row)
            self.assertEqual(out["decision"], dc.PAY, out)
            self.assertIsNone(out["error"])

    def test_invoice_above_the_threshold_goes_to_a_person(self):
        """If this breaks, invoices riskier than the validated threshold are paid without a person."""
        out = self.ask(self.above)
        self.assertEqual(out["decision"], dc.REVIEW)
        self.assertIsNone(out["error"])

    def test_risk_is_the_validated_models_risk(self):
        """If this breaks, the service scores invoices differently from the model notebook 02
        validated, and the correction rate measured there no longer applies."""
        sample = self.pool.sample(200, random_state=7)
        risks = [self.ask(row)["risk"] for _, row in sample.iterrows()]
        np.testing.assert_allclose(risks, sample["batch_risk"], rtol=0, atol=1e-12)

    def test_unknown_invoice_goes_to_a_person(self):
        """If this breaks, an invoice the service knows nothing about could be paid."""
        out = self.d.decide("no-such-item", self.below["decision_time"])
        self.assertEqual(out["decision"], dc.REVIEW)
        self.assertIn("no invoice", out["error"])

    def test_different_invoices_under_one_key_go_to_a_person(self):
        """If this breaks, the service could pay one invoice on the strength of another invoice
        recorded for the same item in the same minute."""
        key, rows = next((k, r) for k, r in self.d._rows.items() if len(r) > 1)
        kept = self.d.table.loc[rows[1], "invoice_value"]
        try:
            self.d.table.loc[rows[1], "invoice_value"] = kept + 1
            out = self.d.decide(*key)
        finally:
            self.d.table.loc[rows[1], "invoice_value"] = kept
        self.assertEqual(out["decision"], dc.REVIEW)
        self.assertIn("different invoices", out["error"])

    def test_missing_value_goes_to_a_person(self):
        """If this breaks, an invoice missing a value that training always had is scored on an
        imputed stand-in and may be paid."""
        i = self.d._rows[(self.below["case_id"], dc.parse_time(self.below["decision_time"]))][0]
        kept = self.d.table.loc[i, "invoice_value"]
        try:
            self.d.table.loc[i, "invoice_value"] = np.nan
            out = self.ask(self.below)
        finally:
            self.d.table.loc[i, "invoice_value"] = kept
        self.assertEqual(out["decision"], dc.REVIEW)
        self.assertIn("invoice_value", out["error"])

    def test_failure_inside_the_model_goes_to_a_person(self):
        """If this breaks, a crash while scoring could leave an invoice paid or unanswered."""
        with mock.patch.object(self.d.calibrator, "predict", side_effect=RuntimeError("calibrator broke")):
            out = self.ask(self.below)
        self.assertEqual(out["decision"], dc.REVIEW)
        self.assertIn("RuntimeError", out["error"])

    def test_risk_that_is_not_a_probability_goes_to_a_person(self):
        """If this breaks, a broken calibrator returning, say, -0.5 makes every invoice look safe
        and pays it."""
        for bad in (-0.5, float("nan"), 1.5):
            with mock.patch.object(self.d.calibrator, "predict", return_value=np.array([bad])):
                out = self.ask(self.below)
            self.assertEqual(out["decision"], dc.REVIEW, bad)
            self.assertIn("not a probability", out["error"])

    def test_no_qualifying_threshold_pays_nothing(self):
        """If this breaks, a target that validation could not support (1% here) still pays invoices."""
        with mock.patch.object(self.d, "threshold", None):
            out = self.ask(self.below)
        self.assertEqual(out["decision"], dc.REVIEW)
        self.assertIn("no threshold", out["error"])

    def test_target_without_a_validated_threshold_does_not_start(self):
        """If this breaks, a mistyped target runs without any threshold chosen on validation."""
        with self.assertRaises(ValueError):
            dc.Decider(target=0.05)

    def test_item_value_is_the_recorded_value(self):
        """If this breaks, the value shown to people and to the robot is not the one the log records
        on the invoice."""
        row = self.pool[self.pool["invoice_value"] != self.pool["po_value"]].iloc[0]
        self.assertEqual(self.ask(row)["item_value"], round(float(row["invoice_value"]), 2))

    def test_service_cannot_see_outcomes(self):
        """If this breaks, a decision could rest on what happened after the invoice was recorded."""
        future = [c for c in self.d.table.columns if c in (m.LABEL, "label_known_at") or c.startswith("outcome_")]
        self.assertEqual(future, [])

    def test_reasons_explain_the_decision(self):
        """If this breaks, the reasons shown with a decision do not explain the risk behind it: a
        person could read why an invoice is risky next to a decision to pay it."""
        for row in (self.below, self.above):
            x = dc._dense(self.d.pre.transform(self.test.loc[[row.name], self.d.features]))[0]
            raw = self.d.lr.predict_proba(x[None])[0, 1]
            shares = self.d.contributions(x)
            self.assertAlmostEqual(self.d.baseline_logit + shares.sum(), np.log(raw / (1 - raw)), places=9)
            out = self.ask(row)
            paid = out["decision"] == dc.PAY
            toward = shares[shares < 0].sort_values() if paid else shares[shares > 0].sort_values(ascending=False)
            expected = [dc.label(c) for c in toward.index[:dc.TOP_REASONS]]
            self.assertEqual([r.split(":")[0] for r in out["reasons"]], expected)
            self.assertTrue(all(("lowers" if paid else "raises") in r for r in out["reasons"]), out["reasons"])


if __name__ == "__main__":
    unittest.main()
