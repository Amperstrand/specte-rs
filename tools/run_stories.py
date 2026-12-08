#!/usr/bin/env python3
"""Replay recorded stories on one target: one line per story, a JSON summary at the end.

On a board that runs the legacy firmware:

  SPECTER_BOARD_CONSOLE=rfc2217://192.168.13.221:49877?ign_set_control \\
      .venv/bin/python tools/run_stories.py --target serial --suite recorded \\
      --image /path/to/specter-diy.bin

On the simulator (the same steps, for comparison; the simulator needs its TCP ports):

  tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded

The simulator runs the application from the bytecode frozen into its binary, the board's
compiler (--legacy-code source compiles the tree at run time instead), and the run's summary
records what it ran: the binary's digest, the commit its frozen application names, and whether
the source tree still builds that.

A story runs from a fresh device through the same steps on every target: the
two PIN entries of the boot, then every recorded step, each one checked against
what the story expects, with the semantics of the Robot keywords. On a board a
load can take 14 s, and a step that changes no screen emits nothing to wait
for. So a step waits long only when the expected screen is not the one shown.

On the serial target the board's identity is read first and compared with the
image given as --image (the same definition as tools/bundle_identity.py): on a
mismatch the board does not run that bundle, nothing runs, the exit code is 2.
A target that reports no SD card (a board without one, the simulator with
SPECTER_LEGACY_SD=absent) ends a story as skipped before its first step that
needs a card.

A run saves the trace of every story (actions and the screens observed after
them, volatile text masked) under --out/traces. A board and the simulator are
not reachable from one process, the simulator needs a network namespace and the
bench is outside of it, so the two are compared in two runs: the simulator's
run writes its traces, and the board's run names that directory as --against.

Exit code: 0 when every story passed, 1 when one failed or could not be judged,
2 when nothing ran.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

SUITES = {
    "recorded": ROOT / "spec" / "stories" / "recorded.json",
    "edges": ROOT / "spec" / "stories" / "recorded_edges.json",
    "wallet_types": ROOT / "spec" / "stories" / "wallet_types_v1.json",
}
FIRST_WAIT = 3.0
LOAD_WAIT = 45.0
MASKS = [
    r"(Firmware version )\S+",
    r"Switch network \([^)]*\)",
    r"\b[0-9a-fA-F]{6,}\b",
    r"[1-9A-HJ-NP-Za-km-z]{20,}",
    r"m/(?:\d+h?/){1,}[\d*h*/]*",
    r"\b\d{2,}\b",
    r"(?:[a-z]{3,8}\s+){5,}[a-z]{3,8}",
]
ONE_WORD = re.compile(r"[a-z]+")


def hush(text: str) -> str:
    for rx in MASKS:
        text = re.sub(rx, "<masked>", text)
    return text


def hush_hint(step: dict) -> dict:
    """A screen that says 'these words' shows a word of the device's mnemonic next to it: every
    one-word lowercase text of such a screen is replaced."""
    texts = [w.get("text") for w in step.get("widgets", []) if isinstance(w.get("text"), str)]
    if not any("these words" in t for t in texts):
        return step
    for w in step.get("widgets", []):
        text = w.get("text")
        if isinstance(text, str) and ONE_WORD.fullmatch(text):
            w["text"] = "<hint>"
    return step


def load_stories(suite: str, ids: list[str]) -> list[dict]:
    data = json.loads(SUITES[suite].read_text())
    stories = data["stories"] if isinstance(data, dict) else data
    if ids:
        by_id = {s["id"]: s for s in stories}
        missing = [i for i in ids if i not in by_id]
        if missing:
            sys.exit(f"unknown story ids: {' '.join(missing)}")
        stories = [by_id[i] for i in ids]
    return stories


def observe(d, first: float, quiet: float = 0.8) -> dict | None:
    marker = d._marker_after_action()
    last = None
    for _ in range(8):
        ev = d.gui.wait_screen(None, timeout=first if last is None else quiet, after_seq=marker)
        if ev is None:
            break
        last = ev
        marker = ev.get("seq", marker)
        d.trace.add_screen(ev)
    if last is None:
        last = d.current_screen(timeout=15)
    return last


SD_STEP = re.compile(r"Save to SD|\(plaintext\)")


def run_story(d, story: dict, absent: list[str] | None = None) -> dict:
    """One story from a fresh device. A step that needs something the board reports as absent
    (absent: names of !status flags) ends the story as skipped at that step."""
    import crawl_legacy as C
    from specter_harness.expectations import check_expectation

    res: dict = {"ok": None, "steps_total": len(story["steps"]), "seconds": None}
    t0 = time.monotonic()
    try:
        cur = d.current_screen(timeout=60)
        res["ok"] = True
        for i, step in enumerate(story["steps"]):
            expect = step.get("expect") or {}
            text = " ".join(str(v) for k, v in step.items() if k not in ("action", "expect"))
            if "sd" in (absent or []) and SD_STEP.search(text):
                res.update(ok="skip", skipped_at=i, reason="needs an SD card; the target reports none")
                break
            pending = bool(check_expectation(cur, expect))
            C.perform(d, [{"do": step["action"], **{k: v for k, v in step.items() if k not in ("action", "expect")}}])
            last = observe(d, LOAD_WAIT if pending else FIRST_WAIT)
            errs = check_expectation(last, expect)
            late = 0
            while errs and last.get("seq", 0) > cur.get("seq", 0):
                ev = d.gui.wait_screen(None, timeout=LOAD_WAIT, after_seq=last["seq"])
                if ev is None:
                    break
                d.trace.add_screen(ev)
                last = ev
                late += 1
                errs = check_expectation(last, expect)
            if late:
                res["late_screens"] = res.get("late_screens", 0) + late
            res["steps_passed"] = i
            if errs:
                res.update(ok=False, failed_step=i, action={k: v for k, v in step.items() if k != "expect"},
                           shown=C.short(last), errors=[hush(e) for e in errs])
                break
            cur = last
        else:
            res["steps_passed"] = len(story["steps"])
    except Exception as ex:
        res.update(ok=None, error=hush(f"{type(ex).__name__}: {str(ex)[:200]}"))
    res["seconds"] = round(time.monotonic() - t0, 1)
    return res


def new_session(target: str, out: Path, legacy_code: str | None = None):
    from specter_harness.device import DeviceSession

    return DeviceSession(target=target, fresh=True, artifacts=str(out / "artifacts"), legacy_code=legacy_code)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("ids", nargs="*", help="story ids (default: every story of the suite)")
    ap.add_argument("--target", default="serial", choices=["serial", "legacy_sim"])
    ap.add_argument("--suite", default="recorded", choices=sorted(SUITES))
    ap.add_argument("--console", help="pyserial URL of the board's console (default: SPECTER_BOARD_CONSOLE)")
    ap.add_argument("--image", type=Path, help="the specter-diy.bin the board has to run")
    ap.add_argument("--against", type=Path,
                    help="traces directory of a run on another target; every story's trace is compared with its file there")
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "stories")
    ap.add_argument("--legacy-code", choices=["frozen", "source"],
                    help="what the simulator runs: the bytecode frozen into its binary (default, the board's "
                         "compiler) or the source tree compiled at run time (default: SPECTER_LEGACY_CODE, frozen)")
    args = ap.parse_args()
    if args.console:
        os.environ["SPECTER_BOARD_CONSOLE"] = args.console
    stories = load_stories(args.suite, args.ids)
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    from specter_harness.device import diff_traces, normalize_trace

    summary: dict = {"target": args.target, "suite": args.suite, "stories": {}}
    absent = None
    if args.target == "serial":
        from specter_harness.device import DeviceSession

        d = DeviceSession(target="serial", fresh=False, artifacts=str(out / args.target / "artifacts"))
        try:
            ident = d._backend.read_identity()
            sd = d._backend.status().get("sd")
        finally:
            d.close()
        summary["board"] = {"sd": sd}
        absent = ["sd"] if sd is False else None
        if sd is False:
            print("board: no SD card; a story stops as skipped at its first step that needs one", flush=True)
        summary["identity"] = {k: ident.get(k) for k in ("firmware", "head_end", "tail_end", "device", "git")}
        if args.image is not None:
            import bundle_identity

            want = bundle_identity.firmware_identity(args.image.read_bytes())
            summary["image"] = {"file": str(args.image), **{k: want[k] for k in ("firmware", "head_end", "tail_end")}}
            got = (ident.get("firmware"), ident.get("head_end"), ident.get("tail_end"))
            need = (want["firmware"], want["head_end"], want["tail_end"])
            if got != need:
                summary["verdict"] = "the board does not run the image given: nothing ran"
                print(f"identity: board {got[0][:16]} ends at {got[2]}; image {need[0][:16]} ends at {need[2]}: "
                      f"the board does not run this bundle, nothing ran", flush=True)
                print(json.dumps(summary, ensure_ascii=False), flush=True)
                return 2
    dead = None
    for story in stories:
        sid = story["id"]
        d = None
        try:
            d = new_session(args.target, out, args.legacy_code)
            if args.target == "legacy_sim" and "simulator" not in summary:
                summary["simulator"] = d._backend.identity_info
                sim = summary["simulator"]
                tree = sim["tree"]
                frozen = (f", the tree's src/ {tree['frozen']}" if "frozen" in tree else "")
                boot = f"; what boot.py gives the device: {', '.join(sorted(sim['boot']))}" if sim.get("boot") else ""
                card = sim.get("sd", "present")
                no_card = "; no SD card" if card == "absent" else ""
                print(f"simulator: {sim['code']} application of commit {sim['application']['commit'][:7]}, "
                      f"tree {tree['head']} (src/ {tree['src']}{frozen}); binary {sim['binary']['sha256'][:8]} of "
                      f"{sim['binary']['bytes']} bytes, built {sim['binary']['built']}{boot}{no_card}", flush=True)
                if card == "absent":
                    absent = ["sd"]
                    print("simulator: no SD card; a story stops as skipped at its first step that needs one", flush=True)
            r = run_story(d, story, absent)
            path = out / "traces" / f"{sid}.{args.target}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"target": args.target, "id": sid,
                                        "steps": normalize_trace(d.trace.steps, MASKS)}, ensure_ascii=False) + "\n")
            path.with_suffix(".layout.json").write_text(json.dumps(
                {"target": args.target, "id": sid,
                 "steps": [hush_hint(s) for s in normalize_trace(d.trace.steps, MASKS, True)]}, ensure_ascii=False) + "\n")
        finally:
            if d is not None:
                d.close()
        summary["stories"][sid] = r
        verdict = {True: "PASS", False: "FAIL", "skip": "SKIP"}.get(r["ok"], "NONE")
        line = f"{sid:<9} {verdict} {r.get('steps_passed', 0)}/{r['steps_total']} steps {r['seconds']:6.1f} s"
        if r["ok"] is False:
            line += f"  step {r['failed_step']} {r['action']}: {r['errors'][0][:150]}"
        elif r["ok"] is None:
            line += f"  {r['error'][:150]}"
        elif r["ok"] == "skip":
            line += f"  step {r['skipped_at']} {r['reason']}"
        other = ([p for p in args.against.glob(f"{sid}.*.json")
                  if not p.name.endswith(f".{args.target}.json") and not p.name.endswith(".layout.json")]
                 if args.against else [])
        if other and r["ok"] != "skip":
            base = json.loads(other[0].read_text())
            diffs = diff_traces(json.loads(path.read_text())["steps"], base["steps"])
            summary["stories"][sid]["trace_diffs"] = diffs
            line += (f"  | trace vs {base['target']}: {len(diffs)} differences" if diffs
                     else f"  | trace = {base['target']}")
        print(line, flush=True)
        if r["ok"] is None and "did not" in (r.get("error") or ""):
            dead = r["error"]
            break
    for story in stories[len(summary["stories"]):]:
        summary["stories"][story["id"]] = {"ok": None, "error": "not run: " + (dead or "the run stopped")}
        print(f"{story['id']:<9} NONE not run: {hush(dead or 'the run stopped')[:90]}", flush=True)
    verdicts = [v["ok"] for v in summary["stories"].values()]
    summary["passed"] = verdicts.count(True)
    summary["failed"] = verdicts.count(False)
    summary["skipped"] = verdicts.count("skip")
    summary["not_judged"] = verdicts.count(None)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if verdicts and summary["failed"] == 0 and summary["not_judged"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
