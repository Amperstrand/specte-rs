#!/usr/bin/env python3
"""One manifest for one authoritative run, read from what the run left behind.

  .venv/bin/python tools/manifest.py DIR                     the manifest of the run in DIR, as JSON
  .venv/bin/python tools/manifest.py DIR --out FILE          and written to FILE
  .venv/bin/python tools/manifest.py DIR --record LEDGER     and one line appended to LEDGER
  .venv/bin/python tools/manifest.py --check MANIFEST [--tree DIR] [--legacy-root DIR] [--image FILE]
                                                            does the manifest say what this tree says?

A gate leaves `build/gate.log`, `build/robot-*/output.xml`, `build/gate-cargo-test.log`,
`build/gate-board-host-test.log` and `build/gate-board-check.log`, one check of the firmware
since 2026-12-13: the default image of `specte-board`, asked with no feature beyond the
defaults (`features` says what the name of a log says, never what the crate's defaults are). A
`gate-board-check-wallet.log` is what a gate of an earlier tree left, which checked a second
image with `--features wallet`: it is read beside the `gate.log` of such a gate, and named under
`not_of_this_run` beside any other. Its step of the loopback (since 2026-12-12) leaves
`build/gate-loopback.log` and `build/loopback-shadow/` beside them: the record of that step is
its one line in `gate.log`, and those files are read no further. Since 2026-12-13 the gate runs
two Robot executors, the spec model and the legacy simulator: a `robot-rust/output.xml` under
`build/` is what a gate of an earlier tree left, and is named under `not_of_this_run`.
`rust/board/tools/build_image.py` leaves `image.json`. The journeys leave `journey.json`, the
table of the host `commands.json`, `hw_worker.py` `board.json`, and a run of the story suites
(`tools/run_stories.py`) a log whose last line is its summary. Each says part of what another
hand needs to check a result: the tree and the commit, the revision of the legacy oracle as the
spec names it and as the running simulator names it, the digest of the simulator binary, the
revision of the spec, the toolchain, the lock, the suites with their counts, the executor and
the crypto backend. This reads a directory and writes one manifest in JSON that names each.

Three rules, and the tool is worth nothing without them:

- Every field says the file it was read from (`from`), and where in the file. A field that
  several files state is written once with every file, when they agree.
- What a run did not leave is `null` with the reason (`why`). Never a guess, and never the
  value of another run: nothing is filled from the checkout the tool runs in, from another
  directory, or from what a run of yesterday said. `made_in` is the one fact about the checkout
  the manifest was made in, it is named as such, and it fills no field of the run.
- Nothing here judges anything. The verdicts are the run's own (`ok`, the status of a test, a
  line of a log); this counts them. A skipped test is counted as skipped, never as passed, and
  files that say two things give no value and say so (`readings` holds each).

A directory where no record of a run can be read is refused (exit 2): a manifest of nulls would
read as a record. A file that carries the name of a record and not its shape, outside or
inside, is named under `refused` and reads no further; the rest of the run is read all the
same, so that a red gate gets its record too.

`tools/gate.sh` writes its log into `build/` and removes only what it writes again. A gate.log
says what is its own under its directory: a Robot output is of the gate when the log names its
target and the output began after the log (both are the wall-clock of the machine of the run),
and any other file this tool would read under that directory is not (an `image.json` that
`build_image.py` put there, the output of a target the gate did not run). Those are named under
`not_of_this_run`. Without a `gate.log` nothing tells the files of one run from those of
another: a directory holds one run, or its manifest mixes them. A Robot suite is never said
complete: Robot prints a summary line after each suite of a step, so one it left early ends
like a whole one; where the executors of one gate ran the same generated suites, the one with
fewer tests is said so. The step of the loopback prints one line for its whole run, after the
tool ended, so its suite is said complete.

`--record` appends one line of JSON and rewrites nothing (the manner of `tools/timings.py`).
`--check` compares the manifest with a checkout (`--tree`, `.` by default) and, with
`--legacy-root`, with the legacy tree and its simulator binary, and with `--image`, with the
SHA-256 of an image file: it names each fact that agrees,
each that differs, each the manifest does not state, and each that could not be compared because
the tree, the root or the file is not there. Exit 1 when one differs, 2 when nothing could be
compared or an input is refused. Where the manifest was made is a note (`note`), and counts for
nothing: it is no fact of the run. That the running simulator names another commit than
the spec is a difference like any other here (#82 measured it): which of the two is the
reference is the owner's decision, not this tool's.

No file that judges or reports the work changes here. `tools/gate.sh` is not run.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

SHA256 = re.compile(r"^[0-9a-f]{64}$")
HEX = re.compile(r"^[0-9a-f]+$")
GATE_HEAD = re.compile(r"^gate run mode=(\w+) at=(\S+)")
ROBOT_STEP = re.compile(r"^== Robot: target=(\w+)")
LOOPBACK_STEP = re.compile(r"^== Loopback: ")
ROBOT_SUMMARY = re.compile(r"^(\d+) tests, (\d+) passed, (?:(\d+) skipped, )?(\d+) failed$")
CARGO_RESULT = re.compile(
    r"^test result: (?P<verdict>ok|FAILED)\. "
    r"(?P<passed>\d+) passed; (?P<failed>\d+) failed"
    r"(?:; (?P<ignored>\d+) ignored(?:; (?P<measured>\d+) measured)?)?"
)
CARGO_ERROR = re.compile(r"^error(?:\[E\d+\])?:")
CARGO_WARNING = re.compile(r"^warning(?:\[[^\]]+\])?:")
CARGO_LOGS = {
    "gate-cargo-test.log": ("cargo:cargo-test", "cargo-test"),
    "gate-board-host-test.log": ("cargo:board-host-test", "board-host-test"),
}
FIRMWARE_CHECK_LOGS = {
    "gate-board-check.log": ("board-check", ()),
    "gate-board-check-wallet.log": ("board-check-wallet", ("wallet",)),
}
LEGACY_LINE = re.compile(r"^legacy ([0-9a-f]{40}): \d+ UX items")
COVERAGE = {"stories": re.compile(r"^stories: (\d+)"),
            "transitions": re.compile(r"^transitions: \d+/(\d+) fired"),
            "states": re.compile(r"^states: \d+/(\d+) seen")}
STORY_LINE = re.compile(
    r"^(?P<story>\S+)\s+(?P<verdict>PASS|FAIL|SKIP)\s+(?P<done>\d+)/(?P<steps>\d+) steps\s+(?P<seconds>[\d.]+) s"
    r"|^(?P<not_run>\S+)\s+NONE\s+(?:not run:|\d+ steps\s+[\d.]+ s)"
)
COUNTS = ("tests", "passed", "failed", "skipped", "other")
ROBOT_NOTE = "nothing says whether the suite ran to its end: Robot prints a summary line after each suite of " \
             "a step, so one it left early ends like a whole one"
SKIP_DIRS = {"target", ".git", "node_modules", "__pycache__", ".venv"}
LOG_BYTES = 5_000_000
VERDICT = {True: "PASS", False: "FAIL"}
STORY_OK = {True: "passed", False: "failed", "skip": "skipped"}

# why a fact is null, by fact: said in the manifest, so that null never reads as "not looked for"
WHY = {
    "run.began": "no file of the run says when it began",
    "run.result": "no file of the run says what it came to",
    "run.mode": "no file of the run says in which mode it ran",
    "tree.commit": "no file of the run names the commit of the checkout it ran in (image.json does; "
                   "tools/gate.sh writes none into build/)",
    "tree.tree": "no file of the run names the tree of the checkout it ran in (image.json does; "
                 "tools/gate.sh writes none into build/)",
    "tree.differs": "no file of the run says whether the checkout differed from its commit (image.json does)",
    "oracle.spec_names": "no file of the run says which legacy commit the spec names (a device says it "
                         "in identity.spec, and the log of a gate in the line of its legacy map)",
    "oracle.simulator_names": "no file of the run says which commit the frozen application of the "
                              "simulator names (the harness keeps identity_info, and the gate's legacy "
                              "suite writes none of it)",
    "oracle.legacy_tree": "no file of the run says at which commit the tree of the legacy simulator is",
    "oracle.binary": "no file of the run says the digest of the simulator binary (bin/micropython_unix)",
    "spec.revision": "no executor said which spec it ran (a device says it in identity.spec)",
    "spec.shape": "no file of the run counts the states, the transitions and the stories of the spec "
                  "(the gate's log does, in the lines of tools/coverage.py)",
    "toolchain.rustc": "no file of the run names the compiler (image.json does; the gate writes none)",
    "toolchain.cargo": "no file of the run names cargo (image.json does)",
    "toolchain.pin": "no file of the run names the channel of the toolchain (image.json does, from "
                     "rust/board/rust-toolchain.toml)",
    "lock": "no file of the run carries the digest of a lock file (image.json does: rust/board/Cargo.lock)",
    "crypto.backend": "no file of the run says which crypto backend ran (a device says it in identity.crypto)",
    "image.sha256": "no file of the run carries the SHA-256 of the image (image.json and the image_expected "
                    "of a run on a device do; a run of the story suites keeps no digest of what the board ran)",
    "image.crc32": "no file of the run carries the CRC of the image",
    "image.bytes": "no file of the run carries the length of the image",
}


class Refused(ValueError):
    """A file that is not what its name says: no manifest is written from it."""


def read_json(path: Path, *keys: str) -> dict:
    """The JSON object of a file, which has to hold `keys`: a file of another shape is refused."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Refused(f"{path.name}: not JSON ({error})") from None
    if not isinstance(data, dict) or any(key not in data for key in keys):
        raise Refused(f"{path.name}: not a record of this kind (no {' and no '.join(keys)})")
    return data


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def moment(text) -> dt.datetime | None:
    """A moment as a file of the run writes it, with its offset where the file has one; None
    where it is not a moment."""
    try:
        return dt.datetime.fromisoformat(str(text))
    except ValueError:
        return None


