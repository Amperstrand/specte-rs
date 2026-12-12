#!/usr/bin/env python3
"""The story suites on several loopbacks at once: the virtual board in a fraction of the time.

    python3 rust/board/tools/loopback_shard.py --loopback <the example built for the host> \\
        --spec <legacy commit> --shards 4 --real
    python3 rust/board/tools/loopback_shard.py --loopback <...> --spec <commit> --suite edges --shards 3
    python3 rust/board/tools/loopback_shard.py --loopback <...> --spec <commit> --shards 4 --real --pacing events

One loopback is the port's device stack behind a console (rust/board/README.md), and the story
tool runs a suite against it in five to eight minutes. A story's time is pacing, not
computing (3.8 to 11.8 seconds a story, on the board and on the loopback alike), so loopbacks
in parallel cut the wall time nearly by their number: every shard is its own loopback, its
own console port and its own story ids. What comes out is the union of the shards, judged
story by story as the story tool judges it; nothing is judged here.

`--pacing events` is the story tool's own flag, given to every shard: the loopback says in its
!identity that its console is synchronous, and a step is then judged on what the console said
for it, with nothing waited for. With four loopbacks and the real wallet (2026-12-12) the three
suites took 127 s with it and 223 s without, the same verdicts and the same traces
(docs/research/experiments/2026-12-12-events-pacing/). The union says under "pacing" which
the shards ran with.

Needs the venv of `requirements.txt`, the example built for the host (`cargo host-run` builds
it with `--target x86_64-unknown-linux-gnu`; the default target of the crate is the board's),
and the legacy commit the stories were recorded against.
"""

from __future__ import annotations

import argparse
import json
import os
import select
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SUITES = {"recorded": "recorded.json", "edges": "recorded_edges.json", "wallet_types": "wallet_types_v1.json"}
SECONDS_TO_CONSOLE = 120
SECONDS_PER_SHARD = 2400


def story_ids(path: Path) -> list[str]:
    """The ids of a suite's file, in its order."""
    data = json.loads(path.read_text())
    stories = data["stories"] if isinstance(data, dict) and "stories" in data else data
    return [story["id"] for story in stories]


def shards_of(ids: list[str], count: int, seconds: dict | None = None) -> list[list[str]]:
    """The ids in `count` shards: by a known time a story took when there is one, else in their order.

    With times, the longest stories go first to the shard that has the least so far; without,
    the ids are dealt round in their order.
    """
    shards: list[list[str]] = [[] for _ in range(count)]
    if seconds:
        load = [0.0] * count
        for name in sorted(ids, key=lambda one: -seconds.get(one, 0.0)):
            least = load.index(min(load))
            shards[least].append(name)
            load[least] += seconds.get(name, 1.0)
        return shards
    for at, name in enumerate(ids):
        shards[at % count].append(name)
    return shards


def free_port(start: int) -> int:
    """The first port from `start` that binds on every interface, so on the loopback of the console too."""
    for port in range(start, start + 200):
        with socket.socket() as probe:
            try:
                probe.bind(("", port))
            except OSError:
                continue
            return port
    raise RuntimeError(f"no free port from {start}")


def start_console(loopback: Path, port: int, real: bool, sd: Path | None = None) -> tuple[subprocess.Popen, str]:
    """One loopback behind the console tool on `port`; its URL once the tool has printed it."""
    command = [sys.executable, str(HERE / "loopback_console.py"), "--quiet", "--loopback", str(loopback), "--port", str(port)]
    if real:
        command.append("--real")
    if sd is not None:
        command.extend(["--sd", str(sd)])
    console = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert console.stdout is not None
    deadline = time.time() + SECONDS_TO_CONSOLE
    while time.time() < deadline:
        ready, _, _ = select.select([console.stdout], [], [], max(0.0, deadline - time.time()))
        if not ready:
            break
        line = console.stdout.readline()
        if "socket://" in line:
            return console, line[line.index("socket://"):].strip()
        if not line:
            # the end of the tool's output: it is going, or gone
            time.sleep(0.2)
        if console.poll() is not None:
            break
    console.terminate()
    raise RuntimeError(f"the console on port {port} ended before it printed its URL")


def stop_console(console: subprocess.Popen) -> None:
    """Ctrl-C to the console: it ends its devices with it."""
    if console.poll() is None:
        console.send_signal(signal.SIGINT)
        try:
            console.wait(timeout=30)
        except subprocess.TimeoutExpired:
            console.terminate()
            console.wait(timeout=10)


def summary_of(log: str) -> dict | None:
    """The one line of JSON with which the story tool ends a run."""
    for line in reversed(log.splitlines()):
        if line.startswith('{"target"'):
            return json.loads(line)
    return None


def merge(summaries: list[dict]) -> dict:
    """The union of the shards: every story once, and the counts added."""
    stories: dict = {}
    for summary in summaries:
        stories.update(summary.get("stories", {}))
    return {
        "stories": stories,
        "passed": sum(summary.get("passed", 0) for summary in summaries),
        "failed": sum(summary.get("failed", 0) for summary in summaries),
        "skipped": sum(summary.get("skipped", 0) for summary in summaries),
        "not_judged": sum(summary.get("not_judged", 0) for summary in summaries),
    }


