#!/usr/bin/env bash
# One-command setup, for a genuinely clean clone. D-05.
#
# WHY THIS IS A SCRIPT AND NOT MAKEFILE LINES
# -------------------------------------------
# `make` is not installed on Windows by default, and the demo machine for this
# project does not have it. A README whose first instruction cannot be run on
# the machine giving the demo is not a verified README. `make setup` now calls
# this, so there is still ONE setup workflow -- it just does not require make to
# exist in order to run.
#
# It also handles the venv layout split (Scripts/ on Windows, bin/ on POSIX),
# which is the single most common way a "just run pip install -e ." instruction
# fails silently for someone on the other platform.

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

ok()   { printf '  \033[32mOK\033[0m    %s\n' "$1"; }
warn() { printf '  \033[33mWARN\033[0m  %s\n' "$1"; }
die()  { printf '  \033[31mFAIL\033[0m  %s\n' "$1"; exit 1; }

echo ""
echo "AI Infrastructure Copilot -- setup"
echo ""

# ---------------------------------------------------------------- 1. python
PY_BOOTSTRAP=""
for candidate in python3 python py; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PY_BOOTSTRAP=$candidate
        break
    fi
done
[ -n "$PY_BOOTSTRAP" ] || die "no python on PATH (3.11+ required)"

if ! "$PY_BOOTSTRAP" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    die "python 3.11+ required, found $("$PY_BOOTSTRAP" -V 2>&1)"
fi
ok "$("$PY_BOOTSTRAP" -V 2>&1)"

# ---------------------------------------------------------------- 2. venv
if [ ! -d .venv ]; then
    "$PY_BOOTSTRAP" -m venv .venv || die "could not create .venv"
fi

if [ -x .venv/Scripts/python.exe ]; then
    PY=.venv/Scripts/python.exe            # Windows venv layout
elif [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
else
    die ".venv exists but has no interpreter -- delete it and re-run"
fi
ok "virtualenv at .venv"

# ---------------------------------------------------------------- 3. deps
$PY -m pip install -q -U pip                 || die "pip self-upgrade failed"
$PY -m pip install -q -e ".[dev]"            || die "dependency install failed"
ok "python dependencies installed (editable)"

mkdir -p data/raw data/processed data/parquet bench/results demo/slides
ok "data directories created"

# ---------------------------------------------------------------- 4. dataset
#
# FATAL IF ABSENT, and named precisely. "File not found" without the path it
# looked for is the single most expensive error message in this project.
CLUSTERDATA=${COPILOT_CLUSTERDATA_DIR:-../clusterdata}
SUBSTRATE_A="$CLUSTERDATA/cluster-trace-gpu-v2020/mini-batch-time/data"

if [ -f "$SUBSTRATE_A/job_1_norm.csv" ]; then
    ok "Substrate A trace found at $SUBSTRATE_A"
else
    echo ""
    warn "Substrate A trace NOT found. Looked for:"
    warn "    $SUBSTRATE_A/job_1_norm.csv"
    echo ""
    echo "  It is four small CSVs in Alibaba's public trace repository. Clone it"
    echo "  as a SIBLING of this repo (shallow -- the full history is not needed):"
    echo ""
    echo "      git clone --depth 1 https://github.com/alibaba/clusterdata.git ../clusterdata"
    echo ""
    echo "  Or point COPILOT_CLUSTERDATA_DIR at an existing checkout."
    echo ""
    exit 1
fi

# ------------------------------------------------- 5. console (OPTIONAL)
if command -v npm >/dev/null 2>&1; then
    if (cd console && npm install --silent >/dev/null 2>&1); then
        ok "console dependencies installed"
    else
        warn "npm install failed -- the headless demo and the benchmark still work"
    fi
else
    warn "no npm on PATH -- skipping the console. \`make demo\` and \`make bench\` do not need it."
fi

# ------------------------------------------- 6. Substrate B (OPTIONAL, slow)
echo ""
echo "  Substrate B attribution is OPTIONAL and takes a few minutes. It is not"
echo "  built here. Nothing in the demo, the benchmark or the gate needs it;"
echo "  without it the agent is offered 3 tools instead of 8, deliberately."
echo "  Build it later with:  make attribution"

echo ""
echo "Setup complete. Next:"
echo ""
echo "    cp .env.example .env      # optional: ANTHROPIC_API_KEY for --live"
echo "    $PY -m copilot.demo       # the demo, offline, ~105s"
echo ""
exit 0
