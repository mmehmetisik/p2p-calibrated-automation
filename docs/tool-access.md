# Tool access

Checked on 2026-11-25 against the vendors' own pages (sources at the end); the sign-up forms were rechecked on 2026-12-06. These offers change often, so recheck before signing up. "Not confirmed" means the pages we read did not say; it does not mean "no".

## Summary

| Tool | Route | Cost and duration | What the pages confirm for our needs | Main risk |
|---|---|---|---|---|
| Celonis | Not used (decision 2026-12-06) | No trial; free access closed | **No platform access:** the STaR sign-up form says free software access for process analysis is currently unavailable | Step 5 dropped |
| Alteryx | Alteryx One trial, signed up for on 2026-12-13 at step 6 (SparkED student license not used) | Free for 30 days | Designer Desktop under the trial | A business email is required; a company-domain address was accepted |
| UiPath | Community plan | Free, no end date (12-month license that renews automatically) | Desktop Studio, 1 unattended robot, Action Center, API workflows | Orchestrator queues not named; monthly credit allowance not published |

## Celonis

> **Update 2026-12-06:** the STaR sign-up form itself now says that free Celonis software access for process analysis is currently not available. Submitting the form only adds you to a list that is notified when access is reinstated. Until then step 5 waits, and the Python analysis stands on its own.

