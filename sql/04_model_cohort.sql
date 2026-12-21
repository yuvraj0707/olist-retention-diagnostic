-- Cohort for the repeat-purchase model.
-- Unit: a person's first revenue order, delivered 2017-01-01 to before 2018-03-01.
-- Prediction time T = delivered_at + 24 hours. Only facts known by T are features.
-- People who already ordered again by T are left out (they are not "at risk" of a first repeat).
-- Target: another revenue order placed after T and within 180 days of delivery.
-- The last delivery date plus 180 days is 2018-08-28, inside the usable data (ends 2018-08-31).

CREATE OR REPLACE TABLE fct_model_cohort AS
WITH rev AS (
    SELECT order_id, customer_unique_id, purchased_at,
           lead(purchased_at) OVER w AS next_purchase_at,
           lead(gmv)          OVER w AS next_order_gmv
    FROM fct_orders
    WHERE is_revenue_order
    WINDOW w AS (PARTITION BY customer_unique_id ORDER BY purchased_at, order_id)
),
top_item AS (
    SELECT i.order_id, p.category
    FROM stg_order_items i
    LEFT JOIN stg_products p USING (product_id)
    QUALIFY row_number() OVER (PARTITION BY i.order_id ORDER BY i.price DESC, i.order_item_id) = 1
),
rv AS (
    -- Latest review score that had already been answered by T (NULL if none).
    SELECT r.order_id, arg_max(r.review_score, r.review_answered_at) AS review_by_T
    FROM stg_order_reviews r
    JOIN fct_orders o USING (order_id)
    WHERE r.review_answered_at <= o.delivered_at + INTERVAL 1 DAY
    GROUP BY r.order_id
),
pay AS (
    SELECT order_id,
           arg_max(payment_type, payment_value) AS main_payment_type,
           max(payment_installments)            AS max_installments
    FROM stg_order_payments
    GROUP BY order_id
)
SELECT
    f.order_id,
    f.customer_unique_id,
    f.customer_state,
    COALESCE(t.category, 'unknown')            AS category,
    COALESCE(p.main_payment_type, 'unknown')   AS main_payment_type,
    COALESCE(p.max_installments, 1)            AS max_installments,
    f.purchased_at,
    f.delivered_at,
    f.n_items,
    f.gmv,
    f.freight_value / NULLIF(f.gmv, 0)         AS freight_share,
    f.delivery_days,
    date_diff('day', f.estimated_delivery_at, f.delivered_at) AS days_vs_estimate,
    f.is_late,
    COALESCE(CAST(v.review_by_T AS VARCHAR), 'none') AS review_by_T,
    r.next_order_gmv,
    date_diff('day', f.delivered_at, r.next_purchase_at) AS days_to_next,
    COALESCE(r.next_purchase_at >  f.delivered_at + INTERVAL 1 DAY
             AND r.next_purchase_at <= f.delivered_at + INTERVAL 180 DAY, FALSE) AS repeat_after_T
FROM fct_orders f
JOIN rev r USING (order_id)
LEFT JOIN top_item t USING (order_id)
LEFT JOIN pay p USING (order_id)
LEFT JOIN rv v USING (order_id)
WHERE f.customer_order_seq = 1
  AND f.is_revenue_order
  AND f.delivered_at IS NOT NULL
  AND f.n_items > 0
  AND f.delivered_at >= TIMESTAMP '2017-01-01'
  AND f.delivered_at <  TIMESTAMP '2018-03-01'
  AND NOT COALESCE(r.next_purchase_at <= f.delivered_at + INTERVAL 1 DAY, FALSE);
