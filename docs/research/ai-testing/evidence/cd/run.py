#!/usr/bin/env python3
"""One measured Robot Framework run. Measurement only: the worktree is read-only.

usage: run.py <spec|rust_sim|legacy_sim> <generated|nightly> <N>

Deviations from the plain command line, all outside the worktree:
  * cwd is a scratch dir under out/cd so the harness default `artifacts/` does not
    land inside the worktree;
  * TMPDIR is private, so the legacy simulator workdirs (prefix specter-sim-) are
    provably ours instead of racing other lanes in /tmp;
  * a `cargo` shim first in PATH: the harness calls `cargo metadata` once per
    Start Device even when SPECTER_RUST_SIM is set;
  * PYTHONDONTWRITEBYTECODE so no .pyc is written into the worktree;
  * SPECTER_RUN_TAG is inherited by every simulator process, which is how this
    script tells its own processes from other lanes' when cleaning up.
"""

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

WT = Path("/root/src/worktrees/specte-rs-research")
OUT = Path("/tmp/opencode/specte-research/out/cd")
RUST_SIM = "/tmp/opencode/specte-research/cargo-target/debug/specte-sim"
SUITES = {"generated": WT / "tests" / "robot" / "generated", "nightly": WT / "tests" / "robot" / "nightly"}
COMM = ("specte-sim", "micropython")  # /proc/<pid>/comm is cut at 15 chars: micropython_uni


def _ident(pid: int):
    """(starttime, exe, cwd, comm) of a pid, or None."""
    try:
        stat = (Path("/proc") / str(pid) / "stat").read_text()
        start = int(stat[stat.rindex(")") + 2:].split()[19])
        return start, os.readlink(f"/proc/{pid}/exe"), os.readlink(f"/proc/{pid}/cwd"), \
            (Path("/proc") / str(pid) / "comm").read_text().strip()
    except (OSError, ValueError, IndexError):
        return None


def tagged(tag: str):
    """[(pid, starttime, exe, cwd, comm)] of processes carrying our tag in their environment."""
    needle = ("SPECTER_RUN_TAG=" + tag).encode()
    found = []
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            if not (p / "comm").read_text().strip().startswith(COMM):
                continue
            if needle not in (p / "environ").read_bytes():
                continue
            ident = _ident(int(p.name))
        except OSError:
            continue
        if ident:
            found.append((int(p.name),) + ident)
    return found


def kill_tagged(tag: str):
    """TERM, then KILL, every process of this run that outlived Robot. Returns what it killed."""
    killed = []
    for sig in (15, 9):
        procs = tagged(tag)
        if not procs:
            break
        for pid, *_ in procs:
            killed.append({"pid": pid, "signal": sig})
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
        if sig == 15:
            time.sleep(2)
    return killed


def loadavg():
    return Path("/proc/loadavg").read_text().split()[:3]


def main() -> int:
    target, suite, n = sys.argv[1:4]
    if target not in ("spec", "rust_sim", "legacy_sim") or suite not in SUITES:
        sys.exit(__doc__)
    short = {"spec": "spec", "rust_sim": "rust", "legacy_sim": "legacy"}[target]
    name = "robot-" + short + "-" + ("" if suite == "generated" else suite + "-") + n
    outdir = OUT / name
    if outdir.exists():
        sys.exit(f"refusing to overwrite {outdir}")
    outdir.mkdir(parents=True)
    tag = name.replace("robot-", "cd-", 1)
    cwd = OUT / "cwd" / name
    tmp = OUT / "tmp" / tag
    cwd.mkdir(parents=True)
    tmp.mkdir(parents=True)

    env = dict(os.environ)
    env["PATH"] = f"{OUT / 'shim'}:{env.get('PATH', '')}"
    for key in ("SPECTER_LEGACY_ROOT", "SPECTER_RUST_SIM", "SPECTER_SIM_KEEP", "SPECTER_TARGET",
                "SPECTER_NETWORK", "PYTHONPATH", "PYTHONPYCACHEPREFIX"):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(tmp), SPECTER_RUN_TAG=tag)
    robot = [str(WT / ".venv" / "bin" / "robot"), "--pythonpath", str(WT / "python"), "--log", "NONE",
             "--report", "NONE", "--outputdir", str(outdir)]
    if target == "spec":
        cmd = robot + [str(SUITES[suite])]
    elif target == "rust_sim":
        env["SPECTER_RUST_SIM"] = RUST_SIM
        cmd = [str(WT / "tools" / "netns-exec")] + robot + ["--variable", "SPECTER_TARGET:rust_sim",
                                                             str(SUITES[suite])]
    else:
        env.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        cmd = [str(WT / "tools" / "netns-exec")] + robot + ["--variable", "SPECTER_TARGET:legacy_sim",
                                                             str(SUITES[suite])]
    cmd = ["timeout", "900"] + cmd

    seen = {}  # (pid, starttime) -> record
    stop = threading.Event()

    def watch():
        while not stop.is_set():
            for pid, start, exe, pcwd, comm in tagged(tag):
                key = (pid, start)
                rec = seen.setdefault(key, {"pid": pid, "comm": comm, "exe": exe, "cwd": pcwd, "first": None,
                                            "last": None})
                now = time.monotonic() - t0
                rec["first"] = rec["first"] if rec["first"] is not None else now
                rec["last"] = now
            stop.wait(0.25)

    load0 = loadavg()
    with open(outdir / "console.txt", "wb") as log:
        t0 = time.monotonic()
        wall0 = time.time()
        proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT)
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        rc = proc.wait()
        seconds = time.monotonic() - t0
        stop.set()
        watcher.join()
    killed = kill_tagged(tag)
    console = (outdir / "console.txt").read_text(errors="replace")
    m = re.findall(r"^\d+ tests?, \d+ passed, \d+ failed.*$", console, re.M)
    rec = {"target": target, "suite": suite, "n": int(n), "tag": tag, "cmd": cmd, "cwd": str(cwd),
           "rc": rc, "seconds": round(seconds, 2), "wall_start": wall0, "wall_end": time.time(),
           "summary": m[-1] if m else None, "load_before": load0, "load_after": loadavg(),
           "sim_processes": sorted(seen.values(), key=lambda r: r["first"]), "killed_after_run": killed,
           "leftover_sim_workdirs": sorted(p.name for p in tmp.iterdir())}
    (outdir / "run.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(f"{name}: rc={rc} {seconds:.1f}s summary={rec['summary']!r} sims={len(seen)} "
          f"killed={len(killed)} leftover_workdirs={len(rec['leftover_sim_workdirs'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
