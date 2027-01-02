# @file: Makefile
# @desc: Check and package Weiming Stack
.PHONY: lock qc package verify-skills evaluations

lock:
	uv run python -m scripts.checksums --write
	uv lock --offline

qc:
	uv run --locked ruff check --fix scripts tests evals
	uv run --locked ruff format scripts tests evals
	uv run --locked ruff check --target-version py39 skills
	uv run --locked mypy
	uv run --locked python -m scripts.checksums
	@for cmd in setup doctor upgrade install projects; do bash -n "$$cmd" || exit 1; done
	./doctor --bundle
	uv run --locked python -m unittest discover -s tests -v
	$(MAKE) verify-skills
	@if command -v claude >/dev/null; then claude plugin validate . --strict --profile directory; fi

verify-skills:
	bun test --check --timeout 60000 tests/*.test.js tests/*.test.ts
	uv run --locked python evals/check.py
	@for suite in weiming-apple-ar weiming-apple-mr weiming-apple-visionos; do \
		uv run --locked python -m unittest discover -s evals/$$suite || exit 1; \
	done

evaluations: verify-skills

package: qc
	archive=$$(uv run --locked python -m scripts.bundle) && \
		printf '%s\n' "$$archive" && \
		cd "$$(dirname "$$archive")" && \
		shasum -a 256 "$$(basename "$$archive")" > SHA256SUMS
