#!/usr/bin/env python3
"""One Robot suite on several Robots at once: which Robot runs which test, what the shards came
to, and the one output that stands for the run.

  .venv/bin/python tools/robot_shards.py plan [--robots N] [--last FILE] SOURCE...
  .venv/bin/python tools/robot_shards.py combine --outputdir DIR SHARD.xml... -- SOURCE...
  .venv/bin/python tools/robot_shards.py run [--robots N] [--last FILE] --outputdir DIR SOURCE... -- ROBOT COMMAND...
                                                 (--executor TARGET: the leg claims this executor)

`tools/gate.sh` calls `run` for its leg on the legacy simulator (#186). That leg was seven tenths
of the gate, and one Robot spends most of it waiting: one simulator at a time, about a second
and a half around each story to boot it and to stop it. The stories are independent (each one
starts and stops its own device), so several Robots at once, each in a network namespace of its
own, run the same tests in a fraction of the time.

The command after `--` is the gate's own without its sources, unchanged: the shards name their
output on its behalf (`--outputdir`, `--output`) and pick their tests (`--test`), and the
sources come before `--`, once. Robot takes everything after the first path for a path, so each
shard gets its options first and the sources last. A command that names one of those options
is refused before anything runs. The sources are read by Robot's own parser to know every test
of the suites, and the run is whole only when each of them ran exactly once.

WHAT STANDS FOR THE RUN. `DIR/output.xml` is one output for all the Robots: every test is the
element its Robot wrote (keywords and messages with it), in the order of the sources; a suite
began when the first of its parts began and ended when the last one ended; the root says how
many Robots ran (`shards`). Every reader of `build/robot-*/output.xml` reads it as it read the
output of one Robot: `tools/gen_port_map.py`, `tools/timings.py`, `tools/manifest.py` and the
trace of a story at `DIR/traces/<target>/<story>.json`. What each Robot wrote itself is kept
beside it under other names (`DIR/shards/shard-N.xml`, its console in `shard-N.txt`), so a
reader can look at it and no tool reads the run twice.

The sources are not given to the command after `--`: each shard names them itself, last.

WHAT IS NOT ACCEPTED. A test of the sources that ran nowhere (lost), a test that ran twice, a
test that is not in the sources, an output Robot did not write whole, two Robots that are not
the same, devices started with another executor than the command asks for (`--variable
SPECTER_TARGET:x`): the run is not whole, nothing stands for it, and no line in the shape of
Robot's own summary is printed, so a gate that judges that line (as `run_robot` in tools/gate.sh
does) fails. A skip is never a pass. The last check is there because the suites hold a default
target: a Robot started without the variable answers from the spec model and passes the whole
suite in a second.

The seconds the deal is made on come from the output of the last gate in the same checkout,
when there is one; a fresh checkout deals in the order of the suites. No file times anything:
`tools/timings.py` reads the clock Robot and this tool wrote.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from robot.api.parsing import TestCase, TestCaseSection, get_model
from robot.errors import DataError

ROBOTS = 4
TOOL = "tools/robot_shards.py"
OWN = {"--output", "-o", "--outputdir", "-O", "--test", "-t", "--task"}
FAILURE = re.compile(r"FAIL \|")
DEVICE = re.compile(r"Starting device target=(\S+)")
VARIABLE = re.compile(r"^(?:--variable|-v)(?:=|$)(.*)$")
SIGNS = {signal.SIGINT: "SIGINT", signal.SIGTERM: "SIGTERM", signal.SIGHUP: "SIGHUP"}


class Refused(Exception):
    """The outputs do not make one whole run: nothing is written that stands for it."""


def sources(paths) -> list[Path]:
    """The files Robot runs for these paths: a directory in the order Robot takes it, by name
    without case; a `.robot` file as it is."""
    found = []
    for path in paths:
        path = Path(path)
        if path.is_dir():
            found += sorted((item for item in path.iterdir() if item.suffix == ".robot"), key=lambda item: item.name.lower())
        else:
            found.append(path)
    return found


def tests_of(paths) -> list[str]:
    """The names of the test cases of the sources, in the order of the suites, read by Robot's own parser."""
    names = []
    for source in sources(paths):
        for section in get_model(str(source)).sections:
            if isinstance(section, TestCaseSection):
                names += [test.name for test in section.body if isinstance(test, TestCase)]
    return names


