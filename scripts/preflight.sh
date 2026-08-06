#!/usr/bin/env bash
# Pre-demo checklist, automated.
#
# Run this the morning of the demo. Every check maps to a failure that has
# ended someone's hackathon.
#
# TODO S-01: implement. Each check prints PASS/FAIL and the script exits
# non-zero if any fail.

set -uo pipefail

# Checks to implement:
#
#  1. make check is green
#  2. make replay succeeds for all 5 scenarios
#  3. `healthy` produces ZERO anomalies          <- the best smoke test we have
#  4. make bench produces bench/results/latest.json
#  5. make demo completes in under 5 minutes
#  6. make demo produces IDENTICAL output on two consecutive runs
#  7. make demo completes with COPILOT_AGENT_ENABLED=false (offline path)
#  8. console builds: cd console && npm run build
#  9. no hardcoded hex colours outside tokens.ts / index.css
# 10. no time.time() outside replay/engine.py
# 11. backup demo video exists at demo/backup.mp4
#
# Checks 6, 7 and 11 are the ones people skip and then regret.

echo "S-01: not implemented"
exit 1
