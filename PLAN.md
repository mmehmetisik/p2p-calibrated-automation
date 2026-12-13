# Plan

**Working agreement:** one step at a time. Before each step, Claude states what it will do, which files it will touch and what it needs; work starts only after Mehmet's go-ahead. After each step, Claude reports the commands it ran and the numbers it got, and updates this file.

## Steps (~2 weeks)

| # | Step | Who | Output | Status |
|---|---|---|---|---|
| 1 | Project skeleton: folders, README, PLAN, CLAUDE.md, `.gitignore`, git | Claude | Clean, empty repo | ✅ Done (2026-11-25) |
| 2 | Tool access: current free, student and trial options for Celonis, Alteryx, UiPath | Claude researches; Mehmet opens the accounts | [docs/tool-access.md](docs/tool-access.md) | ✅ Done (2026-12-06): free tier and trial only; accounts opened when needed |
| 3 | Get the data and verify it (filename, source and size confirmed before download) | Claude | Download script, checksum, verified data summary | ✅ Done (2026-12-06): checksum and all 7 published counts match |
| 4 | Process discovery in Python (PM4Py): flow, variants, durations, rework → bottleneck | Claude | [Notebook](notebooks/01_process_discovery.ipynb) + [findings](docs/process-discovery.md) | ✅ Done (2026-12-06): bottleneck = payment blocks released by people |
| 5 | Same analysis in Celonis; numbers must match Python | Both | Screenshots + matching numbers | ⛔ Dropped (2026-12-06): no trial, free access closed |
| 6 | Euro impact in Alteryx (30-day trial, started at this step), with stated assumptions | Both | Workflow + € table | Pending |
| 7 | Decision point and label: only information known at that moment; time-based train/test split | Claude | [Decision point](docs/decision-point.md) + `data/processed/decisions.parquet` | ✅ Done (2026-12-06): 43,491 / 41,640 / 28,938 decisions; brute-force leakage check 0 mismatches |
| 8 | Baselines + LLM agent + calibration; threshold choice | Claude (Mehmet picks the API and model) | [Baselines](docs/baselines.md) + [notebook](notebooks/02_baselines.ipynb); [LLM agent](docs/llm-agent.md) + [notebook](notebooks/03_llm_agent.ipynb) | ✅ Done (2026-12-13): 8a baselines (2026-12-06). 8b: 6,000 LLM answers, all valid. On 1,500 test decisions neither prompt can be told apart from the logistic regression; with the rates in the prompt, 99.1% of the answers are one of those two rates |
| 9 | Decision service: decision, probability, rationale, € — errors go to a human | Claude | [Decision service](docs/decision-service.md): `src/decision.py`, `src/api.py`, `tests/` | ✅ Done (2026-12-13): replayed on all 28,938 test invoices, it pays 10,650 (36.8%) automatically and 174 of them (1.63%) needed a correction, the same decisions as notebook 02. 18 tests; `tests/break_check.py` breaks each guarded behaviour and all 18 tests fail as they should |
| 10 | UiPath robot (Community plan): queue → service → process, or route to a human | Both | [Robot](docs/robot.md): `uipath/InvoiceRobot/` | ✅ Done (2026-12-13): on 51 invoices with the service up, 21 went on the payment run and 30 to a person, exactly the service's answers, each payment matched by a logged "pay"; with the service down, nothing was paid |
| 11 | Packaging and a polished GitHub repo: one-page report, architecture diagram, demo video/GIF, README with results, LinkedIn post draft | Claude drafts; Mehmet has the final say | Ready-to-share repo and post | Pending |

Roughly two weeks of work in total.

## Decisions

