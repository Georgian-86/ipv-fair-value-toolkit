.PHONY: venv demo test app pack clean

VENV=.venv/bin

venv:
	python3 -m venv .venv && $(VENV)/pip install -U pip && $(VENV)/pip install -e ".[dev,app]"

demo:
	$(VENV)/ipv init-db
	$(VENV)/ipv generate --seed 7
	$(VENV)/ipv run --as-of 2026-06-30
	$(VENV)/ipv run --as-of 2026-07-31
	$(VENV)/ipv run --as-of 2026-08-04
	$(VENV)/ipv export-pack --as-of 2026-08-04

test:
	$(VENV)/pytest

app:
	$(VENV)/streamlit run app/dashboard.py

clean:
	rm -rf data/*.db out/*