def when(text) -> dt.datetime | None:
    """The wall-clock of a moment. `date -Is` writes it with the offset of the machine of the
    run, and Robot writes it alone; both are the wall-clock of one machine. So the offset is
    dropped and nothing is converted: the manifest reads the same in every zone."""
    found = moment(text)
    return found.replace(tzinfo=None) if found is not None else None


def git(where: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(where), *args], capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"git {' '.join(args)} in {where}: {(done.stderr or done.stdout).strip()}")
    return done.stdout.strip()


class Readings:
    """Every reading of every fact in one directory, each with the file it came from."""

    def __init__(self, directory: Path):
        self.directory = directory
        self.facts: dict[str, list[tuple[object, str]]] = {}
        self.kinds: list[str] = []
        self.suites: dict[str, dict] = {}
        self.checks: dict[str, dict] = {}
        self.executors: dict[str, dict] = {}
        self.gates: list[dict] = []      # every gate.log: its directory, when it began, the targets of its Robot steps
        self.beside: list[dict] = []     # files under the directory that another run left
        self.refused: list[dict] = []    # files with the name of a record and not its shape

    def source(self, path: Path, where: str) -> str:
        return f"{path.relative_to(self.directory)}:{where}"

    def named(self, path: Path, why: str) -> dict:
        name = path.relative_to(self.directory).as_posix()
        for prefix in (f"{path}: ", f"{path.name}: "):
            if why.startswith(prefix):
                why = why[len(prefix):]
        return {"file": name, "why": why}

    def restore(self, before) -> None:
        """What a reader wrote of a file that turned out unreadable is taken back: a file named
        under `refused` leaves nothing in the run."""
        self.facts, self.kinds, self.suites, self.checks, self.executors, self.gates, self.beside = before

    def gate_of(self, path: Path) -> dict | None:
        """The gate log in the nearest directory up from `path`; None where there is none."""
        found = [gate for gate in self.gates if gate["directory"] in path.parents]
        return max(found, key=lambda gate: len(gate["directory"].parts), default=None)

    def state(self, name: str, value, source: str) -> None:
        """One file says that the fact `name` has this value. A file that says nothing of it
        is no reading, and no disagreement."""
        if value is not None:
            self.facts.setdefault(name, []).append((value, source))

    def one(self, name: str) -> dict:
        """A fact the files agree on, once, with every file; no value where they disagree or
        nothing says it, and why."""
        readings = self.facts.get(name, [])
        if not readings:
            return {"value": None, "why": WHY[name]}
        if len({json.dumps(value, sort_keys=True) for value, _ in readings}) > 1:
            return {"value": None, "why": "the files disagree", "readings": self.many(name)["value"]}
        return {"value": readings[0][0], "from": [source for _, source in readings]}

    def many(self, name: str) -> dict:
        """A fact that each file states for itself: when a part of the run began, what it came to."""
        readings = [{"value": value, "from": source} for value, source in self.facts.get(name, [])]
        return {"value": readings} if readings else {"value": None, "why": WHY[name]}

    def suite(self, key: str, name: str, kind: str, source: str, counts: dict, **more) -> None:
        """One reading of the counts of one suite (`key` tells suites of one name apart). A
        second file that speaks of the same suite is a second reading: counts that agree give
        one entry with both files, and counts that differ give no counts. `complete` is said
        by a reading that can say it; a `why` is that of the last reading that gave one."""
        entry = self.suites.setdefault(key, {"name": name, "kind": kind, "from": [], "readings": []})
        if kind != entry["kind"]:
            raise Refused(f"{source}: a {kind} here, and a {entry['kind']} under the same name")
        entry["from"].append(source)
        entry["readings"].append(counts)
        complete = more.pop("complete", None)
        if complete is not None:          # a suite read whole in one file and cut in another is cut
            entry["complete"] = bool(complete) and entry.get("complete", True)
        if entry.get("complete") is True:   # whole: the why of a reading that was not is stale
            entry.pop("why", None)
        for field, value in more.items():
            if value is None:
                entry.pop(field, None)
            else:
                entry[field] = value

    def settle_robot(self) -> None:
        """The Robot suites of one gate run the same generated suites on their executors, and its
        step of the loopback replays the same stories: one with fewer tests than the others did
        not run to its end (nothing else says so)."""
        for gate in self.gates:
            keys = [key for key in (*gate["targets"], *(["loopback"] if gate["loopback"] else [])) if key in self.suites]
            sizes = {key: self.settled(self.suites[key])["tests"] for key in keys}
            top = max((size for size in sizes.values() if size is not None), default=None)
            if top is None:
                continue
            for key, size in sizes.items():
                if size is not None and size < top:
                    others = " and ".join(other for other in keys if sizes[other] == top)
                    self.suites[key].update(complete=False, why=f"{size} tests here and {top} on {others}: fewer than "
                                                               f"the other executors of this gate ran, so this one "
                                                               f"did not run to its end")

    def executor(self, name: str, source: str, **said) -> None:
        entry = self.executors.setdefault(name, {"name": name, "from": []})
        entry["from"].append(source)
        for key, value in said.items():
            if value is None:
                continue
            if key in entry and entry[key] != value:
                entry[key] = {"disagree": [entry[key], value]}
            else:
                entry.setdefault(key, value)

    def manifest(self) -> dict:
        return {
            "manifest": 1,
            "kinds": sorted(set(self.kinds)),
            "run": {"began": self.many("run.began"), "result": self.many("run.result"),
                    "mode": self.one("run.mode")},
            "tree": {name: self.one(f"tree.{name}") for name in ("commit", "tree", "differs")},
            "oracle": {name: self.one(f"oracle.{name}")
                       for name in ("spec_names", "simulator_names", "legacy_tree", "binary")},
            "spec": {name: self.one(f"spec.{name}") for name in ("revision", "shape")},
            "toolchain": {name: self.one(f"toolchain.{name}") for name in ("rustc", "cargo", "pin")},
            "lock": self.one("lock"),
            "suites": [dict(self.settled(entry), **({"note": ROBOT_NOTE} if entry["kind"] == "robot" else {}))
                       for _, entry in sorted(self.suites.items())],
            "checks": [self.checks[name] for name in sorted(self.checks)],
            "executors": [self.executors[name] for name in sorted(self.executors)],
            "crypto": {"backend": self.one("crypto.backend")},
            "image": {name: self.one(f"image.{name}") for name in ("sha256", "crc32", "bytes")},
            "not_of_this_run": self.beside,
            "refused": self.refused,
        }

    @staticmethod
    def settled(entry: dict) -> dict:
        """One suite: what every reading says, or that the readings differ."""
        out = {key: value for key, value in entry.items() if key != "readings"}
        out["from"] = entry["from"]
        said = [{key: reading.get(key) for key in COUNTS} for reading in entry["readings"]]
        if all(reading == said[0] for reading in said) and None not in said[0].values():
            out.update(said[0])
            if out.get("complete") is True:
                out.pop("why", None)
        else:
            out.update({key: None for key in COUNTS})
            out["why"] = "the readings disagree" if len({json.dumps(s, sort_keys=True) for s in said}) > 1 \
                else entry["readings"][0].get("why", "no counts")
            if len({json.dumps(s, sort_keys=True) for s in said}) > 1:
                out["readings"] = [{"from": source, **reading} for source, reading in zip(entry["from"], said)]
        return out


