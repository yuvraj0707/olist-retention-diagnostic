"""Builds the executive dashboard: docs/dashboard.html (one self-contained file) and aggregate CSVs
in dashboard/data/ (for Tableau Public or any BI tool). Only aggregates are written, never rows.

Every figure is recomputed from the database with the same functions the analyses use, so the
dashboard and the reports cannot drift apart. The sample-size chart is a calculation from stated
assumptions, and is labelled as such on the page.

Usage: python -m ecomm.dashboard   (requires `python -m ecomm.build_db` first)
"""

import json

import duckdb
import numpy as np
import pandas as pd

from ecomm import analysis_repeat_model as rm
from ecomm import analysis_reviews as rv
from ecomm.ab_design import n_per_arm
from ecomm.analysis_delivery import wilson
from ecomm.analysis_revenue import decompose
from ecomm.config import DB_PATH, DOCS_DIR, ROOT

TEMPLATE = ROOT / "src" / "ecomm" / "templates" / "dashboard.html"
EXPORT_DIR = ROOT / "dashboard" / "data"


def monthly_and_kpis(con) -> tuple:
    m = con.sql(
        """SELECT strftime(purchase_month, '%Y-%m') AS month, count(*) AS orders, sum(gmv) AS gmv
           FROM fct_orders
           WHERE is_revenue_order AND n_items > 0
             AND purchase_month BETWEEN DATE '2017-01-01' AND DATE '2018-08-01'
           GROUP BY 1 ORDER BY 1"""
    ).df()
    m["gmv"] = m["gmv"].round(2)  # parallel sums differ in the 15th digit; keep outputs stable
    m["aov"] = (m["gmv"] / m["orders"]).round(2)
    a = m[(m["month"] >= "2017-01") & (m["month"] <= "2017-08")]
    b = m[(m["month"] >= "2018-01") & (m["month"] <= "2018-08")]
    n0, g0, n1, g1 = a["orders"].sum(), a["gmv"].sum(), b["orders"].sum(), b["gmv"].sum()
    d = decompose(n0, g0 / n0, n1, g1 / n1)
    people = con.sql(
        """SELECT count(*), count(*) FILTER (WHERE n >= 2) FROM (
               SELECT customer_unique_id, count(*) AS n FROM fct_orders
               WHERE is_revenue_order GROUP BY 1)"""
    ).fetchone()
    kpi = {
        "gmv_2017": round(float(g0), 2),
        "gmv_2018": round(float(g1), 2),
        "growth": round(float(g1 / g0 - 1), 6),
        "volume_share": round(float(d["volume"] / d["delta"]), 6),
        "aov_2017": round(float(g0 / n0), 2),
        "aov_2018": round(float(g1 / n1), 2),
        "people": int(people[0]),
        "repeat_people": int(people[1]),
    }
    return m, kpi


def delivery_tables(con) -> tuple:
    df = con.sql("SELECT * FROM fct_first_orders ORDER BY order_id").df()
    df["bucket"] = np.select(
        [~df["is_late"], df["days_vs_estimate"] <= 7],
        ["On time", "Late, up to 7 days"],
        default="Late, more than 7 days",
    )
    rows = []
    for name in ["On time", "Late, up to 7 days", "Late, more than 7 days"]:
        g = df[df["bucket"] == name]
        rev = g[g["review_score"].notna()]
        k_bad, n_rev = int((rev["review_score"] <= 2).sum()), len(rev)
        k_rep, n = int(g["repeat_180_excl_24h"].sum()), len(g)
        bl, bh = wilson(k_bad, n_rev)
        rl, rh = wilson(k_rep, n)
        rows.append(
            {
                "bucket": name,
                "people": n,
                "reviewed": n_rev,
                "bad_review_rate": k_bad / n_rev,
                "bad_lo": bl,
                "bad_hi": bh,
                "repeat_rate": k_rep / n,
                "repeat_lo": rl,
                "repeat_hi": rh,
            }
        )
    late_share = float(df["is_late"].mean())
    return pd.DataFrame(rows), late_share, len(df)


