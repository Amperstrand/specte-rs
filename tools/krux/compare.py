#!/usr/bin/env python3
"""Compares the recordings of the Krux frontend with the recordings of the reference
executor (`tools/krux/ref.py`), step by step: the screen the Rust side draws at an input
against the screen the upstream drew at the same input, as the calls their displays made
(`specte_krux::layout::draws` against the record of the upstream's `lcd`).

What is compared, per step: the strings drawn (where, which), the rectangles filled (the
selected row of a menu, the bar of a status), and the QR codes (the modules a side). The
recordings are made of the same calls on both sides; the fonts and the pixels are the
renderer's and are not judged (`docs/krux.md`).

One equivalence is written here, and only one: an outline of the upstream and a fill of the
frontend over the same rectangle are one selection (`outline ≡ fill`), and both records are
read from the last `clear` of the panel (the reference resets its record there; the
frontend's log says `Clear`). Every other difference is reported, and each is named by its
cause, by the rules below, as one of the classes of `docs/krux.md`:

- `unimplemented`: the frontend drew its notice ("Not built in this frontend"); the feature
  is not built here and the screen says so.
- `simulator-camera`: the upstream drew the error of its simulator's camera (OpenCV); the
  simulator has no camera (`docs/krux.md`, "The simulator"), and the frontend waits for a
  frame on its virtual one.
- `simulator-ended`: the upstream's recording ends at the step, having drawn nothing: its
  simulator ends the application where it reboots or shuts down (`machine.reset`), and the
  steps the frontend still takes are not compared.
- `unresolved`: anything else: an implementation bug, an intentional divergence not yet
  recorded, or a difference nobody has read yet. The exit code is 2 while one stands.

A step after a divergence with no signature of its own is the consequence of the one
before it, and is named with it (the step it began at).

Usage:

    python3 tools/krux/compare.py --reference <dir> --frontend <dir> [--out <dir>]

Writes `summary.json` and `report.md` under `--out` (default: the frontend directory).
"""

import argparse
import json
import os
import sys
from collections import Counter


def key(call):
    """The key a draw call is compared by: its kind, its place, and what it says. The
    reference records `{op, ...}`; the frontend's log is serde's `{Text: {...}}`."""
    if isinstance(call, str):
        # serde writes the unit variant `Clear` as its name alone
        return ("clear",)
    if "op" not in call:
        ((op, body),) = call.items()
        call = dict(body, op=op.lower())
    op = call["op"]
    if op == "text":
        return ("text", call["x"], call["y"], call["text"])
    if op == "draw_line":
        return ("line", call["x"], call["y"], call["w"], call["h"])
    if op in ("fill", "outline"):
        # the equivalence of a selection: an outline of the upstream is a fill here
        return ("select", call["x"], call["y"], call["w"], call["h"], call["color"])
    if op == "qr":
        # what is scanned is the data: the modules are the encoder's (`docs/krux.md`)
        return ("qr", call.get("d", call["n"]))
    # the lines of a touch menu and of a settings pad: drawn by the upstream, not by the
    # renderer; compared as their end points (the reference as x, y, w, h; the frontend's
    # `Line` as x0, y0, x1, y1)
    if op == "line":
        return ("line", call["x0"], call["y0"], call["x1"], call["y1"])
    return (op, call["x"], call["y"], call["w"], call["h"])


def since_clear(calls):
    """What stands on the panel: the reference's record is what was drawn since the last
    `clear`; the frontend's log carries its clears as `{"Clear": null}` entries and is cut
    at the last one the same way."""
    cut = 0
    for i, c in enumerate(calls):
        if c == "Clear" or key(c) == ("clear",):
            cut = i + 1
    return calls[cut:]


def compare_step(ref, front):
    ref_keys = Counter(key(c) for c in since_clear(ref))
    front_keys = Counter(key(c) for c in since_clear(front))
    missing = list((ref_keys - front_keys).elements())
    extra = list((front_keys - ref_keys).elements())
    return missing, extra


NOTICE = "not built in this"   # the notice the frontend draws for a feature not built
CAMERA = "opencv"               # the error of the simulator's camera, as the upstream prints it


def texts(calls):
    return " ".join(k[3] for k in calls if k[0] == "text").lower()


