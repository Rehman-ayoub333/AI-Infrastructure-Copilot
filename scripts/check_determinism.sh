#!/usr/bin/env bash
# D-01: three consecutive `make demo` runs must be byte-identical.
#
# Runs UNPACED, because pacing adds ~105s per run and changes nothing about the
# output except when the diagnosis lands relative to the sample stream. Compare
# like with like: a paced run and an unpaced run differ by design, and the demo
# prints which mode produced a digest for exactly that reason.
#
# The socket layer is sealed for all three, so this doubles as the offline check.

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

OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT

echo ""
echo "Three consecutive demo runs, sealed offline, unpaced."
echo ""

for i in 1 2 3; do
    if ! $PY -m copilot.demo --seed 1337 --no-pace --assert-offline \
            >"$OUT/run$i.txt" 2>"$OUT/err$i.txt"; then
        echo "  FAIL  run $i exited non-zero"
        echo ""
        tail -20 "$OUT/run$i.txt"
        exit 1
    fi
    printf '  run %d  %s\n' "$i" "$(grep -F 'RUN DIGEST' "$OUT/run$i.txt" | tr -s ' ')"
done

echo ""
if ! diff -q "$OUT/run1.txt" "$OUT/run2.txt" >/dev/null || \
   ! diff -q "$OUT/run2.txt" "$OUT/run3.txt" >/dev/null; then
    echo "  FAIL  runs differ. The determinism claim is FALSE. Diff:"
    echo ""
    diff "$OUT/run1.txt" "$OUT/run2.txt" | head -40
    exit 1
fi

# A demo that prints nothing is trivially identical three times. Check it
# actually did the thing before calling this a pass.
for needle in "ANOMALY     SILENT rank=0" "GROUND TRUTH MATCH" "anomalies=0"; do
    if ! grep -qF "$needle" "$OUT/run1.txt"; then
        echo "  FAIL  output is identical but missing a required beat: $needle"
        exit 1
    fi
done

echo "  PASS  three runs byte-identical, and all three contain the full sequence."
echo ""
exit 0
