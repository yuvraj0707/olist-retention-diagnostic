"""What unhappy customers write about. Writes docs/analysis_03_review_text.md.

Design (written before looking at results):
- Unit: a delivered revenue order with a written review, purchased 2017-01 to 2018-08.
  Orders are the unit here (not people); about 3% of people order twice, so independence is
  approximate.
- Bad review = score <= 2 (same definition as analysis 02).
- Part A, description: tag each bad review with transparent keyword themes (Portuguese,
  accent-stripped) and compare late with on-time orders.
- Part B, a text classifier (TF-IDF + logistic regression, the Geron baseline recipe):
  time-based split so that no future text trains a model that is scored on the past.
  Train < 2018-02, validation 2018-02 to 2018-03 (choose C and the threshold), test 2018-04 on
  (scored once).
- The classifier is a measurement and triage tool for review text. It is not a forecast of
  customer satisfaction, because the text is written at the same moment as the score.

Usage: python -m ecomm.analysis_reviews [--spotcheck]  (requires `python -m ecomm.build_db`)
"""

import re
import sys
import unicodedata

import duckdb
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_fscore_support, roc_auc_score
from sklearn.pipeline import make_pipeline

from ecomm.analysis_delivery import compare, fmt_p, pct, pp, wilson
from ecomm.config import DB_PATH, DOCS_DIR, PROCESSED_DIR
from ecomm.profile import md_table

SEED = 42
TRAIN_END = pd.Timestamp("2018-02-01")
VAL_END = pd.Timestamp("2018-04-01")
N_BOOT = 1000
C_GRID = [0.3, 1.0, 3.0, 10.0]

# Keyword themes, matched on lower-case text with accents removed. A review can match several.
THEME_PATTERNS = {
    "Never arrived / not received": (
        r"\bnao (recebi|chegou|recebemos|foi entregue)\b|\bnao veio (o|a|os|as|nada|meu|minha)\b"
        r"|\b(ainda|nunca) (nao )?(recebi|chegou)\b|\bnao (me |nos )?(entregaram|entregou)\b"
    ),
    "Late delivery": (
        r"atras|demor|\bprazo|fora do (prazo|previsto)|entrega (muito )?(lenta|tardia)"
        r"|\bdata (prevista|estimada)"
    ),
    "Wrong item": (
        r"\bdiferente\b|\berrad[oa]|\boutro produto\b|\boutra cor\b|\bgenerico\b|\bfalso\b"
        r"|\bnao (e|era|foi) o (que|produto|item)|\btrocad[oa]"
    ),
    "Missing or partial": (
        r"\bfalt(ou|ando|aram)\b|\bfalta(m)? (um|uma|dois|duas|\d|o|a|as|os|peca|item|parte)\b"
        r"|incomplet|\bparcial|\bmetade\b|\b(so|apenas|somente) (veio|chegou|recebi|mandaram"
        r"|enviaram|foi entregue)\b|\b(veio|chegou|recebi) (so|apenas|somente)\b"
    ),
    "Defective or damaged": (
        r"defeit|quebrad|quebrou|\bnao funciona|danific|avari|rachad|amassad|estragad"
        r"|\bnao liga\b|trincad|\bcom problema"
    ),
    "Poor quality": (
        r"qualidade (ruim|pessima|horrivel|inferior|duvidosa)|baixa qualidade|\bpessim"
        r"|\bnao presta|\bfraco\b|\bdescolou"
    ),
    "Seller or service": (
        r"vendedor|\batendimento|\bcontato|\bresposta|\bresponder|\bsac\b|\bnao respond|\breclam"
    ),
    "Refund or return": r"devol|reembols|estorn|cancel|\btroca\b|dinheiro de volta",
}
_COMPILED = {k: re.compile(v) for k, v in THEME_PATTERNS.items()}
DELIVERY_THEMES = ["Never arrived / not received", "Late delivery"]

