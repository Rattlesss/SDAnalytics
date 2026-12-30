# One command for everything that must pass before a merge:  make check
# Tools come from .venv when it exists, otherwise from PATH (as in CI).
# Tests need Postgres:  docker compose up -d   (see README.md)

BIN := $(if $(wildcard .venv/bin),.venv/bin/,)

.PHONY: fmt lint types security test mutate check changelog lock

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
	# One documented exception (GHSA-rr9w-vmjp-9cg9, Pillow): no fixed release exists and the affected code path is
	# never used; tests/test_known_vulnerabilities.py guards that. Remove it once a fixed Pillow is out.
	$(BIN)pip-audit -r requirements.txt --ignore-vuln GHSA-rr9w-vmjp-9cg9
	gitleaks git --no-banner --redact

test:
	$(BIN)pytest --cov

# Mutation testing: change the code a little (flip a comparison, drop a line) and re-run the tests. A change
# the tests don't notice is a gap in the tests. Needs the test database, like `make test`. About 30 seconds.
#   make mutate                   every logic module (the list is in pyproject.toml)
#   make mutate MODULE=changelog  just one: changelog, images, literal, report_draft, announce, maintenance, validation
MODULE ?=

mutate:  ## find gaps in the tests (about 30 s); run before merging a logic change, MODULE=changelog for one
	$(RM) -r mutants
	$(BIN)mutmut run $(if $(MODULE),"feedback_pipeline.bot.$(MODULE).*")
	@echo "--- survivors: each needs a test, or a reason it cannot matter (see AGENTS.md) ---"
	@for name in $$($(BIN)mutmut results 2>/dev/null | grep survived | cut -d: -f1); do \
		echo "$$name"; $(BIN)mutmut show $$name 2>/dev/null | grep -E '^[-+]( |[^-+])'; done; true

changelog:  ## regenerate CHANGELOG.md (GitHub) from CHANGELOG-DISCORD.md (the file the bot reads)
	PYTHONPATH=src $(BIN)python -m feedback_pipeline.changelog_md

# Everything installs with --require-hashes from the two locks. After editing a .in file (or to take newer
# releases), run `make lock` and commit the result. It needs pip-tools in a throwaway venv, not in the repo:
#   python3 -m venv /tmp/lockenv && /tmp/lockenv/bin/pip install pip-tools && make lock PIPCOMPILE=/tmp/lockenv/bin/pip-compile
# Run it with Python 3.14, the version the image uses.
PIPCOMPILE ?= pip-compile
LOCKFLAGS := --generate-hashes --strip-extras --allow-unsafe --quiet

lock:  ## re-resolve requirements.in and requirements-dev.in into the hashed locks
	$(PIPCOMPILE) $(LOCKFLAGS) -o requirements.txt requirements.in
	$(PIPCOMPILE) $(LOCKFLAGS) -o requirements-dev.txt requirements-dev.in

check: lint types security test  ## everything except mutate
