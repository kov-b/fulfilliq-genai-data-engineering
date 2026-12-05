PYTHON ?= python3
SEED ?= 20261204
SCENARIO ?= grounded_oee_question
VENV ?= .venv
export PYTHONPATH := src:$(PYTHONPATH)

ifeq ($(wildcard $(VENV)/bin/activate),)
  ACTIVATE :=
  PY := $(PYTHON)
else
  ACTIVATE := . $(VENV)/bin/activate &&
  PY := $(PYTHON)
endif

.PHONY: setup test lint typecheck generate-synthetic-data demo-offline eval-offline report-latest clean

setup:
	@if $(PYTHON) -m venv $(VENV) 2>/dev/null; then \
	  . $(VENV)/bin/activate && pip install -U pip && pip install -e ".[dev]"; \
	else \
	  echo "venv unavailable; installing with pip --user"; \
	  $(PYTHON) -m pip install -U pip; \
	  $(PYTHON) -m pip install --user -e ".[dev]"; \
	fi

test:
	$(ACTIVATE) $(PY) -m pytest

lint:
	$(ACTIVATE) $(PY) -m ruff check src tests scripts

typecheck:
	$(ACTIVATE) $(PY) -m mypy src

generate-synthetic-data:
	$(ACTIVATE) $(PY) -m fulfilliq.ingestion.cli --seed $(SEED) --out-dir data

demo-offline:
	$(ACTIVATE) $(PY) -m fulfilliq.demo --scenario $(SCENARIO) --seed $(SEED)

eval-offline:
	$(ACTIVATE) $(PY) -m fulfilliq.eval_runner --mode offline --seed $(SEED)

report-latest:
	$(ACTIVATE) $(PY) -m fulfilliq.report_latest

clean:
	rm -rf data/raw data/curated data/marts .pytest_cache .ruff_cache .mypy_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