def theme_table() -> pd.DataFrame:
    t = rv.prepare_text(rv.load())
    b = t[t["bad"] == 1]
    rows = []
    for name in rv.THEME_PATTERNS:
        has = b["themes"].map(lambda x, n=name: n in x)
        rows.append(
            {
                "theme": name,
                "share_all": float(has.mean()),
                "share_late": float(has[b["late"] == 1].mean()),
                "share_on_time": float(has[b["late"] == 0].mean()),
                "bad_reviews": int(has.sum()),
            }
        )
    out = pd.DataFrame(rows).sort_values("share_all", ascending=False)
    out.attrs["n_late"] = int((b["late"] == 1).sum())
    out.attrs["n_on_time"] = int((b["late"] == 0).sum())
    return out


def model_table() -> tuple:
    df = rm.load()
    tr, va, te = rm.time_split(df)
    _, name, pipe, auc_val = rm.select_model(tr, va)
    y = te["y"].to_numpy()
    p = pipe.predict_proba(te[rm.FEATURES])[:, 1]
    rows = []
    for f in rm.FRACTIONS:
        cap = rm.capture_at(y, p, f)
        lo, hi = rm.boot_ci(y, p, lambda yy, pp, f=f: rm.capture_at(yy, pp, f))
        rows.append(
            {
                "top_share": f,
                "captured": cap,
                "captured_lo": lo,
                "captured_hi": hi,
                "random_pick": f,
            }
        )
    from sklearn.metrics import roc_auc_score

    info = {
        "model": name,
        "auc_val": float(auc_val),
        "auc_test": float(roc_auc_score(y, p)),
        "test_repeaters": int(y.sum()),
    }
    return pd.DataFrame(rows), info


def test_size_table(p0: float) -> pd.DataFrame:
    rows = []
    for rel in [0.10, 0.20, 0.30, 0.50]:
        rows.append(
            {
                "relative_lift": rel,
                "absolute_lift_pp": p0 * rel * 100,
                "per_arm_80pct_power": n_per_arm(p0, p0 * rel),
            }
        )
    return pd.DataFrame(rows)


def main() -> None:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    monthly, kpi = monthly_and_kpis(con)
    deliv, late_share, n_first = delivery_tables(con)
    p0 = float(con.sql("SELECT avg(repeat_after_T::int) FROM fct_model_cohort").fetchone()[0])
    con.close()
    themes = theme_table()
    capture, minfo = model_table()
    sizes = test_size_table(p0)

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    monthly.to_csv(EXPORT_DIR / "monthly_revenue.csv", index=False)
    deliv.to_csv(EXPORT_DIR / "delivery_outcomes.csv", index=False)
    themes.to_csv(EXPORT_DIR / "bad_review_themes.csv", index=False)
    capture.to_csv(EXPORT_DIR / "model_capture.csv", index=False)
    sizes.to_csv(EXPORT_DIR / "test_sample_sizes.csv", index=False)

    late = deliv[deliv["bucket"] != "On time"]
    k_late = int(round((late["bad_review_rate"] * late["reviewed"]).sum()))
    n_late = int(late["reviewed"].sum())
    on = deliv[deliv["bucket"] == "On time"].iloc[0]
    data = {
        "kpi": kpi,
        "late_share": late_share,
        "first_orders": n_first,
        "monthly": monthly.round(2).to_dict("records"),
        "delivery": deliv.to_dict("records"),
        "late_bad_rate": k_late / n_late,
        "on_time_bad_rate": float(on["bad_review_rate"]),
        "themes": themes.to_dict("records"),
        "themes_n": {"late": themes.attrs["n_late"], "on_time": themes.attrs["n_on_time"]},
        "capture": capture.to_dict("records"),
        "model": minfo,
        "base_rate": p0,
        "sizes": sizes.to_dict("records"),
    }
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", json.dumps(data))
    (DOCS_DIR / "dashboard.html").write_text(html, encoding="utf-8")
    print("Wrote docs/dashboard.html and dashboard/data/*.csv")


if __name__ == "__main__":
    main()
