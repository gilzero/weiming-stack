# @file: Makefile
# @desc: Check and package Weiming Stack
.PHONY: qc package

qc:
	uv run --locked ruff check --fix scripts tests
	uv run --locked ruff format scripts tests
	uv run --locked mypy
	bash -n setup
	bun test tests/mock-wx.test.js
	uv run --locked python -m unittest discover -s tests -v
	@if command -v claude >/dev/null; then claude plugin validate . --strict --profile directory; fi

package: qc
	uv run --locked python scripts/bundle.py
