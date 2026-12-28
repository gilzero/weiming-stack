# @file: Makefile
# @desc: Check and package Weiming Stack
.PHONY: lock qc package evaluations

lock:
	uv run --locked python -m scripts.checksums --write

qc:
	uv run --locked ruff check --fix scripts tests
	uv run --locked ruff format scripts tests
	uv run --locked mypy
	uv run --locked python -m scripts.checksums
	@for cmd in setup doctor upgrade install projects; do bash -n "$$cmd" || exit 1; done
	./doctor --bundle
	uv run --locked python -m unittest discover -s tests -v
	$(MAKE) evaluations
	@if command -v claude >/dev/null; then claude plugin validate . --strict --profile directory; fi

evaluations:
	bun test --timeout 60000 tests/*.test.js tests/*.test.ts
	uv run --locked python evals/check.py
	@for suite in apple-ar apple-mr visionos-specialist; do \
		uv run --locked python -m unittest discover -s evals/$$suite || exit 1; \
	done

package: qc
	uv run --locked python scripts/bundle.py
	cd dist && shasum -a 256 weiming-stack-*.zip > SHA256SUMS
