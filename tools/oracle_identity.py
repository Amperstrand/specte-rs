#!/usr/bin/env python3
"""What the legacy oracle is, said and held against what the spec names (#82).

  .venv/bin/python tools/oracle_identity.py [--legacy-root DIR] [--tree DIR] [--no-ask]

Every story is judged against the legacy firmware. The gate runs its simulator: a binary
built by hand from a tree that no version control of this repository keeps. Nothing under
build/ said which commit that tree was at, which commit the application frozen into the
binary names, or which binary ran (#82 measured it: the spec names 8eab8c3, the simulator
ran fa39eb7). This says four facts, one line each, and holds them together:

  oracle.spec_names:       the legacy commit the spec names (spec/theme.json, rust/model/spec.json)
  oracle.legacy_tree:      the commit the legacy tree is at, and whether what its build freezes
                           (src, manifests, f469-disco) has changes the commit does not name
  oracle.simulator_names:  the commit the application the simulator runs names (it is asked once)
  oracle.binary:           the SHA-256, the size and the time of the simulator binary

Exit 0 when they agree, 1 when they differ, 2 when one could not be read. A simulator whose
application names no commit names nothing that can be held against the spec: it is one that
could not be read (#166). --no-ask does not start the simulator: it judges what it reads, and
says so in its last line. Which of two commits that differ is the reference is the owner's
decision, not this tool's: it says that they differ, and changes nothing.

Reads only, and starts the legacy simulator once (never with --no-ask); the simulator is
stopped whatever comes of the question. The simulator opens fixed ports, so it is run
inside a private network namespace (tools/netns-exec).

`tools/gate.sh` is one of the files of D1. The gate calls this tool in its step "legacy oracle
is what the spec names" (#180), and since #166 holds the answer to what the step is for: the
step passes only when the tool ends with status 0, names the file and its digest, names the
commit of a frozen application that it asked of the simulator, and says "oracle: agree".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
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
FROZEN = ("src", "manifests", "f469-disco")      # what the unix build freezes (legacy_sim.py: FROZEN_SOURCES)


def git(root: Path, *args: str) -> str | None:
    """What git says, or None where it fails: a git that does not answer is no answer. The
    leading column of a line of `status --porcelain` is kept (a space is a state of the index)."""
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return done.stdout.rstrip("\n") if done.returncode == 0 else None


def ask(legacy_root: Path, code: str) -> dict:
    """What the running simulator says it runs: the question the harness asks at every start.
    The simulator is stopped whatever comes of the question, a stop by a timeout included."""
    from specter_harness.legacy_sim import LegacySim

    sim = LegacySim(legacy_root=legacy_root, code=code)
    try:
        sim.start()
        return dict(sim.identity_info if sim.identity_info is not None else sim.identity())
    finally:
        sim.stop()


def alike(said, now) -> bool:
    """Whether two readings of one commit say the same: the same value; or the shorter a prefix
    of the longer, where the shorter is a short id of git (at least 7 hexadecimal characters,
    and under 40: a whole id is 40, or 64 with SHA-256)."""
    if said == now:
        return True
    if not (isinstance(said, str) and isinstance(now, str) and HEX.fullmatch(said) and HEX.fullmatch(now)):
        return False
    short, long = sorted((said, now), key=len)
    return (len(short) >= 7 and len(long) <= 64 and (len(short) < 40 or len(short) == len(long))
            and long.startswith(short))


def shown(said: str, other: str) -> str:
    """A commit as two readings of it are told apart: at least 7 characters, and one more than
    the two have in common."""
    return said[:max(7, len(os.path.commonprefix([said, other])) + 1)]


def flat(error: BaseException) -> str:
    """An error in one line: a line of this tool's output is one fact."""
    return " ".join(str(error).split())[:200] or type(error).__name__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What the legacy oracle is, held against what the spec names.")
    parser.add_argument("--legacy-root", type=Path, help="the tree of the legacy firmware (default: the harness's)")
    parser.add_argument("--tree", type=Path, default=ROOT, help="the checkout whose spec is read (default: this one)")
    parser.add_argument("--no-ask", action="store_true", help="do not start the simulator: read the files only")
    args = parser.parse_args(argv)
    # stopped by a timeout or a Ctrl-C: ask() ends, and the simulator is stopped with it
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    from specter_harness.legacy_sim import default_code, default_legacy_root, newer_sources

    legacy_root = args.legacy_root if args.legacy_root is not None else default_legacy_root()
    code = default_code()                  # what the legacy suite of the gate runs (SPECTER_LEGACY_CODE)
    lines: list[str] = []
    differ: list[str] = []
    unreadable: list[str] = []

    # the commit the spec names, in its source and in what is compiled from it
    pins = []
    for file, key in PINS:
        path = args.tree / file
        value = None
        try:
            loaded = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            value = loaded.get(key) if isinstance(loaded, dict) else None
        except (OSError, ValueError):
            value = None
        pins.append((file, value if isinstance(value, str) and HEX.fullmatch(value) and len(value) >= 7 else None))
    named = {value for _, value in pins}
    spec = named.pop() if len(named) == 1 and None not in named else None
    missing = sorted(file for file, value in pins if value is None)
    if missing:
        names = " and ".join(missing)
        lines.append(f"oracle.spec_names: could not be read ({names} {'names' if len(missing) == 1 else 'name'} no "
                     f"legacy commit)")
        unreadable.append("the commit the spec names")
    elif spec is None:                     # two commits: a difference of the spec itself
        (first, second) = sorted(pins)
        lines.append(f"oracle.spec_names: {first[1]} ({first[0]}), {second[1]} ({second[0]})")
        differ.append(f"{first[0]} names {shown(first[1], second[1])} and {second[0]} names {shown(second[1], first[1])}")
    else:
        lines.append(f"oracle.spec_names: {spec} ({', '.join(sorted(file for file, _ in pins))})")

    # the tree of the legacy firmware: its commit, and whether what its build freezes is what the commit names
    head = git(legacy_root, "rev-parse", "HEAD")
    changes = git(legacy_root, "status", "--porcelain", "--", *FROZEN) if head is not None else None
    binary = legacy_root / "bin" / "micropython_unix"
    stale = binary.is_file() and bool(newer_sources(legacy_root, binary.stat().st_mtime))
    if head is None or changes is None:
        lines.append(f"oracle.legacy_tree: could not be read ({legacy_root} is no git tree, or git did not answer)")
        unreadable.append("the commit the legacy tree is at")
    else:
        frozen = ", frozen " + ("stale" if stale else "current")
        lines.append(f"oracle.legacy_tree: {head} ({legacy_root}: {', '.join(FROZEN[:-1])} and {FROZEN[-1]} "
                     f"{'changed' if changes else 'clean'}{frozen})")
        if changes:
            paths = ", ".join(line[3:].strip() for line in changes.splitlines()[:4])
            differ.append(f"{legacy_root} has changes under {', '.join(FROZEN[:-1])} and {FROZEN[-1]} that the commit "
                          f"does not name: {paths}")
    if head is not None and stale:
        differ.append(f"the binary is older than a file of {legacy_root} that it freezes")

    # what the simulator runs, and the binary it is
    application = ran = None
    if args.no_ask:
        lines.append("oracle.simulator_names: not asked")
    else:
        try:
            answer = ask(legacy_root, code)
        except Exception as error:        # the simulator is a process of another firmware: anything may go wrong
            lines.append(f"oracle.simulator_names: could not be read (the simulator: {type(error).__name__}: "
                         f"{flat(error)})")
            unreadable.append("the commit the application the simulator runs names")
        else:
            application = (answer.get("application") or {}).get("commit")
            ran = (answer.get("binary") or {}).get("sha256")
            if not isinstance(application, str) or not application:
                lines.append("oracle.simulator_names: could not be read (the simulator named no commit)")
                unreadable.append("the commit the application the simulator runs names")
                application = None
            else:
                lines.append(f"oracle.simulator_names: {application} ({answer.get('code')} application, "
                             f"asked of the simulator)")
    if code != "frozen":
        differ.append(f"the legacy suite would run the application of the tree, not the one frozen into the binary "
                      f"(SPECTER_LEGACY_CODE={code})")
    digest = None
    if binary.is_file():
        data = binary.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        built = time.strftime("%Y-%m-%d %H:%M", time.localtime(binary.stat().st_mtime))
        lines.append(f"oracle.binary: sha256 {digest} ({binary}, {len(data)} bytes, built {built})")
    else:
        lines.append(f"oracle.binary: could not be read (there is no {binary})")
        unreadable.append("the simulator binary")
    if digest is not None and ran is not None and digest != ran:
        differ.append(f"the simulator ran the binary of digest {ran[:12]} and the file is {digest[:12]}: it changed "
                      f"under the question")

    if spec is not None and head is not None and not alike(head, spec):
        differ.append(f"the legacy tree is at {shown(head, spec)} and the spec names {shown(spec, head)}")
    if spec is not None and application is not None and not alike(application, spec):
        differ.append(f"the application the simulator runs names {shown(application, spec)} and the spec names "
                      f"{shown(spec, application)}")
    if spec is not None and head is not None and git(legacy_root, "cat-file", "-e", f"{spec}^{{commit}}") is None:
        differ.append(f"the legacy tree has no commit {spec[:12]}: the spec names one it does not hold")

    if differ:
        lines.append("oracle: DIFFERS: " + "; ".join(differ))
        code_ = 1
    elif unreadable:
        lines.append("oracle: could not be read: " + ", ".join(unreadable))
        code_ = 2
    else:
        lines.append("oracle: agree" + (" on what was read (the simulator was not asked)" if args.no_ask else ""))
        code_ = 0
    print("\n".join(lines))
    return code_


if __name__ == "__main__":
    sys.exit(main())
