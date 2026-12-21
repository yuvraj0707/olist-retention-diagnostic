# Data dictionary (working notes)

Staging views are defined in `sql/01_staging.sql`. Key facts verified in `docs/data_profile.md`.

| Concept | Definition used in this project |
|---|---|
| Person | `customer_unique_id`. `customer_id` is unique per order and must not be used as the person key. |
| Revenue order | An order whose status is not `canceled` or `unavailable`. |
| Order value | Sum of `payment_value` for the order (payments can be split across several rows). |
| Repeat customer | A person with 2 or more revenue orders. |
| Review per order | Reviews can repeat per order (551 extra rows); keep the latest per order when joining. |
| Free-text review | `review_comment_message` is not null; text is Portuguese. |
| Usable window | 2017-01 to 2018-08. Months outside this range have too few orders (see profile section 3). |