def robot_counts(statuses) -> dict:
    """The counts of tests from their statuses: PASS, FAIL and SKIP are counted as themselves,
    and any other status as other. A skip is never a pass."""
    counted = Counter(status.upper() if isinstance(status, str) else "?" for status in statuses)
    other = sum(count for status, count in counted.items() if status not in ("PASS", "FAIL", "SKIP"))
    return {"tests": sum(counted.values()), "passed": counted["PASS"], "failed": counted["FAIL"],
            "skipped": counted["SKIP"], "other": other}


def summary_counts(line: str) -> dict:
    """The counts of a summary line of Robot. Robot prints `N skipped` only when a test was
    skipped (`TotalStatistics.message`), so a line without it says that none was."""
    found = ROBOT_SUMMARY.match(line)
    if not found:
        raise Refused(f"not a summary line of Robot: {line!r}")
    return {"tests": int(found.group(1)), "passed": int(found.group(2)), "skipped": int(found.group(3) or 0),
            "failed": int(found.group(4)), "other": 0}


def said_device(run: Readings, path: Path, data: dict) -> str:
    """What a record of a device says that the run came to, and the device itself: its identity
    from `!identity`, the spec it names, the crypto backend, the image it was held against."""
    say = lambda where: run.source(path, where)  # noqa: E731
    identity = data.get("identity") if isinstance(data.get("identity"), dict) else {}
    expected = data.get("image_expected") if isinstance(data.get("image_expected"), dict) else {}
    if data.get("began"):
        run.state("run.began", data["began"], say("began"))
    if "ok" in data:
        run.state("run.result", VERDICT.get(data["ok"], "UNFINISHED"), say("ok"))
    run.state("oracle.spec_names", identity.get("spec"), say("identity.spec"))
    run.state("spec.revision", identity.get("spec"), say("identity.spec"))
    run.state("crypto.backend", identity.get("crypto"), say("identity.crypto"))
    run.state("image.sha256", expected.get("sha256"), say("image_expected.sha256"))
    for key in ("crc32", "bytes"):
        run.state(f"image.{key}", (identity.get("image") or {}).get("crc32" if key == "crc32" else "bytes"),
                  say(f"identity.image.{key}"))
        run.state(f"image.{key}", expected.get(key), say(f"image_expected.{key}"))
    run.executor("loopback" if data["target"] == "loopback" else
                 "board" if str(data["target"]).startswith("rfc2217://") else str(data["target"]), say("target"),
                 board=identity.get("board"), chip=identity.get("chip"), entropy=identity.get("entropy"),
                 wallet=identity.get("wallet"), renderer=identity.get("renderer"), profile=identity.get("profile"))


