.PHONY: install dev build test lint format clean run

PYTHON ?= python3
VENV ?= .venv
PIP := $(VENV)/bin/pip
PY := $(VENV)/bin/python

install:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev,llamacpp]"
	cd web && npm install && npm run build

dev:
	cd web && npm run dev &
	$(VENV)/bin/vates serve --reload

build:
	cd web && npm install && npm run build
	$(PY) -m build

test:
	$(VENV)/bin/pytest -v

lint:
	$(VENV)/bin/ruff check vates tests
	cd web && npm run lint

format:
	$(VENV)/bin/ruff format vates tests
	$(VENV)/bin/ruff check --fix vates tests

run:
	$(VENV)/bin/vates serve

clean:
	rm -rf build dist *.egg-info .pytest_cache .ruff_cache web/dist
