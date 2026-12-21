-- Mart layer: one row per order with revenue, delivery and review facts.
-- Revenue definition (docs/data_dictionary.md): gmv = item price + freight, on revenue orders
-- (status not canceled/unavailable). Payment value is kept separately for reconciliation.

CREATE OR REPLACE TABLE fct_orders AS
WITH items AS (
    SELECT order_id,
           count(*)           AS n_items,
           sum(price)         AS items_value,
           sum(freight_value) AS freight_value
    FROM stg_order_items
    GROUP BY 1
),
pay AS (
    SELECT order_id, sum(payment_value) AS payment_value
    FROM stg_order_payments
    GROUP BY 1
),
rev AS (
    -- Some orders have several reviews; keep the latest answered one.
    SELECT order_id, review_score, review_comment_message IS NOT NULL AS has_review_text
    FROM stg_order_reviews
    QUALIFY row_number() OVER (
        PARTITION BY order_id ORDER BY review_answered_at DESC, review_id
    ) = 1
),
base AS (
    SELECT
        o.order_id,
        c.customer_unique_id,
        c.state AS customer_state,
        o.order_status,
        o.order_status NOT IN ('canceled', 'unavailable') AS is_revenue_order,
        o.purchased_at,
        CAST(date_trunc('month', o.purchased_at) AS DATE) AS purchase_month,
        o.approved_at,
        o.shipped_at,
        o.delivered_at,
        o.estimated_delivery_at,
        COALESCE(i.n_items, 0)       AS n_items,
        COALESCE(i.items_value, 0)   AS items_value,
        COALESCE(i.freight_value, 0) AS freight_value,
        COALESCE(i.items_value, 0) + COALESCE(i.freight_value, 0) AS gmv,
        COALESCE(p.payment_value, 0) AS payment_value,
        date_diff('day', o.purchased_at, o.delivered_at) AS delivery_days,
        CASE WHEN o.delivered_at IS NULL THEN NULL
             ELSE o.delivered_at > o.estimated_delivery_at END AS is_late,
        r.review_score,
        COALESCE(r.has_review_text, FALSE) AS has_review_text
    FROM stg_orders o
    JOIN stg_customers c USING (customer_id)
    LEFT JOIN items i USING (order_id)
    LEFT JOIN pay   p USING (order_id)
    LEFT JOIN rev   r USING (order_id)
)
SELECT *,
       -- Sequence of revenue orders per person; NULL for non-revenue orders.
       CASE WHEN is_revenue_order THEN
            row_number() OVER (PARTITION BY customer_unique_id, is_revenue_order
                               ORDER BY purchased_at, order_id)
       END AS customer_order_seq
FROM base;
