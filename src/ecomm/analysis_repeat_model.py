"""Who comes back? A rare-event repeat-purchase model. Writes docs/analysis_04_repeat_model.md.

Design (written before looking at results):
- Unit: a person's first delivered revenue order (sql/04). Prediction time T is 24 hours after
  delivery. Only facts known by T are features. The review score is excluded because it is
  often posted after T, so using it could leak the future.
- Target: another revenue order placed after T and within 180 days of delivery (about 1.7%).
- Split by delivery date: train < 2017-09, validation 2017-09 to 2017-11, test 2017-12 to 2018-02.
  The test part is scored once.
- Models: logistic regression and a shallow gradient-boosted tree model (Geron's baseline then
  ensemble recipe). Hyperparameters chosen on validation by average precision.
- Metrics for a rare event: average precision against the base rate, ROC AUC, and capture of
  repeat buyers in the top 10/20/30% of scores. Accuracy is not used.
- The score ranks who is likely to return. It does not say who would return *because* we
  contacted them; that needs an experiment.

Usage: python -m ecomm.analysis_repeat_model   (requires `python -m ecomm.build_db` first)
"""

import duckdb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ecomm.analysis_delivery import pct
from ecomm.config import DB_PATH, DOCS_DIR
from ecomm.profile import md_table

SEED = 42
TRAIN_END = pd.Timestamp("2017-09-01")
VAL_END = pd.Timestamp("2017-12-01")
N_BOOT = 1000
CAT_COLS = ["customer_state", "category", "main_payment_type"]
NUM_COLS = [
    "log_gmv",
    "freight_share",
    "n_items",
    "delivery_days",
    "days_vs_estimate",
    "is_late",
    "max_installments",
]
FEATURES = CAT_COLS + NUM_COLS
FRACTIONS = [0.10, 0.20, 0.30]


def time_split(df: pd.DataFrame, col: str = "delivered_at"):
    t = df[col]
    return df[t < TRAIN_END], df[(t >= TRAIN_END) & (t < VAL_END)], df[t >= VAL_END]


def capture_at(y: np.ndarray, p: np.ndarray, frac: float) -> float:
    """Share of all positives found in the top `frac` of scores (ties broken by position)."""
    k = max(1, int(round(frac * len(y))))
    top = np.argsort(-p, kind="stable")[:k]
    return float(y[top].sum() / max(1, y.sum()))


def lift_at(y: np.ndarray, p: np.ndarray, frac: float) -> float:
    return capture_at(y, p, frac) / frac


def load() -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    df = con.sql("SELECT * FROM fct_model_cohort ORDER BY order_id").df()
    con.close()
    df["y"] = df["repeat_after_T"].astype(int)
    df["is_late"] = df["is_late"].astype(int)
    df["log_gmv"] = np.log(df["gmv"].clip(lower=1))
    df["freight_share"] = df["freight_share"].clip(0, 1).fillna(0)
    df["n_items"] = df["n_items"].clip(upper=4)
    df["delivery_days"] = df["delivery_days"].clip(0, 60)
    df["days_vs_estimate"] = df["days_vs_estimate"].clip(-30, 30)
    df["max_installments"] = df["max_installments"].clip(1, 12)
    top_cats = df["category"].value_counts().head(25).index
    df["category"] = np.where(df["category"].isin(top_cats), df["category"], "other")
    return df


def make_pipe(model) -> Pipeline:
    pre = ColumnTransformer(
        [
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", min_frequency=50, sparse_output=False),
                CAT_COLS,
            ),
            ("num", StandardScaler(), NUM_COLS),
        ]
    )
    return Pipeline([("pre", pre), ("model", model)])


def candidates() -> list:
    out = []
    for c in [0.01, 0.1, 1.0]:
        out.append((f"Logistic regression, C={c}", LogisticRegression(C=c, max_iter=2000)))
    for lr, it in [(0.03, 150), (0.1, 150), (0.05, 300)]:
        out.append(
            (
                f"Gradient boosting, depth 3, lr={lr}, {it} trees",
                HistGradientBoostingClassifier(
                    max_depth=3,
                    learning_rate=lr,
                    max_iter=it,
                    min_samples_leaf=100,
                    l2_regularization=1.0,
                    random_state=SEED,
                ),
            )
        )
    return out


