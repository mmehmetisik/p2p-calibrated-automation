# Architecture

One decision runs through the project: when an invoice is recorded, pay it as recorded or ask a person. Python finds where that decision matters and builds the model that makes it; a decision service answers for one invoice at a time; a UiPath robot acts on the answer; Alteryx and Python size what is at stake.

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

| Stage | Tool | Code | Result |
|---|---|---|---|
| Discover the process | Python, PM4Py | [notebook 01](../notebooks/01_process_discovery.ipynb), [`src/process_analysis.py`](../src/process_analysis.py) | [The bottleneck](process-discovery.md) |
| Define the decision | Python | [`src/decision_dataset.py`](../src/decision_dataset.py) | [Decision point and leak-free dataset](decision-point.md) |
| Model and threshold | Python, scikit-learn | [notebook 02](../notebooks/02_baselines.ipynb), [`src/models.py`](../src/models.py) | [Baselines](baselines.md) |
| LLM agent | Python, Ollama | [`src/llm_agent.py`](../src/llm_agent.py), [notebook 03](../notebooks/03_llm_agent.ipynb) | [LLM agent](llm-agent.md) |
| Serve the decision | FastAPI | [`src/decision.py`](../src/decision.py), [`src/api.py`](../src/api.py) | [Decision service](decision-service.md) |
| Act on it | UiPath | [`uipath/InvoiceRobot/`](../uipath/InvoiceRobot/) | [Robot](robot.md) |
| Size it | Alteryx, Python | [`alteryx/euro_impact.yxmd`](../alteryx/euro_impact.yxmd), [`src/euro_impact.py`](../src/euro_impact.py) | [Euro impact](euro-impact.md) |

## Where a person decides

Only an explicit "pay" pays an invoice. A person gets the invoice when:

- the model's risk is above the threshold, which was chosen on the validation period;
- the service cannot decide: no such invoice, conflicting records, a missing value, a model failure, or an answer it cannot write to the audit log;
- the robot gets no answer in time, an error status, or an answer about another invoice.

## How each part is checked

Each check is broken on purpose once, to show that it fails when it should:

- [`tests/break_check.py`](../tests/break_check.py) breaks each guarded behaviour of the decision service and expects its test to fail.
- [`tests/break_robot_check.py`](../tests/break_robot_check.py) tampers with copies of the robot's runs and expects the check against the audit log to fail.
- [`tests/break_euro_check.py`](../tests/break_euro_check.py) feeds the Alteryx-against-Python comparison wrong numbers and expects it to fail.
