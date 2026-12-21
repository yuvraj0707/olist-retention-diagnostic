# ADR 0001: Retention scope and secondary dataset

- Status: **Proposed** (needs owner confirmation)
- Date: 2026-12-21

## Context
The profile (`docs/data_profile.md`, section 6) shows that only 3.04% of customers (2,888 of 94,990) placed more than one order.
A churn label defined as "no second order" would be about 97% positive, which makes classic churn modelling and a
customer-lifetime-value model on Olist alone weak and easy to misread.

## Decision
1. Keep Olist as the main dataset for the funnel, revenue decomposition, delivery experience, reviews and NLP.
2. Reframe retention on Olist as a **rare-event question**: does first-order delivery experience predict a second purchase?
3. Add **UCI Online Retail II** (CC BY 4.0) as a secondary dataset for cohort retention and CLV, where repeat buying is normal.

## Consequences
- Two datasets add integration cost; they are analysed separately and joined only at the recommendation level.
- The README must say plainly which findings come from which dataset.
- If the secondary dataset is not added, Q7 is dropped and the project is documented as acquisition and fulfilment focused.
