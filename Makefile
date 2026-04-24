.PHONY: venv run test perf clean

PYTHON := python3
VENV   := .venv
PIP    := $(VENV)/bin/pip
PY     := $(VENV)/bin/python

venv:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"

run: venv
	$(PY) simant.py

run-seed: venv
	$(PY) simant.py --seed 42

test: venv
	$(PY) -m pytest tests/qa.py -v --tb=short

test-only: venv
	$(PY) -m pytest tests/qa.py -v --tb=short -k "$(PAT)"

perf: venv
	$(PY) tests/perf.py

clean:
	rm -rf $(VENV) __pycache__ anthill_tui/__pycache__ \
	       anthill_tui.egg-info tests/__pycache__ tests/out/*.svg
