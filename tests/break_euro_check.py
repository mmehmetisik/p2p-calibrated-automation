"""Breaks the Alteryx-against-Python comparison in each way it can go wrong, and checks that
src/euro_impact.py then fails.

docs/euro-impact.md says the two tools agree only when euro_impact.compare finds no difference. This
script feeds it copies of the Python metrics as if Alteryx had written them: an unchanged copy, and
one with noise far below the tolerance, must pass; every broken copy must fail. It then runs
euro_impact.main() on one passing and one broken copy and expects exit codes 0 and 1, and a page
that says which. Everything is written to a temporary folder; the real metrics and page are never
changed. Run from the repository root, after src/euro_impact.py:

    .venv/Scripts/python tests/break_euro_check.py
"""

import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import euro_impact as em  # noqa: E402

PYTHON = pd.read_csv(em.PYTHON_METRICS)
OURS = dict(zip(PYTHON["metric"], PYTHON["value"]))


def changed(metric: str, change) -> callable:
    def apply(p: pd.DataFrame) -> pd.DataFrame:
        p = p.astype({"value": object})
        row = p["metric"] == metric
        p.loc[row, "value"] = change(p.loc[row, "value"].iloc[0])
        return p
    return apply


CASES = [
    ("unchanged copy", lambda p: p, False),
    ("noise far below the tolerance", lambda p: p.assign(value=p["value"] * (1 + 1e-13)), False),
    ("a count off by one", changed("releases.human.count", lambda v: v + 1), True),
    ("a sum off by one part in a million", changed("releases.human.value_days_whole", lambda v: v * (1 + 1e-6)), True),
    ("a share off by a tenth of a point", changed("test.pay.items_value_share", lambda v: v + 0.001), True),
    ("a median from the wrong rows", changed("test.pay.release_median_days", lambda v: v + 0.5), True),
    ("a value that is not a number", changed("log.items", lambda v: "n/a"), True),
    ("a metric missing", lambda p: p[p["metric"] != "late.central.releases"], True),
    ("a metric not expected", lambda p: pd.concat([p, pd.DataFrame({"metric": ["extra"], "value": [1.0]})]), True),
    ("a metric listed twice", lambda p: pd.concat([p, p.iloc[[0]]]), True),
    ("other column names", lambda p: p.rename(columns={"value": "amount"}), True),
]


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    ok_all = True
    try:
        for name, mutate, should_fail in CASES:
            path = tmp / "alteryx_metrics.csv"
            mutate(PYTHON.copy()).to_csv(path, index=False)
            problems = em.compare(OURS, path)
            as_expected = bool(problems) == should_fail
            ok_all &= as_expected
            print(f"{name:38} | differences found: {len(problems):3} | as expected: {as_expected}")

        # The whole script, with its files redirected: a passing and a failing copy.
        em.PYTHON_METRICS, em.DOC = tmp / "python_metrics.csv", tmp / "euro-impact.md"
        for name, mutate, expected_exit, expected_text in (
            ("whole script, unchanged copy", lambda p: p, 0, "agree on all"),
            ("whole script, a count off by one", changed("test.pay.corrections", lambda v: v + 1), 1, "disagree"),
        ):
            em.ALTERYX_METRICS = tmp / "alteryx_metrics.csv"
            mutate(PYTHON.copy()).to_csv(em.ALTERYX_METRICS, index=False)
            code = em.main()
            as_expected = code == expected_exit and expected_text in em.DOC.read_text(encoding="utf-8")
            ok_all &= as_expected
            print(f"{name:38} | exit code: {code} | page says '{expected_text}': {as_expected}")
    finally:
        shutil.rmtree(tmp)
    print(f"all cases behaved as expected: {ok_all}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
