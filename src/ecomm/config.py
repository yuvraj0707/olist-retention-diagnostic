"""Project paths and constants."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
SQL_DIR = ROOT / "sql"
DOCS_DIR = ROOT / "docs"
# Override with ECOMM_DB_PATH (e.g. a temp location in CI or sandboxed environments).
DB_PATH = Path(os.environ.get("ECOMM_DB_PATH", PROCESSED_DIR / "olist.duckdb"))

# Raw table name -> CSV file name
RAW_TABLES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "order_payments": "olist_order_payments_dataset.csv",
    "order_reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

# Orders that never generated revenue; excluded from revenue and repeat-purchase metrics.
NON_REVENUE_STATUSES = ("canceled", "unavailable")
