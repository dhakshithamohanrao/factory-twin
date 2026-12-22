.PHONY: setup check test bench demo

setup:
	uv sync

check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy

test:
	uv run pytest

bench:
	uv run factory-twin bench

demo:
	uv run factory-twin demo
