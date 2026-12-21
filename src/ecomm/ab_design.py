"""Design of a randomised retention test, with simulation checks. Writes docs/analysis_05_ab_test_design.md.

Everything about the campaign itself is a hypothesis: there is no experiment in this data. Baseline
rates, volumes, order values and the time people take to return come from the real cohort
(sql/04). Costs, margins and plausible lifts are labelled assumptions. Every simulation is
labelled "simulated" and uses seed 42.

Usage: python -m ecomm.ab_design   (requires `python -m ecomm.build_db` first)
"""

import duckdb
import numpy as np
from scipy import stats

from ecomm.analysis_delivery import min_detectable_diff, pct
from ecomm.config import DB_PATH, DOCS_DIR
from ecomm.profile import md_table

SEED = 42
ALPHA = 0.05
N_SIM = 4000
Z_A = float(stats.norm.ppf(1 - ALPHA / 2))


def n_per_arm(p0: float, delta: float, power: float = 0.8, alpha: float = ALPHA) -> int:
    """Sample size per arm for a two-sided two-proportion test (unpooled variance formula)."""
    p1 = p0 + delta
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    pbar = (p0 + p1) / 2
    num = (za * np.sqrt(2 * pbar * (1 - pbar)) + zb * np.sqrt(p0 * (1 - p0) + p1 * (1 - p1))) ** 2
    return int(np.ceil(num / delta**2))


def break_even_uplift(cost_per_contact: float, margin_share: float, order_value: float) -> float:
    """Extra repeat rate (as a fraction) at which the margin on extra orders equals the contact cost."""
    return cost_per_contact / (margin_share * order_value)


def srm_p(n_a: int, n_b: int, expected_share_a: float = 0.5) -> float:
    """Sample-ratio-mismatch check: chi-square p-value for the arm counts."""
    total = n_a + n_b
    exp = [total * expected_share_a, total * (1 - expected_share_a)]
    return float(stats.chisquare([n_a, n_b], exp).pvalue)


def _pvals(x1, x0, n):
    p1, p0 = x1 / n, x0 / n
    pool = (x1 + x0) / (2 * n)
    se = np.sqrt(np.maximum(2 * pool * (1 - pool) / n, 1e-18))
    return 2 * (1 - stats.norm.cdf(np.abs(p1 - p0) / se))


def simulated_power(p0: float, delta: float, n: int, sims: int = N_SIM, seed: int = SEED) -> float:
    rng = np.random.default_rng(seed)
    x0 = rng.binomial(n, p0, sims)
    x1 = rng.binomial(n, p0 + delta, sims)
    return float((_pvals(x1, x0, n) < ALPHA).mean())


def simulated_peeking(
    p0: float, n: int, looks: int, per_look_alpha: float, sims: int = N_SIM, seed: int = SEED
) -> float:
    """Share of null experiments (no true effect) declared significant at any of `looks` looks."""
    rng = np.random.default_rng(seed)
    step = n // looks
    x0 = np.cumsum(rng.binomial(step, p0, (sims, looks)), axis=1)
    x1 = np.cumsum(rng.binomial(step, p0, (sims, looks)), axis=1)
    sizes = step * np.arange(1, looks + 1)
    p = _pvals(x1, x0, sizes[None, :])
    return float((p < per_look_alpha).any(axis=1).mean())


def load():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    base = con.sql(
        """SELECT count(*) n, avg(repeat_after_T::int) rate,
                  avg(next_order_gmv) FILTER (WHERE repeat_after_T) aov,
                  avg((days_to_next <= 60)::int) FILTER (WHERE repeat_after_T) within60,
                  avg((days_to_next <= 90)::int) FILTER (WHERE repeat_after_T) within90
           FROM fct_model_cohort"""
    ).fetchone()
    monthly = con.sql(
        """SELECT strftime(delivered_at, '%Y-%m') m, count(*) n FROM fct_model_cohort
           WHERE delivered_at >= TIMESTAMP '2017-09-01' GROUP BY 1 ORDER BY 1"""
    ).fetchall()
    con.close()
    return base, monthly