def read_gate_log(run: Readings, path: Path) -> None:
    """`gate.log`: when the gate ran and in which mode, what it came to, its Robot steps, its
    step of the loopback, and what it counted of the spec."""
    lines = path.read_text(errors="replace").splitlines()
    head = GATE_HEAD.match(lines[0]) if lines else None
    if head is None:
        raise Refused(f"{path.name}: the first line does not say when the gate ran")
    run.kinds.append("gate")
    stamp = moment(head.group(2))
    gate = {"file": path.relative_to(run.directory).as_posix(), "path": path, "directory": path.parent,
            "began": when(head.group(2)), "stamp": stamp if stamp is not None and stamp.tzinfo else None,
            "targets": {}, "steps": {}, "failed_checks": {}, "fw_step_finished": False, "loopback": None}
    run.gates.append(gate)
    run.state("run.began", head.group(2), run.source(path, "1"))
    run.state("run.mode", head.group(1), run.source(path, "1"))
    results = [number for number, line in enumerate(lines, 1) if line.startswith("== gate result: ")]
    if results:
        run.state("run.result", lines[results[-1] - 1].split(": ", 1)[1], run.source(path, str(results[-1])))
    else:
        run.state("run.result", "UNFINISHED", run.source(path, "no line '== gate result'"))
    shape, numbers = {}, []
    for number, line in enumerate(lines, 1):
        for key, pattern in COVERAGE.items():
            if key not in shape and pattern.match(line):
                shape[key], numbers = int(pattern.match(line).group(1)), numbers + [number]
        inventory = LEGACY_LINE.match(line)
        if inventory:
            run.state("oracle.spec_names", inventory.group(1),
                      run.source(path, f"{number}: the commit of the legacy inventory of the tree"))
    if shape:
        run.state("spec.shape", shape, run.source(path, f"lines {', '.join(map(str, numbers))}"))
    target = summary = kind = None
    in_fw_step = False

    def close() -> None:
        """A Robot step, or the step of the loopback, ends at the next step of the gate: what its
        last summary line said is its verdict."""
        nonlocal target, summary, kind
        if target and summary:
            said = run.source(path, f"{summary[1]}: the last summary line of the step")
            # the loopback prints one line for its whole run, after the tool ended
            run.suite(target, target, kind, said, summary_counts(summary[0]),
                      **({"complete": True} if kind == "loopback" else {}))
        target, summary, kind = None, None, None

    for number, line in enumerate(lines, 1):
        if in_fw_step and line.startswith("== "):
            gate["fw_step_finished"] = True
            in_fw_step = False
        step = ROBOT_STEP.match(line)
        loopback = LOOPBACK_STEP.match(line)
        if step:
            close()
            target, kind = step.group(1), "robot"
            gate["targets"][target] = number
            run.executor(target, run.source(path, str(number)))
        elif loopback:
            close()
            target, kind = "loopback", "loopback"
            run.kinds.append("loopback")
            gate["loopback"] = number
            gate["steps"]["gate-loopback.log"] = number
            run.executor("loopback", run.source(path, str(number)))
        elif line.startswith("== "):
            close()
            if line.startswith("== Rust model replays the stories"):
                gate["steps"]["gate-cargo-test.log"] = number
            elif line.startswith("== rust/board: the host tests"):
                gate["steps"]["gate-board-host-test.log"] = number
            elif line.startswith("== rust/board: the firmware checks"):
                gate["steps"]["gate-board-check.log"] = number
                if "with and without the wallet" in line:
                    gate["steps"]["gate-board-check-wallet.log"] = number
                in_fw_step = True
        elif in_fw_step:
            if line.startswith("GATE FAILED: firmware check (wallet)"):
                gate["failed_checks"]["gate-board-check-wallet.log"] = (number, line)
            elif line.startswith("GATE FAILED: firmware check ("):
                gate["failed_checks"]["gate-board-check.log"] = (number, line)
        elif target and ROBOT_SUMMARY.match(line):
            summary = (line, number)
    close()


def gate_owns_aux_log(run: Readings, path: Path) -> tuple[bool, dict | None]:
    gate = run.gate_of(path)
    if gate is None:
        return True, None
    if path.parent != gate["directory"]:
        run.beside.append(run.named(path, f"not beside {gate['file']}: the gate writes {path.name} next to gate.log"))
        return False, gate
    if path.name not in gate["steps"]:
        run.beside.append(run.named(path, f"not a step of {gate['file']}: the gate ran no step for {path.name}"))
        return False, gate
    try:
        stale = gate["stamp"] is not None and path.stat().st_mtime < gate["stamp"].timestamp()
    except OSError:
        stale = False
    if stale:
        run.beside.append(run.named(path, f"older than {gate['file']}: an earlier gate left it"))
        return False, gate
    return True, gate


def read_cargo_test(run: Readings, path: Path) -> None:
    owned, gate = gate_owns_aux_log(run, path)
    if not owned:
        return
    lines = path.read_text(errors="replace").splitlines()
    matches = [found for line in lines if (found := CARGO_RESULT.match(line)) is not None]
    error_lines = sum(1 for line in lines if CARGO_ERROR.match(line))
    key, name = CARGO_LOGS[path.name]
    if not matches and not error_lines:
        if gate is None:
            raise Refused(f"{path.name}: no 'test result:' or error lines")
        run.kinds.append("cargo")
        run.suite(key, name, "cargo", run.source(path, "no 'test result:' lines"),
                  {"tests": 0, "passed": 0, "failed": 0, "skipped": 0, "other": 0},
                  suites=0, ignored=0, complete=False, why="no 'test result:' lines in cargo log")
        return
    run.kinds.append("cargo")
    if not matches:
        run.suite(key, name, "cargo", run.source(path, f"{error_lines} error lines, no 'test result:' lines"),
                  {"tests": 0, "passed": 0, "failed": 0, "skipped": 0, "other": 0},
                  suites=0, ignored=0, errors=error_lines, complete=False,
                  why="cargo exited with errors before running any test suite")
        return
    passed = sum(int(m.group("passed")) for m in matches)
    failed = sum(int(m.group("failed")) for m in matches)
    ignored = sum(int(m.group("ignored") or 0) for m in matches)
    measured = sum(int(m.group("measured") or 0) for m in matches)
    failed_suites = sum(1 for m in matches if m.group("verdict") != "ok")
    counts = {"tests": passed + failed + ignored + measured, "passed": passed, "failed": failed,
              "skipped": ignored, "other": measured}
    extra = {"suites": len(matches), "ignored": ignored}
    if failed_suites:
        extra["failed_suites"] = failed_suites
    if error_lines:
        extra["errors"] = error_lines
    run.suite(key, name, "cargo", run.source(path, f"{len(matches)} 'test result:' lines"), counts, **extra)


