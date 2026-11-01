.PHONY: setup check test lint typecheck build e2e run simulate train
setup:
	uv sync --frozen
	npm --prefix frontend ci
check: lint typecheck test build
lint:
	uv run --frozen ruff check backend simulator adapters scripts tests
	uv run --frozen ruff format --check backend simulator adapters scripts tests
typecheck:
	uv run --frozen mypy
	cd frontend && npm run typecheck
test:
	uv run --frozen pytest -q
build:
	npm --prefix frontend run build
e2e:
	cd frontend && npm run test:e2e
run:
	./scripts/launch.sh
simulate:
	uv run --frozen python -m simulator.evaluation.run --hands 150
train:
	uv run --frozen python -m scripts.train --iterations 10000
