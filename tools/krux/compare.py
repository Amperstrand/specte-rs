#!/usr/bin/env python3
"""Compares the recordings of the Krux frontend with the recordings of the reference
executor (`tools/krux/ref.py`), step by step: the screen the Rust side draws at an input
against the screen the upstream drew at the same input, as the calls their displays made
(`specte_krux::layout::draws` against the record of the upstream's `lcd`).

What is compared, per step: the strings drawn (where, which), the rectangles filled (the
selected row of a menu, the bar of a status), and the QR codes (the modules a side). The
recordings are made of the same calls on both sides; the fonts and the pixels are the
renderer's and are not judged (`docs/krux.md`).

One equivalence is written here, and only one: where the upstream outlines a choice (Yes or
No, the keys of a keypad, the Esc and Go of the editor), the frontend fills a box, because
the renderer has no outline and the tree draws no pixels of its own; an outline and a fill
of the same rectangle are the same selection (`outline ≡ fill`). Every other difference is
reported, and each reported difference is one of the classes of `docs/krux.md` by the
person who reads the report: an implementation bug, a simulator limitation, a hardware
limitation, an intentional divergence, a feature not built, or a discrepancy unresolved.

Usage:

    python3 tools/krux/compare.py --reference <dir> --frontend <dir> [--out <dir>]

Writes `summary.json` and `report.md` under `--out` (default: the frontend directory).
"""

import argparse
import json
import os
from collections import Counter


def key(call):
    """The key a draw call is compared by: its kind, its place, and what it says. The
    reference records `{op, ...}`; the frontend's log is serde's `{Text: {...}}`."""
    if "op" not in call:
        ((op, body),) = call.items()
        call = dict(body, op=op.lower())
    op = call["op"]
    if op == "text":
        return ("text", call["x"], call["y"], call["text"])
    if op in ("fill", "outline"):
        # the equivalence of a selection: an outline of the upstream is a fill here
        return ("select", call["x"], call["y"], call["w"], call["h"], call["color"])
    if op == "qr":
        return ("qr", call["n"])
    # the lines of a touch menu and of a settings pad: drawn by the upstream, not by the
    # renderer; compared as their end points
    return (op, call["x"], call["y"], call["w"], call["h"])


def compare_step(ref, front):
    ref_keys = Counter(key(c) for c in ref)
    front_keys = Counter(key(c) for c in front)
    missing = list((ref_keys - front_keys).elements())
    extra = list((front_keys - ref_keys).elements())
    return missing, extra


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
    summary = {"stories": [], "steps": 0, "equal": 0, "divergent": 0, "not_compared": 0}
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
            else:
                story["divergent"] += 1
                summary["divergent"] += 1
                story["differences"].append({"step": i + 1, "input": inp, "upstream_drew": missing, "frontend_drew": extra})
        summary["stories"].append(story)
        lines.append(f"## {name}: {story['equal']} of {story['steps']} steps equal")
        lines.append("")
        for d in story["differences"][:12]:
            if "why" in d:
                lines.append(f"- step {d['step']} {d['input']}: {d['why']}")
                continue
            lines.append(f"- step {d['step']} `{d['input']}`:")
            for k in d["upstream_drew"][:6]:
                lines.append(f"    - upstream drew {k}")
            for k in d["frontend_drew"][:6]:
                lines.append(f"    - frontend drew {k}")
        lines.append("")
        if not args.quiet:
            print(f"{name}: {story['equal']} of {story['steps']} equal, {story['divergent']} divergent")
    json.dump(summary, open(os.path.join(out, "summary.json"), "w", encoding="utf-8"), indent=1)
    lines.insert(2, f"{summary['equal']} of {summary['steps']} steps equal; {summary['divergent']} divergent; {summary['not_compared']} not compared.")
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"{summary['equal']} of {summary['steps']} steps equal; {summary['divergent']} divergent; {summary['not_compared']} not compared.")


if __name__ == "__main__":
    main()
