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

## Getting the data without clicking around

With the Kaggle command-line tool configured (`pip install kaggle`, API token in `~/.kaggle`):

```bash
kaggle datasets download -d olistbr/brazilian-ecommerce -p data/raw --unzip
```

Then rebuild everything with `make all`. No second dataset is used (see `docs/decisions/0001`).
