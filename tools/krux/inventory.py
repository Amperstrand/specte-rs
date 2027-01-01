#!/usr/bin/env python3
"""Writes the inventory of the Krux frontend (`docs/krux-inventory.json`): what is built,
what says it is not built and what is disabled, menu by menu, and which stories reach and
take each of it.

The menus come from the frontend itself, printed by its inventory example (`rust/board/krux
&& cargo run -q -p specte-krux --example inventory --target x86_64-unknown-linux-gnu`,
the tables of `rust/board/krux/src/menus.rs`, with the line of the upstream each cites); the
coverage comes from the recordings of the story runner (`SPECTE_KRUX_OUT=<dir> cargo test -p
specte-device --features krux --test krux_stories`, `tools/krux/all.py`): a story reaches a
menu where a step of it stands on that menu, and takes an item where, the cursor on it, the
next step stands elsewhere. The screens are read from the same recordings: the name the
console gives each and the stories that reach it.

    python3 tools/krux/inventory.py --menus /tmp/krux-menus.json --recordings /tmp/kruxcmp/frontend [--out docs/krux-inventory.json]

The upstream is never read here: the ids and the sources are the frontend's tables, and a
row says what the frontend does, not what the upstream would.
"""

import argparse
import glob
import json
import os
import re
from collections import Counter


def focus(note):
    """The row the cursor is on, where the note of the step says (`focus=N ...`)."""
    m = re.search(r"focus=(\d+)", note or "")
    return int(m.group(1)) if m else None


def coverage(recordings):
    """For each menu id: the stories that stand on it, and the items whose way they take."""
    reached = Counter()
    taken = Counter()
    screens = {}
    for path in sorted(glob.glob(os.path.join(recordings, "*.json"))):
        story = os.path.basename(path)[:-5]
        steps = json.load(open(path, encoding="utf-8"))["steps"]
        for i, step in enumerate(steps):
            snap = step["snapshot"]
            state = snap.get("state") or ""
            screen = screens.setdefault(state, {"state": state, "screen": snap.get("screen"), "stories": [], "steps": 0})
            screen["steps"] += 1
            if story not in screen["stories"]:
                screen["stories"].append(story)
            if not state.startswith("menu."):
                continue
            reached[(state, story)] += 1
            if i + 1 < len(steps) and steps[i + 1]["snapshot"].get("state") != state:
                at = focus(snap.get("note"))
                if at is not None and "tap" not in step["input"]:
                    taken[(state, at, story)] += 1
    return reached, taken, screens


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--menus", required=True, help="the JSON the inventory example of specte-krux prints")
    parser.add_argument("--recordings", required=True, help="the recordings of the story runner (SPECTE_KRUX_OUT)")
    parser.add_argument("--upstream", default="selfcustody/krux at the commit docs/krux.md names",
                        help="the name of the pinned upstream, as the page of the frontend names it")
    parser.add_argument("--out", default=None, help="default: docs/krux-inventory.json of the tree")
    args = parser.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    out = args.out or os.path.join(here, "..", "..", "docs", "krux-inventory.json")
    menus = json.load(open(args.menus, encoding="utf-8"))["menus"]
    reached, taken, screens = coverage(args.recordings)

    counts = Counter()
    for menu in menus:
        menu["reached_in"] = sorted({story for (state, story) in reached if state == menu["id"]})
        counts["menus"] += 1
        for item in menu["items"]:
            at = int(item["id"].rsplit(".", 1)[1])
            item["taken_in"] = sorted({story for (state, i, story) in taken if state == menu["id"] and i == at})
            counts[item["status"]] += 1
            counts["items"] += 1
            if item["taken_in"]:
                counts["taken"] += 1
    inventory = {
        "frontend": "krux",
        "generated_by": "tools/krux/inventory.py: the inventory example of specte-krux and the recordings of device/tests/krux_stories.rs",
        "upstream": args.upstream,
        "counts": dict(counts),
        "menus": menus,
        "screens": sorted(screens.values(), key=lambda s: (-(s["steps"]), s["state"])),
    }
    json.dump(inventory, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"{out}: {counts['menus']} menus, {counts['items']} items ({counts['built']} built, "
          f"{counts['not_built']} not built, {counts['disabled']} disabled), {counts['taken']} taken by a story; "
          f"{len(screens)} screens reached")


if __name__ == "__main__":
    main()
