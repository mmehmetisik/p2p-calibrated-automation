"""Breaks the robot's runs on copies and checks that src/check_robot_run.py catches each break.

The robot check is evidence only if it fails on a wrong run. This script reads the two real run
folders under data/interim/robot/, writes tampered copies into temporary folders and runs the check
on each copy: the unchanged copies must pass, every tampered copy must fail. The real run folders
are never changed. Run from the repository root, after the robot's two runs:

    .venv/Scripts/python tests/break_robot_check.py
"""
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import check_robot_run as cr  # noqa: E402
import decision as dc  # noqa: E402

queue = pd.read_csv(cr.QUEUE, dtype=str, keep_default_na=False)
queue_keys = [cr.key(c, t) for c, t in zip(queue["case_id"], queue["decision_time"])]
d = dc.Decider()
expected = {k: d.decide(*k)["decision"] for k in queue_keys}
audit = cr.read_audit()


def first_plain_review(review):
    return review.index[review["error"].eq("")][0]


def move_review_to_paid(paid, review):
    i = first_plain_review(review) if review["error"].eq("").any() else review.index[0]
    return pd.concat([paid, review.loc[[i]]]), review.drop(index=i)


MUTATIONS = [
    ("unchanged (control)", "service-up", True, lambda p, r: (p, r), False),
    ("unchanged (control)", "service-down", False, lambda p, r: (p, r), False),
    ("pays an invoice the service sent to a person", "service-up", True, move_review_to_paid, True),
    ("drops a payment", "service-up", True, lambda p, r: (p.iloc[1:], r), True),
    ("handles an invoice twice", "service-up", True, lambda p, r: (p, pd.concat([r, r.iloc[[0]]])), True),
    ("pays before the service answered", "service-up", True,
     lambda p, r: (p.assign(processed_at=["2000-01-01T00:00:00Z"] + list(p["processed_at"].iloc[1:])), r), True),
    ("pays while the service is down", "service-down", False, move_review_to_paid, True),
]

ok_all = True
for name, folder, up, mutate, should_fail in MUTATIONS:
    tmp = Path(tempfile.mkdtemp())
    try:
        paid, review = (pd.read_csv(cr.RUNS / folder / f, dtype=str, keep_default_na=False) for f in cr.LISTS)
        paid, review = mutate(paid, review)
        paid.to_csv(tmp / cr.LISTS[0], index=False)
        review.to_csv(tmp / cr.LISTS[1], index=False)
        r = cr.check_run(tmp, up, queue_keys, expected, audit)
    finally:
        shutil.rmtree(tmp)
    failed = [c for c, ok in r["checks"].items() if not ok]
    as_expected = bool(failed) == should_fail
    ok_all &= as_expected
    print(f"{folder:12} | {name:45} | failed checks: {len(failed)} {failed} | as expected: {as_expected}")

print(f"all mutations behaved as expected: {ok_all}")
sys.exit(0 if ok_all else 1)
