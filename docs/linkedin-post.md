# LinkedIn post (draft)

A draft for step 11; Mehmet has the final say. The post is between the two lines below, written to be pasted as it is. Every number in it comes from the [report](report.md) and the pages the report links; all of them are measured, none estimated.

**Before and after posting**

- Alteryx is left out of the post and the video until its cross-check has run (step 6). If it runs before posting and agrees on all 85 metrics, add it back to the tools line and the hashtags. If a number changes, change it here too.
- Replace `[repo link]` with the repository's address once it is public.
- Attach the video. It shows [figures/risk-coverage.png](figures/risk-coverage.png), with the 2% target and the 37% paid; without the video, attach that figure instead.
- After posting, remove this file from the repository (decided 2026-12-13).

---

99.1% of the language model's answers were one of the two numbers in its prompt.

I had asked a small local model how likely each invoice was to need a correction, and the prompt gave it the overall correction rate and the vendor's own.

The question behind it: which purchase-to-pay exceptions can an AI agent handle on its own, and how do we know when it shouldn't? I worked through it on a real event log, the BPI Challenge 2019 (251,734 purchase items, 1.6 million events).

→ The bottleneck: people released 73% of the 57,136 payment blocks, a median 29 days after the latest goods receipt. Batch jobs released theirs a median 0.8 days after it.

→ The decision: when an invoice is recorded, pay it or ask a person. About 4% of invoices needed a correction within 60 days.

→ The rule: pay automatically only when the predicted risk is below a threshold, chosen on validation to keep corrections under 2%. Replayed on the test period, a calibrated logistic regression would have paid 36.8% of invoices, and 1.63% of those needed a correction (95% interval 1.41–1.89%).

→ The language model: on 1,500 test decisions, its probabilities could not be told apart from the regression's, and it costs GPU time on every invoice. So it does not decide.

→ The robot: a UiPath robot pays only on an explicit "pay" from the decision service; errors and timeouts go to a person. Of 51 invoices, the 21 the service approved went on the payment run, and only those. With the service down, none did.

→ The money: by count, 1.6% of the automatic payments needed a correction. By value, their items hold 35.6% of what was paid automatically, and one item alone holds 49% of that.

A limit on the correction rate is not a limit on value. A value limit, chosen on validation, is the next control to test.

What this does not show: time saved. A historical log shows where time was lost, not what automation would save. The publisher scaled all amounts, so shares hold but totals are not real euros. And this is one small model, not a verdict on larger ones.

Built with Python (PM4Py), a local model through Ollama, FastAPI and UiPath. Every number links to the script that produced it: [repo link]

#ProcessMining #IntelligentAutomation #Calibration #UiPath

---
