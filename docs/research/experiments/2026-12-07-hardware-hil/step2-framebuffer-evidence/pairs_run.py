#!/usr/bin/env python3
"""Stories with a capture of the screen after every step, on one target; writes a manifest next to the PNGs.

usage: pairs_run.py <serial|legacy_sim> <out-dir> <story id>...   (recorded and edges suites)
"""
import json
import sys
import time
from pathlib import Path

W = Path("/root/src/worktrees/specte-rs-hil-spike")
sys.path.insert(0, str(W / "tools"))
sys.path.insert(0, str(W / "python"))
import run_stories as R  # noqa: E402
from specter_harness.device import DeviceSession  # noqa: E402

target, out, ids = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
known = {s["id"]: s for s in R.load_stories("recorded", []) + R.load_stories("edges", [])}
unknown = [i for i in ids if i not in known]
if unknown:
    sys.exit(f"unknown story ids: {unknown}")
stories = [known[i] for i in ids]
state = {"story": None, "n": 0, "shots": []}
original_observe = R.observe


def shot(d, ev, label):
    state["n"] += 1
    n = state["n"]
    screen = ev.get("screen", "?")
    name = f"{state['story']}.{n:02d}.{label}.{screen}"
    t0 = time.monotonic()
    d.capture(name)
    backend = d._backend
    figures = {k: backend.dump.get(k) for k in ("parts", "runs", "bytes", "ms")} if target == "serial" else {}
    state["shots"].append({"story": state["story"], "n": n, "label": label, "screen": screen,
                           "title": ev.get("title"), "seq": ev.get("seq"), "file": f"artifacts/screens/{name}.png",
                           "wall_s": round(time.monotonic() - t0, 2), **figures})
    return n


def observing(d, first, quiet=0.8):
    last = original_observe(d, first, quiet)
    shot(d, last, "step")
    return last


R.observe = observing
out.mkdir(parents=True, exist_ok=True)
results = {}
for story in stories:
    state.update(story=story["id"], n=0)
    d = None
    t0 = time.monotonic()
    try:
        d = DeviceSession(target=target, fresh=True, screenshots=True, artifacts=str(out / "artifacts"))
        shot(d, d.current_screen(timeout=60), "start")
        r = R.run_story(d, story, None)
    except Exception as ex:
        r = {"ok": None, "error": f"{type(ex).__name__}: {str(ex)[:200]}"}
    finally:
        if d is not None:
            d.close()
    r["seconds_with_captures"] = round(time.monotonic() - t0, 1)
    results[story["id"]] = r
    verdict = {True: "PASS", False: "FAIL", "skip": "SKIP"}.get(r["ok"], "NONE")
    print(f"{story['id']:<9} {verdict} {r.get('steps_passed', 0)}/{r.get('steps_total', 0)} steps "
          f"{r['seconds_with_captures']:6.1f} s  {r.get('error', '')[:120]}{r.get('errors', [''])[0][:120]}", flush=True)
    (out / "manifest.json").write_text(json.dumps({"target": target, "stories": results,
                                                   "shots": state["shots"]}, indent=1, ensure_ascii=False) + "\n")
