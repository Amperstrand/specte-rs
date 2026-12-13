#!/usr/bin/env python3
"""What the runs cost in time, read from what they left behind.

  .venv/bin/python tools/timings.py                      the last gate run: every executor, its slow stories, cargo
  .venv/bin/python tools/timings.py --slow 12            more slow stories
  .venv/bin/python tools/timings.py --board              the journeys and the story suites on the board, record by record
  .venv/bin/python tools/timings.py --record FILE        and one line appended to FILE for this run
  .venv/bin/python tools/timings.py --against FILE       and what changed since the last line of FILE
  .venv/bin/python tools/timings.py --against FILE --max-slower 10
                                                         exit 1 when an executor is more than 10 % slower

`FILE` is one file for the project, one line per gate that passed on `main`, so that the last
line is always the run to hold the next one against; `docs/coordination/gate-timings.jsonl` is
where the ledger is.

Nothing here times anything itself. A gate run already writes the clock of Robot, the `start`
and the `elapsed` of every suite, story and keyword (`build/robot-*/output.xml`), and the
`finished in` of every test binary of `cargo test` (`build/gate-cargo-test.log`). This reads
them, so a number is always that of a run made for another reason, never of a second run made
to measure. No file times the whole gate: the figure here is from the first line of
`build/gate.log` to the end of the last Robot suite, within the second.

A leg that ran on several Robots at once (`tools/robot_shards.py`, the legacy simulator since
#186) leaves one output for them all: its seconds are those of the leg, and the share of a
keyword is of the sum of the stories, which ran at once.

The gate runs two Robot executors since 2026-12-13, the spec model and the legacy simulator: it
runs no leg of rust_sim, and a `robot-rust/output.xml` that a gate of an earlier tree left under
`build/` is read no further. Held against a record that still has `rust_sim`, a record says that
it `is not in this run`.

A keyword that holds other keywords (`Run Keywords`) counts for its own time only, so the
parts of a story add up to the story. A record is one line of JSON, appended and never
rewritten; `--against` names the stories that moved, not only the executors. A run is not
exact from run to run (two gates of one tree on 2026-12-10 differed by 0.1 % on the legacy
suite and by 5 % on the two small ones), so a story counts as moved from 20 % and half a
second, and an executor from 10 %. A gate that did not pass is not recorded.

`--board` reads what the bench left under `docs/research/experiments`: the `seconds` of every
journey in every `journey*.json`, and the line of every story in the logs of the story suites.

No file that judges or reports the work changes here.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
EXPERIMENTS = ROOT / "docs" / "research" / "experiments"
EXECUTORS = (("spec", "robot-spec"), ("legacy_sim", "robot-legacy"))
CARGO_RESULT = re.compile(r"^test result: (\w+)\. (\d+) passed; (\d+) failed;.*finished in ([\d.]+)s")
GATE_HEAD = re.compile(r"^gate run mode=(\w+) at=(\S+)")
BOARD_STORY = re.compile(
    r"^(?P<story>\S+)\s+(?P<verdict>PASS|FAIL|SKIP)\s+(?P<done>\d+)/(?P<steps>\d+) steps\s+(?P<seconds>[\d.]+) s"
)
STORY_FROM, STORY_SHARE = 0.5, 0.2
EXECUTOR_SHARE = 0.1
NAME = 11


def elapsed(node) -> float:
    """The seconds a suite, a story or a keyword says it took; zero where it says nothing."""
    status = node.find("status") if node is not None else None
    try:
        return float(status.get("elapsed")) if status is not None else 0.0
    except (TypeError, ValueError):
        return 0.0


def read_robot(path: Path) -> dict:
    """One Robot output: the seconds of the suite, when it began, the seconds of every story,
    the stories that did not pass, and the seconds of every keyword by name. An output that
    stands for a run of several Robots at once (`tools/robot_shards.py`) is read the same way:
    its seconds are those of the whole leg, and `robots` says how many ran it (one else)."""
    root = ET.parse(path).getroot()
    suite = root.find("suite")
    if suite is None or suite.find("status") is None:
        raise ValueError(f"{path}: no suite with a status")
    stories: dict[str, float] = {}
    keywords: dict[str, float] = {}
    failed: list[str] = []
    count = 0

    def take(keyword) -> None:
        held = [elapsed(kw) for kw in keyword.findall("kw")]
        name = keyword.get("name") or "?"
        keywords[name] = keywords.get(name, 0.0) + max(0.0, elapsed(keyword) - sum(held))
        for kw in keyword.findall("kw"):
            take(kw)

    for story in suite.iter("test"):
        count += 1
        name = story.get("name") or "?"
        stories[name] = stories.get(name, 0.0) + elapsed(story)
        status = story.find("status")
        if status is None or status.get("status") != "PASS":
            failed.append(name)
        for keyword in story.findall("kw"):
            take(keyword)
    try:
        robots = int(root.get("shards") or 1)
    except ValueError:
        robots = 1
    return {"seconds": elapsed(suite), "start": suite.find("status").get("start"),
            "stories": stories, "count": count, "failed": failed, "keywords": keywords,
            "robots": max(1, robots)}


def read_cargo(path: Path) -> dict | None:
    """The `test result` lines of the gate's cargo log, as the seconds of every test binary.
    The binaries have no names here: `cargo test -q` prints none."""
    if not path.is_file():
        return None
    binaries = []
    for line in path.read_text(errors="replace").splitlines():
        found = CARGO_RESULT.match(line)
        if found:
            binaries.append({"seconds": float(found.group(4)), "passed": int(found.group(2)),
                             "failed": int(found.group(3))})
    return {"seconds": sum(binary["seconds"] for binary in binaries), "binaries": binaries}


def read_gate(path: Path) -> dict:
    """The first and the last line of the gate's log: its mode, when it began, its own verdict."""
    if not path.is_file():
        raise ValueError(f"{path}: no gate log there; tools/gate.sh writes it")
    lines = path.read_text(errors="replace").splitlines()
    head = GATE_HEAD.match(lines[0]) if lines else None
    if head is None:
        raise ValueError(f"{path}: the first line does not say when the gate ran")
    result = [line for line in lines if line.startswith("== gate result: ")]
    return {"mode": head.group(1), "at": head.group(2),
            "began": dt.datetime.fromisoformat(head.group(2)).replace(tzinfo=None),
            "result": result[-1].split(": ", 1)[1] if result else "unknown"}