def boot_ci(y: np.ndarray, p: np.ndarray, fn, n: int = N_BOOT, seed: int = SEED):
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        vals.append(fn(y[idx], p[idx]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def select_model(tr: pd.DataFrame, va: pd.DataFrame):
    """Fit every candidate on train, pick the best by validation average precision."""
    rows, fitted = [], []
    for name, model in candidates():
        pipe = make_pipe(model)
        pipe.fit(tr[FEATURES], tr["y"])
        pv = pipe.predict_proba(va[FEATURES])[:, 1]
        ap = average_precision_score(va["y"], pv)
        auc = roc_auc_score(va["y"], pv)
        cap = capture_at(va["y"].to_numpy(), pv, 0.2)
        rows.append([name, f"{ap:.4f}", f"{auc:.3f}", pct(cap, 1)])
        fitted.append((ap, name, pipe, auc))
    _, name_best, pipe, auc_val = max(fitted, key=lambda t: t[0])
    return rows, name_best, pipe, auc_val


def main() -> None:
    df = load()
    tr, va, te = time_split(df)
    have_review = float((df["review_by_T"] != "none").mean())
    body = ["Generated by `python -m ecomm.analysis_repeat_model`. All intervals are 95%.", ""]
    body += [
        "## 1. Question, cohort and target",
        "",
        "Can we rank first-time customers by their chance of buying again, using only what is "
        "known 24 hours after their first order arrives?",
        "",
        f"- {len(df):,} people, one row each: their first delivered revenue order, delivered "
        "2017-01 to 2018-02. People who had already ordered again within 24 hours of delivery "
        "are left out.",
        f"- Target: another revenue order after that point and within 180 days of delivery. "
        f"{int(df['y'].sum()):,} people ({pct(df['y'].mean(), 2)}) do.",
        "- Features: state, product category, payment type, installments, order value, basket "
        "size, freight share, delivery days, days against the estimate, late flag. Not used: the "
        f"review score (only {pct(have_review, 1)} of these people had answered the survey within "
        "24 hours of delivery, so a score feature would be missing for almost everyone) and "
        "anything after delivery.",
        "",
        md_table(
            ["Part", "Delivered", "People", "Repeat buyers", "Rate"],
            [
                [n, d, f"{len(x):,}", f"{int(x['y'].sum()):,}", pct(x["y"].mean(), 2)]
                for n, d, x in [
                    ("Train", "2017-01 to 2017-08", tr),
                    ("Validation", "2017-09 to 2017-11", va),
                    ("Test (scored once)", "2017-12 to 2018-02", te),
                ]
            ],
        ),
        "",
        "With a few hundred repeat buyers per part, every metric below carries wide intervals.",
        "",
    ]

    # 2. Model selection on validation
    rows, name_best, pipe, auc_val = select_model(tr, va)
    prev_va = va["y"].mean()
    body += [
        "## 2. Choosing a model on the validation months",
        "",
        f"No-skill average precision equals the repeat rate ({prev_va:.4f}).",
        "",
        md_table(["Model", "Average precision", "ROC AUC", "Repeaters in top 20%"], rows),
        "",
        f"Chosen on validation average precision: **{name_best}**. The test part was untouched "
        "until now.",
        "",
    ]

    # 3. Test
    y = te["y"].to_numpy()
    p = pipe.predict_proba(te[FEATURES])[:, 1]
    ap = average_precision_score(y, p)
    ap_lo, ap_hi = boot_ci(y, p, average_precision_score)
    auc = roc_auc_score(y, p)
    auc_lo, auc_hi = boot_ci(y, p, roc_auc_score)
    prev = float(y.mean())
    body += [
        "## 3. Test results (scored once)",
        "",
        md_table(
            ["Metric", "Model", "95% bootstrap CI", "No skill"],
            [
                ["Average precision", f"{ap:.4f}", f"{ap_lo:.4f} to {ap_hi:.4f}", f"{prev:.4f}"],
                ["ROC AUC", f"{auc:.3f}", f"{auc_lo:.3f} to {auc_hi:.3f}", "0.500"],
            ],
        ),
        "",
        f"Bootstrap: {N_BOOT:,} resamples of the test people, seed {SEED}.",
        "",
    ]
    trows = []
    for f in FRACTIONS:
        cap = capture_at(y, p, f)
        lo, hi = boot_ci(y, p, lambda yy, pp_, f=f: capture_at(yy, pp_, f))
        k = int(round(f * len(y)))
        trows.append(
            [
                pct(f, 0),
                f"{k:,}",
                f"{int(round(cap * y.sum())):,} of {int(y.sum()):,}",
                f"{pct(cap, 1)} ({pct(lo, 1)} to {pct(hi, 1)})",
                f"{cap / f:.2f}x",
            ]
        )
    body += [
        "### What targeting would capture",
        "",
        "If the highest-scored people were chosen, how many of the eventual repeat buyers fall "
        "inside? A random pick of the same size would capture the same percentage as its size.",
        "",
        md_table(
            ["Top share of people", "People", "Repeat buyers inside", "Captured (CI)", "Lift"],
            trows,
        ),
        "",
    ]
    dec = pd.DataFrame({"y": y, "p": p})
    dec["decile"] = pd.qcut(dec["p"].rank(method="first"), 10, labels=False) + 1
    g = dec.groupby("decile").agg(
        people=("y", "size"), predicted=("p", "mean"), observed=("y", "mean")
    )
    body += [
        "### Calibration on test (deciles of predicted risk, 10 = highest)",
        "",
        md_table(
            ["Decile", "People", "Mean predicted", "Observed rate"],
            [
                [int(i), int(r.people), pct(r.predicted, 2), pct(r.observed, 2)]
                for i, r in g.iterrows()
            ],
        ),
        "",
    ]

    # 4. Drivers (validation, so the test part stays untouched)
    imp = permutation_importance(
        pipe,
        va[FEATURES],
        va["y"],
        scoring="average_precision",
        n_repeats=10,
        random_state=SEED,
    )
    order = np.argsort(-imp.importances_mean)
    body += [
        "## 4. What the model uses",
        "",
        "Permutation importance on the validation months: how much average precision falls when "
        "one feature is shuffled. Values near zero mean the feature adds little.",
        "",
        md_table(
            ["Feature", "Drop in average precision", "Spread (std over 10 shuffles)"],
            [
                [FEATURES[i], f"{imp.importances_mean[i]:.4f}", f"{imp.importances_std[i]:.4f}"]
                for i in order
            ],
        ),
        "",
    ]

    # 5. Value of what is captured
    avg_next = float(df.loc[df["y"] == 1, "next_order_gmv"].mean())
    top10_k = int(round(0.1 * len(y)))
    cap10 = capture_at(y, p, 0.10)
    body += [
        "## 5. What this means and what it does not",
        "",
        f"- Average gmv of a repeat buyer's next order: BRL {avg_next:,.0f}. Contacting the top "
        f"10% ({top10_k:,} people in the test months) would reach {pct(cap10, 0)} of the eventual "
        f"repeat buyers, against 10% for a random pick.",
        "- This is **propensity**, not **uplift**. Many of those people would return without a "
        "message. The money a campaign adds depends on how many extra people return because of "
        "it, which only a randomised test can measure. The next step in the plan is the design "
        "of that test.",
        "- A campaign is worth running only if (extra repeat rate among those contacted) x "
        "(margin on a second order) exceeds the cost of a contact. The data has no margin or "
        "cost; both are inputs the business must supply.",
        "- What could add signal, and was not available here: browsing and email behaviour, "
        "price and promotion history, review sentiment (reviews arrive too late for a 24-hour "
        "score), and the customer's own history on a longer clock.",
        "- About 275 repeat buyers sit in the test months, so a gap of a few points in a "
        "metric is within noise. Compare the intervals, not the point estimates.",
        "- Features come from one marketplace in 2017-2018. Seasonal events (Black Friday) fall "
        "inside the validation and test periods, so month-level effects are not modelled.",
        "- The cohort starts from the people's first order; the model says nothing about "
        "customers who have already bought twice.",
    ]

    summary = [
        "## Summary",
        "",
        f"- {pct(df['y'].mean(), 1)} of {len(df):,} first-time customers buy again within 180 "
        "days of delivery (after a 24-hour quiet period).",
        f"- Best model on validation: {name_best}, but even it was close to no skill there "
        f"(ROC AUC {auc_val:.2f}). On the untouched test months it scores average precision "
        f"{ap:.3f} ({ap_lo:.3f} to {ap_hi:.3f}) against {prev:.3f} for no skill, and ROC AUC "
        f"{auc:.2f} ({auc_lo:.2f} to {auc_hi:.2f}).",
        "- Verdict: a weak, unstable signal. The two periods disagree, so do not build spend on "
        "this score. Order, delivery and payment facts alone barely separate who returns.",
        f"- The top 10% by score contains {pct(cap10, 0)} of later repeat buyers "
        f"({cap10 / 0.1:.1f}x lift).",
        "- It ranks propensity to return, not the effect of contacting someone. A randomised test "
        "is needed before any spend decision.",
        "",
    ]
    out = ["# Analysis 04: who comes back? Repeat-purchase model (generated)", ""] + summary + body
    (DOCS_DIR / "analysis_04_repeat_model.md").write_text("\n".join(out), encoding="utf-8")
    print("Wrote docs/analysis_04_repeat_model.md")


if __name__ == "__main__":
    main()
