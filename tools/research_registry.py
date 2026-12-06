#!/usr/bin/env python3
"""Research registry of the standing mission (docs/research/mission.md): read and validate.

  python3 tools/research_registry.py check                 # the committed registry is well formed
  python3 tools/research_registry.py summary               # counts by track and status, experiments by priority
  python3 tools/research_registry.py list [--track N] [--status S] [--kind K]
  python3 tools/research_registry.py show ID               # one entry in full

The registry separates what was read (`status`, `basis`) from what is only assumed
(`applicability` is a hypothesis until an experiment records evidence). `check` refuses:
a duplicate id, an unknown status or track, an experiment that links to an unknown item
or has no measure, an entry past `listed` without a title, and a reproduced entry
without a result file (`result`).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / "docs" / "research" / "registry.json"
ORDER = ["listed", "metadata-verified", "abstract-read", "full-text-read", "artifact-inspected", "reproduced"]


def load() -> dict:
    return json.loads(REGISTRY.read_text())


def check(reg: dict) -> list[str]:
    problems = []
    allowed = set(reg["status_vocabulary"])
    if allowed != set(ORDER):
        problems.append(f"status vocabulary changed: {sorted(allowed)} against {ORDER}")
    ids = [i["id"] for i in reg["items"]]
    dup = [k for k, n in Counter(ids).items() if n > 1]
    if dup:
        problems.append(f"duplicate item ids: {dup}")
    for it in reg["items"]:
        if not it.get("title") and it["status"] != "listed":
            problems.append(f"{it['id']}: no title")
        if it["status"] not in allowed:
            problems.append(f"{it['id']}: unknown status {it['status']!r}")
        if str(it["track"]) not in reg["tracks"]:
            problems.append(f"{it['id']}: unknown track {it['track']!r}")
        if it["status"] == "reproduced" and not it.get("result"):
            problems.append(f"{it['id']}: reproduced without a result file (`result` must point under docs/research/)")
        if it["status"] in ORDER[2:] and not it.get("basis"):
            problems.append(f"{it['id']}: status {it['status']} without a basis")
    exp_ids = [e["id"] for e in reg["experiments"]]
    if len(exp_ids) != len(set(exp_ids)):
        problems.append("duplicate experiment ids")
    for e in reg["experiments"]:
        for ref in e["items"]:
            if ref not in ids:
                problems.append(f"{e['id']} links to unknown item {ref}")
        if e["status"] == "done" and not e.get("evidence"):
            problems.append(f"{e['id']}: done without evidence")
        if not e.get("measure"):
            problems.append(f"{e['id']}: no measure")
    return problems


def summary(reg: dict) -> list[str]:
    out = [f"registry updated {reg['updated']}: {len(reg['items'])} items, {len(reg['experiments'])} experiments, {len(reg['questions'])} questions"]
    by_t, by_s = Counter(), Counter()
    for it in reg["items"]:
        by_t[str(it["track"])] += 1
        by_s[it["status"]] += 1
    for t in sorted(reg["tracks"], key=int):
        out.append(f"  track {t} ({reg['tracks'][t]}): {by_t[t]} items, "
                   + ", ".join(f"{s} {n}" for s, n in Counter(i['status'] for i in reg['items'] if str(i['track']) == t).items()))
    out.append("  by status: " + ", ".join(f"{s} {by_s[s]}" for s in ORDER if by_s[s]))
    for e in sorted(reg["experiments"], key=lambda e: (e["priority"], e["id"])):
        out.append(f"  {e['id']} priority {e['priority']} status {e['status']}: {e['title']}")
    for q in reg["questions"]:
        out.append(f"  {q['id']} [{q['status'][:70]}] {q['question'][:90]}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "summary", "list", "show"])
    ap.add_argument("id", nargs="?")
    ap.add_argument("--track", type=int)
    ap.add_argument("--status")
    ap.add_argument("--kind")
    a = ap.parse_args()
    reg = load()
    if a.command == "check":
        problems = check(reg)
        print("\n".join(problems) or f"registry ok: {len(reg['items'])} items, {len(reg['experiments'])} experiments")
        return 1 if problems else 0
    if a.command == "summary":
        print("\n".join(summary(reg)))
        return 0
    if a.command == "list":
        for it in reg["items"]:
            if a.track and it["track"] != a.track or a.status and it["status"] != a.status or a.kind and it["kind"] != a.kind:
                continue
            print(f"{it['id']:34} t{it['track']} {it['status']:18} {it['title'][:80]}")
        return 0
    if not a.id:
        print("show needs an id", file=sys.stderr)
        return 2
    for it in reg["items"] + reg["experiments"]:
        if it["id"] == a.id:
            print(json.dumps(it, indent=1, ensure_ascii=False))
            return 0
    print(f"no entry {a.id}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