def run_suite(loopback: Path, suite: str, spec: str, ids: list[str], count: int, real: bool, out: Path, base_port: int,
              seconds: dict | None = None, pacing: str = "quiet", sd: Path | None = None,
              stories: Path | None = None) -> tuple[dict, float, list[int]]:
    """One suite on `count` loopbacks: returns what the shards judged together, the seconds, and their exit codes.

    `pacing` is the one of the story tool (`--pacing events` reads the screens of a step from what
    the console said for it); the union says under "pacing" which the shards ran with.
    `sd`, when given, puts a fresh copy of that card image in every device.
    `stories`, when given, passes `--stories FILE` to the story tool instead of `--suite suite`."""
    out.mkdir(parents=True, exist_ok=True)
    shards = [shard for shard in shards_of(ids, count, seconds) if shard]
    consoles, ports = [], []
    for shard in shards:
        port = free_port(base_port + 0)
        base_port = port + 1
        consoles.append(start_console(loopback, port, real, sd))
        ports.append(port)
    began = time.time()
    runs = []
    source_flag = ["--stories", str(stories)] if stories is not None else ["--suite", suite]
    try:
        for at, (shard, (console, url)) in enumerate(zip(shards, consoles)):
            command = [sys.executable, str(ROOT / "tools" / "run_stories.py"), "--target", "serial", "--console", url,
                       "--spec", spec, "--wipe", *source_flag, "--pacing", pacing, *shard,
                       "--out", str(out / f"shard-{at}")]
            log = (out / f"shard-{at}.log").open("w")
            runs.append((subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT), log))
        codes = []
        for run, log in runs:
            try:
                codes.append(run.wait(timeout=SECONDS_PER_SHARD))
            except subprocess.TimeoutExpired:
                run.terminate()
                codes.append(124)
            log.close()
    finally:
        for console, _ in consoles:
            stop_console(console)
    summaries = []
    for at in range(len(shards)):
        found = summary_of((out / f"shard-{at}.log").read_text())
        if found is not None:
            summaries.append(found)
    judged = merge(summaries)
    judged["pacing"] = sorted({summary.get("pacing", "quiet") for summary in summaries})
    return judged, time.time() - began, codes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="the story suites on several loopbacks at once")
    parser.add_argument("--loopback", type=Path, required=True, help="the example, built for the host")
    parser.add_argument("--spec", required=True, help="the legacy commit the stories were recorded against")
    parser.add_argument("--shards", type=int, default=4, help="how many loopbacks at once")
    parser.add_argument("--suite", default="all", choices=["all", *SUITES])
    parser.add_argument("--stories", type=Path, nargs="+", help="story files to run instead of --suite")
    parser.add_argument("--real", action="store_true", help="the real wallet behind the model's Crypto seam")
    parser.add_argument("--sd", type=Path, help="raw FAT card image; every device gets a fresh copy")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "shards")
    parser.add_argument("--base-port", type=int, default=7200, help="the first port tried for a console")
    parser.add_argument("--pacing", choices=("quiet", "events"), default="quiet",
                        help="how the story tool waits for the screens of a step: quiet (the default), or events, "
                             "which waits for nothing on the loopback's synchronous console")
    args = parser.parse_args(argv)
    if args.stories:
        targets: list[tuple[str, Path, Path | None]] = [(path.stem, path, path) for path in args.stories]
    else:
        suites = list(SUITES) if args.suite == "all" else [args.suite]
        targets = [(suite, ROOT / "spec" / "stories" / SUITES[suite], None) for suite in suites]
    began = time.time()
    code = 0
    for suite, path, story_file in targets:
        if not path.exists():
            print(f"{suite}: no file {path.name}, not run", flush=True)
            continue
        ids = story_ids(path)
        seconds = None
        before = args.out / f"{suite}.seconds.json"
        if before.exists():
            seconds = json.loads(before.read_text())
        judged, took, codes = run_suite(args.loopback, suite, args.spec, ids, args.shards, args.real, args.out / suite,
                                        args.base_port, seconds, args.pacing, sd=args.sd, stories=story_file)
        (args.out / f"{suite}.merged.json").write_text(json.dumps(judged, indent=2) + "\n")
        (args.out / f"{suite}.seconds.json").write_text(json.dumps(
            {name: story.get("seconds", 0) for name, story in judged["stories"].items()}, indent=2) + "\n")
        print("%-12s %d stories on %d loopbacks: %d pass, %d skipped, %d fail, %d not judged, in %d s (pacing %s); "
              "exit codes %s" % (
                  suite, len(judged["stories"]), len(codes), judged["passed"], judged["skipped"], judged["failed"],
                  judged["not_judged"], took, ", ".join(judged["pacing"]), codes), flush=True)
        if judged["failed"] or judged["not_judged"] or any(codes) or len(judged["stories"]) != len(ids):
            code = 1
    print("all suites in %d s, exit %d" % (time.time() - began, code), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
