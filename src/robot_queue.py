"""Picks the invoices the UiPath robot processes in step 10 and writes data/processed/robot_queue.csv.

A fixed random sample of test invoices (seed 7), each with a key of its own, in the order they
were recorded, plus one invoice that does not exist, added on purpose to show that an unknown
invoice goes to a person. The file holds only what the robot sends to the decision service: the
purchase item and the moment the invoice was recorded.

Run from the repository root: .venv/Scripts/python src/robot_queue.py
"""

from __future__ import annotations

import pandas as pd

import decision as dc
import models as m

OUT = m.ROOT / "data" / "processed" / "robot_queue.csv"
N, SEED = 50, 7
UNKNOWN = {"case_id": "unknown-item-demo", "decision_time": "2018-11-15T09:00:00+00:00",
           "note": "does not exist; added on purpose to show that an unknown invoice goes to a person"}


def main() -> None:
    d = pd.read_parquet(m.DECISIONS, columns=dc.KEY + ["split"])
    test = d[d["split"] == "test"]
    own_key = test[~test.duplicated(dc.KEY, keep=False)]
    pick = own_key.sample(N, random_state=SEED).sort_values("decision_time", kind="stable")
    rows = pd.DataFrame({"case_id": pick["case_id"].to_numpy(),
                         "decision_time": [t.isoformat() for t in pick["decision_time"]],
                         "note": ""})
    rows = pd.concat([rows, pd.DataFrame([UNKNOWN])], ignore_index=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(OUT, index=False)
    print(f"{len(rows)} invoices ({N} test invoices and 1 unknown) written to {OUT.relative_to(m.ROOT)}")


if __name__ == "__main__":
    main()