def read_firmware_check(run: Readings, path: Path) -> None:
    owned, gate = gate_owns_aux_log(run, path)
    if not owned:
        return
    lines = path.read_text(errors="replace").splitlines()
    name, features = FIRMWARE_CHECK_LOGS[path.name]
    errors = sum(1 for line in lines if CARGO_ERROR.match(line))
    warnings = sum(1 for line in lines if CARGO_WARNING.match(line))
    sources = [run.source(path, "cargo check output")]
    failed_in_gate = gate["failed_checks"].get(path.name) if gate is not None else None
    if failed_in_gate is not None:
        sources.append(run.source(gate["path"], str(failed_in_gate[0])))
        status, why = "FAIL", failed_in_gate[1]
    elif errors > 0:
        status, why = "FAIL", f"{errors} error line(s) in {path.name}"
    elif gate is not None and gate["fw_step_finished"]:
        sources.append(run.source(gate["path"], str(gate["steps"][path.name])))
        status, why = "PASS", None
    elif gate is not None:
        status, why = None, f"{gate['file']} did not finish the firmware checks step"
    else:
        status, why = None, "no errors in log; cargo check exit status is not in this file"
    run.kinds.append("cargo-check")
    entry = {"name": name, "kind": "cargo-check", "target": "thumbv7em-none-eabihf",
             "features": list(features), "status": status, "errors": errors, "warnings": warnings,
             "from": sources}
    if why is not None:
        entry["why"] = why
    run.checks[name] = entry


def read_robot(run: Readings, path: Path) -> None:
    """One `output.xml` of Robot: the executor its devices were started with (the messages of
    `Start Device`), the counts of its tests by their status, when the suite began."""
    try:
        try:
            root = ET.parse(path).getroot()
        except (OSError, ET.ParseError) as error:
            raise Refused(f"{path.name}: not the output of Robot ({error})") from None
        suite = root.find("suite")
        if suite is None or suite.find("status") is None:
            raise Refused(f"{path.name}: no suite with a status")
        tests = list(root.iter("test"))
        targets = Counter(match.group(1) for match in
                          (re.search(r"Starting device target=(\S+)", message.text or "") for message in root.iter("msg"))
                          if match)
        if len(targets) != 1:
            raise Refused(f"{path.name}: its devices were started with the targets {dict(targets) or 'none'}")
    except Refused as error:
        gate = run.gate_of(path)
        try:      # broken and older than the gate: an earlier run left it, and it is not this run's to refuse
            stale = gate is not None and gate["stamp"] is not None \
                and path.stat().st_mtime < gate["stamp"].timestamp()
        except OSError:
            stale = False
        if not stale:
            raise
        run.beside.append(run.named(path, f"older than {gate['file']}: an earlier gate left it, and it reads no "
                                          f"further ({error})"))
        return
    name = targets.most_common(1)[0][0]
    start = suite.find("status").get("start")
    gate = run.gate_of(path)
    if gate is not None:      # gate.sh removes only what it writes again: the rest is of an earlier gate
        if name not in gate["targets"]:
            run.beside.append(run.named(path, f"not a step of {gate['file']}: the gate ran no Robot suite of {name}"))
            return
        if gate["began"] is not None and when(start) is not None and when(start) < gate["began"]:
            run.beside.append(run.named(path, f"older than {gate['file']} ({start[:19]} is before "
                                              f"{gate['began'].isoformat(timespec='seconds')}): an earlier gate left it"))
            return
    run.kinds.append("robot")
    statuses = [test.find("status").get("status") if test.find("status") is not None else "?" for test in tests]
    run.suite(name, name, "robot", run.source(path, "the status of every test"), robot_counts(statuses),
              start=start, robot=root.get("generator"), statuses=dict(sorted(Counter(statuses).items())))
    run.executor(name, run.source(path, "the messages 'Starting device target=…'"))


def read_image(run: Readings, path: Path) -> None:
    """`image.json` of build_image.py: the commit and the tree of the checkout, the toolchain,
    the digest of the lock file, the figures of the image."""
    data = read_json(path, "commit", "tree", "toolchain", "lock", "image", "built")
    if not HEX.fullmatch(str(data["commit"])) or not HEX.fullmatch(str(data["tree"])) \
            or not SHA256.fullmatch(str(data["lock"])):
        raise Refused(f"{path.name}: commit, tree or lock is not a hash")
    say = lambda where: run.source(path, where)  # noqa: E731
    run.kinds.append("image")
    run.state("run.began", data["built"], say("built"))
    run.state("tree.commit", data["commit"], say("commit"))
    run.state("tree.tree", data["tree"], say("tree"))
    run.state("tree.differs", data.get("differs"), say("differs"))
    run.state("toolchain.rustc", data["toolchain"], say("toolchain"))
    run.state("toolchain.cargo", data.get("cargo"), say("cargo"))
    run.state("toolchain.pin", (data.get("pin") or {}).get("channel"), say("pin.channel"))
    run.state("lock", {"file": "rust/board/Cargo.lock", "sha256": data["lock"]}, say("lock"))
    for key in ("sha256", "crc32", "bytes"):
        run.state(f"image.{key}", data["image"].get(key), say(f"image.{key}"))


def read_journey(run: Readings, path: Path) -> None:
    """`journey.json` of journey.py: the device it drove, the image it held it against, and the
    journeys with the checks of the host."""
    data = read_json(path, "journeys", "target")
    if any(key in data and not isinstance(data[key], list) for key in ("journeys", "probes")):
        raise Refused(f"{path.name}: journeys or probes is not a list")
    run.kinds.append("journeys")
    said_device(run, path, data)
    stopped = {"complete": False, "why": f"the run stopped at an error: {str(data['error'])[:160]}"} \
        if "error" in data else {"complete": True}
    journeys = [journey for journey in data["journeys"] + data.get("probes", []) if isinstance(journey, dict)]
    verdicts = Counter(VERDICT.get(journey.get("ok"), "other") if "known" not in journey else "known"
                       for journey in journeys)
    checks = Counter(str(value) for journey in journeys for value in (journey.get("checks") or {}).values())
    run.suite("journeys", "journeys", "journeys", run.source(path, "journeys"),
                             {"tests": len(journeys), "passed": verdicts["PASS"], "failed": verdicts["FAIL"],
                "skipped": 0, "other": verdicts["other"] + verdicts["known"]},
               known_fail=verdicts["known"], checks=dict(sorted(checks.items())), **stopped,

              note="other: journeys with no verdict of their own, and those that fail as known (a defect "
                   "the port still has: journey.py counts them against no exit code); a journey is never skipped")


