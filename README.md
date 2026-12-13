# P2P Calibrated Automation

**Which purchase-to-pay exceptions can an AI agent handle on its own — and how do we know when it shouldn't?**

![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-local%20LLM-000000?logo=ollama&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-decision%20service-009688?logo=fastapi&logoColor=white)
![UiPath](https://img.shields.io/badge/UiPath-robot-FA4616?logo=uipath&logoColor=white)
![Alteryx](https://img.shields.io/badge/Alteryx-workflow-0078C0)
![License: MIT](https://img.shields.io/badge/License-MIT-green)

On a real purchase-to-pay log, about a third of invoices could be paid without a person while keeping corrections under a 2% target. The model that earns this is a calibrated logistic regression, not the language model. And the threshold that holds the correction rate does not hold the value at risk: the largest item paid automatically needed a correction.

**The results in one page: [docs/report.md](docs/report.md).**

![How many invoices can be paid without a person? On the test set, the logistic regression at its 2% target pays 37% of invoices, and 1.6% of those needed a correction](docs/figures/risk-coverage.png)

## Results at a glance

| | Finding | Source |
|---|---|---|
| Bottleneck | People did 73.0% of the 57,136 payment-block releases, a median 29.2 days after the latest goods receipt; batch jobs released theirs a median 0.8 days after it | [Process discovery](docs/process-discovery.md) |
| Automation | At a 2% target, the calibrated logistic regression pays 36.8% of test invoices automatically, and 1.63% of them needed a correction (95% interval 1.41%–1.89%) | [Baselines](docs/baselines.md) |
| Language model | With two rates in its prompt, 99.1% of its answers are one of those rates; on 1,500 test decisions it cannot be told apart from the logistic regression | [LLM agent](docs/llm-agent.md) |
| Robot | With the decision service up, the robot paid exactly the 21 invoices the service approved; with the service down, it paid none | [Robot](docs/robot.md) |
| Value at risk | By count, 1.6% of automatic payments needed a correction; by value, their items hold 35.6% of what was paid automatically | [Euro impact](docs/euro-impact.md) |

All five are measured on the log, not estimated. Each linked page names the script or notebook that produced its numbers.

## What it looks like

**The bottleneck.** Payment blocks released by people wait weeks after the goods arrive; batch jobs release theirs within a day.

![Share of payment-block releases done within x days of the latest goods receipt: batch jobs reach their median at 0.8 days, people at 29.2 days](docs/figures/block-release-after-goods-receipt.png)

**Do the stated probabilities hold?** The local language model's probabilities, from two prompts, against what happened on the test set, next to the logistic regression's.

![Reliability diagram on the test set: observed share needing a correction against the predicted probability, for the logistic regression and two language-model prompts, with 95% intervals](docs/figures/reliability-llm.png)

**The robot, fail-closed.** The UiPath robot run twice on the same 51 invoices: with the decision service up, then down. It reads its work list from a file; in production the list would come from an Orchestrator queue. These are screenshots of Studio's Output panel from 2026-12-13, cropped and captioned; Studio's interface and the operating system's error text are in Turkish, the robot's log lines in English. The checks behind the numbers are in [docs/robot.md](docs/robot.md).

![The robot in UiPath Studio: with the decision service up, 21 of 51 invoices go on the payment run and 30 to a person; with the service down, all 51 go to a person](docs/figures/robot-demo.gif)

## How it works

| Stage | What happens | Tool |
|---|---|---|
| 1. Discover | Reconstruct the real process and find the bottleneck | Python (PM4Py) |
| 2. Size | Value tied up in the bottleneck, with every assumption stated; a Python twin checks the workflow's numbers | Alteryx + Python |
| 3. Decide | At one decision point, a local LLM and a simple ML model each state the probability that an invoice will need a correction | Python + Ollama |
| 4. Measure | Calibration against what happened; thresholds are chosen on validation and the test set is measured once | Python |
| 5. Automate | A decision service pays only on an explicit "pay"; a robot puts it in the payment process and routes the rest to a person | FastAPI + UiPath |

```mermaid
flowchart LR
    log[("BPI Challenge 2019<br/>event log")] --> events["Event table<br/>src/xes_to_table.py"]
    events --> discovery["Process discovery<br/>notebook 01, PM4Py"]
    discovery --> bottleneck{{"Bottleneck: payment blocks<br/>released by people"}}
    bottleneck -. "where to decide" .-> dataset
    events --> dataset["Decision dataset, leak-free<br/>src/decision_dataset.py"]
    dataset --> models["Baselines, calibration, threshold<br/>notebook 02"]
    dataset --> llm["Local LLM agent<br/>src/llm_agent.py, Ollama"]
    llm -. "compared; does not decide" .-> models
    models --> service["Decision service<br/>src/api.py, FastAPI"]
    service --> audit[("Audit log")]
    robot["UiPath robot<br/>uipath/InvoiceRobot"] -- "one invoice" --> service
    service -- "pay or review, with reasons" --> robot
    robot --> payment["Payment run"]
    robot --> worklist["Person's worklist"]
    events --> euro["Euro impact<br/>Alteryx workflow and its Python twin"]
    models --> euro
```

Where a person decides and how each part is checked: [docs/architecture.md](docs/architecture.md).

## Principles

- **Measured and estimated stay apart.** A historical log shows where time was lost; it cannot show time saved. Every number in the report states its source and which of the two it is.
- **Fail-closed.** Below the calibrated threshold, or on any error, the decision goes to a human.
- **Money is computed by code**, never by the LLM.
- **No leakage.** Models and the agent see only what was known at the decision moment; train/test splits follow time.
- **Reproducible.** Starting from the raw log, anyone can rerun the pipeline and get the same numbers.

## Data

BPI Challenge 2019 (van Dongen, 2019; 4TU.ResearchData; CC BY 4.0), a real purchase-to-pay event log from a multinational company. Raw data is not committed: `python src/download_data.py` fetches it and checks it against the publisher's checksum. Source, license and checksums are in [data/README.md](data/README.md); the recount against the publisher's figures is in [docs/data-summary.md](docs/data-summary.md).

## Step by step

- Step 4, process discovery: [docs/process-discovery.md](docs/process-discovery.md), generated by [the notebook](notebooks/01_process_discovery.ipynb).
- Step 6, the euro impact: the value behind the bottleneck and what the decision rule touches, with every assumption stated: [docs/euro-impact.md](docs/euro-impact.md).
- Step 7, the decision the agent will make, and its leak-free dataset: [docs/decision-point.md](docs/decision-point.md).
- Step 8a, baselines: how many invoices can be paid without a person at a given correction rate: [docs/baselines.md](docs/baselines.md).
- Step 8b, the LLM agent: does its stated probability hold, and does it beat the baseline on the same decisions? [docs/llm-agent.md](docs/llm-agent.md).
- Step 9, the decision service: pay automatically or ask a person, with the reasons, and what it decides on every test invoice: [docs/decision-service.md](docs/decision-service.md).
- Step 10, the robot: a UiPath robot puts the decision service inside a payment process, checked against the service's audit log with the service up and down: [docs/robot.md](docs/robot.md).
- Step 11, the report and how the pieces connect: [docs/report.md](docs/report.md), [docs/architecture.md](docs/architecture.md).

## Reproduce

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # macOS/Linux: .venv/bin/python
.venv/Scripts/python src/download_data.py    # 729 MB, checked against the publisher's MD5
.venv/Scripts/python src/data_summary.py     # recount against the publisher's figures
.venv/Scripts/python src/xes_to_table.py     # event table for the analysis
.venv/Scripts/jupyter nbconvert --to notebook --execute --inplace notebooks/01_process_discovery.ipynb
.venv/Scripts/python src/decision_dataset.py # decision dataset + leakage check
.venv/Scripts/jupyter nbconvert --to notebook --execute --inplace notebooks/02_baselines.ipynb
ollama pull qwen3.5:4b                       # the local LLM, through Ollama
.venv/Scripts/python src/llm_agent.py --variant anchored --split validation --n 1500
.venv/Scripts/python src/llm_agent.py --variant anchored --split test --n 1500
.venv/Scripts/python src/llm_agent.py --variant facts --split validation --n 1500
.venv/Scripts/python src/llm_agent.py --variant facts --split test --n 1500
.venv/Scripts/jupyter nbconvert --to notebook --execute --inplace notebooks/03_llm_agent.ipynb
.venv/Scripts/python -m unittest discover -s tests -v      # decision service tests
.venv/Scripts/python tests/break_check.py                 # each test fails when its behaviour is broken
.venv/Scripts/python src/replay_decisions.py              # the service on every test invoice
.venv/Scripts/uvicorn --app-dir src api:app --host 127.0.0.1 --port 8000   # run the service
.venv/Scripts/python src/robot_queue.py                   # the robot's work list
.venv/Scripts/python src/check_robot_run.py               # after the robot runs (docs/robot.md says how)
.venv/Scripts/python tests/break_robot_check.py           # the robot check fails on tampered runs
.venv/Scripts/python src/euro_inputs.py                   # inputs for the euro impact
# then run alteryx/euro_impact.yxmd in Alteryx Designer (writes data/interim/euro/alteryx_metrics.csv)
.venv/Scripts/python src/euro_impact.py                   # euro impact; compares with the Alteryx workflow's output
.venv/Scripts/python tests/break_euro_check.py            # the comparison fails when the two tools disagree
```

The four LLM runs take hours on a laptop GPU. A rerun resumes where the last one stopped; `--pause` and `--max-gpu-temp` keep the GPU cool. Every answer records the model digest, which the report quotes.

## Repository layout

```text
.
├── data/        raw, interim and processed data (not committed)
├── notebooks/   analysis notebooks, numbered in run order
├── src/         reusable Python code and the decision service
├── tests/       tests of the decision service
├── alteryx/     Alteryx workflow(s)
├── uipath/      UiPath Studio project
├── docs/        report, figures, architecture diagram
├── PLAN.md      roadmap and decision log
├── CLAUDE.md    working rules for the AI coding assistant
└── LICENSE      MIT license
```

## Status

Steps 1–4 and 7–10 are done; step 5 was dropped because Celonis offers no trial and its free access is closed. Step 6 is half done: the Python side is finished, and the Alteryx cross-check waits for the Alteryx sign-in. Step 11, packaging, is nearly done. The plan and every decision are in [PLAN.md](PLAN.md).

## License

MIT, see [LICENSE](LICENSE). The data is not part of the repository: the download script fetches the BPI Challenge 2019 log, which its publisher released under CC BY 4.0 (see *Data*). The process-discovery notebook uses pm4py, which is licensed separately under AGPL-3.0-or-later and installed from `requirements.txt`.
