"""All tunables live here.

RULE: no magic numbers anywhere else in the codebase. Every constant below carries
its unit and the reasoning behind its default. When a judge asks "why 3.5 sigma?"
you want an answer, not a shrug.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="COPILOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # WITHOUT THIS, A FIELD WITH AN ALIAS CANNOT BE SET BY ITS OWN NAME.
        #
        # `anthropic_api_key` is aliased to ANTHROPIC_API_KEY, so
        # `Settings(anthropic_api_key="")` was SILENTLY IGNORED and the value
        # came from .env instead. The offline-path test constructed exactly that
        # to prove the agent falls back without a key -- and once a real key
        # existed in .env, that test started making live API calls and asserting
        # nothing. It failed only because the live call succeeded.
        #
        # Silently ignoring a keyword argument is the worst kind of default.
        populate_by_name=True,
    )

    # ---------------------------------------------------------------- agent
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    agent_model: str = Field(default="claude-sonnet-5")
    agent_max_tool_calls: int = Field(
        default=5,
        description="Bound on the diagnosis loop. MEASURED CORRECTION -- was 8.\n\n"
        "THIS DID NOT FIX LATENCY, AND THE REASON IS RECORDED HERE SO NOBODY "
        "RE-DERIVES THE WRONG CONCLUSION. It was cut 8 -> 5 on the theory that "
        "the first run's 55s came from round trips, since the model batches ~2 "
        "calls per turn. Five runs afterwards measured 51-75s (median 63s), and "
        "the FASTEST of them used only 3 calls -- the ceiling never bound. The "
        "cost is adaptive thinking per turn, not the number of round trips. See "
        "AI_AGENT_DESIGN section 11b.\n\n"
        "The ceiling is kept anyway, because it bounds worst-case spend, which "
        "is a thing it actually does.\n\n"
        "Why 5 and not fewer: in the observed run the first five calls carry the "
        "ENTIRE D-22 argument -- worker 0's own baseline, its timeline, the cohort "
        "comparison, and the controlled check of ranks 1 and 2 that tests whether "
        "worker 0 is actually isolated. The two calls dropped were Substrate B "
        "cluster context, which is the least certain material we have and already "
        "ships with a provenance caveat saying so.\n\n"
        "Brief and sharp beats long and shallow. Reasoning effort is NOT reduced "
        "to buy this -- the depth per call is the product; the number of round "
        "trips is not.",
    )
    agent_enabled: bool = Field(
        default=True,
        description="False routes all diagnosis through the deterministic fallback. "
        "Set False to prove the demo runs fully offline.",
    )

    # ---------------------------------------------------------------- paths
    data_dir: Path = Field(default=Path("./data"))
    db_path: Path = Field(default=Path("./data/copilot.duckdb"))
    clusterdata_dir: Path = Field(
        default=Path("../clusterdata"),
        description="Root of the Alibaba cluster trace checkout, READ-ONLY. Sibling of "
        "the repo by default. Override with COPILOT_CLUSTERDATA_DIR. Nothing in "
        "src/ may hardcode a dataset path -- this is the only one.",
    )

    @property
    def minibatch_dir(self) -> Path:
        """Substrate A: mini-batch-time/data/, holding job_N_norm.csv.

        These files HAVE a header row; the Substrate B main trace does not.
        Never share a loader between them (M-04).
        """
        return self.clusterdata_dir / "cluster-trace-gpu-v2020" / "mini-batch-time" / "data"

    @property
    def pai_dir(self) -> Path:
        """Substrate B: the main PAI trace. NO header rows -- column names come
        from the sibling .header files."""
        return self.clusterdata_dir / "cluster-trace-gpu-v2020" / "data"

    # ---------------------------------------------------------------- replay
    replay_speed: float = Field(
        default=60.0,
        description="Multiplier vs. wall clock. 60 = one minute of trace per second. "
        "Chosen so a 30-minute incident fits in a 30-second demo beat.",
    )
    replay_seed: int = Field(
        default=1337, description="Fixed so every demo run is byte-identical. Never randomize."
    )

    # ---------------------------------------------------------------- detection
    #
    # ALL VALUES BELOW ARE CALIBRATED AGAINST MEASURED DATA, not guessed.
    # Source: docs/VALIDATION.md section 4 (job_1_norm.csv, 10 workers, 300 samples).
    # Re-derive them with scripts/validate_phase0.py -- do not tune by feel.

    window_size_s: float = Field(
        default=120.0,
        description="Detector window, SECONDS (the time axis is wall-clock -- see D-19). "
        "Samples arrive every ~10s, so 120s gives ~12 points per worker. The "
        "previous 30s default gave 3, which is not enough for a stable median.",
    )
    window_stride_s: float = Field(
        default=120.0,
        description="NON-OVERLAPPING (stride == size). Changed from 30.0 after the "
        "Phase 0 gate run.\n\n"
        "Why: with stride 30 and size 120, adjacent windows share 75%% of their "
        "samples, so 'N consecutive windows' is a heavily correlated and much "
        "weaker persistence signal. Non-overlapping makes the rule mean what it "
        "says: 3 consecutive windows = 360s of genuinely sustained divergence.\n\n"
        "Cost: detection granularity is 120s and minimum TTD after onset is ~360s. "
        "Acceptable against a baseline that never detects the silent case at all.",
    )
    min_ranks_for_cohort: int = Field(
        default=4,
        description="Below this, cross-rank statistics are meaningless and the detector "
        "must abstain rather than guess. job_1 has 10 workers.",
    )
    straggler_mad_threshold: float = Field(
        default=3.5,
        description="Iglewicz-Hoaglin modified z-score cutoff. Median/MAD, NOT mean/stdev: "
        "with one bad worker in ten, both mean and stdev are dragged by the very "
        "outlier we are hunting, so a mean-based score understates it.",
    )
    straggler_min_divergence_pct: float = Field(
        default=8.0,
        description="SANITY GATE ONLY -- no longer the primary rule. A worker must be at "
        "least this far above the cohort median to be considered at all. Measured: "
        "job_1 healthy workers deviate +/-3-8%%. NOT sufficient on its own -- see "
        "straggler_delta_pct.",
    )
    straggler_delta_pct: float = Field(
        default=5.0,
        description="THE PRIMARY RULE. Percentage POINTS above the worker's OWN baseline "
        "divergence.\n\n"
        "Why absolute divergence failed (VALIDATION_REPORT.md section 3): job_2 "
        "worker 5 sits at +8-9%% above its cohort median for the ENTIRE run. Under "
        "an absolute 8%% floor it is flagged as a straggler -- on the negative "
        "control job. It is not a straggler; it is stably slower, a known "
        "characteristic nobody should be paged about.\n\n"
        "job_1 worker 0 starts at +1.5%% and rises to +10.5%% -- a delta of +9pp. "
        "job_2 worker 5 goes from +9.1%% to +8.3%% -- a delta of -0.8pp.\n\n"
        "LEVEL does not separate them. CHANGE does. See D-22.",
    )
    straggler_baseline_windows: int = Field(
        default=5,
        description="Windows used to establish each worker's own baseline divergence. "
        "MEASURED CORRECTION -- was 10, changed after the Phase 0 gate run.\n\n"
        "Why 10 was wrong: 10 x 120s = 1200s of baseline on job_1's 2988s run = "
        "40%% of the job, and job_1 worker 0's onset falls at t~500-1100 -- INSIDE "
        "that window. The baseline absorbed the degradation it was supposed to "
        "measure against (baseline 7.43%%, post-baseline 8.23%%, delta 0.80pp << "
        "5.0pp trigger). The spec'd config could not detect its own hero case.\n\n"
        "Why 5 is right, statistically rather than by fitting: at 120s windows with "
        "10s samples, each window holds ~12 samples per worker. 5 windows = ~60 "
        "samples for the baseline median, already far more than needed for "
        "stability. 10 was conservatism with no benefit and a real cost.\n\n"
        "DECLARED LIMITATION (now sharper): we detect degradation that begins AFTER "
        "the first ~600s of a run. A worker degraded from t=0, or within the "
        "baseline window, has that degradation baked into its own baseline and "
        "will not be flagged. Say this on stage. It is the honest price of not "
        "paging about workers that are simply always slow.",
    )
    straggler_persistence_windows: int = Field(
        default=3,
        description="A worker must exceed straggler_delta_pct for this many CONSECUTIVE "
        "windows.\n\n"
        "Why: job_1 worker 1 spikes to +14.7%% for ONE window while healthy "
        "(delta +6.7pp, which alone would clear the delta gate). Persistence kills "
        "it. Delta handles stable-slow workers; persistence handles transients. "
        "Both are required -- neither alone is sufficient. See D-20, D-22.",
    )
    min_variance_for_window: float = Field(
        default=1e-6,
        description="Skip any worker whose values have effectively zero variance in a "
        "window. MEASURED: job_2 worker 0's tail is a constant 710 for its final "
        "~10 samples -- padding or a held value, not telemetry. Constant series "
        "drag MAD toward zero and produce spurious z-scores.",
    )
    loud_transient_multiplier: float = Field(
        default=1.5,
        description="A single sample above this multiple of the cohort median is a LOUD "
        "transient (job_1 worker 6 spikes >2x for ~150s). We detect these too, "
        "but we concede on stage that threshold alerting also catches them. "
        "Conceding a class we don't own is what makes the benchmark credible.",
    )

    # ---------------------------------------------------------------- economics
    usd_per_gpu_hour: float | None = Field(
        default=None,
        description="OFF BY DEFAULT, and the meter reads in GPU-hours instead.\n\n"
        "This was 2.50 with the comment 'cite your source on the demo slide'. No "
        "source was ever cited -- DATA_ANALYSIS.md B-07 still reads 'price: still "
        "a placeholder'. 2.50 was a plausible-looking number, which is the most "
        "dangerous kind: nobody questions it, and it silently multiplies every "
        "figure the demo puts on screen.\n\n"
        "Rule 0 has no exception for the number we most want to be big. Wasted "
        "GPU-hours are fully MEASURED from the trace; dollars require a price we "
        "do not have. So GPU-hours are the unit, and an operator with a real "
        "price for their own fleet can set this -- together with a source.",
    )
    usd_per_gpu_hour_source: str = Field(
        default="",
        description="REQUIRED whenever usd_per_gpu_hour is set. A price with no "
        "provenance is exactly the thing this change removed; re-adding one "
        "silently would defeat the point. Validated below, not by convention.",
    )

    @model_validator(mode="after")
    def _price_requires_a_source(self) -> Settings:
        if self.usd_per_gpu_hour is not None and not self.usd_per_gpu_hour_source.strip():
            raise ValueError(
                "COPILOT_USD_PER_GPU_HOUR is set but COPILOT_USD_PER_GPU_HOUR_SOURCE is "
                "empty. Every price on screen must name where it came from -- set both "
                "or neither, and the meter reads in GPU-hours when neither is set."
            )
        return self

    checkpoint_interval_min: float = Field(
        default=30.0,
        description="Assumed checkpoint cadence, used to project loss-if-undetected. "
        "Anything derived from this must set CostImpact.estimated=True.",
    )

    # ---------------------------------------------------------------- benchmark
    detect_deadline_s: float = Field(
        default=600.0,
        description="Detection later than this counts as a miss. 10 minutes is generous to "
        "the baseline on purpose -- an unfair benchmark is worthless.",
    )
    baseline_util_threshold_pct: float = Field(
        default=50.0,
        description="The naive threshold alert every team actually runs. Implement it "
        "honestly; a strawman baseline destroys the whole benchmark's credibility.",
    )
    baseline_temp_threshold_c: float = Field(default=85.0)

    # ---------------------------------------------------------------- api
    api_host: str = Field(default="127.0.0.1")
    api_port: int = Field(default=8000)
    log_level: str = Field(default="info")
    cors_origins: list[str] = Field(default=["http://localhost:5173"])

    # ---------------------------------------------------------------- live node (optional)
    live_node_host: str = Field(
        default="", description="Blank = replay only. The demo MUST work with this blank."
    )
    live_node_dcgm_port: int = Field(default=9400)

    @property
    def has_live_node(self) -> bool:
        return bool(self.live_node_host)

    @property
    def use_llm(self) -> bool:
        return self.agent_enabled and bool(self.anthropic_api_key)


#: The parameters that change what the detector decides. Logged at startup and
#: embedded in every benchmark result: a number nobody can trace back to the
#: config that produced it is not evidence. Keep in sync with the assertions in
#: scripts/validate_phase0.py.
DETECTION_PARAMS = (
    "window_size_s",
    "window_stride_s",
    "min_ranks_for_cohort",
    "min_variance_for_window",
    "straggler_min_divergence_pct",
    "straggler_delta_pct",
    "straggler_baseline_windows",
    "straggler_persistence_windows",
    "loud_transient_multiplier",
)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached singleton. Import this, do not instantiate Settings directly."""
    return Settings()


def resolved_detection_config(settings: Settings | None = None) -> dict[str, float | int]:
    """The detection parameters actually in force, as a plain dict.

    Why this exists: an env-var typo silently falls back to a default, and the
    run looks fine while measuring something other than what you configured
    (M-02). Log this at startup and attach it to every result.
    """
    s = settings or get_settings()
    return {name: getattr(s, name) for name in DETECTION_PARAMS}


def log_resolved_config(settings: Settings | None = None) -> None:
    """Emit the resolved detection config to the structured log."""
    import structlog

    structlog.get_logger(__name__).info("config.resolved", **resolved_detection_config(settings))