def read_commands(run: Readings, path: Path) -> None:
    """`commands.json` of commands.py: the device, the image, and every request of the host
    with the checks the host made of the answer."""
    data = read_json(path, "requests", "identity", "target_kind")
    if not isinstance(data["requests"], list) or not all(isinstance(r, dict) for r in data["requests"]):
        raise Refused(f"{path.name}: requests is not a list of records")
    run.kinds.append("host table")
    said_device(run, path, {**data, "target": data["target_kind"]})
    requests = data["requests"]
    checks = Counter(str(value) for request in requests for value in (request.get("checks") or {}).values())
    verdicts = Counter(verdict_of(request.get("checks")) for request in requests)
    run.suite("host commands", "host commands", "host table", run.source(path, "requests"),
              {"tests": len(requests), "passed": verdicts["passed"], "failed": verdicts["failed"],
               "skipped": 0, "other": verdicts["other"]},
              checks=dict(sorted(checks.items())),
              note="other: requests with a check the host did not judge, and requests with no check (a scan, a file "
                   "of wallet software)")


def verdict_of(checks) -> str:
    """What the checks of one request of the host came to: passed only where every check is
    true, failed where one is false, and anything else (a check not judged) is neither."""
    values = list((checks or {}).values()) if isinstance(checks, dict) else []
    if any(value is False for value in values):
        return "failed"
    return "passed" if values and all(value is True for value in values) else "other"


def read_worker(run: Readings, path: Path) -> None:
    """`board.json` of hw_worker.py: the console it took, the image it held the board against,
    what the board ran before, and whether the worker came to an error."""
    data = read_json(path, "began", "image", "console")
    run.kinds.append("worker")
    say = lambda where: run.source(path, where)  # noqa: E731
    before = data.get("before") if isinstance(data.get("before"), dict) else {}
    run.executor("board", say("console"), before=(before.get("identity") or {}).get("image"),
                 boots=data.get("boots"))
    run.state("run.began", data["began"], say("began"))
    journey = data.get("journey") if isinstance(data.get("journey"), dict) else {}
    if data.get("error"):                 # the worker writes board.json in a finally: no error is no pass
        run.state("run.result", "FAIL", say("error"))
    elif "ok" in journey:
        run.state("run.result", VERDICT.get(journey["ok"], "UNFINISHED"), say("journey.ok"))
    run.state("image.sha256", data["image"].get("sha256"), say("image.sha256"))


def suite_log(path: Path) -> dict | None:
    """The log of a run of the story suites: `summary` is the last line of the run when it
    ended, None where it did not end in this file, and `lines` the verdict of every story as
    the run printed it. None where the file is no such log."""
    if path.stat().st_size > LOG_BYTES:
        return None
    lines = path.read_text(errors="replace").splitlines()
    found = [{"story": match["story"] or match["not_run"], "verdict": match["verdict"] or "NONE"}
             for match in map(STORY_LINE.match, lines) if match]
    last = next((line for line in reversed(lines) if line.strip()), "")
    summary = None
    if last.startswith("{"):
        try:
            summary = json.loads(last)
        except ValueError:
            summary = None
        if not is_summary(summary):
            summary = None          # a run in progress ends on a story line, as a log of the console does
    if summary is None and len(found) < 3:
        return None
    return {"summary": summary, "lines": found}


def is_summary(data) -> bool:
    """The last line of a run of the story suites: what tools/run_stories.py prints at its end."""
    return isinstance(data, dict) and {"target", "suite", "stories", "passed"} <= set(data)


def read_suite_log(run: Readings, path: Path) -> None:
    """The log of `tools/run_stories.py`: its target, its counts read three ways (the `ok` of
    every story of the summary, the four counts of the summary, the lines of the log), and the
    identity of the board or of the simulator it ran."""
    log = suite_log(path)
    if log is None:
        return
    say = lambda where: run.source(path, where)  # noqa: E731
    summary, lines = log["summary"], log["lines"]
    if summary is not None and (not is_summary(summary) or not isinstance(summary["stories"], dict)):
        raise Refused(f"{path.name}: its last line is not the summary of tools/run_stories.py")
    run.kinds.append("story suite")
    by_line = Counter(line["verdict"] for line in lines)
    from_lines = {"tests": len(lines), "passed": by_line["PASS"], "failed": by_line["FAIL"],
                  "skipped": by_line["SKIP"], "other": by_line["NONE"]}
    name = path.stem if summary is None else str(summary["suite"])
    target = "the log" if summary is None else str(summary["target"])
    key = f"{target}:{name}"
    stories = {} if summary is None else summary["stories"]
    # the traces of this run: a run writes one per story it ran, named after the story and the target;
    # a directory that was the --out of a run before holds that run's too (run_stories.py cleans nothing)
    ids = set(stories) if summary is not None else {line["story"] or line["not_run"] for line in lines}
    traces = next((folder for folder in (path.parent / "traces", path.parent / path.stem / "traces")
                   if folder.is_dir()), None)
    kept = None
    if traces is not None:
        found = [item for item in traces.glob("*.json") if not item.name.endswith(".layout.json")
                 and item.name.rsplit(".", 2)[0] in ids]
        kept = {"files": len(found), "of": len(ids), "in": traces.relative_to(run.directory).as_posix()}
    if summary is None:
        run.suite(key, name, "story suite", say("its lines"), from_lines, complete=False, target=target,
                  traces=kept, why="no summary line: the run did not end here, or its end is not in this file")
        return
    by = Counter(STORY_OK.get(story.get("ok"), "other") for story in stories.values())
    said = {"tests": len(stories), "passed": by["passed"], "failed": by["failed"], "skipped": by["skipped"],
            "other": by["other"]}
    if "verdict" in summary:            # what tools/run_stories.py says when it ran nothing (exit 2)
        run.state("run.result", str(summary["verdict"]), say("summary.verdict"))
    ended = {"complete": True} if "verdict" not in summary else {"complete": False, "why": str(summary["verdict"])}
    said_more = {"summary.stories: the ok of every story": said,
                 "summary: passed, failed, skipped, not_judged": {"tests": len(stories), "passed": summary.get("passed"),
                                                                  "failed": summary.get("failed"),
                                                                  "skipped": summary.get("skipped"),
                                                                  "other": summary.get("not_judged")},
                 "the lines of the log": from_lines}
    for where, counts in said_more.items():
        run.suite(key, name, "story suite", say(where), counts, target=target, traces=kept, **ended)
    identity = summary.get("identity") if isinstance(summary.get("identity"), dict) else {}
    run.executor(str(summary["target"]), say("summary.target"),
                 **({"board": identity["board"]} if "board" in identity else {}))
    if "spec" in identity:
        for fact in ("oracle.spec_names", "spec.revision"):
            run.state(fact, identity["spec"], say(f"summary.identity.spec"))
    simulator = summary.get("simulator") if isinstance(summary.get("simulator"), dict) else {}
    if simulator:
        run.state("oracle.simulator_names", (simulator.get("application") or {}).get("commit"),
                  say("summary.simulator.application.commit"))
        run.state("oracle.legacy_tree", simulator.get("tree"), say("summary.simulator.tree"))
        run.state("oracle.binary", simulator.get("binary"), say("summary.simulator.binary"))
        run.executors[str(summary["target"])]["code"] = simulator.get("code")


