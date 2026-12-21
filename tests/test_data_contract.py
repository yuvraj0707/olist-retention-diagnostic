"""Data-contract tests. Skipped automatically when data/raw is not present (e.g. in CI)."""

import datetime as dt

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


def test_mart_has_one_row_per_order(con):
    assert scalar(con, "SELECT count(*) - count(DISTINCT order_id) FROM fct_orders") == 0
    assert scalar(con, "SELECT count(*) FROM fct_orders") == scalar(
        con, "SELECT count(*) FROM stg_orders"
    )


def test_mart_gmv_reconciles_to_raw_items(con):
    raw = scalar(con, "SELECT sum(price + freight_value) FROM stg_order_items")
    mart = scalar(con, "SELECT sum(gmv) FROM fct_orders")
    assert abs(raw - mart) < 0.01


def test_customer_order_sequence_starts_at_one(con):
    sql = """SELECT count(*) FROM (
        SELECT customer_unique_id, min(customer_order_seq) m FROM fct_orders
        WHERE is_revenue_order GROUP BY 1) WHERE m <> 1"""
    assert scalar(con, sql) == 0
    assert (
        scalar(
            con,
            "SELECT count(*) FROM fct_orders WHERE NOT is_revenue_order AND customer_order_seq IS NOT NULL",
        )
        == 0
    )


def test_funnel_is_monotonic(con):
    f = con.sql(
        "SELECT count(*), count(approved_at), count(shipped_at), count(delivered_at) FROM fct_orders"
    ).fetchone()
    assert list(f) == sorted(f, reverse=True)


def test_first_order_cohort_has_one_row_per_person_and_full_followup(con):
    assert (
        scalar(con, "SELECT count(*) - count(DISTINCT customer_unique_id) FROM fct_first_orders")
        == 0
    )
    # 180 days of follow-up must fit inside the usable data (ends 2018-08-31).
    last_first_order = scalar(con, "SELECT max(purchased_at) FROM fct_first_orders")
    assert last_first_order + dt.timedelta(days=180) <= dt.datetime(2018, 8, 31, 23, 59, 59)


def test_first_order_cohort_flags_are_consistent(con):
    assert scalar(con, "SELECT count(*) FROM fct_first_orders WHERE is_late IS NULL") == 0
    bad = """SELECT count(*) FROM fct_first_orders
             WHERE repeat_180_excl_24h AND NOT repeat_180"""
    assert scalar(con, bad) == 0


def test_model_cohort_one_row_per_person_and_no_leaky_outcomes(con):
    n, n_people = con.sql(
        "SELECT count(*), count(DISTINCT customer_unique_id) FROM fct_model_cohort"
    ).fetchone()
    assert n == n_people and n > 40000
    # Full 180-day follow-up from delivery sits inside the usable data (ends 2018-08-31).
    assert con.sql("SELECT max(delivered_at) FROM fct_model_cohort").fetchone()[0] < dt.datetime(
        2018, 3, 1
    )
    # Nobody who ordered again within 24 hours of delivery is in the cohort, and no target
    # row has a next order inside that window (checked against the revenue-order table).
    bad = con.sql(
        """
        SELECT count(*) FROM fct_model_cohort c
        JOIN fct_orders o2 ON o2.customer_unique_id = c.customer_unique_id
         AND o2.is_revenue_order AND o2.purchased_at > c.purchased_at
         AND o2.purchased_at <= c.delivered_at + INTERVAL 1 DAY
        """
    ).fetchone()[0]
    assert bad == 0
    rate = con.sql("SELECT avg(repeat_after_T::int) FROM fct_model_cohort").fetchone()[0]
    assert 0.005 < rate < 0.05


def test_dashboard_numbers_match_the_reports(con):
    from ecomm import dashboard as d

    monthly, kpi = d.monthly_and_kpis(con)
    assert (kpi["people"], kpi["repeat_people"]) == (94990, 2888)  # docs/data_profile.md
    assert len(monthly) == 20 and monthly["month"].iloc[0] == "2017-01"
    assert kpi["volume_share"] > 0.95  # growth is almost all order volume
    deliv, late_share, n_first = d.delivery_tables(con)
    assert deliv["people"].sum() == n_first
    assert 0.07 < late_share < 0.085
    on, short, long_ = deliv["bad_review_rate"].tolist()
    assert on < short < long_
    assert (deliv["repeat_lo"] <= deliv["repeat_rate"]).all()
    assert (deliv["repeat_rate"] <= deliv["repeat_hi"]).all()


def test_dashboard_template_has_one_data_slot():
    from ecomm.dashboard import TEMPLATE

    html = TEMPLATE.read_text(encoding="utf-8")
    assert html.count("__DATA__") == 1
