#!/usr/bin/env bash
# Pre-demo checklist, automated.
#
# Run this the morning of the demo. Every check maps to a failure that has ended
# someone's hackathon.
#
# Checks marked PENDING belong to phases not yet built. They report their state
# rather than passing silently -- a checklist that reports PASS for a thing it
# never checked is worse than no checklist.

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

if [ -x .venv/Scripts/python.exe ]; then
    PY=.venv/Scripts/python.exe            # Windows venv layout
elif [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
else
    echo "FAIL  no virtualenv -- run 'make setup' first"
    exit 1
fi

FAILURES=0
PENDING=0

pass() { printf '  \033[32mPASS\033[0m  %s\n' "$1"; }
fail() { printf '  \033[31mFAIL\033[0m  %s\n' "$1"; FAILURES=$((FAILURES + 1)); }
warn() { printf '  \033[33mWARN\033[0m  %s\n' "$1"; }
todo() { printf '  \033[90mPENDING\033[0m  %s\n' "$1"; PENDING=$((PENDING + 1)); }

echo ""
echo "PRE-DEMO CHECKLIST"
echo ""

# ----------------------------------------------------------------- 1. gate
echo "Gate"
if $PY -m pytest tests -m "not llm and not integration" -q >/dev/null 2>&1; then
    pass "test-fast is green"
else
    fail "test-fast is RED -- run 'make check'"
fi

if $PY -m ruff check src tests >/dev/null 2>&1; then
    pass "lint is clean"
else
    fail "lint is dirty -- run 'make fmt'"
fi

# ------------------------------------------------------- 2. phase 0 gate
echo ""
echo "Validation"
if [ -f bench/results/phase0.json ]; then
    pass "Phase 0 results present (bench/results/phase0.json)"
else
    warn "no Phase 0 results -- run 'make validate CLUSTERDATA=../clusterdata'"
fi

# ------------------------------------------------- 3. the four acceptance cases
if $PY -m copilot.replay.cli --job job_1 2>/dev/null | grep -q "VERDICT: CORRECT"; then
    pass "job_1 timeline is CORRECT (worker 0 silent, worker 6 loud)"
else
    fail "job_1 timeline is wrong -- the demo has no story"
fi

# THE best smoke test we have: silence on the negative control.
if $PY -m copilot.replay.cli --job job_2 2>/dev/null | grep -q "VERDICT: CORRECT"; then
    pass "job_2 negative control produces ZERO anomalies"
else
    fail "job_2 fired -- calibration is wrong, do not demo"
fi

# ----------------------------------------------------------- 4. benchmark
echo ""
echo "Benchmark"
if [ -f bench/results/latest.json ]; then
    pass "benchmark results present"
else
    warn "no benchmark results -- run 'make bench'"
fi

# --------------------------------------------------- 5. substrate B (OPTIONAL)
echo ""
echo "Substrate B attribution (OPTIONAL -- demo runs without it)"
ATTRIBUTION=$($PY -c "
from copilot.attribution.context import attribution_ready
print('yes' if attribution_ready() else 'no')
" 2>/dev/null)

if [ "$ATTRIBUTION" = "yes" ]; then
    pass "attribution table built -- agent has all 8 tools"
    if $PY -c "
import sys
from copilot.attribution.context import build_attribution
i = build_attribution()
sys.exit(0 if i['orphans'] == 0 and i['fanout'] == 0 else 1)
" >/dev/null 2>&1; then
        pass "zero orphans, zero join fan-out"
    else
        fail "attribution join integrity broken -- see M-08"
    fi
else
    warn "attribution NOT built -- agent degrades to Substrate A tools only."
    warn "  This is a supported state, not a failure. Build it with 'make attribution'."
fi

# ------------------------------------------------------------ 6. later phases
echo ""
echo "Demo"
todo "make demo deterministic across two runs (D-01)"
todo "make demo with COPILOT_AGENT_ENABLED=false, the offline path (D-01)"
todo "backup demo video at demo/backup.mp4 (D-02)"
todo "console builds (Phase 7)"

# ------------------------------------------------------------------ summary
echo ""
if [ "$FAILURES" -gt 0 ]; then
    echo "PREFLIGHT FAILED: $FAILURES blocking issue(s), $PENDING pending."
    exit 1
fi
echo "Preflight passed. $PENDING check(s) pending on unbuilt phases."
exit 0
