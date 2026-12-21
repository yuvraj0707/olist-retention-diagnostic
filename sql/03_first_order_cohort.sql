-- Cohort for the delivery-experience analysis.
-- Unit: a person's FIRST revenue order, delivered, purchased 2017-01 to 2018-02.
-- The cutoff leaves a full 180-day follow-up window inside the usable data (ends 2018-08-31),
-- so a late first order is not penalised by having less time to come back.

CREATE OR REPLACE TABLE fct_first_orders AS
WITH rev AS (
    SELECT order_id, customer_unique_id, purchased_at, gmv,
           lead(purchased_at) OVER w AS next_purchase_at,
           lead(gmv)          OVER w AS next_order_gmv
    FROM fct_orders
    WHERE is_revenue_order
    WINDOW w AS (PARTITION BY customer_unique_id ORDER BY purchased_at, order_id)
),
top_item AS (
    -- Category of the most expensive item in the order.
    SELECT i.order_id, p.category
    FROM stg_order_items i
    LEFT JOIN stg_products p USING (product_id)
    QUALIFY row_number() OVER (PARTITION BY i.order_id ORDER BY i.price DESC, i.order_item_id) = 1
)
SELECT
    f.order_id,
    f.customer_unique_id,
    f.customer_state,
    COALESCE(t.category, 'unknown') AS category,
    f.purchased_at,
    date_trunc('quarter', f.purchased_at)::DATE AS purchase_quarter,
    f.n_items,
    f.gmv,
    f.delivery_days,
    date_diff('day', f.estimated_delivery_at, f.delivered_at) AS days_vs_estimate,
    f.is_late,
    f.review_score,
    r.next_purchase_at,
    r.next_order_gmv,
    COALESCE(r.next_purchase_at <= f.purchased_at + INTERVAL 180 DAY, FALSE) AS repeat_180,
    COALESCE(r.next_purchase_at >  f.purchased_at + INTERVAL 1 DAY
             AND r.next_purchase_at <= f.purchased_at + INTERVAL 180 DAY, FALSE) AS repeat_180_excl_24h
FROM fct_orders f
JOIN rev r USING (order_id)
LEFT JOIN top_item t USING (order_id)
WHERE f.customer_order_seq = 1
  AND f.delivered_at IS NOT NULL
  AND f.n_items > 0
  AND f.purchased_at >= TIMESTAMP '2017-01-01'
  AND f.purchased_at <  TIMESTAMP '2018-03-01';
