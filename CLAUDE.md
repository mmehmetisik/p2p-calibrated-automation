# CLAUDE.md

Working rules for AI coding assistants in this repository. The question is in [README.md](README.md); the roadmap and decisions are in [PLAN.md](PLAN.md).

## Working agreement

- Work one PLAN.md step at a time. Before a step, tell the owner — in Turkish — what you will do, which files you will touch and what you need from him. Start only after an explicit go-ahead.
- After a step, report the commands you ran and the numbers you got, then update the step's status in PLAN.md.
- Talk to the owner in Turkish. Everything in the repository — code, comments, docs, commit messages — is in English.
- Ask before any download (give filename, source and size), install, account sign-up or other network action. Commit or push only when asked.
- Keep the project neutral: name no real company other than the tool vendors and the dataset's publisher — in files, commit messages or posts.

## Evidence

- Never write "tested", "verified" or "measured" without the command and the number. If you cannot show them, call it an estimate.
- Every number has a source: the script or notebook cell that produced it.
- Keep measured and estimated apart in every table, chart and sentence. A historical log cannot show time saved, only where time was lost.
- A passing test is not evidence on its own: break the behaviour once and watch the test fail.

## Data and modelling

- Raw and derived data are never committed (see `.gitignore`); the download script and checksum are the reproducibility contract.
- Secrets live in `.env`, which is never committed; `.env.example` lists the variable names.
- No leakage: features use only events before the decision point; split train/validation/test by time; choose thresholds on validation, never on test.
- Report baselines (majority class and a simple ML model) next to the LLM, with sample sizes and calibration metrics (Brier score, reliability diagram).
- Money is computed by code, never by the LLM.
- Fail-closed: on low confidence, error or timeout, the decision goes to a human.
- Pin dependency versions.

## Tool files

- Alteryx: commit `.yxmd` workflows; never commit `.yxdb` outputs.
- UiPath: commit the Studio project; never commit `.local/`.
