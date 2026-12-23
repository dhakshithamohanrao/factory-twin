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
	uv run factory-twin bench --final --main-sets 200 --sets 50 --out experiments/results/final --resume runs/resume-final
	uv run factory-twin uncertainty
	uv run factory-twin results

demo:
	uv run factory-twin demo