def gate_seconds(began: dt.datetime, runs) -> float | None:
    """From the first line of the gate to the end of its last Robot suite, one clock for both."""
    ends = [dt.datetime.fromisoformat(run["start"]) + dt.timedelta(seconds=run["seconds"])
            for run in runs if run and run.get("start")]
    return round((max(ends) - began).total_seconds(), 1) if ends else None


def load_run(build: Path) -> dict:
    """The gate run that a build directory holds."""
    return {**read_gate(build / "gate.log"),
            "executors": {name: read_robot(build / folder / "output.xml")
                          if (build / folder / "output.xml").is_file() else None
                          for name, folder in EXECUTORS},
            "cargo": read_cargo(build / "gate-cargo-test.log")}


def tree() -> dict:
    """The commit of the tree and whether it is clean: a record never stands for a tree it does not name."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return {"commit": git("rev-parse", "--short", "HEAD") or "unknown", "dirty": bool(git("status", "--porcelain"))}


def make_record(run: dict, of: dict) -> dict:
    """One gate run as one line of JSON."""
    record = {"at": run["at"], "mode": run["mode"], **of,
              "gate_seconds": gate_seconds(run["began"], run["executors"].values()),
              "executors": {}, "cargo": None}
    for name, execution in run["executors"].items():
        if execution:
            record["executors"][name] = {
                "seconds": round(execution["seconds"], 3),
                "stories": {story: round(seconds, 3)
                            for story, seconds in sorted(execution["stories"].items())}}
    if run["cargo"]:
        record["cargo"] = {"seconds": round(run["cargo"]["seconds"], 2),
                           "binaries": len(run["cargo"]["binaries"])}
    return record


def compare(old: dict, new: dict) -> tuple[list[str], list[str]]:
    """What changed between two records: the lines to say it, and the executors that are
    slower than EXECUTOR_SHARE."""
    lines, slower_executors = [], []
    before_all, after_all = old.get("executors", {}), new.get("executors", {})
    for name in sorted(set(before_all) | set(after_all)):
        before, after = before_all.get(name), after_all.get(name)
        if before is None or after is None:
            lines.append(f"{name:{NAME}s} {'is new in this run' if after else 'is not in this run'}")
            continue
        share = (after["seconds"] - before["seconds"]) / before["seconds"] if before["seconds"] else 0.0
        lines.append(f"{name:{NAME}s} {before['seconds']:8.2f} s -> {after['seconds']:8.2f} s   {share:+.1%}")
        if share > EXECUTOR_SHARE:
            slower_executors.append(name)
    moved = {"slower": [], "faster": []}
    for name, after in after_all.items():
        before = before_all.get(name)
        if not before:
            continue
        for story, seconds in after["stories"].items():
            was = before["stories"].get(story)
            if was is None:
                continue
            change = seconds - was
            if abs(change) < STORY_FROM or (was and abs(change) / was < STORY_SHARE):
                continue
            moved["slower" if change > 0 else "faster"].append(
                f"{story} on {name} {was:.2f} s -> {seconds:.2f} s"
                + (f" ({change / was:+.0%})" if was else ""))
    both = [name for name in after_all if name in before_all]
    new_stories = sorted(f"{story} on {name}" for name in both
                         for story in after_all[name]["stories"] if story not in before_all[name]["stories"])
    gone_stories = sorted(f"{story} on {name}" for name in both
                          for story in before_all[name]["stories"] if story not in after_all[name]["stories"])
    for way in ("slower", "faster"):
        lines.append(f"stories {way} by more than {STORY_SHARE:.0%} and {STORY_FROM} s: {len(moved[way])}"
                     + (": " + "; ".join(moved[way][:8]) if moved[way] else ""))
    lines.append(f"stories new in this run: {len(new_stories)}" + (f": {', '.join(new_stories[:8])}" if new_stories else ""))
    lines.append(f"stories not in this run: {len(gone_stories)}" + (f": {', '.join(gone_stories[:8])}" if gone_stories else ""))
    return lines, slower_executors


def last_record(path: Path) -> dict:
    """The last line of a record file, as it was read."""
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"{path}: no record in it")
    return json.loads(lines[-1])


def report(run: dict, slow: int) -> list[str]:
    """The lines of one gate run."""
    whole = gate_seconds(run["began"], run["executors"].values())
    lines = [f"gate run mode={run['mode']} at={run['at']}, {run['result']}, "
             + (f"about {whole} s to the end of its last Robot suite" if whole is not None else "no Robot suite in build/")]
    for name, execution in run["executors"].items():
        if not execution:
            lines.append(f"{name:{NAME}s} no output in build/")
            continue
        times = sorted(execution["stories"].values())
        median = statistics.median(times) if times else 0.0
        slowest = sorted(execution["stories"].items(), key=lambda item: (-item[1], item[0]))[:slow]
        robots = execution.get("robots", 1)
        together = f" on {robots} Robots at once" if robots > 1 else ""
        lines.append(f"{name:{NAME}s} {execution['count']:3d} stories, {len(execution['failed'])} failed,"
                     f" {execution['seconds']:8.2f} s{together}   median {median:.3f} s")
        lines.append("            slowest: " + ", ".join(f"{story} {seconds:.2f} s" for story, seconds in slowest))
        keywords = sorted(execution["keywords"].items(), key=lambda item: -item[1])[:5]
        # the share of a keyword is of the time of the suite; on several Robots the stories ran
        # at once, so it is of their sum
        whole = sum(execution["stories"].values()) if robots > 1 and execution["stories"] else execution["seconds"]
        if whole:
            lines.append("            keywords: " + ", ".join(
                f"{key} {seconds:.1f} s ({seconds / whole:.0%})" for key, seconds in keywords))
    cargo = run["cargo"]
    if cargo:
        top = sorted(cargo["binaries"], key=lambda binary: -binary["seconds"])[:3]
        lines.append(f"{'cargo test':{NAME}s} {len(cargo['binaries']):3d} test binaries,"
                     f" {cargo['seconds']:8.2f} s   slowest: "
                     + ", ".join(f"the {binary['passed']}-test binary {binary['seconds']:.2f} s" for binary in top))
    return lines


def board_runs(root: Path | None = None) -> list[dict]:
    """Every record of the journeys on the bench, oldest first."""
    runs = []
    for path in sorted((root or EXPERIMENTS).rglob("journey*.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not isinstance(data.get("journeys"), list) or not isinstance(data.get("began"), str):
            continue
        identity = data.get("identity") if isinstance(data.get("identity"), dict) else {}
        image = identity.get("image") if isinstance(identity.get("image"), dict) else {}
        runs.append({
            "began": data["began"], "path": str(path.relative_to(root or EXPERIMENTS)),
            "kind": "board" if str(data.get("target", "")).startswith("rfc2217://") else "loopback",
            "image": str(image.get("crc32", "?")),
            "journeys": {str(journey.get("name")): (float(journey.get("seconds") or 0.0), journey.get("ok"))
                         for journey in data["journeys"] if isinstance(journey, dict)},
        })
    return sorted(runs, key=lambda run: (run["began"], run["path"]))


def board_table(runs: list[dict]) -> list[str]:
    """Seconds per journey, one line per record; ! marks a journey that did not pass."""
    names: list[str] = []
    for run in runs:
        names += [name for name in run["journeys"] if name not in names]
    lines = ["the journeys on the bench, seconds per journey, oldest record first (! = not passed)",
             f"{'began (UTC)':17s} {'kind':8s} {'image':12s} " + " ".join(f"{name[:9]:>10s}" for name in names) + f" {'total':>7s}"]
    for run in runs:
        cells = []
        for name in names:
            if name not in run["journeys"]:
                cells.append(f"{'-':>10s}")
                continue
            seconds, ok = run["journeys"][name]
            cells.append(f"{seconds:9.1f}{'!' if ok is False else ' '}")
        total = sum(seconds for seconds, _ in run["journeys"].values())
        lines.append(f"{run['began'][:16]:17s} {run['kind']:8s} {run['image']:12s} " + " ".join(cells) + f" {total:7.1f}")
    if not runs:
        lines.append("no record of the journeys under docs/research/experiments")
    return lines


def board_suites(root: Path | None = None) -> list[dict]:
    """Every log of a story suite on the bench that has the line of every story."""
    runs = []
    for path in sorted((root or EXPERIMENTS).rglob("*.log")):
        if path.stat().st_size > 5_000_000:
            continue
        stories = []
        for line in path.read_text(errors="replace").splitlines():
            found = BOARD_STORY.match(line)
            if found:
                stories.append(found.groupdict())
        if len(stories) < 3:
            continue
        verdicts = [story["verdict"] for story in stories]
        runs.append({"path": str(path.relative_to(root or EXPERIMENTS)), "suite": path.stem, "stories": stories,
                     "seconds": sum(float(story["seconds"]) for story in stories),
                     "pass": verdicts.count("PASS"), "skip": verdicts.count("SKIP"), "fail": verdicts.count("FAIL")})
    return runs


def board_suite_lines(suites: list[dict]) -> list[str]:
    """One line per log of a story suite on the bench."""
    lines = ["the story suites in the records, as their logs tell them: the board, the loopback and the simulator"]
    if not suites:
        lines.append("no log of a story suite under docs/research/experiments")
    for run in suites:
        slowest = sorted(run["stories"], key=lambda story: -float(story["seconds"]))[:3]
        lines.append(f"{run['path']}: {len(run['stories'])} stories, {run['pass']} pass, {run['skip']} skipped,"
                     f" {run['fail']} failed, {run['seconds']:.1f} s   slowest: "
                     + ", ".join(f"{story['story']} {story['seconds']} s" for story in slowest))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="What the runs cost in time, read from what they left behind.")
    parser.add_argument("--slow", type=int, default=5, metavar="N", help="slow stories to name (default 5)")
    parser.add_argument("--board", action="store_true", help="the journeys and the story suites on the board")
    parser.add_argument("--record", type=Path, metavar="FILE", help="append one line of JSON for this run")
    parser.add_argument("--against", type=Path, metavar="FILE", help="say what changed since the last line of FILE")
    parser.add_argument("--max-slower", type=float, metavar="PERCENT",
                        help="with --against: exit 1 when an executor is more than PERCENT slower")
    args = parser.parse_args(argv)
    slower_executors = []
    try:
        if args.board:
            lines = board_table(board_runs()) + [""] + board_suite_lines(board_suites())
        else:
            run = load_run(BUILD)
            record = make_record(run, tree())
            old = last_record(args.against) if args.against else None
            lines = report(run, args.slow)
            if args.record:
                if run["result"] != "PASS" or any(execution and execution["failed"] for execution in run["executors"].values()):
                    raise ValueError(f"not recorded: the gate said {run['result']}, and only a gate that passed is a measure")
                args.record.parent.mkdir(parents=True, exist_ok=True)
                with args.record.open("a") as handle:
                    handle.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
                lines.append(f"recorded in {args.record}")
            if old is not None:
                lines += [f"against the record of {old.get('at')}, commit {old.get('commit')}"
                          + (" (dirty)" if old.get("dirty") else "") + ":"]
                compared, _ = compare(old, record)
                lines += compared
                if args.max_slower is not None:
                    beyond = sorted(name for name in set(old.get("executors", {})) & set(record["executors"])
                                    if (record["executors"][name]["seconds"] / old["executors"][name]["seconds"] - 1) * 100
                                    > args.max_slower)
                    lines.append(f"executors more than {args.max_slower:g} % slower than the record: {len(beyond)}"
                                 + (f": {', '.join(beyond)}" if beyond else ""))
                    slower_executors = beyond  # only --max-slower makes the exit status say so
    except (OSError, ValueError, KeyError, ET.ParseError, json.JSONDecodeError) as error:
        print(f"timings: {error}", file=sys.stderr)
        return 2
    print("\n".join(lines))
    return 1 if slower_executors else 0


if __name__ == "__main__":
    sys.exit(main())
