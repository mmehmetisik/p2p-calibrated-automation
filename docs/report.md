# Report: calibrated automation in purchase-to-pay

**Which purchase-to-pay exceptions can an AI agent handle on its own, and how do we know when it shouldn't?**

**Short answer.** On a real purchase-to-pay log, about a third of invoices could be paid without a person while keeping corrections under a 2% target. The model that earns this is a calibrated logistic regression, not the language model. And the threshold that holds the correction rate does not hold the value at risk: the largest item paid automatically needed a correction.

Every number below links to the page that produced it, and each of those pages names its script or notebook. *Measured* means counted in the log; *estimated* means it also depends on a stated assumption.

## What was done

1. Find the bottleneck in the BPI Challenge 2019 log: 251,734 purchase items, 1,595,923 events ([data summary](data-summary.md)).
2. Take one decision inside it: when an invoice is recorded, pay it as recorded or ask a person ([decision point](decision-point.md)).
3. Judge models by how many invoices they can pay at a target correction rate. Thresholds are chosen on validation; test is measured once.
4. Let a local language model state a probability for the same decisions, and check it against what happened.
5. Put the rule into a payment process: a decision service and a UiPath robot, both fail-closed ([architecture](architecture.md)).
6. Size the euro side with stated assumptions, in Alteryx and in Python.

## Findings

| | Finding | Kind | Source |
|---|---|---|---|
| Bottleneck | People did 73.0% of the 57,136 payment-block releases, a median 29.2 days after the latest goods receipt; batch jobs released theirs a median 0.8 days after it | Measured | [Process discovery](process-discovery.md) |
| Decision | Between 3.96% (train) and 4.39% (test) of invoices needed a correction within 60 days | Measured | [Decision point](decision-point.md) |
| Automation | At a 2% target, the calibrated logistic regression pays 36.8% of test invoices automatically; 1.63% of them needed a correction (95% interval 1.41%–1.89%), against 4.39% if every invoice were paid. At 1%, no model qualifies | Measured | [Baselines](baselines.md) |
| Language model | With the rates in its prompt, 99.1% of its answers are one of those rates. On 1,500 test decisions, neither prompt can be told apart from the logistic regression | Measured | [LLM agent](llm-agent.md) |
| Robot | With the service up, the robot put on the payment run exactly the 21 invoices the service approved, each matched by a logged "pay"; with the service down, it paid nothing | Measured | [Robot](robot.md) |
| Value | Releases by people involve items holding 22.7% of the log's item value. The rule pays 36.8% of test invoices, but their items hold 22.9% of the value | Measured | [Euro impact](euro-impact.md) |
| Value at risk | By count, 1.6% of automatic payments needed a correction; by value, their items hold 35.6% of the value paid automatically, and one item holds 49% of that | Measured | [Euro impact](euro-impact.md) |
| Value waiting | On an average day, 7.9 to 10.2 million anonymized EUR waits for a person to release a block | Estimated: invoice amounts | [Euro impact](euro-impact.md) |

## What it means

- **Calibrate first, then automate only where the interval holds.** The model's risk held on test: 1.63% against a 2% target. Because only an explicit "pay" pays, errors and outages sent invoices to a person instead of paying them.
- **The language model did not earn the decision.** Its probabilities were no better than the simple model's at this sample size, and with the rates in its prompt it mostly read them back. It does not decide.
- **A limit on the correction rate is not a limit on value.** Where value is concentrated, a value limit chosen on validation is the next control to test. In practice an amount limit comes from the company's approval policy, not from the model; the decision service has none, as logged in [PLAN.md](../PLAN.md).

## Limits

- One company's log, mostly from 2018. The publisher scaled all amounts, so shares hold but totals are not real euros.
- The log records no invoice amounts, payment terms or handling times; they enter only as stated assumptions.
- A replay shows what the rule would have decided on history. It does not show time saved.
- One small local model (`qwen3.5:4b`) on 1,500 validation and 1,500 test decisions; differences in Brier score smaller than about ±0.003 would go unseen.
- The value-at-risk finding was seen on test. Any value limit must be chosen on validation and reported as a change made after the test results.
- The Alteryx run that cross-checks the euro numbers is still pending ([PLAN.md](../PLAN.md), step 6).

The commands that rebuild every number are in the [README](../README.md#reproduce).
