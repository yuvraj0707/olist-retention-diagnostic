# Olist Revenue and Retention Diagnostic

[![ci](https://github.com/yuvraj0707/olist-retention-diagnostic/actions/workflows/ci.yml/badge.svg)](https://github.com/yuvraj0707/olist-retention-diagnostic/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/code-MIT-blue.svg)](LICENSE)

An end-to-end analytics project on the public Olist Brazilian e-commerce data (99,441 orders, 2016-2018): where does a marketplace's revenue come from, does a late delivery cost repeat purchases, what do unhappy customers write about, and is a retention campaign worth testing? The framing (a Head of Growth asking where to put effort) is hypothetical; the data is real.

![Executive dashboard](docs/images/dashboard.png)

## The answer

**Do not fund a repeat-purchase campaign yet, and do not expect faster delivery to buy repeat revenue.** Fix what makes on-time orders go wrong, protect review scores on late orders, and only test a message if it costs almost nothing per customer. The one-page case is in [`docs/recommendation.md`](docs/recommendation.md); the interactive dashboard is [`docs/dashboard.html`](docs/dashboard.html) (open it in a browser; it works offline, in light and dark).

## Key results

| Question | Finding | Report |
|---|---|---|
| Where does growth come from? | Jan-Aug 2018 revenue was BRL 8.59M vs 3.57M a year earlier (+140%). 98% came from more orders; average order value barely moved. | [01](docs/analysis_01_funnel_revenue.md) |
| How many customers return? | Only 3.04% of customers (2,888 of 94,990) ever order twice. | [data profile](docs/data_profile.md) |
| Does late delivery cost repeat purchases? | It wrecks reviews (58.2% bad vs 9.4% on time) but the repeat-purchase gap is -0.38 pp (95% CI -0.73 to +0.05), not detectable; the study could only see gaps of about 0.6 pp or more. | [02](docs/analysis_02_delivery_experience.md) |
| What do unhappy customers write about? | Most commented bad reviews (6,330 of 9,188) come from on-time orders: partial deliveries, wrong items, defects, returns. | [03](docs/analysis_03_review_text.md) |
| Can we predict who returns? | Weak and unstable: ROC AUC 0.51 on validation, 0.57 on test (95% CI 0.54 to 0.61). Not a basis for spend. | [04](docs/analysis_04_repeat_model.md) |
| What would a retention test need? | About 11,300 people per arm for a +30% relative lift; a BRL 0.50 contact cannot break even at plausible lifts (costs and margins are labelled assumptions; nothing was run). | [05](docs/analysis_05_ab_test_design.md) |

## How it was done

- **Process:** a [charter](docs/project_charter.md) written first, data assessed before modelling, an [ADR](docs/decisions/0001-retention-scope-and-secondary-dataset.md) when the 3.04% repeat rate forced a change of plan, and a [postmortem](docs/postmortem.md) that scores the work against the charter, including what is missing.
- **Data layer:** DuckDB over the raw CSVs, with typed staging views and mart tables in SQL ([`sql/`](sql/)). Revenue is reconciled to the raw item totals; the data dictionary is in [`docs/data_dictionary.md`](docs/data_dictionary.md).
- **Statistics:** Wilson and Newcombe intervals, score and permutation tests, a Bonferroni threshold for two primary outcomes, adjusted logistic regression using only pre-treatment variables, power and minimum-detectable-effect checks.
- **Modelling:** time-based train, validation and test splits, a test set scored once, precision-recall metrics for a rare event, bootstrap intervals, features limited to what is known at prediction time.
- **Care with claims:** every generated number is rebuilt by code; reports say what they cannot show; simulations are labelled as simulated.
- **Quality:** unit and data-contract tests, `ruff` for lint and format, GitHub Actions CI, fixed random seeds, and reports that rebuild identically.

## Reproduce it

Needs Python 3.9 or newer (3.11 recommended) and the Olist files, which need a free Kaggle login.

```bash
git clone https://github.com/yuvraj0707/olist-retention-diagnostic.git
cd olist-retention-diagnostic
make setup && source .venv/bin/activate
# put the nine Olist CSV files in data/raw/ (see data/README.md)
make all          # lint, build database, profile, analyses, dashboard, tests
```

`make all` takes a few minutes. After changing a SQL file, run `make db` before `make analysis`. Without the data, `make test` still runs the unit tests; the data tests skip.

## Repository layout

```
sql/                staging and mart SQL (DuckDB)
src/ecomm/          build, profiling, analyses, dashboard builder
tests/              unit tests and data-contract tests
docs/               recommendation, dashboard, analyses, charter, ADR, postmortem
dashboard/data/     aggregate tables behind the dashboard (CSV, for Tableau or other BI tools)
data/               where the raw files go (not committed)
```

## Limitations

- **Observational data, one marketplace, 2017-2018.** Nothing here is an experiment; the delivery comparison is adjusted, not randomised.
- **Retention is thin.** With 3% repeat buyers, cohort curves, RFM and lifetime-value work are out of scope (ADR 0001); they suit a dataset with real repeat buying.
- **Reviews are partial.** Only 40% of orders carry a comment and commenters are unhappier than average. The keyword tagger leaves about a third of bad reviews untagged; its hand check was one reader and 40 reviews per sample.
- **Not covered:** revenue at risk by segment (charter Q4), whether delivery affects who becomes a customer at all, anything after 2018.
- **Economics are assumed.** Contact cost, margin and plausible lift are inputs a business would have to supply.

## Data, license and attribution

The Olist Brazilian E-Commerce Public Dataset is licensed CC BY-NC-SA 4.0 and is not redistributed here; see [`data/README.md`](data/README.md) to download it. The code is MIT licensed ([`LICENSE`](LICENSE)). The small aggregate tables in `dashboard/data/` and the figures in `docs/` are derived from the Olist data and are shared under CC BY-NC-SA 4.0 with attribution to Olist and the dataset's Kaggle page. No review text or row-level data is included.
