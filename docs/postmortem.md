# Postmortem

Written after the work, against the success criteria in `docs/project_charter.md`. One author, no outside review.

## Did it meet the charter?

| Criterion | Result | Evidence and gap |
|---|---|---|
| Every headline number reproducible with `make all` | Met | Reports and dashboard rebuild identically from two separate database builds. Needs the Olist files, which need a free Kaggle login. |
| Each recommendation states size, interval and main caveat | Partly | Findings carry sizes and 95% intervals. The four recommended actions do not: the data cannot size them, and the recommendation says so. |
| A non-technical reader can act on the one page | Not tested | `docs/recommendation.md` is written for that reader, but no one outside the project has read it. |
| Simulated parts labelled as simulated | Met | Analysis 05 and the dashboard mark simulation, calculation and assumption wherever they appear. |

| Question | Status |
|---|---|
| Q1 revenue decomposition | Done (analysis 01) |
| Q2 funnel | Done (analysis 01) |
| Q3 delivery experience and repeat purchase | Done (analyses 02 and 04) |
| Q4 segments with most revenue at risk from late delivery | **Not done.** State and category are adjusted for in analysis 02, but there is no segment table of revenue at risk. |
| Q5 what unhappy customers write about | Done (analysis 03) |
| Q6 test design | Done as a design with simulation; no experiment exists (analysis 05) |
| Q7 cohort retention and lifetime value | Dropped on purpose (ADR 0001) |

## What went well
- **Assessing the data first changed the plan.** The 3.04% repeat rate led to a rare-event framing instead of a churn model.
- **Designs were written before results**, and held-out data was scored once. That kept the weak model result (ROC AUC 0.57 on test, 0.51 on validation) from being polished into a better story.
- **Verification caught real errors:** revenue wording that overstated what the numbers showed, a permutation p-value that moved between builds because row order was not fixed, and a Python 3.9 incompatibility on the author's machine.

## What did not go well, or is weaker than it looks
- **One analyst choice was made after seeing data.** About 40% of raw repeat purchases happen within 24 hours of the first order, so repeats are counted only after 24 hours. Analysis 02 says this, and shows the result without the rule.
- **Hand checks are small.** The review-tag check is one reader and 40 reviews per sample. The dictionary leaves about a third of bad reviews untagged.
- **The stakeholder is hypothetical.** Nobody asked these questions, so "decision to inform" is a framing, not a real decision.
- **Costs and margins are assumptions.** The economics in analysis 05 move with them.
- **Process slips:** a SQL file was added without telling the user to rebuild the database first, which caused one failed run.

## What the data cannot say
Whether delivery affects who becomes a customer at all, anything after 2018, anything about other marketplaces, and anything causal about a retention message.

## If this were continued
1. Add the Q4 segment table.
2. Run a real test of a cheap reminder, if a business can supply cost and margin.
3. Start the separate cohort, RFM and lifetime-value project on a dataset with real repeat buying.