def classify(missing, extra, run, step):
    """The cause of a divergent step, and the step the divergence it belongs to began at:
    a rule of its own when the step carries a signature, else the run it is in (the cause
    and the first step of the divergence before it)."""
    if NOTICE in texts(extra):
        return "unimplemented", step
    if CAMERA in texts(missing):
        return "simulator-camera", step
    if run:
        return run
    return "unresolved", step


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True)
    parser.add_argument("--frontend", required=True)
    parser.add_argument("--out", default=None)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    out = args.out or args.frontend
    os.makedirs(out, exist_ok=True)
    names = sorted(n[:-5] for n in os.listdir(args.reference) if n.endswith(".json"))
    summary = {"stories": [], "steps": 0, "equal": 0, "divergent": 0, "not_compared": 0,
               "causes": {"unimplemented": 0, "simulator-camera": 0, "simulator-ended": 0, "unresolved": 0}}
    lines = ["# The Krux frontend against the upstream", ""]
    for name in names:
        ref_path = os.path.join(args.reference, name + ".json")
        front_path = os.path.join(args.frontend, name + ".json")
        if not os.path.exists(front_path):
            summary["stories"].append({"name": name, "status": "no recording of the frontend"})
            continue
        ref = json.load(open(ref_path, encoding="utf-8"))["steps"]
        front = json.load(open(front_path, encoding="utf-8"))["steps"]
        story = {"name": name, "steps": 0, "equal": 0, "divergent": 0, "not_compared": 0, "differences": []}
        run = None   # (the cause of the divergence the story is in, the step it began at)
        for i in range(max(len(ref), len(front))):
            if i >= len(ref) or i >= len(front):
                story["not_compared"] += 1
                summary["not_compared"] += 1
                continue
            inp = ref[i]["input"]
            if i < len(front) and front[i]["input"] != inp:
                story["differences"].append({"step": i + 1, "input": inp, "why": "the inputs diverge"})
                story["not_compared"] += 1
                summary["not_compared"] += 1
                continue
            story["steps"] += 1
            summary["steps"] += 1
            missing, extra = compare_step(ref[i]["draws"], front[i]["draws"])
            if not missing and not extra:
                story["equal"] += 1
                summary["equal"] += 1
                run = None   # the two sides draw the same again
            else:
                story["divergent"] += 1
                summary["divergent"] += 1
                if i == len(ref) - 1 and len(front) > len(ref) and not missing:
                    cause, began = "simulator-ended", i + 1
                else:
                    cause, began = classify(missing, extra, run, i + 1)
                run = (cause, began)
                summary["causes"][cause] += 1
                story["differences"].append({"step": i + 1, "input": inp, "cause": cause, "began": began,
                                             "upstream_drew": missing, "frontend_drew": extra})
        summary["stories"].append(story)
        lines.append(f"## {name}: {story['equal']} of {story['steps']} steps equal")
        lines.append("")
        for d in story["differences"][:12]:
            if "why" in d:
                lines.append(f"- step {d['step']} {d['input']}: {d['why']}")
                continue
            tag = f" ({d['cause']}" + (f", since step {d['began']}" if d.get("began") != d["step"] else "") + ")"
            lines.append(f"- step {d['step']} `{d['input']}`{tag}:")
            for k in d["upstream_drew"][:6]:
                lines.append(f"    - upstream drew {k}")
            for k in d["frontend_drew"][:6]:
                lines.append(f"    - frontend drew {k}")
        lines.append("")
        if not args.quiet:
            print(f"{name}: {story['equal']} of {story['steps']} equal, {story['divergent']} divergent")
    json.dump(summary, open(os.path.join(out, "summary.json"), "w", encoding="utf-8"), indent=1)
    causes = summary["causes"]
    lines.insert(2, f"{summary['equal']} of {summary['steps']} steps equal; {summary['divergent']} divergent "
                    f"({causes['unimplemented']} of a feature not built, {causes['simulator-camera']} of the simulator's camera, "
                    f"{causes['simulator-ended']} of the simulator ending at a reboot, "
                    f"{causes['unresolved']} unresolved); {summary['not_compared']} not compared.")
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(lines[2])
    if causes["unresolved"]:
        print(f"unresolved divergences stand: {causes['unresolved']} (report.md names them)")
        sys.exit(2)


if __name__ == "__main__":
    main()
