"""Run lifecycle and act sequencing — M-12.

All logic lives here; api/ routes are thin. A route that computes anything is a
bug -- it makes the logic untestable without HTTP.

See BACKEND_DESIGN.md section 3 for the state machine.
"""
