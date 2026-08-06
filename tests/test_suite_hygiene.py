"""Tests about the tests.

One specific failure has already happened twice in this repo, in the same file:
a `pytest.raises(Exception)` wrapped around a block that raised AttributeError
for an unrelated reason (a Metric member that did not exist). The assertion
passed, the test reported green, and the behaviour it claimed to check was never
exercised. A test that cannot fail is worse than no test, because it is counted.

This guard is cheap and it runs in the gate.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).parent

#: Catching these tells you almost nothing: AttributeError, TypeError, ImportError
#: and NameError are all subclasses, so a typo in the test body satisfies the
#: assertion just as well as the behaviour under test.
TOO_BROAD = {"Exception", "BaseException"}


def _raises_targets(path: Path) -> list[tuple[int, str]]:
    """Every `pytest.raises(X)` / `raises(X)` in a file, as (lineno, X)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = (
            func.attr
            if isinstance(func, ast.Attribute)
            else func.id
            if isinstance(func, ast.Name)
            else None
        )
        if name != "raises" or not node.args:
            continue
        arg = node.args[0]
        if isinstance(arg, ast.Name):
            found.append((node.lineno, arg.id))
        elif isinstance(arg, ast.Tuple):
            for elt in arg.elts:
                if isinstance(elt, ast.Name):
                    found.append((node.lineno, elt.id))
    return found


@pytest.mark.parametrize("path", sorted(TESTS_DIR.glob("test_*.py")), ids=lambda p: p.name)
def test_no_bare_exception_assertions(path: Path) -> None:
    """Assert on the SPECIFIC exception, so a typo fails instead of passing."""
    offenders = [
        f"{path.name}:{lineno} catches `{name}`"
        for lineno, name in _raises_targets(path)
        if name in TOO_BROAD
    ]

    assert not offenders, (
        "pytest.raises must name a specific exception:\n  "
        + "\n  ".join(offenders)
        + "\nCatching Exception also catches AttributeError/TypeError/NameError, so a "
        "typo inside the block satisfies the assertion and the real check silently "
        "stops running."
    )


def test_the_guard_itself_detects_a_bare_raises(tmp_path: Path) -> None:
    """A guard that cannot fire is the same bug one level up."""
    sample = tmp_path / "test_sample.py"
    sample.write_text(
        "import pytest\ndef test_x():\n    with pytest.raises(Exception):\n        pass\n",
        encoding="utf-8",
    )

    assert ("Exception") in [name for _, name in _raises_targets(sample)]