def main() -> None:
    (n_cohort, p0, aov, within60, within90), monthly = load()
    per_month = float(np.median([n for _, n in monthly]))
    rel = [0.10, 0.20, 0.30, 0.50]
    deltas = [p0 * r for r in rel]

    # sample sizes
    size_rows = []
    for r, d in zip(rel, deltas):
        n80, n90 = n_per_arm(p0, d, 0.8), n_per_arm(p0, d, 0.9)
        size_rows.append(
            [
                f"+{r:.0%}",
                f"+{d * 100:.2f} pp",
                f"{p0 + d:.2%}",
                f"{n80:,}",
                f"{n90:,}",
                f"{2 * n80 / per_month:.1f}",
            ]
        )

    # economics
    econ_rows = []
    for cost in [0.05, 0.50, 2.00]:
        for margin in [0.10, 0.20, 0.30]:
            be = break_even_uplift(cost, margin, aov)
            n_be = n_per_arm(p0, be) if be < 0.5 * p0 + p0 else None
            econ_rows.append(
                [
                    f"BRL {cost:.2f}",
                    f"{margin:.0%}",
                    f"+{be * 100:.2f} pp",
                    f"{be / p0:+.0%}",
                    f"{n_be:,}" if n_be else "n/a",
                ]
            )

    # simulations
    d_mid = p0 * 0.30
    n_mid = n_per_arm(p0, d_mid)
    sim_pow = simulated_power(p0, d_mid, n_mid)
    sim_aa = simulated_power(p0, 0.0, n_mid, seed=SEED + 1)
    sim_peek_naive = simulated_peeking(p0, n_mid, 5, 0.05)
    sim_peek_bonf = simulated_peeking(p0, n_mid, 5, 0.05 / 5)
    srm_ok, srm_bad = srm_p(10_000, 10_040), srm_p(10_000, 10_400)

    be_mid = break_even_uplift(0.5, 0.2, aov)
    be_cheap = [break_even_uplift(0.05, m, aov) for m in (0.30, 0.20, 0.10)]
    be_dear = break_even_uplift(0.5, 0.3, aov)
    n_30 = n_per_arm(p0, p0 * 0.30)
    months_enrol = 2 * n_30 / per_month
    out = ["# Analysis 05: design of a randomised retention test (generated)", ""]
    out += [
        "## Summary",
        "",
        f"- Baseline from the real cohort: {pct(p0, 2)} of first-time customers buy again within 180 "
        f"days of delivery; a repeat buyer's next order averages BRL {aov:,.0f}; about "
        f"{per_month:,.0f} eligible customers per month in Sep 2017 to Feb 2018.",
        f"- To detect a +30% relative lift ({p0 * 0.3 * 100:+.2f} pp) with 80% power you need "
        f"{n_30:,} people per arm, about {months_enrol:.0f} months of eligible customers, plus 6 "
        "months of follow-up for the 180-day outcome. Smaller lifts need far more.",
        "- The economics decide whether to run it at all (costs and margins are assumptions): a "
        f"BRL 0.50 contact at a 20% margin needs an uplift of {be_mid * 100:.2f} pp, "
        f"{be_mid / p0:.0%} of the entire base rate. Only very cheap contacts can pay.",
        f"- Simulated checks (not real data) confirm the formula: power {sim_pow:.0%} at the planned "
        f"size, false-positive rate {sim_aa:.1%} with no effect, and {sim_peek_naive:.0%} false "
        "positives if the result is checked at five looks with the plain 5% test.",
        "",
        "## 1. Test card (proposal; nothing here has been run)",
        "",
        md_table(
            ["Item", "Plan"],
            [
                [
                    "Hypothesis",
                    "A reminder message after delivery raises repeat purchase within 180 days of delivery.",
                ],
                ["Unit of randomisation", "Person (first-time customer), never the order."],
                [
                    "Eligibility",
                    "First delivered order; no other order within 24 hours of delivery.",
                ],
                ["Arms", "Control: no message. Treatment: one message at delivery + 24 hours."],
                [
                    "Assignment",
                    "50/50 by a fixed hash of the person id; check arm counts for sample-ratio mismatch.",
                ],
                [
                    "Primary metric",
                    "Repeat purchase within 180 days of delivery (same definition as the model).",
                ],
                [
                    "Early read",
                    "Repeat within 60 days, only as a progress signal, never to stop or ship.",
                ],
                [
                    "Guardrails",
                    "Unsubscribe or complaint rate; review score of the next order; refund rate.",
                ],
                [
                    "Analysis",
                    "One pre-set look at full sample; two-sided 5% test; report the uplift with a 95% interval.",
                ],
                [
                    "Decision rule",
                    "Roll out only if the lower end of the uplift interval, times margin times order value, exceeds the cost per contact.",
                ],
            ],
        ),
        "",
        "## 2. Baseline from the real data",
        "",
        f"- Cohort: {n_cohort:,} people. Repeat rate {pct(p0, 2)}. Average gmv of the next order "
        f"BRL {aov:,.0f}.",
        f"- Of the people who do repeat, {pct(within60, 0)} do so within 60 days and "
        f"{pct(within90, 0)} within 90 days. So a 60-day read sees only about {pct(within60, 0)} "
        "of the final outcome: useful for monitoring, too incomplete to decide on.",
        "",
        md_table(["Delivered", "Eligible people"], [[m, f"{n:,}"] for m, n in monthly]),
        "",
        "## 3. How many people are needed",
        "",
        "Two-sided 5% test, equal arms, baseline "
        f"{pct(p0, 2)}. Months of enrolment assume {per_month:,.0f} eligible people a month (the "
        "median above) and both arms drawn from the same flow; add 6 months for the 180-day follow-up.",
        "",
        md_table(
            [
                "Relative lift",
                "Absolute lift",
                "Treatment rate",
                "Per arm, 80% power",
                "Per arm, 90% power",
                "Months to enrol (80%)",
            ],
            size_rows,
        ),
        "",
        f"With 20,000 people per arm the smallest lift detectable at 80% power is "
        f"{min_detectable_diff(p0, 20000, 20000) * 100:.2f} pp "
        f"({min_detectable_diff(p0, 20000, 20000) / p0:+.0%} relative).",
        "",
        "## 4. Does a lift pay for the contact? (assumptions, not data)",
        "",
        "The break-even uplift is cost per contact divided by (margin share x order value). Costs "
        "and margins below are **assumed**: the data holds neither. The order value is the real "
        f"average next-order gmv, BRL {aov:,.0f}.",
        "",
        md_table(
            [
                "Cost per contact",
                "Margin share",
                "Break-even uplift",
                "Relative to base",
                "Per arm to detect it (80%)",
            ],
            econ_rows,
        ),
        "",
        "Read it like this. Suppose a lift of +10% to +30% of the base rate is plausible (an "
        f"assumption: {p0 * 0.1 * 100:.2f} to {p0 * 0.3 * 100:.2f} pp). A BRL 0.05 contact breaks "
        f"even at {be_cheap[0] * 100:.2f} to {be_cheap[2] * 100:.2f} pp depending on margin, "
        f"inside that range. A BRL 0.50 contact breaks even at {be_dear * 100:.2f} pp or more "
        "even at a 30% margin, above the range, and a voucher costs more still.",
        "",
        "## 5. Simulated checks (simulated data, seed 42)",
        "",
        md_table(
            ["Check", "Result", "What it shows"],
            [
                [
                    f"Power at planned size ({n_mid:,} per arm, +30% lift)",
                    f"{sim_pow:.1%}",
                    "Formula's 80% holds in simulation",
                ],
                [
                    "A/A test, no true effect",
                    f"{sim_aa:.1%} significant",
                    "False-positive rate stays near 5%",
                ],
                [
                    "Five looks, plain 5% test each",
                    f"{sim_peek_naive:.1%} significant",
                    "Peeking inflates false positives",
                ],
                [
                    "Five looks, 1% per look (Bonferroni)",
                    f"{sim_peek_bonf:.1%} significant",
                    "Correction brings it back under 5%",
                ],
                ["Arm counts 10,000 vs 10,040", f"SRM p = {srm_ok:.2f}", "Normal imbalance"],
                [
                    "Arm counts 10,000 vs 10,400",
                    f"SRM p = {srm_bad:.4f}",
                    "Flags a broken assignment",
                ],
            ],
        ),
        "",
        f"{N_SIM:,} simulated experiments per row. Simulations assume independent people and "
        "a fixed true rate; the real data would add seasonality and drift.",
        "",
        "## 6. Limits",
        "",
        "- No experiment exists in this data, so the lift, cost and margin are inputs to "
        "decide, not findings.",
        "- The baseline is 2017-2018 Olist behaviour and one slice of customers; a new test "
        "should re-measure it.",
        "- Customers who order again within 24 hours are excluded, as in the model, so results "
        "apply to the quiet majority only.",
        "- Several campaigns or arms multiply the sample need and call for an adjustment for "
        "multiple comparisons.",
        "- The weak repeat-purchase model (analysis 04) is not used to pick who gets contacted. "
        "Targeting the top-scored people would shrink the contacted group but could not be "
        "judged without randomising within it.",
    ]
    (DOCS_DIR / "analysis_05_ab_test_design.md").write_text("\n".join(out), encoding="utf-8")
    print("Wrote docs/analysis_05_ab_test_design.md")


if __name__ == "__main__":
    main()
