.PHONY: lint test

lint:
	uv run --quiet --locked ruff check .
	uv run --quiet --locked ruff format --check .
	uv run --quiet --locked ty check src

test:
	uv run --quiet --locked pytest -q tests
