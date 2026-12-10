#!/usr/bin/env python3
"""What the legacy oracle is, said and held against what the spec names (#82).

  .venv/bin/python tools/oracle_identity.py [--legacy-root DIR] [--tree DIR] [--no-ask]

Every story is judged against the legacy firmware. The gate runs its simulator: a binary
built by hand from a tree that no version control of this repository keeps. Nothing under
build/ said which commit that tree was at, which commit the application frozen into the
binary names, or which binary ran (#82 measured it: the spec names 8eab8c3, the simulator
ran fa39eb7). This says the four facts, one line each, and holds them together:

  oracle.spec_names:       the legacy commit the spec names (spec/theme.json, rust/model/spec.json)
  oracle.legacy_tree:      the commit the legacy tree is at
  oracle.simulator_names:  the commit the application the simulator runs names (it is asked once)
  oracle.binary:           the SHA-256, the size and the time of the simulator binary

Exit 0 when they agree, 1 when they differ, 2 when one could not be read. Which of two
commits that differ is the reference is the owner's decision, not this tool's: it says that
they differ, and changes nothing.

Reads only, and starts the legacy simulator once (never with --no-ask). The simulator
opens fixed ports, so it is run inside a private network namespace (tools/netns-exec).

`tools/gate.sh` is one of the files of D1. This tool is written for a step of the gate
that waits for the owner's word; until then the gate does not call it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

HEX = re.compile(r"^[0-9a-f]+$")
PINS = (("spec/theme.json", "legacy_commit"), ("rust/model/spec.json", "legacy_commit"))


def git(root: Path, *args: str) -> str | None:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def ask(legacy_root: Path) -> dict:
    """What the running simulator says it runs: the question the harness asks at every start."""
    from specter_harness.legacy_sim import LegacySim

    with LegacySim(legacy_root=legacy_root, code="frozen") as sim:
        return dict(sim.identity_info if sim.identity_info is not None else sim.identity())


def alike(said, now) -> bool:
    """Whether two readings of one commit say the same: the same value, or the shorter a prefix
    of the longer where both are hexadecimal (git's short ids)."""
    if said == now:
        return True
    return isinstance(said, str) and isinstance(now, str) and HEX.fullmatch(said) and HEX.fullmatch(now) \
        and min(len(said), len(now)) >= 7 and (said.startswith(now) or now.startswith(said))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What the legacy oracle is, held against what the spec names.")
    parser.add_argument("--legacy-root", type=Path, help="the tree of the legacy firmware (default: the harness's)")
    parser.add_argument("--tree", type=Path, default=ROOT, help="the checkout whose spec is read (default: this one)")
    parser.add_argument("--no-ask", action="store_true", help="do not start the simulator: read the files only")
    args = parser.parse_args(argv)
    # stopped by a timeout or a Ctrl-C: the `with` of ask() ends, and the simulator is stopped with it
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    legacy_root = args.legacy_root
    if legacy_root is None:
        from specter_harness.legacy_sim import default_legacy_root
        legacy_root = default_legacy_root()
    lines: list[str] = []
    differ: list[str] = []
    unreadable: list[str] = []

    # the commit the spec names, in its source and in what is compiled from it
    pins = []
    for file, key in PINS:
        path = args.tree / file
        try:
            value = json.loads(path.read_text(encoding="utf-8")).get(key) if path.is_file() else None
        except (OSError, ValueError):
            value = None
        pins.append((file, value if isinstance(value, str) and HEX.fullmatch(value) and len(value) >= 7 else None))
    named = {value for _, value in pins}
    spec = named.pop() if len(named) == 1 and None not in named else None
    (first, second) = sorted(pins)
    if None in named:
        lines.append(f"oracle.spec_names: could not be read ({', '.join(file for file, _ in sorted(pins))} "
                     f"{'name no legacy commit' if len(named) == 0 else 'name no commit in ' + first[0]})")
        unreadable.append("the commit the spec names")
    elif spec is None:                  # two commits: a difference of the spec itself
        lines.append(f"oracle.spec_names: {first[1]} ({first[0]}), {second[1]} ({second[0]})")
        differ.append(f"{first[0]} names {first[1][:7]} and {second[0]} names {second[1][:7]}")
    else:
        lines.append(f"oracle.spec_names: {spec} ({', '.join(sorted(file for file, _ in pins))})")

    # the tree of the legacy firmware, and its binary
    from specter_harness.legacy_sim import tree_state

    head = git(legacy_root, "rev-parse", "HEAD")
    binary = legacy_root / "bin" / "micropython_unix"
    state = tree_state(legacy_root, binary.stat().st_mtime if binary.is_file() else None)
    if head is None:
        lines.append(f"oracle.legacy_tree: could not be read ({legacy_root} is no git tree)")
        unreadable.append("the commit the legacy tree is at")
    else:
        frozen = f", frozen {state['frozen']}" if "frozen" in state else ""
        lines.append(f"oracle.legacy_tree: {head} ({legacy_root}: src {state['src']}{frozen})")
    if state.get("src") == "modified":
        differ.append(f"{legacy_root} has changes under src/ that no commit names")
    if state.get("frozen") == "stale":
        differ.append(f"the binary is older than a file of {legacy_root} that it freezes")

    # what the simulator runs
    application = None
    if args.no_ask:
        lines.append("oracle.simulator_names: not asked")
    else:
        try:
            answer = ask(legacy_root)
        except Exception as error:        # the simulator is a process of another firmware: anything may go wrong
            lines.append(f"oracle.simulator_names: could not be read (the simulator: {type(error).__name__}: {error})")
            unreadable.append("the commit the application the simulator runs names")
        else:
            application = (answer.get("application") or {}).get("commit")
            lines.append(f"oracle.simulator_names: {application} ({answer.get('code')} application, "
                         f"asked of the simulator)")
            if answer.get("code") != "frozen":
                differ.append("the simulator loaded specter from the tree, not from its binary")

    if binary.is_file():
        data = binary.read_bytes()
        built = time.strftime("%Y-%m-%d %H:%M", time.localtime(binary.stat().st_mtime))
        lines.append(f"oracle.binary: sha256 {hashlib.sha256(data).hexdigest()} "
                     f"({binary}, {len(data)} bytes, built {built})")
    else:
        lines.append(f"oracle.binary: could not be read (there is no {binary})")
        unreadable.append("the simulator binary")

    if spec is not None and head is not None and not alike(head, spec):
        differ.append(f"the legacy tree is at {head[:7]} and the spec names {spec[:7]}")
    if spec is not None and application is not None and not alike(application, spec):
        differ.append(f"the application the simulator runs names {application[:7]} and the spec names {spec[:7]}")

    if differ:
        lines.append("oracle: DIFFERS: " + "; ".join(differ))
        code = 1
    elif unreadable:
        lines.append("oracle: could not be read: " + ", ".join(unreadable))
        code = 2
    else:
        lines.append("oracle: agree" + (" on what was read (the simulator was not asked)" if args.no_ask else ""))
        code = 0
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