**Route: STaR program** ([page](https://www.celonis.com/company/our-programs/academic-alliance/thesis-support), [sign-up form](https://forms.monday.com/forms/24dab85787a2de60c652703a7b31e67f?r=euc1))

- **Form fields (2026-12-06):** given name, family name, a university-issued student email (required), and whether you need a software account for process analysis.
- **Stated:** free access to the academic version of the Celonis Platform, learning resources and the Academy, for thesis projects, seminar papers, project studies, capstone projects and PhD work.
- **Stated:** the academic version is for research projects only; commercial use is not permitted (the terms of use themselves were not read).
- **Stated:** no country restriction apart from the sanctioned countries listed on the page.
- **Apply:** the "Join the STaR Program" form on the page; questions go to the Academic Alliance team by email (address on the page). The page warns that replies can take a few days.
- **Not confirmed:** how long access lasts, whether we can upload our own event log, and the rules on publishing screenshots. Check the Thesis Guidelines in the welcome letter before publishing anything from the platform.

**Why not the free plan:** the free-plan URL redirects to a generic sign-up flow. In a [Community thread from May 2026](https://community.celonis.com/general-product-q-a-2/celonis-free-plan-academic-alliance-no-longer-accessible-for-new-users-is-this-discontinued-6430), a user reports that a new account got Academy and Community access but no platform. The only reply, from a Community MVP rather than Celonis staff, says self-serve free access was recently gated and points students to a professor's tenant invite or to the Academic Alliance team.

**If access fails:** the Python (PM4Py) analysis is the source of truth anyway. Step 5 is then reported as not done; we don't swap in another tool to fill the slot.

## Alteryx

**Route: SparkED student license** ([students page](https://www.alteryx.com/sparked/learning-programs/students))

- **Stated:** current university and college students qualify for a free one-year Alteryx Designer license, renewable while still a student.
- **Form fields (2026-12-06):** verification runs through SheerID and asks for the institution's country and name, legal first and last name, birth date, university email (used for verification and to send the license) and a mobile number. The form states that the data is transferred to the US and used for verification only.
- **Not confirmed:** usage restrictions (the terms are PDFs we did not read). The pages are live but undated.

**Fallback: Alteryx One trial** ([trial page](https://www.alteryx.com/trial), [activation guide](https://help.alteryx.com/aac/en/platform/license-and-activate-with-alteryx-one/activate-designer-in-a-free-trial-with-alteryx-one.html))

- **Stated:** 30 days; includes Designer Desktop, installed through the Alteryx One app and activated online (offline activation is not supported).
- The sign-up form has a "Business Email" field marked as required.
- **Start the trial only when step 6 begins**, so its 30 days aren't spent waiting.

**Sign-up, 2026-12-13**

- The form's first question asks what you hope to evaluate. Answering "Academic or personal learning" replaces the trial form with a pointer to the academic license, so the trial needs one of the other answers; we chose "Learning the basics".
- A company-domain email was accepted. The second page requires country, first and last name, company, phone, function, role and job title. Marketing emails are a separate, optional checkbox, left unticked.
- After submitting, the page says the trial is being set up and that sign-in details will follow by email. It gives no time.
- Alteryx One has no password: each sign-in sends a one-time code by email. The welcome email arrived the same day, but the codes did not reach the company address.
- A second sign-up the same day, with an address on another company domain, was accepted, but its sign-in codes did not arrive either. A personal webmail address is refused as not a business email.

## UiPath

**Route: Community plan** ([plan page](https://docs.uipath.com/automation-cloud/automation-cloud/latest/admin-guide/community-plan), [licensing framework](https://docs.uipath.com/automation-cloud/automation-cloud/latest/admin-guide/unified-pricing-licensing-plan-framework), [announcement, 2026-07-28](https://forum.uipath.com/t/community-edition-rebuilt-for-today-s-developers/5764700), [pricing](https://www.uipath.com/pricing))

- **Stated:** free with no end date (the license runs 12 months and renews automatically); meant for individuals and small organizations.
- **Stated:** 1 tenant, 1 Pro user (full desktop Studio), 1 Plus user (Studio Web, intended for approvals), 1 unattended robot on your own machine, Action Center, Apps, Integration Service, API workflows and Agent Builder; Maestro up to 10,000 executions a month while in preview; forum-only support; EU data residency.
- **Not included:** Process Mining, Insights, AI Center, Automation Hub, vendor support.
- **Not confirmed:** Orchestrator queues (not named on the plan pages) and the size of the monthly credit pool.
- **Sign up through "Start building free" on the Community card.** The "Try UiPath free" button starts a 60-day Standard trial instead; after a trial, the free option the docs describe is a separate "Free" plan with no robots.
- **If queues are missing:** the robot gets its work list from the decision service or a file; the design doesn't depend on queues.

## Decision (2026-12-06)

No student programs. Free tiers and trials need only an account (email and password), while the student programs ask for identity verification.

1. **UiPath Community:** sign up before step 10 through "Start building free". Once in, check whether Orchestrator shows Queues and how many credits the Licenses page lists.
2. **Alteryx One trial:** start it at step 6, not earlier; the form requires a business email. Signed up for on 2026-12-13. If the sign-in email has not come by 2026-12-15, the SparkED student license is the fallback ([PLAN.md](../PLAN.md)).
3. **Celonis:** not used. There is no trial and free access is closed, so step 5 is dropped. Revisit only if free access returns.

## Sources

Checked on 2026-11-25; the two sign-up forms rechecked on 2026-12-06.

- Celonis STaR program: <https://www.celonis.com/company/our-programs/academic-alliance/thesis-support>
- Celonis STaR sign-up form: <https://forms.monday.com/forms/24dab85787a2de60c652703a7b31e67f?r=euc1>
- Celonis Community thread (posted 2026-05-14, reply 2026-05-22): <https://community.celonis.com/general-product-q-a-2/celonis-free-plan-academic-alliance-no-longer-accessible-for-new-users-is-this-discontinued-6430>
- Alteryx SparkED: <https://www.alteryx.com/sparked/learning-programs/students>, <https://www.alteryx.com/sparked/learning-programs>
- Alteryx One trial: <https://www.alteryx.com/trial>, <https://help.alteryx.com/aac/en/platform/license-and-activate-with-alteryx-one/activate-designer-in-a-free-trial-with-alteryx-one.html>
- UiPath Community plan: <https://docs.uipath.com/automation-cloud/automation-cloud/latest/admin-guide/community-plan>
- UiPath licensing framework: <https://docs.uipath.com/automation-cloud/automation-cloud/latest/admin-guide/unified-pricing-licensing-plan-framework>
- UiPath announcement (2026-07-28): <https://forum.uipath.com/t/community-edition-rebuilt-for-today-s-developers/5764700>
- UiPath pricing: <https://www.uipath.com/pricing>
