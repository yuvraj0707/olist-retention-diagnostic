export PYTHONPATH := src
.PHONY: setup db profile analysis test lint format all
PY ?= python3

setup:
	$(PY) -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

db:        ## Build the DuckDB database from data/raw
	$(PY) -m ecomm.build_db

profile:   ## Regenerate docs/data_profile.md
	$(PY) -m ecomm.profile

analysis:  ## Regenerate docs/analysis_01_funnel_revenue.md
	$(PY) -m ecomm.analysis_revenue

test:
	$(PY) -m pytest

lint:
	ruff check . && ruff format --check .

format:
	ruff check --fix . && ruff format .

all: lint db profile analysis test
