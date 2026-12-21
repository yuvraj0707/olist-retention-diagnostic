# Data

Raw and processed data are **not committed** (see `.gitignore`). The raw files are licensed
CC BY-NC-SA 4.0 (non-commercial, share-alike), so this repo links to the source instead of redistributing it.

## Primary dataset: Olist Brazilian E-Commerce

- Source: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce (free Kaggle login required)
- Place the nine CSV files in `data/raw/`:
  `olist_customers_dataset.csv`, `olist_geolocation_dataset.csv`, `olist_order_items_dataset.csv`,
  `olist_order_payments_dataset.csv`, `olist_order_reviews_dataset.csv`, `olist_orders_dataset.csv`,
  `olist_products_dataset.csv`, `olist_sellers_dataset.csv`, `product_category_name_translation.csv`
- Raw files are treated as read-only. All transformations happen in `sql/` and `src/`.

## Secondary dataset (proposed, see docs/decisions/0001): UCI Online Retail II

- Source: https://archive.ics.uci.edu/dataset/502/online+retail+ii (CC BY 4.0)
- Place `online_retail_II.xlsx` in `data/raw/online_retail_ii/`.

Rebuild everything with `make db profile`.
