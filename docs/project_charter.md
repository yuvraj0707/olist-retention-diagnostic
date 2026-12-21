# Project charter: Revenue and retention diagnostic

Status: final. Written before the analysis so results could be judged against it; the outcome is in `docs/postmortem.md`.

## 1. Business context (hypothetical)
Framing: an analyst supporting the Head of Growth at a two-sided e-commerce marketplace
(modelled on Olist, Brazil, 2017 to 2018). The stakeholder is hypothetical; the data is real.

## 2. Decision to inform
Where should the next unit of effort go: **acquisition, activation, pricing and freight, or retention
(fulfilment quality)** to grow revenue most efficiently?

## 3. Questions (filtered by: possible, valuable, efficient)
| # | Question | Possible with data? | Priority |
|---|---|---|---|
| Q1 | How is revenue decomposed (orders x basket x price x freight) and what drove growth from 2017 to 2018? | Yes | High |
| Q2 | Where do orders fall out of the funnel (created, approved, shipped, delivered, reviewed)? | Yes | High |
| Q3 | Does the first-order delivery experience (late delivery, review score) predict a second purchase? | Yes, but repeat rate is about 3% | High |
| Q4 | Which segments (state, category, payment type) have the highest revenue at risk from late delivery? | Yes | Medium |
| Q5 | What do unhappy customers write about (NLP on Portuguese review text)? | Yes, 41% of reviews have text | Medium |
| Q6 | What sample size would a delivery-promise A/B test need, and what is the expected payoff? | Design only; no experiment data exists | Medium |
| Q7 | Cohort retention and customer lifetime value | Weak on Olist; see ADR 0001 | Dropped from this project (separate project) |

## 4. Success criteria
- Every headline number is reproducible with `make all` from the raw files.
- Each recommendation states its estimated size, a confidence interval and its main caveat.
- A non-technical reader can act on the one-page recommendation without reading code.
- Any simulated component (the A/B test) is labelled as simulated everywhere it appears.

## 5. Analysis plan (with decision points)
1. **Assess data** (done: `docs/data_profile.md`). Decision point: repeat rate of 3.04% forces ADR 0001.
2. **Model the funnel and revenue decomposition** in SQL (`sql/`), validated against raw totals.
3. **Delivery experience analysis**: define late delivery (delivered after the estimated date), compare repeat rates with confidence intervals; adjust for confounders (category, state, price) before any causal wording.
4. **Predictive model for repeat purchase** (rare event): time-based split, baseline logistic regression first,
   then gradient boosting; judge by PR-AUC and calibration, not accuracy.
5. **A/B test design and simulation**: pre-specify metric, minimum detectable effect and power; run on simulated data, labelled as such.
6. **NLP on review text**: topic or sentiment classification with a simple, explainable baseline before any large model.
7. **Deliver**: executive dashboard and a one-page recommendation; then postmortem against these criteria.

## 6. Risks and assumptions
| Risk | Mitigation |
|---|---|
| Very low repeat rate makes churn models unstable | Report uncertainty; keep cohort and CLV work for a separate project (ADR 0001) |
| Confounding (late deliveries cluster in certain regions and categories) | Stratify and adjust; use causal language only where supported |
| Data window edges are thin (2016, late 2018) | Restrict to 2017-01 to 2018-08 |
| Review text is Portuguese | Use a multilingual or Portuguese-capable model; validate on a hand-labelled sample |
| License is non-commercial | Do not redistribute data; credit Olist |

## 7. Out of scope
Knowledge-graph and fraud analysis (reserved for a separate project), cohort retention, RFM and customer lifetime value (separate project, see ADR 0001), real-time serving, causal claims from observational data without stated assumptions.

## 8. Definitions
See `docs/data_dictionary.md`.
