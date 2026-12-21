-- Staging layer: typed, renamed views over raw_* tables. No business logic here.
-- Gotcha: customers.customer_id is unique PER ORDER. The real person is customer_unique_id.

CREATE OR REPLACE VIEW stg_orders AS
SELECT
    order_id,
    customer_id,
    order_status,
    CAST(order_purchase_timestamp AS TIMESTAMP)      AS purchased_at,
    CAST(order_approved_at AS TIMESTAMP)             AS approved_at,
    CAST(order_delivered_carrier_date AS TIMESTAMP)  AS shipped_at,
    CAST(order_delivered_customer_date AS TIMESTAMP) AS delivered_at,
    CAST(order_estimated_delivery_date AS TIMESTAMP) AS estimated_delivery_at
FROM raw_orders;

CREATE OR REPLACE VIEW stg_customers AS
SELECT customer_id, customer_unique_id, customer_zip_code_prefix AS zip_prefix,
       customer_city AS city, customer_state AS state
FROM raw_customers;

CREATE OR REPLACE VIEW stg_order_items AS
SELECT order_id, order_item_id, product_id, seller_id,
       CAST(shipping_limit_date AS TIMESTAMP) AS shipping_limit_at,
       price, freight_value
FROM raw_order_items;

CREATE OR REPLACE VIEW stg_order_payments AS
SELECT order_id, payment_sequential, payment_type, payment_installments, payment_value
FROM raw_order_payments;

CREATE OR REPLACE VIEW stg_order_reviews AS
SELECT review_id, order_id, review_score,
       review_comment_title, review_comment_message,
       CAST(review_creation_date AS TIMESTAMP)      AS review_created_at,
       CAST(review_answer_timestamp AS TIMESTAMP)   AS review_answered_at
FROM raw_order_reviews;

CREATE OR REPLACE VIEW stg_products AS
SELECT p.product_id,
       COALESCE(t.product_category_name_english, p.product_category_name) AS category,
       p.product_weight_g, p.product_photos_qty
FROM raw_products p
LEFT JOIN raw_category_translation t USING (product_category_name);

CREATE OR REPLACE VIEW stg_sellers AS
SELECT seller_id, seller_zip_code_prefix AS zip_prefix, seller_city AS city, seller_state AS state
FROM raw_sellers;
