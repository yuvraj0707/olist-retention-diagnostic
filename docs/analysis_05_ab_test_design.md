# Analysis 05: design of a randomised retention test (generated)

## Summary

- Baseline from the real cohort: 1.74% of first-time customers buy again within 180 days of delivery; a repeat buyer's next order averages BRL 143; about 5,000 eligible customers per month in Sep 2017 to Feb 2018.
- To detect a +30% relative lift (+0.52 pp) with 80% power you need 11,315 people per arm, about 5 months of eligible customers, plus 6 months of follow-up for the 180-day outcome. Smaller lifts need far more.
- The economics decide whether to run it at all (costs and margins are assumptions): a BRL 0.50 contact at a 20% margin needs an uplift of 1.74 pp, 100% of the entire base rate. Only very cheap contacts can pay.
- Simulated checks (not real data) confirm the formula: power 79% at the planned size, false-positive rate 5.3% with no effect, and 15% false positives if the result is checked at five looks with the plain 5% test.

## 1. Test card (proposal; nothing here has been run)

| Item | Plan |
|---|---|
| Hypothesis | A reminder message after delivery raises repeat purchase within 180 days of delivery. |
| Unit of randomisation | Person (first-time customer), never the order. |
| Eligibility | First delivered order; no other order within 24 hours of delivery. |
| Arms | Control: no message. Treatment: one message at delivery + 24 hours. |
| Assignment | 50/50 by a fixed hash of the person id; check arm counts for sample-ratio mismatch. |
| Primary metric | Repeat purchase within 180 days of delivery (same definition as the model). |
| Early read | Repeat within 60 days, only as a progress signal, never to stop or ship. |
| Guardrails | Unsubscribe or complaint rate; review score of the next order; refund rate. |
| Analysis | One pre-set look at full sample; two-sided 5% test; report the uplift with a 95% interval. |
| Decision rule | Roll out only if the lower end of the uplift interval, times margin times order value, exceeds the cost per contact. |

## 2. Baseline from the real data

- Cohort: 50,945 people. Repeat rate 1.74%. Average gmv of the next order BRL 143.
- Of the people who do repeat, 47% do so within 60 days and 62% within 90 days. So a 60-day read sees only about 47% of the final outcome: useful for monitoring, too incomplete to decide on.

| Delivered | Eligible people |
|---|---|
| 2017-09 | 3,765 |
| 2017-10 | 4,271 |
| 2017-11 | 4,456 |
| 2017-12 | 6,865 |
| 2018-01 | 6,341 |
| 2018-02 | 5,544 |

## 3. How many people are needed

Two-sided 5% test, equal arms, baseline 1.74%. Months of enrolment assume 5,000 eligible people a month (the median above) and both arms drawn from the same flow; add 6 months for the 180-day follow-up.

| Relative lift | Absolute lift | Treatment rate | Per arm, 80% power | Per arm, 90% power | Months to enrol (80%) |
|---|---|---|---|---|---|
| +10% | +0.17 pp | 1.91% | 93,151 | 124,702 | 37.3 |
| +20% | +0.35 pp | 2.08% | 24,375 | 32,630 | 9.8 |
| +30% | +0.52 pp | 2.26% | 11,315 | 15,147 | 4.5 |
| +50% | +0.87 pp | 2.61% | 4,419 | 5,916 | 1.8 |

With 20,000 people per arm the smallest lift detectable at 80% power is 0.37 pp (+21% relative).

## 4. Does a lift pay for the contact? (assumptions, not data)

The break-even uplift is cost per contact divided by (margin share x order value). Costs and margins below are **assumed**: the data holds neither. The order value is the real average next-order gmv, BRL 143.

| Cost per contact | Margin share | Break-even uplift | Relative to base | Per arm to detect it (80%) |
|---|---|---|---|---|
| BRL 0.05 | 10% | +0.35 pp | +20% | 24,205 |
| BRL 0.05 | 20% | +0.17 pp | +10% | 92,490 |
| BRL 0.05 | 30% | +0.12 pp | +7% | 204,849 |
| BRL 0.50 | 10% | +3.49 pp | +201% | n/a |
| BRL 0.50 | 20% | +1.74 pp | +100% | 1,311 |
| BRL 0.50 | 30% | +1.16 pp | +67% | 2,631 |
| BRL 2.00 | 10% | +13.95 pp | +803% | n/a |
| BRL 2.00 | 20% | +6.97 pp | +401% | n/a |
| BRL 2.00 | 30% | +4.65 pp | +268% | n/a |

Read it like this. Suppose a lift of +10% to +30% of the base rate is plausible (an assumption: 0.17 to 0.52 pp). A BRL 0.05 contact breaks even at 0.12 to 0.35 pp depending on margin, inside that range. A BRL 0.50 contact breaks even at 1.16 pp or more even at a 30% margin, above the range, and a voucher costs more still.

## 5. Simulated checks (simulated data, seed 42)

| Check | Result | What it shows |
|---|---|---|
| Power at planned size (11,315 per arm, +30% lift) | 79.4% | Formula's 80% holds in simulation |
| A/A test, no true effect | 5.3% significant | False-positive rate stays near 5% |
| Five looks, plain 5% test each | 14.8% significant | Peeking inflates false positives |
| Five looks, 1% per look (Bonferroni) | 3.4% significant | Correction brings it back under 5% |
| Arm counts 10,000 vs 10,040 | SRM p = 0.78 | Normal imbalance |
| Arm counts 10,000 vs 10,400 | SRM p = 0.0051 | Flags a broken assignment |

4,000 simulated experiments per row. Simulations assume independent people and a fixed true rate; the real data would add seasonality and drift.

## 6. Limits

- No experiment exists in this data, so the lift, cost and margin are inputs to decide, not findings.
- The baseline is 2017-2018 Olist behaviour and one slice of customers; a new test should re-measure it.
- Customers who order again within 24 hours are excluded, as in the model, so results apply to the quiet majority only.
- Several campaigns or arms multiply the sample need and call for an adjustment for multiple comparisons.
- The weak repeat-purchase model (analysis 04) is not used to pick who gets contacted. Targeting the top-scored people would shrink the contacted group but could not be judged without randomising within it.