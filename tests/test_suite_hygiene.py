"""Tests about the tests.

FIVE tests in this repo have now been found passing for the wrong reason:

  1. `pytest.raises(Exception)` satisfied by an AttributeError from a Metric
     member that did not exist -- twice, in the same file.
  2. An orphan-count assertion made unfalsifiable by filtering the orphans out
     upstream of the query.
  3. An offline-path test that made LIVE API CALLS, because a field alias meant
     `Settings(anthropic_api_key="")` was silently ignored. It failed only if
     the network call succeeded.
  4. Two whole test modules that raised a COLLECTION error under `make
     test-fast` -- a collection error is not a test failure, so the suite
     reported green while those files never ran.
  5. `assert all(p.gpu_name == ctx.gpu_name for p in ctx.gpu_sharing_peers)`
     against a fixture whose worker had ZERO gpu-sharing peers. `all([])` is
     True. The test had never once exercised the behaviour it named.

That is not five coincidences, it is a property of the suite: **a test here is
counted before anyone checks it can fail.** These guards are the structural
answer, and they run in the gate.

A test that cannot fail is worse than no test, because it is counted.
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


# --------------------------------------------------------------- vacuous loops


def _unguarded_iterations(path: Path) -> list[tuple[int, str, str]]:
    """Assertions over a collection that pass when the collection is EMPTY.

    Two shapes, both silent:
        assert all(pred(x) for x in coll)     # all([]) is True
        for x in coll: assert pred(x)         # body never runs

    `any(...)` is deliberately NOT flagged: `any([])` is False, so an empty
    collection FAILS the assertion. It is already safe.

    A site counts as guarded when the same test asserts the collection is
    non-empty (`assert coll`, `len(coll)`, an equality against a literal) or
    skips. This is a heuristic, and it is meant to be: it should nag rather than
    be clever, because the fix -- one extra assert -- is nearly free.
    """
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    found: list[tuple[int, str, str]] = []

    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith("test_"):
            continue
        body = ast.get_source_segment(source, fn) or ""
        iterated: set[str] = set()

        for node in ast.walk(fn):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "all"
            ):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.comprehension):
                        iterated.add(ast.unparse(sub.iter))
            elif isinstance(node, ast.For) and any(isinstance(b, ast.Assert) for b in node.body):
                iterated.add(ast.unparse(node.iter))

        # Names bound to a literal list/tuple/set/dict IN THIS FUNCTION. Their
        # length is visible on the same screen as the assertion, so they cannot
        # become unexpectedly empty without someone editing the literal.
        literals = {
            t.id
            for node in ast.walk(fn)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.List | ast.Tuple | ast.Set | ast.Dict)
            for t in node.targets
            if isinstance(t, ast.Name)
        }

        for coll in iterated:
            if coll.startswith(("range(", "[", "(")) or coll[0].isdigit():
                continue  # literals and range() are never unexpectedly empty
            root = coll.split(".")[0].split("(")[0].split("[")[0]
            if root in literals:
                continue
            guarded = any(
                token in body
                for token in (
                    f"assert {coll}",
                    f"len({coll})",
                    f"assert {root}",
                    f"len({root})",
                    f"{coll} ==",
                    f"{root} ==",
                    "pytest.skip",
                )
            )
            if not guarded:
                found.append((fn.lineno, fn.name, coll))
    return found


@pytest.mark.parametrize("path", sorted(TESTS_DIR.glob("test_*.py")), ids=lambda p: p.name)
def test_no_assertions_that_an_empty_collection_would_satisfy(path: Path) -> None:
    """MEASURED: `test_gpu_sharing_requires_same_machine_and_gpu_name` asserted a
    property of every gpu-sharing peer of a worker that had none. It passed for
    the entire life of the file without ever running its own predicate."""
    offenders = [
        f"{path.name}:{lineno} {name} iterates `{coll}`"
        for lineno, name, coll in _unguarded_iterations(path)
    ]

    assert not offenders, (
        "These assertions pass when the collection is empty:\n  "
        + "\n  ".join(offenders)
        + "\nAssert the collection is non-empty first. Otherwise the day the "
        "collection becomes empty -- a regression, a bad fixture, a filter moved "
        "upstream -- the test goes green instead of red."
    )


def test_the_vacuous_guard_itself_fires(tmp_path: Path) -> None:
    """And does not fire on the guarded form, or on `any`."""
    bad = tmp_path / "test_bad.py"
    bad.write_text(
        "def test_x(c):\n    assert all(i > 0 for i in c.items)\n",
        encoding="utf-8",
    )
    good = tmp_path / "test_good.py"
    good.write_text(
        "def test_x(c):\n    assert c.items\n    assert all(i > 0 for i in c.items)\n",
        encoding="utf-8",
    )
    any_is_safe = tmp_path / "test_any.py"
    any_is_safe.write_text(
        "def test_x(c):\n    assert any(i > 0 for i in c.items)\n",
        encoding="utf-8",
    )

    assert [c for _, _, c in _unguarded_iterations(bad)] == ["c.items"]
    assert _unguarded_iterations(good) == []
    assert _unguarded_iterations(any_is_safe) == []


# ------------------------------------------------------- permanently-skipped


def _unconditional_skips(path: Path) -> list[tuple[int, str, str]]:
    """`pytest.skip(...)` as a bare statement in a test body -- i.e. one that
    fires on EVERY run, not a conditional skip on a missing fixture."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    found: list[tuple[int, str, str]] = []

    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith("test_"):
            continue
        # A `return` means there is a success path that exits before the skip --
        # the "search the trace for a qualifying case, skip if the data has
        # none" pattern. That skip carries information and is honest; it fires
        # only when the dataset genuinely lacks the case.
        if any(isinstance(n, ast.Return) for n in ast.walk(fn)):
            continue
        for stmt in fn.body:  # top level of the body only, so `if x: skip()` is fine
            if (
                isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Call)
                and isinstance(stmt.value.func, ast.Attribute)
                and stmt.value.func.attr == "skip"
            ):
                reason = ""
                if stmt.value.args and isinstance(stmt.value.args[0], ast.Constant):
                    reason = str(stmt.value.args[0].value)
                found.append((fn.lineno, fn.name, reason))
    return found


@pytest.mark.parametrize("path", sorted(TESTS_DIR.glob("test_*.py")), ids=lambda p: p.name)
def test_no_test_is_permanently_skipped(path: Path) -> None:
    """A `pytest.skip("T-12")` placeholder left behind after T-12 shipped.

    MEASURED: 11 such tests were sitting in the suite -- 6 guarding label
    derivation (T-12, complete) and 5 guarding the threshold baseline (T-13,
    complete, skipping on a "T-36" that is not in the roadmap at all). They
    describe exactly the properties those modules must hold, and they had never
    run once.

    A skipped test is a TODO wearing the costume of coverage. Implement it or
    delete it; do not let it sit in the count.
    """
    offenders = [
        f"{path.name}:{lineno} {name} always skips ({reason!r})"
        for lineno, name, reason in _unconditional_skips(path)
    ]

    assert not offenders, (
        "These tests skip unconditionally on every run:\n  "
        + "\n  ".join(offenders)
        + "\nImplement them or delete them. A conditional skip on a genuinely "
        "absent fixture is fine -- put the condition in an `if` or a "
        "`pytest.mark.skipif`, so the skip carries information."
    )