def seconds_of(path: Path) -> dict[str, float]:
    """The seconds of every test of an output of Robot, by name: one Robot's, or one that stands for a run."""
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return {}
    seconds: dict[str, float] = {}
    for test in root.iter("test"):
        status = test.find("status")
        try:
            took = float(status.get("elapsed")) if status is not None else 0.0
        except (TypeError, ValueError):
            took = 0.0
        name = test.get("name") or "?"
        seconds[name] = seconds.get(name, 0.0) + took
    return seconds


def deal(tests, robots: int, seconds: dict[str, float] | None = None) -> list[list[str]]:
    """Which Robot runs which test, by name: each name to one Robot, and no Robot without one.
    By the seconds where there are (the longest first, to the one with the least to do), else in
    the order of the suites; a test with no seconds counts for nothing; where two Robots have
    as much to do, the one with fewer tests, else the first. At most ROBOTS at once, and fewer
    when there are fewer tests."""
    names = list(dict.fromkeys(tests))
    took = seconds or {}
    count = min(robots, ROBOTS, len(names))
    dealt: list[list[str]] = [[] for _ in range(count)]
    load = [0.0] * count
    for at in sorted(range(len(names)), key=lambda at: (-took.get(names[at], 0.0), at)):
        least = min(range(count), key=lambda shard: (load[shard], len(dealt[shard]), shard))
        dealt[least].append(names[at])
        load[least] += took.get(names[at], 0.0)
    return dealt


def literal(name: str) -> str:
    """`name` as a `--test` pattern that matches this name alone: to Robot `*`, `?`, `[` and `]`
    are wildcards, and here each stands for itself."""
    return "".join({"*": "[*]", "?": "[?]", "[": "[[]", "]": "[]]"}.get(char, char) for char in name)


def read_shard(path: Path) -> dict:
    """One output of Robot: what made it, its root suite, and the devices its tests say they
    started (`Starting device target=...`). Refused where it is none."""
    if not path.is_file():
        raise Refused(f"{path}: Robot wrote nothing there: it crashed, was killed or timed out")
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as error:
        raise Refused(f"{path}: not the output of Robot ({error})") from None
    suite = root.find("suite")
    if root.tag != "robot" or suite is None or suite.find("status") is None:
        raise Refused(f"{path}: no suite with a status")
    devices = Counter(match.group(1) for message in suite.iter("msg")
                      for match in [DEVICE.search(message.text or "")] if match)
    return {"path": path, "generator": root.get("generator") or "", "rpa": root.get("rpa") or "false",
            "schema": root.get("schemaversion") or "5", "suite": suite, "devices": devices}


def executor_of(command: list[str]) -> str | None:
    """The device a Robot command asks for: the value of its `--variable SPECTER_TARGET:x`, as
    the legs of the gate name it. None where the command names none."""
    for at, token in enumerate(command):
        found = VARIABLE.match(token)
        if found:
            value = found.group(1) or (command[at + 1] if at + 1 < len(command) else "")
            name, separator, target = value.partition(":")
            return target if separator and name == "SPECTER_TARGET" else None
    return None


def status_of(test) -> str:
    status = test.find("status")
    return (status.get("status") if status is not None else None) or "?"


def counted(tests) -> dict:
    """The counts of tests from their statuses, as Robot counts them: PASS, FAIL and SKIP are
    counted as themselves, and any other status as a failure: a skip is never a pass."""
    statuses = Counter(status_of(test) for test in tests)
    whole = sum(statuses.values())
    return {"tests": whole, "passed": statuses["PASS"], "skipped": statuses["SKIP"],
            "failed": whole - statuses["PASS"] - statuses["SKIP"],
            "other": sum(count for status, count in statuses.items() if status not in ("PASS", "FAIL", "SKIP"))}


def summary(counts: dict) -> str:
    """The line Robot prints at the end of a run. Robot prints `N skipped` only when a test was skipped."""
    skipped = f"{counts['skipped']} skipped, " if counts["skipped"] else ""
    return f"{counts['tests']} tests, {counts['passed']} passed, {skipped}{counts['failed']} failed"


