#!/usr/bin/env python3
"""The recordings of the SeedSigner frontend that `tools/wasm-emulator/harness/seedsigner.ts`
judges the module against (spec/seedsigner/recorded/*.json), made from what the device's own
test wrote with SPECTE_STORY_OUT — the device application on the host, the first executor of
these stories. Generated, never edited by hand:

    cd rust/board && SPECTE_STORY_OUT=../../build/seedsigner-stories cargo host-test \\
        -p specte-device --features seedsigner --test seedsigner_stories
    python3 rust/board/tools/seedsigner_recorded.py build/seedsigner-stories

Every story of spec/seedsigner/stories/p0.json goes into recorded/p0.json and the export of the
xpub of p2 (`p2_xpub_export`) into recorded/p2_xpub_export.json: the SUITES of the harness. A
step keeps what the screen event says on the wire (screen, title, buttons, keys, labels, note,
message) and the key that led to it; the frame (a picture of the step) is not kept.
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
STORIES = ROOT / "spec" / "seedsigner" / "stories"
RECORDED = ROOT / "spec" / "seedsigner" / "recorded"
SUITES = (("p0.json", None, "p0.json"), ("p2.json", "p2_xpub_export", "p2_xpub_export.json"))
FIELDS = ("key", "screen", "title", "buttons", "keys", "labels", "note", "message")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    out = pathlib.Path(argv[1])
    RECORDED.mkdir(parents=True, exist_ok=True)
    for story_file, only, recording in SUITES:
        stories = json.loads((STORIES / story_file).read_text(encoding="utf-8"))["stories"]
        kept: dict[str, dict] = {}
        for story in stories:
            if only is not None and story["name"] != only:
                continue
            path = out / f"{story['name']}.json"
            if not path.is_file():
                print(f"{path} is not there: the stories test writes it with SPECTE_STORY_OUT", file=sys.stderr)
                return 1
            record = json.loads(path.read_text(encoding="utf-8"))
            if record["name"] != story["name"] or record["keys_played"] != len(story["keys"]):
                print(f"{path} is not the recording of {story['name']} as the tree has it", file=sys.stderr)
                return 1
            kept[story["name"]] = {
                "name": story["name"],
                "keys_played": record["keys_played"],
                "steps": [{field: step[field] for field in FIELDS} for step in record["steps"]],
            }
        target = RECORDED / recording
        text = json.dumps(kept, indent=1, sort_keys=True) + "\n"
        target.write_text(text, encoding="utf-8")
        print(f"{target.relative_to(ROOT)}: {len(kept)} stories, {sum(len(s['steps']) for s in kept.values())} steps")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
