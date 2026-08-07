"""Startup validation — T-30.

A backend that starts successfully and then fails mid-demo is far worse than one
that refuses to start with a clear message. So this runs before the first
request and splits its findings into two piles:

    FATAL   the dataset is missing. Nothing works. Refuse to start, and print
            the exact path we looked for -- "file not found" without the path
            costs five minutes at the worst possible time.

    WARN    the API key is absent, or Substrate B attribution has not been
            built. Both degrade to a still-demoable state: the agent falls back
            deterministically and the Substrate B tools are withheld rather than
            offered-and-failing. Warning is correct; failing would be a backend
            that refuses to run the offline demo we deliberately built.

`validate()` is a PURE FUNCTION over Settings that returns a report. It does not
raise, print, or exit -- the caller decides. That is what makes it testable
without starting a server, and the distinction between fatal and warning is
exactly the thing worth testing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import structlog

from copilot.config import Settings, get_settings, resolved_detection_config

log = structlog.get_logger(__name__)

#: Substrate A jobs the console offers. job_2 is the negative control and comes
#: first deliberately -- see routes.list_jobs.
REQUIRED_JOBS = ("job_1", "job_2", "job_3", "job_4")


@dataclass
class StartupReport:
    fatal: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resolved_config: dict[str, float | int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.fatal


def validate(settings: Settings | None = None) -> StartupReport:
    """Check everything the run path depends on. Never raises."""
    s = settings or get_settings()
    report = StartupReport(resolved_config=resolved_detection_config(s))

    # ---- FATAL: no dataset, no product ------------------------------------
    if not s.minibatch_dir.exists():
        report.fatal.append(
            f"Substrate A directory not found: {s.minibatch_dir.resolve()}\n"
            f"  Set COPILOT_CLUSTERDATA_DIR to your clusterdata checkout "
            f"(currently {s.clusterdata_dir}), or run `make data`."
        )
    else:
        missing = [j for j in REQUIRED_JOBS if not (s.minibatch_dir / f"{j}_norm.csv").exists()]
        if missing:
            report.fatal.append(
                f"Missing job files in {s.minibatch_dir.resolve()}: "
                f"{', '.join(f'{j}_norm.csv' for j in missing)}"
            )

    # ---- WARN: degraded but demoable --------------------------------------
    if not s.anthropic_api_key:
        report.warnings.append(
            "ANTHROPIC_API_KEY is not set. Diagnosis will use the deterministic "
            "fallback and every Diagnosis will carry used_fallback=True. This is "
            "a supported mode -- the offline demo depends on it -- not an error."
        )
    elif not s.agent_enabled:
        report.warnings.append("agent_enabled=False. All diagnosis routes through the fallback.")

    if not s.pai_dir.exists():
        report.warnings.append(
            f"Substrate B trace not found at {s.pai_dir.resolve()}. Cluster-context "
            f"tools will be withheld from the agent rather than offered and failing, "
            f"and the scale slide has no data behind it."
        )

    if not s.db_path.exists():
        report.warnings.append(
            f"No database at {s.db_path}. Substrate B attribution has not been built; "
            f"run `make attribution`. Substrate A replay does not need it."
        )

    return report


def log_report(report: StartupReport) -> None:
    """Emit the report. Resolved config goes out as JSON on every start --
    an env-var typo otherwise falls back to a default silently and the run
    measures something other than what you configured (M-02)."""
    log.info("startup.config_resolved", **report.resolved_config)
    for warning in report.warnings:
        log.warning("startup.degraded", detail=warning)
    for fatal in report.fatal:
        log.error("startup.fatal", detail=fatal)