| Date | Decision | Why |
|---|---|---|
| 2026-11-25 | Scenario: purchase-to-pay | A common, audited finance process with a real public log |
| 2026-11-25 | Dataset: BPI Challenge 2019 | Real P2P log, publicly available; no employer or institutional data |
| 2026-11-25 | Each tool does the job it would do in practice | A tool collage is easy to spot and proves nothing |
| 2026-11-25 | Repo and post in English; a Turkish Medium article may follow | International audience |
| 2026-11-25 | Access routes: Celonis STaR, Alteryx SparkED, UiPath Community; the Alteryx trial only as a fallback, started at step 6 | Free routes that cover the needs; a time-limited trial starts only when it is needed |
| 2026-11-25 | If Celonis access fails, step 5 is reported as not done | Python is the source of truth; no substitute tool just to fill the slot |
| 2026-12-06 | No student programs: UiPath Community (free), Alteryx 30-day trial started at step 6, Celonis not used. Supersedes the 2026-11-25 access routes | Free tiers and trials need only an account, while the student programs ask for identity verification; Celonis has no trial and its free access is closed |
| 2026-12-06 | Amounts are reported as "anonymized EUR" | The publisher scaled all amounts linearly with zero kept at zero: they compare within the log but are not real euros |
| 2026-12-06 | Timestamp rule: drop vendor-dated events dated before 2017 or after the last system-recorded event (104 events, 88 cases); keep every case | They are vendor document dates, not system times, and some are impossible |
| 2026-12-06 | Bottleneck: payment blocks released by people | 73.0% of releases, a median 7.1 days after the invoice and 29.2 days after the goods receipt, against 0.8 days for batch releases ([findings](docs/process-discovery.md)). The largest total wait, invoice → clearing, most likely reflects payment terms |
| 2026-12-06 | Decision point: when an invoice is recorded, pay it as recorded or ask a person; label = a correction in the same item within 60 days (4.24% of invoices) | Tied to the bottleneck, carries a real cost of error, and a constant "always pay" model gains nothing when judged on how many invoices it can automate at a low correction rate ([definition](docs/decision-point.md)) |
| 2026-12-06 | Time split with 60-day gaps: train 2018-01-01..04-01, validation 06-01..08-01, test 10-01..11-19 | Each split's labels are complete before the next starts. The brute-force check is not blind: deliberately leaked features gave 7 mismatches (future price changes) and 275 (future vendor outcomes) out of 13,200 values |
| 2026-12-06 | A threshold is accepted only if the pessimistic end of the 95% interval of the correction rate among automatically paid invoices stays under the target on validation | Fail-closed: a point estimate that just meets the target is not enough |
| 2026-12-06 | Carried forward: logistic regression | Higher validation coverage at the 2% target, a rule fixed before the results ([baselines](docs/baselines.md)) |
| 2026-12-07 | LLM agent: local `qwen3.5:4b` through Ollama, temperature 0, seed 7, thinking off; two prompt variants (rates given, facts only), 1,500 validation + 1,500 test decisions each | Free, the data stays on the machine, and answers are reproducible with the recorded model digest. The pilot showed the model repeating the rates it was given, so the second variant leaves them out |
| 2026-12-13 | After the LLM's test answers were read: the risk–coverage figure marks the 3% target, because no model qualifies at 2% on 1,500 validation decisions; generated notes explain the coarse calibration; and one comparison was added in its own labelled section, a rule that states the vendor's own correction rate. Models, prompts, samples and the threshold rule stay as fixed on 2026-12-07 | With the rates given, 99.1% of the LLM's answers were the overall or the vendor's rate, so the question became whether it does more than that lookup. Changes made after seeing test results are logged, so a reader can tell them apart from the protocol |
| 2026-12-13 | Decision service: the logistic regression decides at the 2% target and the LLM does not decide. The reasons are the model's own factors, those that moved the risk most toward the decision. Only an explicit "pay" pays; every failure goes to a person, and an answer that cannot be written to the audit log is not paid. The service listens on this computer only | Step 8b: the LLM's probability could not be told apart from this model's and costs GPU time on every invoice. A linear model's factors add up exactly to its score, so the reasons can be checked |
| 2026-12-13 | Robot: reads a file work list (no Orchestrator queue) and writes the payment run and the person's worklist as files. Only a 200 answer saying "pay" about the same invoice pays; an error, a timeout or an answer about another invoice goes to a person | The same fail-closed rule as the service, checked against its audit log ([robot](docs/robot.md)). A file keeps the demo free of cloud queue setup |
| 2026-12-13 | UiPath set up on a fresh Community organization | UiPath had disabled the user license of the first organization (error 1931, which only UiPath can clear), so it was deleted and a new one created |
| 2026-12-13 | The service returns the item's net worth as `item_value`, and the replay gives no euro totals | The log records no invoice amount. The item's value repeats on every invoice of the item, so a sum over invoices counts the same money many times ([decision service](docs/decision-service.md)). Step 6 sizes the euro impact with stated assumptions |

## Open questions

- **Alteryx trial:** the sign-up form requires a business email — which address to use (step 6).
- **Orchestrator queue:** the robot reads a file work list; whether to show an Orchestrator queue in the demo is open (step 11).
- **Publishing:** repository license (pm4py is AGPL-3.0, which the choice must respect); whether PLAN.md and CLAUDE.md stay public (step 11).
