"""SPLIT — see test_divergence.py and test_persistence.py.

detect/straggler.py was split into divergence (measurement) and persistence
(decision) after V-02 showed that deciding on level alone flags the stably-slow
worker on the negative control job.

  tests/test_divergence.py   median/MAD, ragged cohorts, zero-variance guards
  tests/test_persistence.py  THE FOUR ACCEPTANCE CASES that define the project

Tests for thermal and collective detectors were deleted -- those detectors no
longer exist (no temperature, ECC, NVLink, or collective-latency columns in the
dataset). See DECISIONS.md D-17.
"""