def when(text: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(text)
    except ValueError:
        return None


def stamp(node: ET.Element, suites: list[ET.Element]) -> None:
    """The status of a suite merged from `suites`: what the tests under it came to, when the
    first of them began, and how long until the last one ended."""
    counts = counted(node.iter("test"))
    begins, ends = [], []
    for suite in suites:
        status = suite.find("status")
        began = when((status.get("start") if status is not None else None) or "")
        try:
            seconds = float(status.get("elapsed")) if status is not None else 0.0
        except (TypeError, ValueError):
            seconds = 0.0
        if began is not None:
            begins.append(began)
            ends.append(began + dt.timedelta(seconds=max(0.0, seconds)))
    attributes = {"status": "FAIL" if counts["failed"] else "SKIP" if not counts["passed"] else "PASS"}
    if begins:
        first = min(begins)
        attributes.update(start=first.strftime("%Y-%m-%dT%H:%M:%S.%f"),
                          elapsed=f"{(max(ends) - first).total_seconds():.6f}")
    ET.SubElement(node, "status", attributes)


def merged(suites: list[ET.Element], order: dict[str, int], rank: dict[str, int]) -> ET.Element:
    """One suite out of the suites of one name in the shards. What each Robot's did is kept: the
    suites under it are merged the same way (in the order of the sources), its tests are the
    elements the Robots wrote in the order of the sources, and what is neither a suite nor a
    test (the teardown of the suite) is there once for each Robot that ran it."""
    out = ET.Element("suite", dict(suites[0].attrib))
    for tag in ("doc", "metadata"):
        first = next((node for suite in suites for node in suite.findall(tag)), None)
        if first is not None:
            out.append(copy.deepcopy(first))
    children: dict[str, list[ET.Element]] = {}
    for suite in suites:
        for child in suite.findall("suite"):
            children.setdefault(child.get("name"), []).append(child)
    for name, group in sorted(children.items(), key=lambda item: (
            rank.get(Path(item[1][0].get("source") or "").name.lower(), len(rank)), item[0])):
        out.append(merged(group, order, rank))
    tests = [test for suite in suites for test in suite.findall("test")]
    for test in sorted(tests, key=lambda test: order.get(test.get("name"), len(order))):
        out.append(copy.deepcopy(test))
    for suite in suites:
        for node in suite:
            if node.tag not in ("suite", "test", "status", "doc", "metadata"):
                out.append(copy.deepcopy(node))
    stamp(out, suites)
    return out


def number(suite: ET.Element, prefix: str = "s1") -> None:
    """The ids Robot gives in a whole run: s1, s1-s1, s1-s1-t1, in the order of the tree."""
    suite.set("id", prefix)
    for at, test in enumerate(suite.findall("test"), 1):
        test.set("id", f"{prefix}-t{at}")
    for at, child in enumerate(suite.findall("suite"), 1):
        number(child, f"{prefix}-s{at}")


def combine(shards: list[Path], tests: list[str], rank: dict[str, int] | None = None,
            executor: str | None = None) -> tuple[ET.Element, dict]:
    """Several outputs of Robot as one run, when they are one: every test of the sources exactly
    once, and the devices of one executor: the one `executor` asks for where it is named. Refused
    when a test is lost, ran twice or is not in the sources, when an output is none, when the
    Robots are not one (their generators differ), and when the devices were started with another
    executor: an output of the spec model stands for no run on a simulator."""
    read = [read_shard(path) for path in shards]
    made = sorted({shard["generator"] for shard in read})
    if len(made) != 1:
        raise Refused(f"the shards were not made by one Robot: {'; '.join(made)}")
    devices: Counter = Counter()
    for shard in read:
        devices.update(shard["devices"])
    if len(devices) > 1:
        raise Refused(f"the devices were started with several executors: {', '.join(sorted(devices))}")
    if executor is not None and devices and executor not in devices:
        raise Refused(f"the command asks for devices of {executor}, and the Robots started: {', '.join(sorted(devices))}")
    expected = Counter(tests)
    got = Counter(test.get("name") for shard in read for test in shard["suite"].iter("test"))
    lost = sorted(name for name in expected if got[name] < expected[name])
    twice = sorted(name for name in got if expected.get(name) and got[name] > expected[name])
    unknown = sorted(name for name in got if name not in expected)
    if lost or twice or unknown:
        raise Refused("; ".join(f"{len(names)} {word}: {', '.join(names)}"
                                for word, names in (("lost", lost), ("run twice", twice), ("not in the sources", unknown)) if names))
    order: dict[str, int] = {}
    for at, name in enumerate(tests):
        order.setdefault(name, at)
    suite = merged([shard["suite"] for shard in read], order, rank or {})
    number(suite)
    root = ET.Element("robot", {
        "generator": f"{TOOL} over {made[0]}", "generated": dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S.%f"),
        "rpa": read[0]["rpa"], "schemaversion": read[0]["schema"], "shards": str(len(read))})
    root.append(suite)
    return root, counted(suite.iter("test"))


def write(outdir: Path, root: ET.Element, works: list[Path]) -> None:
    """The one output that stands for the run, and the traces of the shards under it, each where
    one Robot would have left it (`traces/<target>/<story>.json`). Two shards that wrote one file
    are refused, and nothing is written."""
    moves = []
    for work in works:
        traces = work / "traces"
        if traces.is_dir():
            moves += [(path, outdir / "traces" / path.relative_to(traces)) for path in sorted(traces.rglob("*")) if path.is_file()]
    twice = sorted(str(target.relative_to(outdir)) for target, count in Counter(target for _, target in moves).items() if count > 1)
    if twice:
        raise Refused(f"two shards wrote {'; '.join(twice)}")
    outdir.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(outdir / "output.xml", encoding="UTF-8", xml_declaration=True)
    for source, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
    for work in works:   # the directories a shard's traces were in go when they are empty
        traces = work / "traces"
        if traces.is_dir():
            for folder in sorted(traces.rglob("*"), reverse=True):
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            if not any(traces.iterdir()):
                traces.rmdir()


def rank_of(paths) -> dict[str, int]:
    return {path.name.lower(): at for at, path in enumerate(sources(paths))}


def run(robots: int, outdir: Path, last: Path | None, paths, command: list[str],
        executor: str | None = None) -> int:
    """The leg: deal the tests, start one Robot a shard, wait, and judge the union. Prints what
    each shard came to in a line of its own, and the line of the union last, in the shape of
    Robot's own summary: a gate that judges that line judges the union. The devices of the run
    must be of `executor`, or of the one the command asks for where the leg names none. Returns
    what Robot would: 0 when every test passed, 1 when they did not or the run is not whole,
    2 when nothing ran."""
    taken = sorted(set(command) & OWN)
    if taken:
        print(f"robot_shards: the command names {' and '.join(taken)}: the shards name their own; nothing ran")
        return 2
    # Robot puts an output named by a relative path under its --outputdir: the gate names
    # build/robot-legacy relative to the checkout, so everything here is absolute
    outdir = Path(outdir).resolve()
    try:
        tests = tests_of(paths)
    except (OSError, DataError) as error:   # Robot's parser says of a source what it would say to Robot
        print(f"robot_shards: {error}; nothing ran")
        return 2
    if not tests:
        print(f"robot_shards: no test in {', '.join(map(str, paths))}; nothing ran")
        return 2
    seconds = seconds_of(last) if last is not None and last.is_file() else {}
    dealt = deal(tests, robots, seconds)
    if not all(dealt):   # a Robot asked for no test would run them all
        print("robot_shards: a shard with no test; nothing ran")
        return 2
    by = f"by the seconds of the last gate ({last})" if seconds else "in the order of the suites"
    if outdir.exists():
        shutil.rmtree(outdir)
    (outdir / "shards").mkdir(parents=True)
    print(f"{len(set(tests))} tests on {len(dealt)} Robots at once, {by}")
    running = []
    for at, names in enumerate(dealt):
        work = outdir / "shards" / f"shard-{at}"
        picked = [part for name in names for part in ("--test", literal(name))]
        with (outdir / "shards" / f"shard-{at}.txt").open("w") as console:
            # its own session: a signal for the leg reaches each Robot with everything it started.
            # Robot takes everything after the first path for a path, so the options come first.
            process = subprocess.Popen(command + ["--outputdir", str(work), "--output", f"{work}.xml"] + picked
                                       + [str(path) for path in paths],
                                       stdout=console, stderr=subprocess.STDOUT, start_new_session=True)
        running.append((process, work))
    stopped: list[str] = []

    def stop(signum, frame):
        if not stopped:
            for process, _ in running:
                group(process, signum)
        stopped.append(SIGNS.get(signum, str(signum)))

    for signum in SIGNS:
        signal.signal(signum, stop)
    began = time.time()
    ended = []
    for process, work in running:
        code = process.wait()
        with (outdir / "shards" / f"{work.name}.txt").open(errors="replace") as console:
            failures = [line.rstrip() for line in console if FAILURE.search(line)][:12]
        ended.append((work, code, failures))
    if stopped:
        for process, _ in running:
            group(process, signal.SIGKILL)   # what a Robot told to stop left behind
        print(f"robot_shards: stopped by {stopped[0]} after {time.time() - began:.1f} s with {len(running)} Robots running; "
              "nothing stands for the run")
        return 1
    refused: Exception | None = None
    asked = executor if executor is not None else executor_of(command)
    for at, (work, code, failures) in enumerate(ended):
        if failures:
            print("\n".join(failures))
        try:
            shard = read_shard(Path(f"{work}.xml"))
            status = shard["suite"].find("status")
            took = f"{float(status.get('elapsed')):.1f} s" if status is not None and status.get("elapsed") else "no clock"
            print(f"shard {at} of {len(ended)}: {summary(counted(shard['suite'].iter('test')))}; exit {code}; {took}")
        except (Refused, ValueError) as error:
            print(f"shard {at} of {len(ended)}: exit {code}; {error}")
            refused = refused or error
    if refused is None:
        try:
            root, counts = combine([Path(f"{work}.xml") for work, _, _ in ended], tests, rank_of(paths), asked)
            write(outdir, root, [work for work, _, _ in ended])
        except Refused as error:
            refused = error
        else:
            print(summary(counts))
            return 0 if counts["failed"] == 0 else 1
    print(f"robot_shards: {refused}; nothing stands for the run")
    return 1


def group(process: subprocess.Popen, signum: int) -> None:
    try:
        os.killpg(process.pid, signum)
    except ProcessLookupError:
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    head, tail = (argv[:argv.index("--")], argv[argv.index("--") + 1:]) if "--" in argv else (argv, [])
    parser = argparse.ArgumentParser(description="One Robot suite on several Robots at once.")
    commands = parser.add_subparsers(dest="what", required=True)
    how = argparse.ArgumentParser(add_help=False)
    how.add_argument("--robots", type=int, default=ROBOTS, metavar="N", help=f"Robots at once, at most (default {ROBOTS})")
    how.add_argument("--last", type=Path, metavar="FILE", help="the output of the last gate: its seconds deal the tests")
    plan = commands.add_parser("plan", parents=[how], help="which Robot would run which test; judges nothing, runs nothing")
    plan.add_argument("paths", nargs="+", metavar="SOURCE")
    combine_ = commands.add_parser("combine", parents=[how], help="judge outputs that are there, and write what stands for them")
    combine_.add_argument("--outputdir", type=Path, required=True)
    combine_.add_argument("shards", nargs="+", metavar="SHARD.xml")
    leg = commands.add_parser("run", parents=[how], help="the leg of the gate: deal, start one Robot a shard, judge, write")
    leg.add_argument("--outputdir", type=Path, required=True)
    leg.add_argument("--executor", metavar="TARGET",
                     help="the executor the leg claims to run: the devices of every output must be its")
    leg.add_argument("paths", nargs="+", metavar="SOURCE")
    args = parser.parse_args(head)
    if args.robots < 1:
        parser.error("--robots: at least one")
    if args.what == "plan":
        seconds = seconds_of(args.last) if args.last else {}
        dealt = deal(tests_of(args.paths), args.robots, seconds)
        print(f"{len(set(tests_of(args.paths)))} tests on {len(dealt)} Robots at once, "
              + ("by the seconds of the last gate" if seconds else "in the order of the suites"))
        for at, names in enumerate(dealt):
            print(f"shard {at}: {len(names)} tests, {sum(seconds.get(name, 0.0) for name in names):.1f} s: {', '.join(names)}")
        return 0
    if args.what == "combine":
        try:
            root, counts = combine([Path(path) for path in args.shards], tests_of(tail), rank_of(tail))
            write(args.outputdir, root, [Path(path).with_suffix("") for path in args.shards])
        except Refused as error:
            print(f"robot_shards: {error}; nothing stands for the run")
            return 1
        print(summary(counts))
        return 0 if counts["failed"] == 0 else 1
    if not tail:
        parser.error("run: no command after --")
    return run(args.robots, args.outputdir, args.last if args.last else args.outputdir / "output.xml", args.paths, tail,
               args.executor)


if __name__ == "__main__":
    sys.exit(main())