# Hand check of the keyword tagger (one reader, so a sanity check, not a measured accuracy).
# A: read while building the dictionary (python -m ecomm.analysis_reviews --spotcheck).
# B: a different random sample read after the last dictionary change (--spotcheck-b).
# "untagged" counts reviews with no tag at all; every untagged review in both samples held a
# complaint a reader could code, except two vague ones in A.
MANUAL_CHECK = {
    "A": {"n_reviews": 40, "n_tags": 34, "n_correct": 28, "n_untagged": 14, "n_untagged_vague": 2},
    "B": {"n_reviews": 40, "n_tags": 38, "n_correct": 35, "n_untagged": 14, "n_untagged_vague": 0},
}


def normalize(text) -> str:
    """Lower-case, strip accents, keep letters and digits only, collapse whitespace."""
    if text is None or (isinstance(text, float) and np.isnan(text)):
        return ""
    s = unicodedata.normalize("NFKD", str(text))
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tag_themes(norm_text: str) -> list:
    return [name for name, rx in _COMPILED.items() if rx.search(norm_text)]


def time_split(df: pd.DataFrame, col: str = "purchased_at"):
    """Train, validation, test by purchase time. No row appears in more than one part."""
    t = df[col]
    return df[t < TRAIN_END], df[(t >= TRAIN_END) & (t < VAL_END)], df[t >= VAL_END]


def load() -> pd.DataFrame:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    df = con.sql(
        """
        WITH r AS (
            SELECT order_id, review_score, review_comment_title AS title,
                   review_comment_message AS msg
            FROM stg_order_reviews
            QUALIFY row_number() OVER (PARTITION BY order_id
                                       ORDER BY review_answered_at DESC, review_id) = 1
        )
        SELECT o.order_id, o.purchased_at, o.is_late, o.delivery_days, r.review_score,
               r.title, r.msg
        FROM fct_orders o JOIN r USING (order_id)
        WHERE o.is_revenue_order AND o.delivered_at IS NOT NULL
          AND o.purchased_at >= TIMESTAMP '2017-01-01' AND o.purchased_at < TIMESTAMP '2018-09-01'
        ORDER BY o.order_id
        """
    ).df()
    con.close()
    df["has_text"] = df["msg"].notna()
    df["bad"] = (df["review_score"] <= 2).astype(int)
    df["late"] = df["is_late"].astype(int)
    return df


def prepare_text(df: pd.DataFrame) -> pd.DataFrame:
    t = df[df["has_text"]].copy()
    t["text"] = (t["title"].fillna("") + " " + t["msg"].fillna("")).map(normalize)
    t = t[t["text"].str.len() > 0].copy()
    t["themes"] = t["text"].map(tag_themes)
    return t


def boot_ap(y: np.ndarray, p: np.ndarray, n: int = N_BOOT, seed: int = SEED):
    rng = np.random.default_rng(seed)
    aps = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        aps.append(average_precision_score(y[idx], p[idx]))
    return float(np.percentile(aps, 2.5)), float(np.percentile(aps, 97.5))


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> float:
    grid = np.linspace(0.05, 0.95, 91)
    f1s = [
        precision_recall_fscore_support(y, p >= g, average="binary", zero_division=0)[2]
        for g in grid
    ]
    return float(grid[int(np.argmax(f1s))])


def prf(y, pred) -> tuple:
    p, r, f, _ = precision_recall_fscore_support(y, pred, average="binary", zero_division=0)
    return float(p), float(r), float(f)


def spotcheck(t: pd.DataFrame, held_out: bool = False) -> None:
    """Sample A (seed 42) was read while building the dictionary. Sample B (seed 43, excluding A)
    was read after the final revision and is the one reported."""
    pool = t[t["bad"] == 1]
    a = pool.sample(40, random_state=SEED)
    bad = pool.drop(a.index).sample(40, random_state=SEED + 1) if held_out else a
    out = bad[["order_id", "late", "text", "themes"]].copy()
    out["themes"] = out["themes"].map(lambda x: "; ".join(x))
    path = PROCESSED_DIR / "review_spotcheck.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    print(f"Wrote {path} (local only; review text is not committed).")


