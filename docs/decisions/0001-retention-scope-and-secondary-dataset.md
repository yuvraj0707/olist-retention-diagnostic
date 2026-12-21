# ADR 0001: Retention scope and secondary dataset

- Status: **Accepted** (revised 2026-12-21: the secondary dataset was considered and not added)
- Date: 2026-12-21

## Context
The profile (`docs/data_profile.md`, section 6) shows that only 3.04% of customers (2,888 of 94,990) placed more than one order.
A churn label defined as "no second order" would be about 97% positive, which makes classic churn modelling and a
customer-lifetime-value model on Olist alone weak and easy to misread.

## Decision
1. Keep Olist as the only dataset for the funnel, revenue decomposition, delivery experience, reviews, NLP, the
   repeat-purchase model and the test design.
2. Reframe retention on Olist as a **rare-event question**: does first-order delivery experience predict a second purchase?
   (Answered in analyses 02 and 04: no detectable effect; a weak, unstable model.)
3. **Do not add UCI Online Retail II to this project.** Cohort retention curves, RFM segmentation and customer lifetime
   value need a dataset where repeat buying is normal, and they belong in a separate project aimed at CRM, marketing and
   growth roles. Mixing a UK wholesale retailer from 2009-2011 into a Brazilian marketplace study would blur the story.

## Consequences
- Charter question Q7 (cohort retention and lifetime value) is out of scope here and said so plainly in the README.
- The project is documented as acquisition and fulfilment focused, and its limits are listed in the README and
  `docs/postmortem.md`.
- A follow-up project can use Online Retail II (CC BY 4.0) or another dataset with real repeat purchasing.
