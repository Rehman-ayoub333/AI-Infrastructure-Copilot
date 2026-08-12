.DEFAULT_GOAL := help
SHELL := /bin/bash
VENV := .venv

# Windows venvs put executables in Scripts/, POSIX in bin/. Detect rather than
# assume: `make setup` creating .venv/Scripts while every other target looks in
# .venv/bin fails with a confusing "command not found" on a correct install.
ifeq ($(OS),Windows_NT)
    PY  := python
    BIN := $(VENV)/Scripts
else
    PY  := python3
    BIN := $(VENV)/bin
endif

#: Which job to replay. Substrate A has four: job_1 (the demo -- silent
#: straggler w0 + loud transient w6), job_2 (NEGATIVE CONTROL, must stay
#: silent), job_3, job_4 (both unlabelled).
JOB ?= job_1

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- setup

$(VENV):
	$(PY) -m venv $(VENV)

# ONE setup workflow, in a script rather than in recipe lines. `make` is absent
# on a default Windows install -- including on this project's demo machine -- so
# a README whose first instruction is `make setup` cannot be verified there.
# scripts/setup.sh needs only bash and python, and this target calls it so the
# two paths cannot drift apart.
.PHONY: setup
setup: ## Install all deps, create data dirs, check the dataset is present
	bash scripts/setup.sh

.PHONY: attribution
attribution: ## Build Substrate B attribution (one time, ~3 min). Included in `make setup`.
	$(BIN)/python -m copilot.attribution.build

.PHONY: validate
validate: ## PHASE 0 -- V-01..V-05. Run BEFORE writing any detector code.
	$(BIN)/python scripts/validate_phase0.py --data $(CLUSTERDATA) --out bench/results/phase0.json

CLUSTERDATA ?= ../clusterdata

# `make data` and `make data-synthetic` are DELETED, not broken-and-kept. They
# invoked copilot.replay.fetch, which has been a docstring saying "REMOVED --
# nothing to download" since the dataset turned out to already be local. The
# README told a new user to run one of them; it would have failed on the first
# command of the quickstart. Nothing is synthetic in this project any more --
# that was the era the stale TTD claims came from too.
.PHONY: data
data: ## Where the trace comes from (it is not downloaded by us)
	@echo ""
	@echo "  There is nothing to download. Substrate A is four small CSVs in"
	@echo "  Alibaba's public trace repo; clone it as a sibling of this repo:"
	@echo ""
	@echo "      git clone --depth 1 https://github.com/alibaba/clusterdata.git $(CLUSTERDATA)"
	@echo ""
	@echo "  Then point COPILOT_CLUSTERDATA_DIR at it if it is not ../clusterdata."
	@echo ""

# ---------------------------------------------------------------- quality

.PHONY: fmt
fmt: ## Auto-format and autofix
	$(BIN)/ruff format src tests
	$(BIN)/ruff check --fix src tests

.PHONY: lint
lint: ## Lint (no fixes)
	$(BIN)/ruff check src tests
	$(BIN)/ruff format --check src tests

.PHONY: types
types: ## Typecheck
	$(BIN)/mypy src

.PHONY: test-fast
test-fast: ## Unit tests, no LLM, must stay under 10s
	$(BIN)/pytest tests -m "not llm and not integration" -q

.PHONY: test
test: ## Full test suite
	$(BIN)/pytest tests -q

.PHONY: check
check: lint types test-fast ## THE GATE. Green before any task counts as done.
	@echo ""
	@echo "  check passed"

# ---------------------------------------------------------------- run

.PHONY: api
api: ## Run the API only (:8000)
	$(BIN)/uvicorn copilot.api.main:app --reload --port 8000

.PHONY: console
console: ## Run the console only (:5173)
	cd console && npm run dev

.PHONY: dev
dev: ## Run API + console together
	@trap 'kill 0' EXIT; \
	$(BIN)/uvicorn copilot.api.main:app --reload --port 8000 & \
	(cd console && npm run dev) & \
	wait

.PHONY: replay
replay: ## MILESTONE A. Headless replay + timeline. Usage: make replay JOB=job_1
	$(BIN)/python -m copilot.replay.cli --job $(JOB) --print-timeline

.PHONY: bench
bench: ## Run benchmark harness vs. threshold baseline
	$(BIN)/python -m copilot.bench.harness --out bench/results/latest.json
	$(BIN)/python -m copilot.bench.report bench/results/latest.json

.PHONY: demo
demo: ## The exact demo sequence, deterministic, offline. ~105s.
	$(BIN)/python -m copilot.demo --seed 1337

.PHONY: demo-offline
demo-offline: ## The demo with the SOCKET LAYER SEALED. REHEARSE THIS.
	$(BIN)/python -m copilot.demo --seed 1337 --assert-offline

.PHONY: demo-live
demo-live: ## The demo calling the real model. Needs a network; NOT deterministic.
	$(BIN)/python -m copilot.demo --seed 1337 --live

.PHONY: demo-determinism
demo-determinism: ## D-01: three consecutive runs, diffed. Must be identical.
	bash scripts/check_determinism.sh

.PHONY: metrics
metrics: ## D-03: regenerate the metrics slide from `make bench`, verbatim.
	bash scripts/capture_metrics.sh

.PHONY: preflight
preflight: ## Pre-demo checklist. Run the morning of.
	bash scripts/preflight.sh

# ---------------------------------------------------------------- misc

.PHONY: clean
clean: ## Remove build artifacts and caches
	rm -rf .pytest_cache .mypy_cache .ruff_cache dist build
	find . -type d -name __pycache__ -prune -exec rm -rf {} +

.PHONY: nuke
nuke: clean ## clean + remove venv and node_modules (keeps data/)
	rm -rf $(VENV) console/node_modules
