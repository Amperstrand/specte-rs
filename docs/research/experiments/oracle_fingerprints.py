#!/usr/bin/env python3
"""What the gate trusts, and whether anything says so (IMP-001; M2 of 2026-12-09-rust-anything.md).

The gate judges three executors. The inputs inside the repository are checked against the
tree by the gate itself: the compiled spec, the generated suites, the port map. The inputs
outside it are not, and one of them is the reference every story is compared with: the
legacy tree, and the simulator binary its suite runs, which is built by hand and kept by no
version control.

One block per input: what it is now, what is expected of it, and a verdict.

  agrees    the same as what it is expected to be
  drift     something else than expected: the gate would run an oracle the spec does not name
  stale     a file of the repository that describes a state that is no longer the state of things
  unpinned  nothing says what it should be, so nothing can tell when it changes
  unknown   it could not be read

Reads only, and starts nothing. With --identity it starts the legacy simulator once and asks
it what it runs, which needs the ports of a private network namespace:

  python3 docs/research/experiments/oracle_fingerprints.py
  tools/netns-exec .venv/bin/python docs/research/experiments/oracle_fingerprints.py --identity

Exit status 1 when an input drifts or is stale.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.legacy_sim import LegacySim, default_legacy_root, newer_sources  # noqa: E402


@dataclass
class Row:
    name: str
    now: str
    expected: str
    verdict: str


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True).stdout.strip()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def ask_simulator() -> dict:
    """What the running simulator says it runs (the same question the harness asks at every start)."""
    with LegacySim() as sim:
        return dict(sim.identity_info)


def rows(identity: dict | None) -> list[Row]:
    out: list[Row] = []
    pin = read_json(ROOT / "spec" / "theme.json")["legacy_commit"]
    compiled = read_json(ROOT / "rust" / "model" / "spec.json")["legacy_commit"]
    out.append(Row("the commit the spec names as the legacy (spec/theme.json)", pin,
                   "the compiled spec says the same", "agrees" if pin == compiled else "drift"))

    root = default_legacy_root()
    binary = root / "bin" / "micropython_unix"
    head = git(root, "rev-parse", "HEAD")
    if not head:
        out.append(Row("the legacy tree the simulator runs", f"no git repository at {root}", pin, "unknown"))
        return out
    ahead = git(root, "rev-list", "--count", f"{pin}..HEAD") or "?"
    behind = git(root, "rev-list", "--count", f"HEAD..{pin}") or "?"
    changed = len(git(root, "diff", "--name-only", pin, "HEAD", "--", "src").splitlines())
    out.append(Row("the legacy tree the simulator runs",
                   f"{head[:12]} on {git(root, 'rev-parse', '--abbrev-ref', 'HEAD')}; {ahead} ahead of the pin, "
                   f"{behind} behind; {changed} file(s) under src/ differ from it",
                   f"{pin}: the commit the spec names", "agrees" if head.startswith(pin) else "drift"))

    dirty = git(root, "status", "--porcelain", "--", "src")
    out.append(Row("the legacy tree, src/ without uncommitted changes",
                   "clean" if not dirty else f"{len(dirty.splitlines())} file(s) modified", "clean",
                   "agrees" if not dirty else "drift"))

    if identity is not None:
        frozen, where = identity["application"]["commit"], "the running binary says so"
    else:
        info = root / "src" / "git_info.py"
        found = re.search(r"^COMMIT\s*=\s*['\"]([0-9a-f]+)['\"]", info.read_text(errors="replace") if info.is_file() else "", re.M)
        frozen, where = (found.group(1) if found else ""), f"read from {info}, which the build writes"
    out.append(Row("the commit the frozen application names", f"{frozen[:12] or 'not found'} ({where})",
                   f"{pin}: the commit the spec names",
                   "agrees" if frozen.startswith(pin) else ("drift" if frozen else "unknown")))

    if not binary.is_file():
        out.append(Row("the simulator binary (bin/micropython_unix)", f"missing: {binary}",
                       "a digest kept somewhere", "unknown"))
        return out
    data = binary.read_bytes()
    tracked = bool(git(root, "ls-files", "--", "bin/micropython_unix"))
    built = time.strftime("%Y-%m-%d %H:%M", time.localtime(binary.stat().st_mtime))
    if identity is not None and identity["binary"]["sha256"] == hashlib.sha256(data).hexdigest():
        built = identity["binary"]["built"]
    out.append(Row("the simulator binary (bin/micropython_unix)",
                   f"sha256 {hashlib.sha256(data).hexdigest()}, {len(data):,} bytes, built {built}; "
                   + ("in the tree of the legacy repository" if tracked else "kept by no version control"),
                   "a digest kept somewhere", "unpinned"))
    newer = newer_sources(root, binary.stat().st_mtime)
    out.append(Row("the frozen application is older than no file it freezes",
                   f"{len(newer)} file(s) newer than the binary" + (f", first {newer[0]}" if newer else ""),
                   "0", "agrees" if not newer else "drift"))

    legacy_map = read_json(ROOT / "spec" / "legacy-map.json")
    stories = sum(len(read_json(p)["stories"]) for p in sorted((ROOT / "spec" / "stories").glob("*.json")))
    kept = legacy_map["summary"]["stories"]
    out.append(Row("spec/legacy-map.json",
                   f"made from {legacy_map['legacy']['commit'][:12]}; {kept} stories",
                   f"{stories} stories, as spec/stories has",
                   "agrees" if kept == stories else "stale"))

    run = read_json(ROOT / "port" / "map.json").get("evidence", {}).get("gate_run")
    out.append(Row("port/map.json says which gate run proved its rows", f"gate_run {run}",
                   "the start of that run", "agrees" if run and run != "unknown" else "unknown"))

    named = [w.split("#")[0].strip() for w in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()]
    named = [w for w in named if w]
    pinned = [w for w in named if "==" in w]
    installed = sorted(p.name[:-len(".dist-info")] for p in (ROOT / ".venv").glob("lib/python3*/site-packages/*.dist-info")
                       if any(p.name.lower().startswith(re.split(r"[<>=!~ ]", w)[0].lower() + "-") for w in named))
    out.append(Row("the Python packages the suites run on (requirements.txt)",
                   f"{len(named)} named, {len(named) - len(pinned)} without a version; in .venv: {', '.join(installed) or 'none found'}",
                   "a version for each", "agrees" if len(pinned) == len(named) else "unpinned"))

    toolchain = sorted(p.name for p in (ROOT / "rust").glob("rust-toolchain*"))
    rustc = subprocess.run(["rustc", "--version"], capture_output=True, text=True).stdout.strip()
    out.append(Row("the Rust compiler",
                   f"{rustc or 'rustc is not on the path'}; "
                   + (f"pinned by rust/{toolchain[0]}" if toolchain else "no rust-toolchain file"),
                   "a rust-toolchain file", "agrees" if toolchain else "unpinned"))
    locked = bool(git(ROOT, "ls-files", "--", "rust/Cargo.lock"))
    out.append(Row("the Rust dependencies (rust/Cargo.lock)", "in the tree" if locked else "not in the tree",
                   "in the tree", "agrees" if locked else "drift"))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--identity", action="store_true",
                        help="start the legacy simulator once and ask it what it runs (needs tools/netns-exec)")
    args = parser.parse_args()
    identity = None
    if args.identity:
        try:
            identity = ask_simulator()
        except Exception as error:  # the simulator not starting is a result too
            print(f"the simulator could not be asked: {type(error).__name__}: {error}")
    table = rows(identity)
    counts: dict[str, int] = {}
    for r in table:
        counts[r.verdict] = counts.get(r.verdict, 0) + 1
        print(f"[{r.verdict}] {r.name}")
        print(f"{' ' * 12}now:      {r.now}")
        print(f"{' ' * 12}expected: {r.expected}")
    print()
    print(f"inputs: {len(table)}; " + ", ".join(f"{v} {n}" for v, n in sorted(counts.items())))
    return 1 if counts.get("drift") or counts.get("stale") else 0


if __name__ == "__main__":
    sys.exit(main())
