"""Unified `copilot` CLI (installed via pyproject scripts).

Convenience wrapper. The Makefile targets are the documented interface; this exists
for ad-hoc use.
"""

from __future__ import annotations

import typer

app = typer.Typer(help="AI Infrastructure Copilot", no_args_is_help=True)


@app.command()
def replay(scenario: str = "silent_straggler", seed: int = 1337) -> None:
    """Replay a scenario headlessly."""
    from copilot.replay import cli

    cli.main()


@app.command()
def bench(out: str = "bench/results/latest.json") -> None:
    """Run the benchmark harness."""
    from copilot.bench import harness

    harness.main()


@app.command()
def demo(seed: int = 1337) -> None:
    """Run the judge-facing demo."""
    from copilot import demo as d

    d.main()


if __name__ == "__main__":
    app()
