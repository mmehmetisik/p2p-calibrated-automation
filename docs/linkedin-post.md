# LinkedIn post (draft)

A draft for step 11; Mehmet has the final say. The post is between the two lines below, written to be pasted as it is. Every number in it comes from the [report](report.md) and the pages the report links; all of them are measured, none estimated.

**Before and after posting**

- Alteryx is left out of the post and the video until its cross-check has run (step 6). If it runs before posting and agrees on all 85 metrics, add it back to the tools line and the hashtags. If a number changes, change it here too.
- The link points to this repository, which has to be public before the post goes out.
- Attach the video. It shows [figures/risk-coverage.png](figures/risk-coverage.png), with the 2% target and the 37% paid; without the video, attach that figure instead.
- After posting, remove this file from the repository (decided 2026-12-13).

---

An invoice arrives at a company; someone checks it, approves it, and then it is paid. That approval sometimes takes weeks.

We asked: which of these invoices can an AI pay without asking a person? More importantly, when should it stop and say "a person should look at this"?

We tried it on a real company's purchase records and measured every result.

→ The bottleneck: people release 73% of payment blocks, a median 29 days after the goods arrive. For batch jobs, the median is 0.8 days.

→ The result: in the test period, a simple calibrated model could have paid 36.8% of invoices without a person. Only 1.63% of those later needed a correction (95% interval 1.41–1.89%); our target was under 2%.

→ The language model: 99.1% of its answers were one of the two numbers in its prompt. On 1,500 test decisions it could not be told apart from the simple model. So it does not decide.

→ The robot: a UiPath robot pays only on an explicit "pay" from the decision service. Of 51 invoices, it paid the 21 the service approved; with the service down, it paid none, and all of them went to a person.

→ The money: automatic payments that needed a correction were 1.6% by count, but 35.6% by value. A limit on the correction rate is not a limit on value.

What this does not show: time saved. The data's publisher scaled all amounts, so shares hold but totals do not.

Data: BPI Challenge 2019 (1.6 million events). Tools: Python (PM4Py), Ollama, FastAPI, UiPath. Every number links to the code that produced it: https://github.com/mmehmetisik/p2p-calibrated-automation

#ProcessMining #IntelligentAutomation #Calibration #UiPath

---
