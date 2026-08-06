"""The virtual clock.

THIS IS THE ONLY MODULE IN src/copilot/ ALLOWED TO CALL time.time().

Everything else receives timestamps. That rule is what makes runs deterministic,
seekable, and replayable at 60x speed -- and determinism is what makes the demo safe.

TODO T-06: implement.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from copilot.models import TelemetrySample

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator


class ReplayClock:
    """Maps virtual trace time to wall-clock time at a fixed speed multiplier."""

    def __init__(self, start_ts: float, speed: float = 60.0) -> None:
        self.start_ts = start_ts
        self.speed = speed
        self._virtual_now = start_ts

    @property
    def now(self) -> float:
        """Current virtual time, epoch seconds."""
        return self._virtual_now

    def advance_to(self, ts: float) -> float:
        """Move virtual time forward. Returns the wall-clock seconds to sleep to
        stay in sync at `speed`. Caller does the sleeping -- the clock stays pure.

        Never returns a negative sleep: trace time can jump backwards across a
        ragged boundary, and a negative sleep would make the caller busy-spin.
        """
        delta = ts - self._virtual_now
        self._virtual_now = max(self._virtual_now, ts)
        return max(0.0, delta / self.speed)


class ReplayEngine:
    """Streams a sample source through the clock at controlled speed.

    Deterministic under a fixed seed: same seed in, byte-identical stream out.
    Verified by tests/test_replay.py.
    """

    def __init__(self, samples: Iterator[TelemetrySample], speed: float = 60.0, seed: int = 1337):
        self.speed = speed
        self.seed = seed
        self._samples = samples

    def run(self) -> Iterator[TelemetrySample]:
        """Synchronous replay. Used by the headless CLI and the benchmark harness,
        where you want it to run as fast as possible with no sleeping.

        No clock, no sleeping, no randomness -- so it is deterministic by
        construction, not by seeding. The seed is carried for the async path and
        for reproducibility metadata.
        """
        yield from self._samples

    async def stream(self) -> AsyncIterator[TelemetrySample]:
        """Async replay honouring wall-clock pacing. Used by the API/WebSocket path,
        where the pacing IS the demo.

        THE ONLY PLACE IN src/copilot/ THAT SLEEPS AGAINST THE WALL CLOCK.
        """
        import asyncio

        clock: ReplayClock | None = None
        for sample in self._samples:
            if clock is None:
                clock = ReplayClock(start_ts=sample.ts, speed=self.speed)
            sleep_s = clock.advance_to(sample.ts)
            if sleep_s > 0:
                await asyncio.sleep(sleep_s)
            yield sample
