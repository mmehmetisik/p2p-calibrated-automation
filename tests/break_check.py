"""Breaks each protected behaviour once and checks that the test guarding it fails.

A passing test is evidence only if it fails when the behaviour it protects is broken. This script
copies src/ to a temporary folder, runs every test against the copy (all must pass), then for each
behaviour breaks one line in the copy, runs the one test that guards it, and expects that test to
fail. The repository's own files are never changed. Run from the repository root:

    .venv/Scripts/python tests/break_check.py
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (file in src/, line as written, the same line broken, the test that must then fail)
BREAKS = [
    ("decision.py", "            elif risk <= self.threshold:",
     "            elif risk < self.threshold:", "test_invoice_at_or_below_the_threshold_is_paid"),
    ("decision.py", "            elif risk <= self.threshold:",
     "            elif risk <= self.threshold or True:", "test_invoice_above_the_threshold_goes_to_a_person"),
    ("decision.py", "            risk = float(self.calibrator.predict(self.lr.predict_proba(x)[:, 1])[0])",
     "            risk = float(self.lr.predict_proba(x)[:, 1][0])", "test_risk_is_the_validated_models_risk"),
    ("decision.py", "            rows = self._rows.get((str(case_id), t))",
     "            rows = self._rows.get((str(case_id), t), np.array([0]))", "test_unknown_invoice_goes_to_a_person"),
    ("decision.py", "            if len(frame) > 1 and (frame.nunique(dropna=False) > 1).any():",
     "            if False:", "test_different_invoices_under_one_key_go_to_a_person"),
    ("decision.py", "            if missing:",
     "            if False:", "test_missing_value_goes_to_a_person"),
    ("decision.py", '            out.update(decision=REVIEW, error=f"{type(exc).__name__}: {exc}"[:300])',
     "            raise", "test_failure_inside_the_model_goes_to_a_person"),
    ("decision.py", "            if not (math.isfinite(risk) and 0.0 <= risk <= 1.0):",
     "            if False:", "test_risk_that_is_not_a_probability_goes_to_a_person"),
    ("decision.py", "            if self.threshold is None:",
     "            if False:", "test_no_qualifying_threshold_pays_nothing"),
    ("decision.py", '        if target not in artifact["thresholds"]:',
     "        if False:", "test_target_without_a_validated_threshold_does_not_start"),
    ("decision.py", '            value = row["invoice_value"].iloc[0]',
     '            value = row["po_value"].iloc[0]', "test_item_value_is_the_recorded_value"),
    ("decision.py", '        table = pd.read_parquet(table_path, columns=KEY + ["split"] + self.features)',
     "        table = pd.read_parquet(table_path)", "test_service_cannot_see_outcomes"),
    ("decision.py", "        return pd.Series(self._group @ (self._coef * (x - self._mean)), index=self._columns)",
     "        return pd.Series(self._group @ (self._coef * x), index=self._columns)", "test_reasons_explain_the_decision"),
    ("decision.py", '        return {"status": "ok", "model": self.model_name, "target": self.target, "threshold": self.threshold,',
     '        return {"status": "ok", "model": self.model_name, "target": self.target, "threshold": None,',
     "test_health_reports_the_validated_threshold"),
    ("api.py", "    return _record(decider.decide(invoice.case_id, invoice.decision_time))",
     '    return _record(decider.decide(invoice.case_id, "2000-01-01"))', "test_answer_over_http_is_the_services_decision"),
    ("api.py", "    case_id: str = Field(min_length=1, max_length=100,",
     "    case_id: str = Field(max_length=100,", "test_request_that_names_no_invoice_is_refused"),
    ("api.py", '                f.write(json.dumps(entry, ensure_ascii=False) + "\\n")',
     "                pass", "test_every_answer_is_recorded"),
    ("api.py", '        return {**result, "decision": decision.REVIEW, "error": f"the answer could not be recorded: {exc}"[:300]}',
     "        return result", "test_answer_that_cannot_be_recorded_is_not_paid"),
]


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        shutil.copytree(ROOT / "src", src, ignore=shutil.ignore_patterns("__pycache__"))
        # The copy must still find the repository's data and model.
        models = src / "models.py"
        anchor = "ROOT = Path(__file__).resolve().parents[1]"
        text = models.read_text(encoding="utf-8")
        if text.count(anchor) != 1:
            raise SystemExit(f"models.py: {anchor!r} not found exactly once")
        models.write_text(text.replace(anchor, f"ROOT = Path({str(ROOT)!r})"), encoding="utf-8")
        env = {**os.environ, "DECISION_SRC": str(src), "PYTHONDONTWRITEBYTECODE": "1"}

        def run(test=None):
            cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(ROOT / "tests")] + (["-k", test] if test else [])
            return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True)

        intact = run()
        if intact.returncode != 0:
            print(intact.stderr[-3000:])
            raise SystemExit("the tests fail on the unbroken copy; nothing to compare against")
        print("unbroken copy: all tests pass")

        caught = 0
        for file, good, bad, test in BREAKS:
            path = src / file
            original = path.read_text(encoding="utf-8")
            if original.count(good) != 1:
                raise SystemExit(f"{file}: the line to break is not found exactly once: {good.strip()}")
            path.write_text(original.replace(good, bad), encoding="utf-8")
            try:
                result = run(test)
            finally:
                path.write_text(original, encoding="utf-8")
            hit = result.returncode != 0 and "Ran 1 test" in result.stderr
            caught += hit
            print(f"{'caught' if hit else 'MISSED'}  {test}  <-  {file}: {bad.strip()}")
        print(f"{caught} of {len(BREAKS)} broken behaviours were caught by their test")
        return 0 if caught == len(BREAKS) else 1


if __name__ == "__main__":
    sys.exit(main())
