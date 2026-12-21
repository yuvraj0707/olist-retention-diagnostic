export PYTHONPATH := src
.PHONY: setup db profile analysis dashboard test lint format all
PY ?= python3

setup:
	$(PY) -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

db:        ## Build the DuckDB database from data/raw
	$(PY) -m ecomm.build_db

profile:   ## Regenerate docs/data_profile.md
	$(PY) -m ecomm.profile

analysis:  ## Regenerate docs/analysis_0*.md
	$(PY) -m ecomm.analysis_revenue
	$(PY) -m ecomm.analysis_delivery
	$(PY) -m ecomm.analysis_reviews
	$(PY) -m ecomm.analysis_repeat_model
	$(PY) -m ecomm.ab_design

dashboard:  ## Rebuild docs/dashboard.html and dashboard/data/*.csv
	$(PY) -m ecomm.dashboard

test:
	$(PY) -m pytest

lint:
	ruff check . && ruff format --check .

format:
	ruff check --fix . && ruff format .

all: lint db profile analysis dashboard test
