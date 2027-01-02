#!/usr/bin/env python3
"""Planted defects — the controls of the touch tier (SPECTER-DIFF-FUZZ, specte-rs#442
c8249448863; amperstrand-ops#761).

A test tier proves nothing until a defect is planted and it is caught. Each plant is one
deliberate change to the port, at the place the charter names — digit routing, the release of
a stale press, deletion, the masking of a PIN — with the invariant of `touch.py` that must
fire on it. A plant the tier does not catch is a surviving control: the tier is blind there,
and that is reported, never counted as a pass. The unmutated tree is the control: nothing may
fire on it, or the invariants are false-red and every kill above is in doubt.

    plants.py list
    plants.py apply --root DIR NAME        # exactly one occurrence of the old text, or it refuses
    plants.py revert --root DIR            # every planted file back from its backup, by the registry
    jobs: tools/hp-qual/specter-diff-fuzz/jobs/plants.sh (amperstrand-ops) builds and checks each

The plants are never committed to the tree they are applied to: a job applies them to its
disposable checkout, and the sources here are the only durable copy.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

# what is planted in a tree is kept in this file of the tree's root — and nowhere else: a
# glob for `*.orig` would also find the `Cargo.toml.orig` of every vendored crate (318 of
# them in specte-rs's two vendor trees) and copy each over its Cargo.toml (2026-12-31,
# plants-1: every build after the first "failed to load source")
REGISTRY = ".plants-applied.json"
BACKUP = ".plant-orig"
TOUCH = "rust/board/device/src/session/touch.rs"
ENTRY = "rust/model/src/screen_entry.rs"
MODEL = "rust/model/src/lib.rs"

PLANTS = [
    {
        "name": "digit-routed-as-key",
        "what": "a digit key is sent to the text buffer as a key, not to the digits (touch.rs: the digit arm never matches)",
        "file": TOUCH,
        "old": "            Some(Tap::Key(k)) if is_digit(&k.key) => {\n",
        "new": "            Some(Tap::Key(k)) if is_digit(&k.key) && false => {\n",
        "expect": ["digit-routed-as-key"],
    },
    {
        "name": "stale-release-is-a-tap",
        "what": "a lift whose press was read on another screen counts as a tap (touch.rs: the screen check is dropped)",
        "file": TOUCH,
        "old": "                if self.down_on.take() != Some(self.screen_no) {\n                    event.tap = false;\n                }\n",
        "new": "                self.down_on.take();\n",
        "expect": ["tap-without-press"],
    },
    {
        "name": "delete-adds",
        "what": "the left arrow adds its glyph instead of taking a character back (screen_entry.rs)",
        "file": ENTRY,
        "old": "        } else if key == \"\\u{F053}\" {\n            held.pop();\n",
        "new": "        } else if key == \"\\u{F053}\" {\n            held.push_str(key);\n",
        "expect": ["delete-grows"],
    },
    {
        "name": "pin-drawn-unmasked",
        "what": "a masked text area shows what was typed (lib.rs: the mask characters are not applied; the flag stays)",
        "file": MODEL,
        "old": "                    Some(mask) => typed.chars().map(|_| mask).collect::<String>(),\n",
        "new": "                    Some(_) => typed.clone(),\n",
        "expect": ["masked-area-leaks-content"],
    },
    {
        "name": "reset-keeps-entry",
        "what": "the boot does not empty a masked entry (screen_entry.rs: show_screen keeps the buffer)",
        "file": ENTRY,
        "old": "            self.set(&buf, Var::Str(String::new()));\n",
        "new": "            self.set(&buf, Var::Str(held_once(&buf)));\n",
        "expect": ["unbuildable"],  # a control of the unbuildable class: `held_once` does not exist
    },
]


def plant_of(name: str) -> dict:
    for plant in PLANTS:
        if plant["name"] == name:
            return plant
    raise SystemExit("no plant %r: %s" % (name, ", ".join(p["name"] for p in PLANTS)))


def apply(root: Path, name: str) -> dict:
    plant = plant_of(name)
    path = Path(root) / plant["file"]
    text = path.read_text(encoding="utf-8")
    count = text.count(plant["old"])
    if count != 1:
        return {"name": name, "applied": False, "why": "the old text occurs %d times, not once: the tree moved" % count}
    backup = Path(str(path) + BACKUP)
    if not backup.exists():
        shutil.copyfile(path, backup)
    path.write_text(text.replace(plant["old"], plant["new"]), encoding="utf-8")
    registry = Path(root) / REGISTRY
    held = json.loads(registry.read_text()) if registry.exists() else []
    held.append({"plant": name, "file": plant["file"], "backup": str(backup)})
    registry.write_text(json.dumps(held))
    return {"name": name, "applied": True, "file": plant["file"]}


def revert(root: Path) -> list:
    """Every planted file back from its backup, by the registry alone; nothing else is touched.

    Two entries may name one backup — two plants in one file: the file is copied back from it
    and the backup unlinked once, the first time it is named, and the registry goes whatever the
    entries held (review #651 F10: the second entry raised on the unlinked backup, and the
    registry stayed behind)."""
    registry = Path(root) / REGISTRY
    back = []
    if registry.exists():
        done = set()
        for held in json.loads(registry.read_text()):
            backup = Path(root) / held["backup"]
            if str(backup) in done:
                continue
            done.add(str(backup))
            shutil.copyfile(backup, Path(root) / held["file"])
            backup.unlink()
            back.append(held["file"])
        registry.unlink()
    return back


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("command", choices=["list", "apply", "revert"])
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(argv)
    if args.command == "list":
        for plant in PLANTS:
            print("%s  expects %s  (%s)" % (plant["name"], ", ".join(plant["expect"]), plant["what"]))
        return 0
    if args.command == "apply":
        said = [apply(args.root, name) for name in args.names]
        print(said)
        return 0 if all(item.get("applied") for item in said) else 1
    said = {"restored": revert(args.root)}
    print(said)
    return 0


if __name__ == "__main__":
    sys.exit(main())