READERS = {
    "gate.log": read_gate_log,
    "output.xml": read_robot,
    "image.json": read_image,
    "commands.json": read_commands,
    "board.json": read_worker,
    "gate-cargo-test.log": read_cargo_test,
    "gate-board-host-test.log": read_cargo_test,
    "gate-board-check.log": read_firmware_check,
    "gate-board-check-wallet.log": read_firmware_check,
}
GATE_READERS = (read_robot, read_cargo_test, read_firmware_check)


def files_under(directory: Path) -> list[Path]:
    """Every file under the directory, in a fixed order, outside the directories that are no run."""
    found = []
    for base, dirs, names in os.walk(directory):
        dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
        found += [Path(base) / name for name in sorted(names)]
    return found


def reader_of(path: Path):
    """The reader of a file, by its name; None where the file is no record of a run."""
    if path.name in READERS:
        return READERS[path.name]
    if path.suffix == ".json" and "journey" in path.name:
        return read_journey
    if path.suffix == ".log" and suite_log(path) is not None:
        return read_suite_log
    return None


def read(run: Readings, path: Path, reader) -> None:
    """One record. One that carries the name of a record and not its shape, outside or inside,
    is named under `refused` and reads no further; the rest of the run is read all the same,
    so that a red gate gets its record too."""
    before = copy.deepcopy((run.facts, run.kinds, run.suites, run.checks, run.executors, run.gates, run.beside))
    try:
        reader(run, path)
    except Refused as error:
        run.restore(before)
        run.refused.append(run.named(path, str(error)))
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        run.restore(before)
        run.refused.append(run.named(path, f"no shape this tool knows ({type(error).__name__}: {error})"))


def gate_owns_loopback_file(gate: dict, path: Path) -> bool:
    """Whether `path` is what the step of the loopback of `gate` left: the log of its run, or a
    file under the directory its tool wrote to. It is read no further: the record of the step is
    its line in gate.log."""
    relative = path.relative_to(gate["directory"])
    return "gate-loopback.log" in gate["steps"] and (
        relative.as_posix() == "gate-loopback.log" or relative.parts[0] == "loopback-shadow")


def collect(directory: Path) -> Readings:
    """Every record of the run under the directory. What another run left there is named
    under `not_of_this_run`, and is read no further. A directory where no record could be
    read is refused."""
    run = Readings(directory)
    files = files_under(directory)
    for path in files:                  # the gate logs first: they say what else under their directory is theirs
        if path.name == "gate.log":
            read(run, path, read_gate_log)
    for path in files:
        if path.name == "gate.log":
            continue
        gate = run.gate_of(path)
        if gate is not None and gate_owns_loopback_file(gate, path):
            continue
        reader = reader_of(path)
        if reader is None:
            continue
        if gate is not None and reader not in GATE_READERS:
            run.beside.append(run.named(path, f"under the directory of {gate['file']}, and the gate writes no {path.name}"))
            continue
        read(run, path, reader)
    if not run.kinds:
        named = "; ".join(f"{entry['file']}: {entry['why']}" for entry in run.refused)
        raise ValueError(f"{directory}: no file of a run here could be read (looked for gate.log, output.xml, "
                         f"image.json, journey.json, commands.json, board.json and the log of a story suite{'; ' + named if named else ''})")
    run.settle_robot()
    return run


def made_in(directory: Path) -> dict:
    """The checkout the run directory is in, read when the manifest is made: a fact about the
    manifest, and no fact of the run."""
    try:
        head, tree = git(directory, "rev-parse", "HEAD", "HEAD^{tree}").splitlines()
        return {"value": {"commit": head, "tree": tree, "dirty": git(directory, "status", "--porcelain").splitlines()},
                "from": f"git rev-parse HEAD in {directory}, when the manifest was made"}
    except ValueError:
        return {"value": None, "why": f"{directory} is in no git checkout"}


def alike(said, now) -> bool:
    """Whether two readings of one commit say the same: the same value, or the shorter a prefix
    of the longer where both are hexadecimal of seven characters or more (git's short ids: the
    simulator names its tree by twelve)."""
    if said == now:
        return True
    return isinstance(said, str) and isinstance(now, str) and HEX.fullmatch(said) and HEX.fullmatch(now) \
        and min(len(said), len(now)) >= 7 and (said.startswith(now) or now.startswith(said))


def load_manifest(path: Path) -> dict:
    """A manifest this tool wrote; anything else is refused."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"{path}: not JSON ({error})") from None
    if not isinstance(data, dict) or data.get("manifest") != 1:
        raise ValueError(f"{path}: not a manifest of this tool (no 'manifest': 1)")
    return data


def fact_at(manifest: dict, *path: str) -> dict | None:
    """The fact at a path of the manifest: a dict with a `value`, or None where there is none."""
    node = manifest
    for part in path:
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node if isinstance(node, dict) and "value" in node else None


def itself(value):
    """A fact's value as it is."""
    return value


def field(name: str):
    """The value of a key of a fact's value (a dict), or None."""
    return lambda value: value.get(name) if isinstance(value, dict) else None


def the_pins(tree: Path) -> list[tuple[str, str | None]]:
    """The legacy commit the spec of a checkout names: in its source (`spec/theme.json`) and in
    what is compiled from it (`rust/model/spec.json`)."""
    pins = []
    for file, key in (("spec/theme.json", "legacy_commit"), ("rust/model/spec.json", "legacy_commit")):
        path = tree / file
        try:
            pins.append((str(path), json.loads(path.read_text(encoding="utf-8")).get(key) if path.is_file() else None))
        except (OSError, ValueError):
            pins.append((str(path), None))
    return pins


