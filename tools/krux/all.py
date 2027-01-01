#!/usr/bin/env python3
"""Runs the reference executor (`tools/krux/ref.py`) over every story of
`spec/krux/stories/*.json` and the comparison (`tools/krux/compare.py`) over the two
recordings: one process a story (the settings of the upstream live in singletons), as many
at a time as `--jobs` (one: the card and the flash of the simulator are folders the
stories share, and two at once contaminate each other).

    <krux>/.venv/bin/python tools/krux/all.py --krux <checkout> [--out <dir>] [--jobs 4] [--only <story> ...]

The recordings go under `build/krux/comparison` (reference, frontend, summary.json, report.md).

The frontend's recordings are made by the story runner
(`SPECTE_KRUX_OUT=<out>/frontend cargo test -p specte-device --features krux --test
krux_stories`); with `--skip-frontend` they are taken as they are. `DISPLAY` must be a
virtual display (Xvfb).
"""

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--krux", required=True)
    # under build/, which the tree ignores: the recordings are the evidence and outlive a /tmp
    parser.add_argument("--out", default=os.path.join(ROOT, "build", "krux", "comparison"))
    parser.add_argument("--jobs", type=int, default=1, help="one at a time: the stories share the folders of the card and the flash")
    parser.add_argument("--only", nargs="*", default=None)
    parser.add_argument("--skip-frontend", action="store_true")
    args = parser.parse_args()
    out = os.path.abspath(args.out)
    ref_dir, fe_dir = os.path.join(out, "reference"), os.path.join(out, "frontend")
    os.makedirs(ref_dir, exist_ok=True)
    os.makedirs(fe_dir, exist_ok=True)
    jobs = []
    for name in sorted(os.listdir(os.path.join(ROOT, "spec", "krux", "stories"))):
        if not name.endswith(".json"):
            continue
        path = os.path.join(ROOT, "spec", "krux", "stories", name)
        for story in json.load(open(path, encoding="utf-8"))["stories"]:
            if args.only and story["name"] not in args.only:
                continue
            if os.path.exists(os.path.join(ref_dir, story["name"] + ".json")):
                continue
            jobs.append((path, story["name"]))

    def record(job):
        path, name = job
        started = time.time()
        run = subprocess.run(
            [sys.executable, os.path.join(HERE, "ref.py"), "--krux", args.krux, "--story", path, "--name", name, "--out", ref_dir],
            capture_output=True, text=True, timeout=1800,
        )
        return name, run.returncode, run.stdout.strip()[-80:], run.stderr.strip()[-300:], round(time.time() - started, 1)

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for name, code, tail, err, seconds in pool.map(record, jobs):
            print(("ok  " if code == 0 else "FAIL"), name, seconds, "s", tail, err if code else "")
            if code:
                # a story the executor failed on leaves no recording of the previous run
                stale = os.path.join(ref_dir, name + ".json")
                if os.path.exists(stale):
                    os.remove(stale)

    if not args.skip_frontend:
        cargo = os.environ.get("CARGO", "cargo")
        env = dict(os.environ, SPECTE_KRUX_OUT=fe_dir, CARGO_INCREMENTAL="0", CARGO_PROFILE_TEST_DEBUG="0", CARGO_PROFILE_DEV_DEBUG="0")
        run = subprocess.run(
            [cargo, "test", "--target", "x86_64-unknown-linux-gnu", "-p", "specte-device", "--features", "krux", "--test", "krux_stories"],
            cwd=os.path.join(ROOT, "rust", "board"), env=env, capture_output=True, text=True,
        )
        tail = [line for line in run.stdout.splitlines() if "test result" in line or "not taken" in line or "panicked" in line]
        print("frontend:", "ok" if run.returncode == 0 else "FAILED", tail[:4])
        if run.returncode:
            print(run.stderr[-600:])
    subprocess.run([sys.executable, os.path.join(HERE, "compare.py"), "--reference", ref_dir, "--frontend", fe_dir, "--out", out, "--quiet"])


if __name__ == "__main__":
    main()
