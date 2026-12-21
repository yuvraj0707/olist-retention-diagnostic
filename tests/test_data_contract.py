"""Data-contract tests. Skipped automatically when data/raw is not present (e.g. in CI)."""

import duckdb
import pytest

from ecomm import build_db
from ecomm.config import RAW_DIR, RAW_TABLES
from ecomm.profile import md_table

RAW_PRESENT = all((RAW_DIR / f).exists() for f in RAW_TABLES.values())


def test_md_table_renders_header_and_rows():
    out = md_table(["a", "b"], [(1, 2)])
    assert out.splitlines() == ["| a | b |", "|---|---|", "| 1 | 2 |"]


@pytest.fixture(scope="session")
def con(tmp_path_factory):
    if not RAW_PRESENT:
        pytest.skip("raw data not available")
    db = tmp_path_factory.mktemp("db") / "test.duckdb"
    build_db.DB_PATH = db
    build_db.build()
    c = duckdb.connect(str(db), read_only=True)
    yield c
    c.close()


def scalar(con, sql):
    return con.sql(sql).fetchone()[0]


def test_order_id_is_unique(con):
    assert scalar(con, "SELECT count(*) - count(DISTINCT order_id) FROM stg_orders") == 0


def test_every_order_has_a_customer(con):
    sql = """SELECT count(*) FROM stg_orders o
             LEFT JOIN stg_customers c USING (customer_id) WHERE c.customer_id IS NULL"""
    assert scalar(con, sql) == 0


def test_customer_unique_id_is_the_person_key(con):
    # customer_id is per order; if these were equal, repeat purchase analysis would be impossible.
    assert scalar(con, "SELECT count(DISTINCT customer_unique_id) FROM stg_customers") < scalar(
        con, "SELECT count(DISTINCT customer_id) FROM stg_customers"
    )


def test_repeat_purchase_rate_is_in_expected_range(con):
    sql = """WITH x AS (
        SELECT c.customer_unique_id, count(*) k FROM stg_orders o
        JOIN stg_customers c USING (customer_id)
        WHERE o.order_status NOT IN ('canceled', 'unavailable') GROUP BY 1)
        SELECT avg(CASE WHEN k >= 2 THEN 1.0 ELSE 0.0 END) FROM x"""
    assert 0.01 < scalar(con, sql) < 0.10