def check(manifest: dict, tree: Path | None, legacy_root: Path | None, image: Path | None = None) -> list[str]:
    """One line per fact compared: `agree`, `DIFFERS`, or `not said` where the manifest states
    nothing. A fact whose own files disagree is compared reading by reading."""
    rows: list[str] = []

    def compare(label: str, fact: dict | None, against, where: str, pick=itself, note=False) -> None:
        if not isinstance(fact, dict):
            return
        found = fact["readings"] if fact.get("readings") else [fact]
        for reading in found:
            said = pick(reading.get("value"))
            name = label if len(found) == 1 else f"{label} [{reading.get('from')}]"
            now = None if said is None else against(said) if callable(against) else against
            if said is None:
                rows.append(f"not said  {name}: {fact.get('why') or 'null in the manifest'}")
            elif now is None:
                rows.append(f"not compared  {name}: {where}")
            elif note:                    # where the manifest was made is no fact of the run
                rows.append(f"note      {name}: the manifest was made in {said}" + ("" if alike(said, now)
                             else f"; {where} {now}"))
            elif alike(said, now):
                rows.append(f"agree     {name}: {said}")
            else:
                rows.append(f"DIFFERS   {name}: the manifest says {said}; {where} {now}")

    if tree is not None:
        head, tree_hash = git(tree, "rev-parse", "HEAD", "HEAD^{tree}").splitlines()
        compare("made_in.commit", fact_at(manifest, "made_in"), head, f"{tree} is at", field("commit"), note=True)
        compare("made_in.tree", fact_at(manifest, "made_in"), tree_hash, f"the tree of {tree} is", field("tree"),
                note=True)
        compare("tree.commit", fact_at(manifest, "tree", "commit"), head, f"{tree} is at")
        compare("tree.tree", fact_at(manifest, "tree", "tree"), tree_hash, f"the tree of {tree} is")
        pins = the_pins(tree)
        for name in ("oracle.spec_names", "spec.revision"):
            for where, pin in pins:
                compare(name, fact_at(manifest, *name.split(".")), pin,
                        f"{where} names" if pin is not None else f"{where} is not there or names none:")
        spec_path = tree / "rust" / "model" / "spec.json"
        spec = {}
        if spec_path.is_file():
            try:
                spec = json.loads(spec_path.read_text(encoding="utf-8"))
            except ValueError:
                spec = {}
        counts = {"states": len(spec.get("states", [])), "transitions": len(spec.get("transitions", [])),
                  "stories": len(spec.get("stories", []))}
        compare("spec.shape", fact_at(manifest, "spec", "shape"),
                lambda said: {key: counts.get(key) for key in said} if spec else None,
                f"{spec_path} counts" if spec else f"{spec_path} is not there or is not JSON:")
        lock = fact_at(manifest, "lock")
        if isinstance(lock, dict):
            file = (lock.get("value") or {}).get("file") if isinstance(lock.get("value"), dict) else None
            path = tree / str(file) if file else None
            compare("lock", lock, {"file": file, "sha256": digest(path)} if path is not None and path.is_file() else None,
                    f"the sha256 of {path} in {tree} is" if path is not None and path.is_file()
                    else f"{tree} has no {file}:")
        pin = tree / "rust" / "board" / "rust-toolchain.toml"
        channel = tomllib.loads(pin.read_text(encoding="utf-8"))["toolchain"]["channel"] if pin.is_file() else None
        compare("toolchain.pin", fact_at(manifest, "toolchain", "pin"), channel,
                f"{pin} names" if channel else f"{tree} pins no toolchain:")
    if legacy_root is not None:
        head = git(legacy_root, "rev-parse", "HEAD")
        binary = legacy_root / "bin" / "micropython_unix"
        compare("oracle.legacy_tree.head", fact_at(manifest, "oracle", "legacy_tree"), head,
                f"{legacy_root} is at", field("head"))
        compare("oracle.simulator_names", fact_at(manifest, "oracle", "simulator_names"), head,
                f"{legacy_root} is at")
        compare("oracle.binary.sha256", fact_at(manifest, "oracle", "binary"),
                digest(binary) if binary.is_file() else None,
                f"{binary} has" if binary.is_file() else f"there is no {binary}:", field("sha256"))
        if tree is not None:
            for name, pick in (("oracle.legacy_tree", field("head")), ("oracle.simulator_names", itself)):
                for where, pin in pins:
                    compare(name, fact_at(manifest, "oracle", name.split(".")[1]), pin,
                            f"{where} names" if pin is not None else f"{where} is not there or names none:", pick)
    if image is not None:
        compare("image.sha256", fact_at(manifest, "image", "sha256"), digest(image) if image.is_file() else None,
                f"the sha256 of {image} is" if image.is_file() else f"there is no {image}:")
    return rows


def make(directory: Path, out: Path | None, record: Path | None) -> int:
    if record is not None and out is not None and out.resolve() == record.resolve():
        raise Refused("--out and --record name the same file: the ledger would be rewritten")
    if record is not None and record.is_file() and record.stat().st_size \
            and not record.read_bytes().endswith(b"\n"):
        raise Refused(f"{record}: its last line has no end of line, so a writer left it mid-line: "
                      "nothing is appended to a ledger that another hand has to look at")
    run = collect(directory)
    manifest = {**run.manifest(), "directory": str(directory), "made_in": made_in(directory),
                "made": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if record is not None:
        record.parent.mkdir(parents=True, exist_ok=True)
        with record.open("a") as handle:
            handle.write(json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n")
        print(f"manifest: one line appended to {record}", file=sys.stderr)
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"manifest: {out}", file=sys.stderr)
    else:
        sys.stdout.write(json.dumps(manifest, indent=2) + "\n")
    return 0


def run_check(path: Path, tree: Path | None, legacy_root: Path | None, image: Path | None) -> int:
    rows = check(load_manifest(path), tree, legacy_root, image)
    compared = [row for row in rows if row.startswith(("agree", "DIFFERS"))]
    if not compared:
        print("nothing to compare: no fact the manifest states could be held against this tree, this root or this image")
    print("\n".join(rows))
    return 1 if any(row.startswith("DIFFERS") for row in compared) else 0 if compared else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One manifest for one authoritative run, read from what the run left behind.")
    parser.add_argument("directory", nargs="?", type=Path, help="the directory of the run")
    parser.add_argument("--out", type=Path, metavar="FILE", help="write the manifest to FILE (default: stdout)")
    parser.add_argument("--record", type=Path, metavar="LEDGER", help="append one line of JSON to LEDGER; rewrite nothing")
    parser.add_argument("--check", type=Path, metavar="MANIFEST", help="compare a manifest with a tree, and write no manifest")
    parser.add_argument("--tree", type=Path, default=Path("."), help="the checkout to compare with (default: .)")
    parser.add_argument("--legacy-root", type=Path, help="the legacy tree whose HEAD and simulator binary are compared")
    parser.add_argument("--image", type=Path, metavar="FILE", help="the image file whose SHA-256 is compared with the manifest's")
    args = parser.parse_args(argv)
    try:
        if args.check is not None:
            return run_check(args.check, args.tree.resolve(), args.legacy_root.resolve() if args.legacy_root else None,
                             args.image.resolve() if args.image else None)
        if args.directory is None:
            parser.error("the directory of the run")
        return make(args.directory.resolve(), args.out, args.record)
    except Refused as error:
        print(f"manifest: refused: {error}", file=sys.stderr)
        return 2
    except ValueError as error:      # what git said of a directory, a manifest that is none, a directory with no run
        print(f"manifest: {error}", file=sys.stderr)
        return 2
    except (OSError, KeyError, TypeError, IndexError, AttributeError) as error:
        print(f"manifest: not read: a fault of tools/manifest.py, or an input of a shape it does not know "
              f"({type(error).__name__}: {error})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