def main() -> None:
    df = load()
    t = prepare_text(df)
    if "--spotcheck" in sys.argv or "--spotcheck-b" in sys.argv:
        spotcheck(t, held_out="--spotcheck-b" in sys.argv)
        return

    body = ["Generated by `python -m ecomm.analysis_reviews`. All intervals are 95%.", ""]

    # 1. Coverage and selection
    n_all = len(df)
    n_text = len(t)
    bad_text = t["bad"].mean()
    nt = df[~df["has_text"]]
    bad_notext = nt["bad"].mean()
    k_t, n_t = int(t["bad"].sum()), len(t)
    lo, hi = wilson(k_t, n_t)
    cmp_sel = compare(k_t, n_t, int(nt["bad"].sum()), len(nt))
    body += [
        "## 1. Who writes a comment",
        "",
        f"- {n_all:,} delivered revenue orders have a review score. {n_text:,} "
        f"({n_text / n_all:.1%}) also have a written comment.",
        f"- Bad reviews (score 1-2): {pct(bad_text, 1)} of commented orders "
        f"({pct(lo, 1)} to {pct(hi, 1)}) against {pct(bad_notext, 1)} of orders with a score only. "
        f"Difference {pp(cmp_sel['diff'])} ({pp(cmp_sel['lo'])} to {pp(cmp_sel['hi'])}).",
        "- So the text sample over-represents unhappy customers. Theme shares below describe "
        "people who chose to write, not all customers.",
        "",
    ]

    # 2. Themes among bad reviews
    b = t[t["bad"] == 1].copy()
    for name in THEME_PATTERNS:
        b[name] = b["themes"].map(lambda x, n=name: n in x)
    b["any_theme"] = b["themes"].map(len) > 0
    b["delivery_theme"] = b["themes"].map(lambda x: any(d in x for d in DELIVERY_THEMES))
    bl, bo = b[b["late"] == 1], b[b["late"] == 0]
    rows = []
    for name in list(THEME_PATTERNS) + ["delivery_theme", "any_theme"]:
        label = {
            "delivery_theme": "**Any delivery theme (never arrived or late)**",
            "any_theme": "**Any theme matched**",
        }.get(name, name)
        k = int(b[name].sum())
        lo_, hi_ = wilson(k, len(b))
        c = compare(int(bl[name].sum()), len(bl), int(bo[name].sum()), len(bo))
        rows.append(
            [
                label,
                f"{k:,}",
                f"{pct(k / len(b), 1)} ({pct(lo_, 1)} to {pct(hi_, 1)})",
                pct(bl[name].mean(), 1),
                pct(bo[name].mean(), 1),
                f"{pp(c['diff'])} ({pp(c['lo'])} to {pp(c['hi'])})",
            ]
        )
    body += [
        f"## 2. What bad reviews say ({len(b):,} commented orders with score 1-2)",
        "",
        f"{len(bl):,} of them were delivered late and {len(bo):,} on time. "
        "A review can match several themes.",
        "",
        md_table(
            [
                "Theme",
                "Reviews",
                "Share of bad (CI)",
                "Late orders",
                "On-time orders",
                "Late minus on-time",
            ],
            rows,
        ),
        "",
    ]
    unm = 1 - b["any_theme"].mean()
    mism = int(bo["delivery_theme"].sum())
    body += [
        f"- {pct(unm, 1)} of bad reviews match none of the themes. The dictionary is a floor on "
        "what people complain about, not a full coding.",
        f"- Late orders are {pct(len(bl) / len(b), 1)} of bad commented orders. On-time orders "
        f"supply most of the bad reviews ({len(bo):,}).",
        f"- {mism:,} on-time bad reviews still mention a delivery theme "
        f"({pct(mism / len(bo), 1)} of on-time bad reviews). That is consistent with partial "
        "deliveries, multi-seller orders or a customer expecting a faster date than the "
        "estimate; we cannot tell which from this data.",
        "",
    ]

    # 3. Classifier
    tr, va, te = time_split(t)
    body += [
        "## 3. Text classifier for bad reviews (explainable baseline)",
        "",
        "TF-IDF (1-2 word grams, minimum 5 reviews per term, sublinear tf) into logistic "
        "regression with balanced class weights. The vectorizer is fitted on the training part "
        "only. Split by purchase date so that the model never sees text newer than what it is "
        "scored on:",
        "",
        md_table(
            ["Part", "Purchased", "Reviews", "Bad share", "Late share"],
            [
                [
                    "Train",
                    "2017-01 to 2018-01",
                    f"{len(tr):,}",
                    pct(tr["bad"].mean(), 1),
                    pct(tr["late"].mean(), 1),
                ],
                [
                    "Validation",
                    "2018-02 to 2018-03",
                    f"{len(va):,}",
                    pct(va["bad"].mean(), 1),
                    pct(va["late"].mean(), 1),
                ],
                [
                    "Test (scored once)",
                    "2018-04 to 2018-08",
                    f"{len(te):,}",
                    pct(te["bad"].mean(), 1),
                    pct(te["late"].mean(), 1),
                ],
            ],
        ),
        "",
        "The validation months are unusual: more late deliveries and more bad reviews than the "
        "months either side. Choosing C and the threshold there is a stress test, and the test "
        "part comes from calmer months.",
        "",
    ]
    results = []
    best = None
    for c_ in C_GRID:
        pipe = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2), min_df=5, sublinear_tf=True),
            LogisticRegression(C=c_, class_weight="balanced", max_iter=1000, solver="liblinear"),
        )
        pipe.fit(tr["text"], tr["bad"])
        ap = average_precision_score(va["bad"], pipe.predict_proba(va["text"])[:, 1])
        results.append([c_, f"{ap:.3f}"])
        if best is None or ap > best[0]:
            best = (ap, c_, pipe)
    _, c_best, pipe = best
    thr = best_f1_threshold(va["bad"].to_numpy(), pipe.predict_proba(va["text"])[:, 1])
    body += [
        "Regularization strength C was chosen on the validation part by average precision "
        "(area under the precision-recall curve):",
        "",
        md_table(["C", "Validation average precision"], results),
        "",
        f"Chosen C = {c_best}. The decision threshold ({thr:.2f}) maximizes F1 on the "
        "validation part. The test part was used once, below.",
        "",
    ]
    y_te = te["bad"].to_numpy()
    p_te = pipe.predict_proba(te["text"])[:, 1]
    ap_te = average_precision_score(y_te, p_te)
    ap_lo, ap_hi = boot_ap(y_te, p_te)
    auc_te = roc_auc_score(y_te, p_te)
    pm, rm, fm = prf(y_te, p_te >= thr)
    pd_, rd, fd = prf(y_te, te["themes"].map(len).to_numpy() > 0)
    pl, rl, fl = prf(y_te, te["late"].to_numpy() == 1)
    prev = float(y_te.mean())
    body += [
        "### Test results",
        "",
        md_table(
            ["Method", "Precision", "Recall", "F1", "Average precision"],
            [
                [
                    "Always predict bad",
                    pct(prev, 1),
                    "100.0%",
                    f"{2 * prev / (1 + prev):.3f}",
                    f"{prev:.3f}",
                ],
                ["Late delivery flag only", pct(pl, 1), pct(rl, 1), f"{fl:.3f}", "n/a"],
                ["Keyword themes (any match)", pct(pd_, 1), pct(rd, 1), f"{fd:.3f}", "n/a"],
                [
                    "TF-IDF + logistic regression",
                    pct(pm, 1),
                    pct(rm, 1),
                    f"{fm:.3f}",
                    f"{ap_te:.3f} ({ap_lo:.3f} to {ap_hi:.3f})",
                ],
            ],
        ),
        "",
        f"- ROC AUC of the text model on test: {auc_te:.3f}. The average-precision interval is a "
        f"{N_BOOT:,}-resample bootstrap of the test reviews (seed {SEED}).",
        "- The 'always predict bad' row is the no-skill reference for average precision "
        "(the bad share).",
        "",
    ]
    vec = pipe.named_steps["tfidfvectorizer"]
    coef = pipe.named_steps["logisticregression"].coef_[0]
    terms = np.array(vec.get_feature_names_out())
    order = np.argsort(coef)
    pos = terms[order[::-1][:15]]
    neg = terms[order[:15]]
    body += [
        "### Most informative terms (accent-stripped Portuguese)",
        "",
        f"- Push towards **bad**: {', '.join(pos)}",
        f"- Push towards **not bad**: {', '.join(neg)}",
        "",
    ]

    # 4. Manual check
    a_, b_ = MANUAL_CHECK["A"], MANUAL_CHECK["B"]
    body += [
        "## 4. Hand check of the keyword tagger",
        "",
        md_table(
            [
                "Sample (bad reviews)",
                "Tags",
                "Tags that fit what was written",
                "Reviews with no tag",
            ],
            [
                [
                    "A: 40, read while building the dictionary",
                    a_["n_tags"],
                    f"{a_['n_correct']} ({pct(a_['n_correct'] / a_['n_tags'], 0)})",
                    f"{a_['n_untagged']} of {a_['n_reviews']}",
                ],
                [
                    "B: 40 different ones, read after the last change",
                    b_["n_tags"],
                    f"{b_['n_correct']} ({pct(b_['n_correct'] / b_['n_tags'], 0)})",
                    f"{b_['n_untagged']} of {b_['n_reviews']}",
                ],
            ],
        ),
        "",
        'Sample A led to four fixes ("falta de ..." is not a missing part, "reclamacao" is a '
        'complaint not a refund, "nao veio funcionando" is not non-delivery, and partial-delivery '
        "wording was widened). Sample B is the cleaner estimate. Precision of the tags is "
        "reasonable; recall is the weakness: almost every untagged review still held a codable "
        "complaint, most often a partial delivery worded in a way the patterns miss, or waiting "
        'with no explicit "not received". One reader, 40 reviews each: a sanity check, not a '
        "measured accuracy. Review text is not committed with the repository.",
        "",
    ]

    body += [
        "## 5. Limits",
        "",
        "- Commented orders are not all orders (section 1). Theme shares do not describe silent "
        "customers.",
        "- Keyword tags are crude: negation and sarcasm are not handled, and missed themes are "
        "likely. The classifier picks up wording the dictionary does not.",
        "- The classifier reads text written together with the score, so it labels reviews; it "
        "does not predict who will be unhappy before they write. Use it to sort and count free "
        "text, for example to route complaint types to the right team.",
        "- Orders, not people, are the unit, and the review can be written weeks after delivery.",
        f"- Late-versus-on-time theme differences use a Newcombe interval and a score test; "
        f"p-values are not adjusted across the {len(THEME_PATTERNS) + 2} rows, so read the "
        "intervals rather than single p-values.",
    ]

    d_theme = compare(
        int(bl["delivery_theme"].sum()), len(bl), int(bo["delivery_theme"].sum()), len(bo)
    )
    top_theme = max(THEME_PATTERNS, key=lambda n: b[n].mean())
    summary = [
        "## Summary",
        "",
        f"- Only {n_text / n_all:.0%} of reviewed orders carry a comment, and those people are "
        f"unhappier than average ({pct(bad_text, 1)} bad against {pct(bad_notext, 1)}).",
        f"- Delivery themes appear in {pct(bl['delivery_theme'].mean(), 0)} of late-order bad "
        f"reviews and {pct(bo['delivery_theme'].mean(), 0)} of on-time ones "
        f"(difference {pp(d_theme['diff'])}, {pp(d_theme['lo'])} to {pp(d_theme['hi'])}, "
        f"p {fmt_p(d_theme['p'])}).",
        f"- Most bad commented reviews come from on-time orders ({len(bo):,} of {len(b):,}). "
        f'The most common keyword theme overall is "{top_theme}" '
        f"({pct(b[top_theme].mean(), 0)}); {pct(unm, 0)} match no theme.",
        f"- A TF-IDF logistic baseline scores average precision {ap_te:.2f} on later months "
        f"({ap_lo:.2f} to {ap_hi:.2f}) against {prev:.2f} for no skill. It reads text written "
        "with the score, so it is a labelling tool, not an early-warning model.",
        "",
    ]
    out = ["# Analysis 03: what unhappy customers write about (generated)", ""] + summary + body
    (DOCS_DIR / "analysis_03_review_text.md").write_text("\n".join(out), encoding="utf-8")
    print("Wrote docs/analysis_03_review_text.md")


if __name__ == "__main__":
    main()
