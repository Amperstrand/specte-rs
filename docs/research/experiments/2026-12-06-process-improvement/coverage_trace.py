#!/usr/bin/env python3
"""States a story reaches: what `tools/coverage.py` credits against what the spec model enters.

Usage: coverage_trace.py <tree>          (read-only; the tree's python/ and tools/ are imported)

`coverage.py` derives "states seen" from the transitions a story fires, looked up by the key
(from, action, argument). Two transitions can share a key and differ in guard and target; the
lookup credits the first. A host flow sets the state directly, without a transition. This script
replays every story with a model that records each assignment to its state and compares the sets.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(root / "python"), str(root / "tools")]
import coverage as Cov  # noqa: E402
import validate_spec  # noqa: E402
from specter_harness.spec import SpecModel, load_spec  # noqa: E402


def main() -> int:
    spec = load_spec()
    all_states = set(spec["states"])
    entered: set = set()

    class Traced(SpecModel):
        def __setattr__(self, name, value):
            if name == "state" and value:
                entered.add(str(value))
            object.__setattr__(self, name, value)

    validate_spec.SpecModel = Traced
    errors = 0
    for story in spec["stories"]:
        errors += bool(validate_spec.replay(spec, story))

    fired: list = []

    def factory(*a, **k):
        m = Cov.Recording(*a, **k)
        m.fired = fired
        return m

    validate_spec.SpecModel = factory
    for story in spec["stories"]:
        validate_spec.replay(spec, story)

    def targets(transitions) -> set:
        out = set()
        for t in transitions:
            out.add(t["from"])
            for n in (t.get("to"), t.get("push")):
                if n and not str(n).startswith("$"):
                    out.add(n)
        return out

    by_key = {Cov.key(t): t for t in spec["transitions"]}
    credited = {"boot"} | targets(by_key[k] for k in {Cov.key(t) for t in fired} if k in by_key)
    actual = {"boot"} | targets(fired)
    entered &= all_states
    credited &= all_states
    actual &= all_states
    shared = [k for k, n in __import__("collections").Counter(Cov.key(t) for t in spec["transitions"]).items() if n > 1]
    print(f"tree {root}")
    print(f"stories {len(spec['stories'])}, with errors in the spec model {errors}; transitions fired {len(fired)}")
    print(f"keys (from, action, argument) shared by several transitions: {len(shared)}")
    print(f"states credited by coverage.py {len(credited)}; targets of the transitions actually fired {len(actual)}; "
          f"states the model enters {len(entered)}")
    print("credited, never entered:", ", ".join(sorted(credited - entered)) or "none")
    print("entered, never credited:", ", ".join(sorted(entered - credited)) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
