"""SPLIT — see divergence.py and persistence.py.

This module measured magnitude and decided in one step. Validation against the
real data showed that is wrong: magnitude alone ranks a healthy transient
(job_1 worker 1, +14.7%, one window) ABOVE the real straggler (job_1 worker 0,
+10%, ~2500s).

The responsibilities are now separated:
  detect/divergence.py   -- measures per-window divergence from the cohort
  detect/persistence.py  -- decides what is real, scoring persistence x magnitude

See docs/VALIDATION.md section 4 and DECISIONS.md D-20.
"""
