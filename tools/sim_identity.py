#!/usr/bin/env python3
"""What the legacy simulator of a gate run is, asked of the simulator before a suite runs on it.

Starts the simulator once, as the suites do (the root and the code that SPECTER_LEGACY_ROOT and
SPECTER_LEGACY_CODE name, else the defaults of the harness), asks it what it runs, stops it, and
prints the answer. tools/gate.sh copies the answer into build/gate.log, so that a run that
passed says which file it ran, with which digest, and which commit of the firmware its frozen
application names. The binary is built by hand in the legacy tree and kept by no version
control: nothing else says so.

    tools/netns-exec .venv/bin/python tools/sim_identity.py

Exit status 1, and no suite is run on it, when the simulator is not one a gate may judge on:

  - it does not start, or does not say where it loaded the application from;
  - it carries no frozen application, or the binary is older than a file it freezes
    (the harness refuses both at every start; here they end the gate before a suite runs);
  - the environment asks for the source tree of the firmware (SPECTER_LEGACY_CODE=source):
    the gate judges the frozen application;
  - the application names no commit, or src/ of the tree has uncommitted changes: what ran
    cannot be named by a commit.

The last line compares the commit the application names with the one the spec names
(spec/theme.json, legacy_commit) and says `agrees` or `drift`. The exit status does not depend
on it: which firmware is the reference is the owner's decision (#82), and until it is made the
gate writes the drift down.

tools/test_sim_identity.py tries this on a simulator that is not there.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.legacy_sim import LegacySim, default_code, default_legacy_root  # noqa: E402

# a commit as git names it: hexadecimal, at least the seven characters git prints
COMMIT = re.compile(r"^[0-9a-f]{7,40}$")


def spec_names() -> str:
    """The commit of the legacy firmware the spec names (spec/theme.json); empty when it cannot be read."""
    try:
        return json.loads((ROOT / "spec" / "theme.json").read_text(encoding="utf-8")).get("legacy_commit") or ""
    except (OSError, ValueError):
        return ""


def main() -> int:
    root, code = default_legacy_root(), default_code()
    if code != "frozen":
        print(f"legacy simulator: {root}: refused: SPECTER_LEGACY_CODE says {code}, and the gate judges "
              f"the frozen application")
        return 1
    try:
        with LegacySim() as sim:
            info = dict(sim.identity_info)
    except Exception as e:  # noqa: BLE001 - whatever kept the simulator from answering is the answer
        print(f"legacy simulator: {root}: refused: {e}")
        return 1
    binary, tree = info["binary"], info["tree"]
    firmware = info["application"]["commit"]
    named = spec_names()
    print(f"legacy simulator: {root} (frozen)")
    print(f"binary: {binary['path']}, {binary['bytes']} bytes, sha256 {binary['sha256']}, built {binary['built']}")
    print(f"firmware: {firmware}, the commit the frozen application names")
    print(f"tree: head {tree.get('head') or 'unknown'}, src {tree.get('src')}, "
          f"frozen application {tree.get('frozen')}")
    print(f"spec names: {named or 'nothing that can be read'} (spec/theme.json): "
          f"{'agrees' if named and firmware.startswith(named) else 'drift'}")
    if not COMMIT.match(firmware):
        print(f"refused: the frozen application names no commit ({firmware})")
        return 1
    if tree.get("src") != "clean":
        print(f"refused: src/ of {root} is {tree.get('src')}: what ran cannot be named by its commit")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
