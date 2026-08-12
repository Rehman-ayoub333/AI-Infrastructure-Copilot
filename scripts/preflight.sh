#!/usr/bin/env bash
# Pre-demo checklist, automated.
#
# Run this the morning of the demo. Every check maps to a failure that has ended
# someone's hackathon.
#
# THERE ARE NO `PENDING` CHECKS LEFT (D-06). Four of them used to stand in for
# Phase 8 work, and a checklist that reports PENDING for the thing you are about
# to do on stage is a checklist you stop reading. They now either run or they
# say plainly that a human has to do them.

set -uo pipefail

cd "$(dirname "$0")/.." || exit 1

if [ -x .venv/Scripts/python.exe ]; then
    PY=.venv/Scripts/python.exe            # Windows venv layout
elif [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
else
    echo "FAIL  no virtualenv -- run 'bash scripts/setup.sh' first"
    exit 1
fi

FAILURES=0
WARNINGS=0
HUMAN=0

pass()  { printf '  \033[32mPASS\033[0m  %s\n' "$1"; }
fail()  { printf '  \033[31mFAIL\033[0m  %s\n' "$1"; FAILURES=$((FAILURES + 1)); }
warn()  { printf '  \033[33mWARN\033[0m  %s\n' "$1"; WARNINGS=$((WARNINGS + 1)); }
human() { printf '  \033[36mHUMAN\033[0m %s\n' "$1"; HUMAN=$((HUMAN + 1)); }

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

if $PY -m mypy src >/dev/null 2>&1; then
    pass "typecheck is clean"
else
    fail "mypy is red -- run 'make types'"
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

if [ -f demo/slides/metrics.txt ] && grep -qF "NO — even with hindsight" demo/slides/metrics.txt; then
    pass "metrics slide present and still shows the hindsight-oracle result"
else
    fail "metrics slide missing or stale -- run 'make metrics'"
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

# ------------------------------------------------------------------ 6. demo
echo ""
echo "Demo"

# The recording is what makes the demo offline. Check it LOADS, not that the
# file exists -- an unreadable recording silently falls back to the live path,
# which is the one thing the demo must never do without saying so.
if $PY -c "
import sys
from copilot.orchestrator.providers import RecordedDiagnosisProvider
sys.exit(0 if RecordedDiagnosisProvider().available else 1)
" >/dev/null 2>&1; then
    pass "recorded agent run loads (demo/recorded_run_job_1_worker_0.json)"
else
    fail "recording missing or unreadable -- the demo would fall back to a LIVE call"
fi

# D-01, the whole claim: three identical runs, sealed offline. ~25s unpaced.
if bash scripts/check_determinism.sh >/dev/null 2>&1; then
    pass "make demo: 3 consecutive runs byte-identical, socket layer sealed"
else
    fail "make demo is NOT deterministic or NOT offline -- run 'make demo-determinism'"
fi

if [ -d console/node_modules ]; then
    if (cd console && npm run build >/dev/null 2>&1); then
        pass "console builds"
    else
        fail "console build is broken -- the operator console is the demo"
    fi
else
    warn "console/node_modules absent -- skipping the build check. Run 'bash scripts/setup.sh'."
fi

# ------------------------------------------------------- 7. human-only checks
#
# These cannot be automated from inside the process that would have to cheat to
# pass them. Naming them is the point: an unchecked box is information, a box
# quietly ticked by a script that could not check it is a lie.
echo ""
echo "Human checks -- nothing below can be verified from in here"
if [ -f demo/backup.mp4 ]; then
    pass "backup video present at demo/backup.mp4"
else
    human "record the backup video (D-02) -- see demo/RECORDING_GUIDE.md"
fi

if [ -f demo/reveal.mp4 ]; then
    pass "20-second reveal clip present at demo/reveal.mp4"
else
    human "record the 20s reveal clip (D-02) -- see demo/RECORDING_GUIDE.md"
fi

human "disable the network ADAPTER and run 'make demo-offline' once, by hand"
human "rehearse aloud with a timer, three times, under 3:00"

# ------------------------------------------------------------------ summary
echo ""
if [ "$FAILURES" -gt 0 ]; then
    echo "PREFLIGHT FAILED: $FAILURES blocking issue(s), $WARNINGS warning(s), $HUMAN human check(s)."
    exit 1
fi
echo "Preflight passed. $WARNINGS warning(s), $HUMAN check(s) only a human can do."
exit 0
