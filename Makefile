# One command for everything that must pass before a merge:  make check
# Tools come from .venv when it exists, otherwise from PATH (as in CI).
# Tests need Postgres:  docker compose up -d   (see README.md)

BIN := $(if $(wildcard .venv/bin),.venv/bin/,)

.PHONY: fmt lint types security test mutate check

fmt:  ## rewrite files into the project style
	$(BIN)black src tests
	$(BIN)isort src tests

lint:  ## style and bug checks, without changing files
	$(BIN)black --check src tests
	$(BIN)isort --check src tests
	$(BIN)ruff check src tests

types:
	$(BIN)mypy

security:  ## code, dependencies and leaked secrets
	$(BIN)bandit -q -r src
	# One known exception: GHSA-rr9w-vmjp-9cg9 (Pillow ImageMath divide on a crafted TIFF). Pillow has no fixed
	# release yet, we never call ImageMath and we refuse TIFF; tests/test_known_vulnerabilities.py guards that.
	# Remove this ignore as soon as a fixed Pillow is out (Dependabot will propose it).
	$(BIN)pip-audit -r requirements.txt --ignore-vuln GHSA-rr9w-vmjp-9cg9
	gitleaks git --no-banner --redact

test:
	$(BIN)pytest --cov

mutate:  ## slow: run before merging bigger changes, not on every commit
	$(BIN)mutmut run

check: lint types security test  ## everything except mutate
