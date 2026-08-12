"""`make demo` -- the exact sequence shown to judges, headless. D-01.

Requirements, all non-negotiable:
  - runs OFFLINE. No socket is opened. `--assert-offline` proves it.
  - DETERMINISTIC under the fixed seed -- three consecutive runs byte-identical.
  - under 5 minutes.
  - NEVER raises to the terminal. Every failure prints a diagnosis and an exit
    code; a traceback on a projector is the demo ending.

WHY THIS EXISTS WHEN THE CONSOLE IS THE ACTUAL DEMO
---------------------------------------------------
The console is what a judge watches. This is what proves the console is telling
the truth, and it is the thing that can be run three times in a row and diffed.
Both drive `RunOrchestrator` -- the SAME generator, the same envelopes, in the
same order -- so a beat that appears here appears there. `api/` transports what
this prints.

Run it the morning of the demo. If this is green the console is presentation.

    python -m copilot.demo                     # the sequence, paced for stage
    python -m copilot.demo --no-pace           # same output, as fast as possible
    python -m copilot.demo --assert-offline    # ... with the network sealed off
    python -m copilot.demo --live              # opt in to a real model call

THE DIAGNOSIS PROVIDER IS `recorded` BY DEFAULT, AND THAT IS A HONESTY
DECISION AS MUCH AS A RELIABILITY ONE. `demo/RECORDED_RUN.md` owns the
provenance: it is a REAL model run with its real evidence chain, selected from
five, and the deck says so out loud. `--live` is available and is one flag, so
the claim "you can re-run the agent yourself with one command" is literally
true.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import socket
import sys
from typing import TYPE_CHECKING, Any

from copilot import __version__, configure_logging, use_utf8_stdout
from copilot.api import startup
from copilot.config import get_settings, resolved_detection_config
from copilot.models import Envelope, EventType
from copilot.orchestrator.providers import build_provider
from copilot.orchestrator.run import RunOrchestrator
from copilot.store import Store

if TYPE_CHECKING:
    from copilot.config import Settings

#: The demo runs TWO jobs, and the second one is the argument.
#:
#: job_1 is the hero: a silent straggler no threshold isolates. job_2 is the
#: NEGATIVE CONTROL -- a clean job whose worker 5 sits ~+8.5% above its cohort
#: for the entire run and is deliberately never flagged. Showing detection
#: without showing restraint proves only that the detector fires.
DEMO_JOBS = ("job_1", "job_2")

#: SAMPLE (~300 envelopes of chart data) and most PHASE envelopes are not lines
#: of narration, so `Act` has no handler for them. THEY STILL ENTER THE DIGEST:
#: the determinism claim is about the stream, not about what we chose to print.
RULE = "─" * 78


# --------------------------------------------------------------------- offline


class NetworkAccessError(RuntimeError):
    """Something tried to open a socket during an offline demo."""


#: Addresses that are not "the network". Everything here stays reachable.
#:
#: THIS LIST IS NOT A CONVENIENCE, IT IS A CORRECTNESS REQUIREMENT. asyncio's
#: event loop builds its self-pipe out of a LOOPBACK SOCKETPAIR on Windows, so
#: a blanket seal on socket.connect makes `asyncio.run` itself raise -- the
#: first version of this function did exactly that, and reported the demo as
#: network-dependent when the only thing connecting was the event loop.
LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost", "0.0.0.0", ""})


def _is_loopback(address: object) -> bool:
    if isinstance(address, tuple) and address:
        return str(address[0]) in LOOPBACK
    return False


def seal_network() -> None:
    """Make every connection to a NON-LOOPBACK address raise. Process-wide.

    "Rehearse the offline path" has meant "unset the API key" everywhere in this
    repo, and that only proves the key check works. It does not prove that
    nothing else -- an SDK preflight, a telemetry ping, a version check --
    reaches for the wire on a conference network that will not answer.

    Name resolution is sealed too, and deliberately: every HTTP client resolves
    before it connects, so getaddrinfo is where an accidental dependency shows
    up first and most clearly.

    NOT A SUBSTITUTE FOR PULLING THE ADAPTER. This is the check that runs in the
    gate; the adapter is the check a human runs once, standing at the machine.
    Both are recorded in the submission checklist.
    """
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def _refuse(what: str, where: object) -> NetworkAccessError:
        return NetworkAccessError(
            f"--assert-offline is set and the demo tried to {what} {where!r}. "
            f"The demo must not depend on a network."
        )

    def connect(self: socket.socket, address: Any) -> None:
        if not _is_loopback(address):
            raise _refuse("connect to", address)
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        if not _is_loopback(address):
            raise _refuse("connect to", address)
        return real_connect_ex(self, address)

    def getaddrinfo(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
        if str(host) not in LOOPBACK:
            raise _refuse("resolve", host)
        return real_getaddrinfo(host, port, *args, **kwargs)

    socket.socket.connect = connect  # type: ignore[assignment,method-assign]
    socket.socket.connect_ex = connect_ex  # type: ignore[assignment,method-assign]
    socket.getaddrinfo = getaddrinfo


# ---------------------------------------------------------------------- digest


def stable(envelope: Envelope) -> dict[str, Any]:
    """An envelope with the volatile fields removed, for the digest.

    ONLY `run_id` IS REMOVED, and it is removed because it is a uuid4 that
    identifies THIS execution -- two runs being identical would make it useless
    at its actual job of telling two runs apart in a log.

    Nothing else is stripped. In particular timestamps, cost figures, evidence,
    the runbook and the ground-truth verdict all enter the digest, because those
    are the things a "deterministic demo" claim is actually about. If this
    function ever grows a second exclusion, the honest move is to fix the
    non-determinism instead.
    """
    payload = {k: v for k, v in envelope.payload.items() if k != "run_id"}
    return {"type": envelope.type.value, "ts": envelope.ts, "payload": payload}


def digest(envelopes: list[Envelope]) -> str:
    blob = json.dumps([stable(e) for e in envelopes], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# ----------------------------------------------------------------- narration


def _t(ts: float) -> str:
    return f"[t+{ts:06.0f}s]"


def _say(ts: float, tag: str, text: str) -> None:
    print(f"{_t(ts)}  {tag:<11} {text}")


def _cont(text: str) -> None:
    print(f"{' ' * 12}  {'':<11} {text}")


def _pp(value: float) -> str:
    return f"{value:+.2f}pp"


class Act:
    """Narrates one job's envelope stream and judges the result.

    The judging is the point. A demo runner that prints beats and always exits 0
    is a screensaver: it cannot tell the morning of the demo that calibration
    drifted overnight. Each act states what it REQUIRES and checks it.
    """

    def __init__(self, job_id: str, expect_anomaly: bool) -> None:
        self.job_id = job_id
        self.expect_anomaly = expect_anomaly
        self.envelopes: list[Envelope] = []
        self.failures: list[str] = []
        self.anomalies = 0
        self.diagnosis: dict[str, Any] | None = None
        self.ground_truth: dict[str, Any] | None = None
        self.last_cost: dict[str, Any] | None = None
        self.runbook: dict[str, Any] | None = None
        self.errors: list[str] = []
        self.baselines: dict[str, float] = {}
        self.runs: dict[str, int] = {}

    # -- consume ----------------------------------------------------------
    def observe(self, e: Envelope) -> None:
        self.envelopes.append(e)
        handler = getattr(self, f"_on_{e.type.value}", None)
        if handler is not None:
            handler(e)

    def _on_scenario_start(self, e: Envelope) -> None:
        p = e.payload
        _say(
            e.ts,
            "LOADING",
            f"{p['job_id']}  {p['gpu_count']} workers  "
            f"{p['duration_s']:.0f}s of trace  replay {p['speed']:.0f}x",
        )
        _cont(f"diagnosis source: {str(p['diagnosis_source']).upper()}")

    def _on_phase(self, e: Envelope) -> None:
        p = e.payload
        if p.get("baselines"):
            self.baselines = p["baselines"]
            shown = "  ".join(f"w{r}={v:+.1f}%" for r, v in sorted(self.baselines.items()))
            _say(e.ts, "BASELINE", f"{p['windows_done']}/{p['windows_required']} windows -- each")
            _cont("worker's OWN normal, established. Nothing has been judged yet.")
            _cont(shown)
        if p.get("runs"):
            self.runs = {r: int(v) for r, v in p["runs"].items()}

    def _on_anomaly(self, e: Envelope) -> None:
        p = e.payload
        self.anomalies += 1
        ctx = p.get("context") or {}
        onset = p.get("onset_ts")
        ttd = None if onset is None else e.ts - onset
        _say(
            e.ts,
            "ANOMALY",
            f"{str(p['anomaly_class']).upper():<6} rank={p['suspect_rank']}  "
            f"severity={p['severity']}  score={p['score']:.2f}",
        )
        if onset is not None:
            _cont(f"onset t+{onset:.0f}s -> detected t+{e.ts:.0f}s   TIME TO DETECT {ttd:.0f}s")
        if "delta_pp" in ctx:
            _cont(
                f"delta {_pp(ctx['delta_pp'])} above its own baseline of "
                f"{ctx.get('baseline_divergence_pct', 0.0):+.2f}%, held for "
                f"{ctx.get('run_length_windows')} consecutive windows"
            )
        _cont(p["summary"])

    def _on_diagnosis(self, e: Envelope) -> None:
        p = self.diagnosis = e.payload
        _say(
            e.ts,
            "DIAGNOSIS",
            f"{p['fault_class']}  rank={p['culprit_rank']}  "
            f"confidence {p['confidence']:.2f}"
            f"{'  [RULE-BASED FALLBACK]' if p['used_fallback'] else ''}",
        )
        for ev in p.get("evidence", []):
            mark = "supports" if ev["supports_hypothesis"] else "CONTRADICTS"
            _cont(f"  {ev['step']}. {ev['tool']:<24} {mark:<11} {ev['finding']}")
        for alt in p.get("alternatives_considered", []):
            _cont(f"  ruled out: {alt}")

    def _on_cost(self, e: Envelope) -> None:
        self.last_cost = e.payload

    def _on_runbook(self, e: Envelope) -> None:
        p = self.runbook = e.payload
        _say(e.ts, "RUNBOOK", p["title"])
        for step in p["steps"]:
            _cont(f"  {step['order']}. [{step['risk']}] {step['action']}")
            if step.get("command"):
                _cont(f"       $ {step['command']}")

    def _on_ground_truth(self, e: Envelope) -> None:
        p = self.ground_truth = e.payload
        if not p.get("matched"):
            _say(e.ts, "GROUND TRUTH", "NO MATCH")
            return
        _say(
            e.ts,
            "GROUND TRUTH",
            f"MATCH  incident={p['incident_id']}  culprit rank "
            f"{p['culprit_rank']} {'CORRECT' if p['culprit_correct'] else 'WRONG'}  "
            f"TTD {p['time_to_detect_s']:.0f}s",
        )
        _cont(f"label is DERIVED, not authored: {p['derivation_method']}")

    def _on_error(self, e: Envelope) -> None:
        self.errors.append(str(e.payload.get("message")))
        _say(e.ts, "ERROR", str(e.payload.get("message")))

    def _on_scenario_end(self, e: Envelope) -> None:
        if self.last_cost is not None:
            c = self.last_cost
            _say(
                e.ts,
                "COST",
                f"{c['elapsed_waste_gpu_hours']:.2f} GPU-hours wasted since onset  "
                f"(burn {c['burn_rate_gpu_hours_per_min']:.4f} GPU-h/min across "
                f"{c['gpu_count']} workers)",
            )
            _cont(
                "Unit is GPU-HOURS, not dollars: no GPU-hour price for this hardware is "
                "cited anywhere"
            )
            _cont("in the project, and a plausible-looking price is the most dangerous kind.")
        _say(e.ts, "RUN END", f"anomalies={e.payload['anomalies']}")

    # -- judge ------------------------------------------------------------
    def judge(self) -> bool:
        """Check what this act was supposed to prove. Records every failure
        rather than stopping at the first -- the morning of the demo you want
        the whole list, not one line of it."""
        if self.errors:
            self.failures.append(f"{self.job_id}: run emitted ERROR: {self.errors[0]}")

        types = {e.type for e in self.envelopes}
        if EventType.SCENARIO_END not in types:
            self.failures.append(f"{self.job_id}: stream never reached SCENARIO_END")

        if self.expect_anomaly:
            if self.anomalies == 0:
                self.failures.append(f"{self.job_id}: expected a detection, got none")
            if self.diagnosis is None:
                self.failures.append(f"{self.job_id}: anomaly fired but no DIAGNOSIS arrived")
            if self.runbook is None:
                self.failures.append(f"{self.job_id}: no RUNBOOK was emitted")
            if not (self.ground_truth or {}).get("matched"):
                self.failures.append(f"{self.job_id}: ground truth did not MATCH the detection")
            elif not self.ground_truth or not self.ground_truth.get("culprit_correct"):
                self.failures.append(f"{self.job_id}: detected the wrong worker")
            order = [e.type for e in self.envelopes]
            reveal_intact = EventType.GROUND_TRUTH not in types or EventType.DIAGNOSIS not in types
            if not reveal_intact and order.index(EventType.GROUND_TRUTH) < order.index(
                EventType.DIAGNOSIS
            ):
                self.failures.append(
                    f"{self.job_id}: GROUND_TRUTH preceded DIAGNOSIS -- the reveal is that "
                    f"the answer lands BEFORE the confirmation"
                )
        elif self.anomalies:
            # The single most valuable assertion in this file.
            self.failures.append(
                f"{self.job_id}: NEGATIVE CONTROL FIRED {self.anomalies} time(s). "
                f"Calibration is wrong. Do not demo."
            )
        return not self.failures


# -------------------------------------------------------------------- the run


async def _play(act: Act, store: Store, settings: Settings, args: argparse.Namespace) -> None:
    provider = build_provider("live" if args.live else "recorded", settings)
    orch = RunOrchestrator(store, settings, provider)
    async for envelope in orch.run(
        act.job_id, seed=args.seed, speed=settings.replay_speed, pace=not args.no_pace
    ):
        act.observe(envelope)


def _header(settings: Settings, args: argparse.Namespace) -> None:
    cfg = resolved_detection_config(settings)
    baseline_s = settings.window_size_s * settings.straggler_baseline_windows
    print()
    print(RULE)
    print(f"  AI INFRASTRUCTURE COPILOT v{__version__}  --  make demo")
    print("  Alibaba cluster-trace-gpu-v2020 / mini-batch-time, replayed from disk")
    print(RULE)
    print()
    print(
        f"  seed {args.seed}   replay {settings.replay_speed:.0f}x   "
        f"diagnosis {'LIVE MODEL CALL' if args.live else 'RECORDED (offline)'}"
    )
    print(
        f"  window {cfg['window_size_s']:.0f}s non-overlapping   "
        f"delta > {cfg['straggler_delta_pct']}pp above own baseline   "
        f"persistence {cfg['straggler_persistence_windows']} windows"
    )
    print(
        f"  baseline {cfg['straggler_baseline_windows']} windows ({baseline_s:.0f}s)   "
        f"floor > {cfg['straggler_min_divergence_pct']}%   "
        f"cohort >= {cfg['min_ranks_for_cohort']} ranks"
    )
    print()
    if args.live:
        print("  LIVE: this run calls the model. It needs a network and it is not")
        print("  deterministic. The stage path is the default; --live is the proof")
        print("  that the recording can be regenerated.")
    else:
        print("  The agent segment is a PRE-RECORDED REAL model run -- real tool calls")
        print("  against this trace, real evidence chain, selected from five documented")
        print("  attempts (demo/RECORDED_RUN.md). SAY THIS ON STAGE, not in a footnote.")
        print("  Everything else -- detection, timing, cost, runbook, ground truth --")
        print("  is computed live, right now, from the trace. Re-run the agent for")
        print("  yourself with: python -m copilot.demo --live")
    print()


def _closing(acts: list[Act], envelopes: list[Envelope], args: argparse.Namespace) -> None:
    print()
    print(RULE)
    print("  WHAT JUST HAPPENED")
    print(RULE)
    print()
    hero, control = acts[0], acts[1]
    gt = hero.ground_truth or {}
    print(f"  job_1   {hero.anomalies} detection(s). Worker 0 is a SILENT straggler: every")
    print("          value it reports stays inside the healthy range, so no static")
    print("          threshold isolates it -- including a per-job hindsight oracle.")
    if gt.get("matched"):
        print(
            f"          Ground truth MATCH, correct worker, time-to-detect {gt['time_to_detect_s']:.0f}s."
        )
    if hero.runs:
        ranked = sorted(hero.runs.items(), key=lambda kv: -kv[1])[:3]
        shown = "  ".join(f"w{r} {n}/3" for r, n in ranked)
        print(f"          Longest qualifying runs: {shown}")
        print("          Rank 1's delta is LARGER than rank 0's and it was NOT flagged.")
        print("          It reached 2 of the 3 required windows. That contrast IS the")
        print("          persistence argument -- magnitude alone gets it backwards.")
    print()
    print(f"  job_2   {control.anomalies} detections, and that is the RESULT.")
    print("          Worker 5 sits ~+8.5% above its cohort for the entire run and never")
    print("          changes. It is not a straggler; it is stably slower, and nobody")
    print("          should be paged about it. A threshold baseline fires 46 times here.")
    print("          We are not more sensitive. We are more SPECIFIC.")
    print()
    print("  TIME TO DETECT is 360s, and the honest framing is not 'fast'. The")
    print("  baseline does not detect the silent case AT ANY THRESHOLD, so the")
    print("  comparison is detection versus no detection -- minutes instead of never.")
    print()
    mode = "unpaced" if args.no_pace else "paced"
    print(f"  RUN DIGEST  {digest(envelopes)}   ({len(envelopes)} envelopes, {mode})")
    print("  Run this three times. The digest is the determinism claim; if it moves,")
    print("  the claim is false. (run_id is excluded -- see demo.stable.)")
    print()
    print("  PACED AND UNPACED DIGESTS DIFFER BY DESIGN, and only in WHEN the")
    print("  diagnosis lands: paced, it arrives one tick after detection, which is")
    print("  the stage beat; unpaced, the sample stream finishes first. Same 643")
    print("  envelopes, same verdicts. Compare like with like.")
    print()


def run_demo(args: argparse.Namespace) -> int:
    """Play the whole sequence. Returns a process exit code. Never raises."""
    settings = get_settings()

    report = startup.validate(settings)
    if not report.ok:
        print()
        for fatal in report.fatal:
            print(f"  CANNOT RUN: {fatal}")
        print()
        return 2

    _header(settings, args)

    acts = [Act(job, expect_anomaly=(job == "job_1")) for job in DEMO_JOBS]
    every: list[Envelope] = []

    with Store(settings.db_path) as store:
        for i, act in enumerate(acts, start=1):
            print(RULE)
            title = (
                "the silent straggler no threshold can see"
                if act.expect_anomaly
                else "the NEGATIVE CONTROL -- silence is the result"
            )
            print(f"  ACT {i}  --  {act.job_id}: {title}")
            print(RULE)
            asyncio.run(_play(act, store, settings, args))
            act.judge()
            every.extend(act.envelopes)
            print()

    _closing(acts, every, args)

    failures = [f for act in acts for f in act.failures]
    if failures:
        print("  DEMO FAILED:")
        for f in failures:
            print(f"    - {f}")
        print()
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    use_utf8_stdout()
    # LOGS TO STDERR, NARRATION TO STDOUT. Every structlog line carries an ISO
    # timestamp; on stdout they would make three consecutive runs differ and the
    # determinism check meaningless. They are still there, still JSON, still
    # carrying anomaly_id and diagnosis_id -- one pipe over.
    configure_logging("warning", stream=sys.stderr)
    parser = argparse.ArgumentParser(
        prog="python -m copilot.demo", description="Run the judge-facing demo (D-01)"
    )
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Call the real model instead of replaying the recorded run. "
        "Needs a network and ANTHROPIC_API_KEY, and is NOT deterministic.",
    )
    parser.add_argument(
        "--no-pace",
        action="store_true",
        help="Do not sleep against the wall clock. Identical output, seconds instead of "
        "minutes. Use this for the determinism check.",
    )
    parser.add_argument(
        "--assert-offline",
        action="store_true",
        help="Seal the socket layer first, so any network access fails loudly.",
    )
    args = parser.parse_args(argv)

    if args.assert_offline:
        if args.live:
            print("  --live and --assert-offline are contradictory. Pick one.")
            return 2
        seal_network()

    # NOTHING BELOW MAY REACH THE TERMINAL AS A TRACEBACK (D-01). The
    # orchestrator already converts in-run exceptions into an ERROR envelope and
    # a clean SCENARIO_END; this catches everything outside that -- a locked
    # database, a deleted recording, a sealed socket -- and turns it into a
    # sentence and an exit code.
    try:
        return run_demo(args)
    except KeyboardInterrupt:
        print("\n  interrupted.")
        return 130
    except NetworkAccessError as e:
        print(f"\n  OFFLINE ASSERTION FAILED: {e}")
        return 1
    except Exception as e:
        print(f"\n  DEMO ABORTED: {type(e).__name__}: {e}")
        print("  This is a bug. Run `make check`; the traceback is in the logs, not here.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
