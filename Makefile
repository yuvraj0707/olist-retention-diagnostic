export PYTHONPATH := src
.PHONY: setup db profile test lint format all
PY ?= python3

setup:
	$(PY) -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

db:        ## Build the DuckDB database from data/raw
	$(PY) -m ecomm.build_db

profile:   ## Regenerate docs/data_profile.md
	$(PY) -m ecomm.profile

test:
	$(PY) -m pytest

lint:
	ruff check . && ruff format --check .

format:
	ruff check --fix . && ruff format .

all: lint test db profile
