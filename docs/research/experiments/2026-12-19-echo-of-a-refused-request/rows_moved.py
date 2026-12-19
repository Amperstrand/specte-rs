#!/usr/bin/env python3
"""The rows of two runs of the differential tool compared by id: the same seed gives the
same cases, so a verdict that differs is the port's change.

    .venv/bin/python docs/research/experiments/2026-12-19-echo-of-a-refused-request/rows_moved.py \
        <rows before>.jsonl <rows after>.jsonl

The run before is the one of `2026-12-19-differential-model-doors` (its summary is in the
tree; its rows file is not: the seed `2026-12-19-morning` gives its cases again).
"""
import collections
import json
import sys

sys.path.insert(0, "tools/differential")
import orchestrator  # noqa: E402

REFUSAL = "error: Can't find matching app for this request:\n\n "


def rows(path):
    with open(path, encoding="utf-8") as lines:
        return {row["id"]: row for row in map(json.loads, lines) if row}


def main(before_path, after_path):
    before, after = rows(before_path), rows(after_path)
    print(f"rows before/after: {len(before)} {len(after)}; same ids: {set(before) == set(after)}")
    same_cases = all(before[i]["kind"] == after[i]["kind"] and before[i]["case"] == after[i]["case"] for i in before)
    print(f"same cases: {same_cases}")
    changes = collections.Counter()
    for i in before:
        b, a = before[i], after[i]
        if b["verdict"] != a["verdict"]:
            changes[(b["kind"], b.get("known"), b["verdict"], a["verdict"], a.get("known"))] += 1
    print("verdict changes (kind, known before, verdict before, verdict after, known after):")
    for key, count in sorted(changes.items(), key=lambda item: -item[1]):
        print(f"   {count} {key}")
    moved = [i for i in before if after[i]["verdict"] == "parity" and before[i]["verdict"] != "parity"]
    back = [i for i in before if before[i]["verdict"] == "parity" and after[i]["verdict"] != "parity"]
    print(f"moved to parity: {len(moved)}; from parity: {len(back)}")
    print("legacy answers changed:", sum(1 for i in before if before[i]["legacy"] != after[i]["legacy"]))
    fields = collections.Counter()
    for i in before:
        b, a = before[i]["port"], after[i]["port"]
        if b != a and isinstance(b, dict) and isinstance(a, dict):
            for key in b:
                if b.get(key) != a.get(key):
                    fields[(before[i]["kind"], key)] += 1
        elif b != a:
            fields[(before[i]["kind"], "?")] += 1
    print("port answers changed, by kind and field:", dict(sorted(fields.items())))
    stays = collections.Counter(
        (after[i]["verdict"], after[i].get("known")) for i in before
        if before[i]["port"] != after[i]["port"] and before[i]["verdict"] == after[i]["verdict"])
    print("where the port's answer changed and the verdict stays:", dict(stays))
    long = [i for i in moved if len(after[i]["case"].get("request", "").encode()) > 240]
    blank = [i for i in long if set(after[i]["case"]["request"][240:340]) <= {" ", "\t", "\n", "\r"}]
    print(f"of the rows moved: {len(long)} over 240 bytes (the echo is not empty), {len(blank)} of them blanks there")
    tags = collections.Counter()
    for i in moved:
        for tag in orchestrator.tags(dict(after[i]["case"], cmd=after[i]["kind"])):
            if tag.startswith("door:"):
                tags[tag] += 1
    print("tags of the rows moved:", dict(sorted(tags.items())))
    prints = [i for i in after if str(after[i]["port"].get("line", "")).startswith(REFUSAL)]
    same = [i for i in prints if after[i]["port"]["line"] == after[i]["legacy"].get("line")]
    print(f"rows where the port prints the refusal: {len(prints)}; the line of the device: {len(same)}; "
          f"verdicts: {dict(collections.Counter(after[i]['verdict'] for i in prints))}")
    print("totals after:", dict(sorted(collections.Counter(r["verdict"] for r in after.values()).items())))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
