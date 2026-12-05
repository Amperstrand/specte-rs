#!/usr/bin/env python3
"""Progress of the Rust port, generated from port/map.json (never hand-written status).

  .venv/bin/python tools/port_map.py            # summary
  .venv/bin/python tools/port_map.py --list     # unmapped spec rows
  .venv/bin/python tools/port_map.py --check    # exit 1 on dangling references

port/map.json links every spec row (state, menu, host command) to the Rust
module that implements it, the renderer-independent UI element that shows it
and the stories that prove it. A row counts as done when module, element and
at least one existing story are named.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.spec import load_spec  # noqa: E402

MAP = ROOT / "port" / "map.json"


def row_status(e: dict | None, stories: set) -> str:
    """One port map row: unmapped -> no module -> no ui element -> no test -> done.
    Shared with tools/legacy_map.py, which reports the rows per legacy item."""
    if e is None:
        return "unmapped"
    if not e.get("rust"):
        return "no module"
    if not e.get("ui"):
        return "no ui element"
    if not any(t in stories for t in e.get("tests", [])):
        return "no test"
    return "done"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    spec = load_spec()
    m = json.loads(MAP.read_text())
    stories = {s["id"] for s in spec["stories"]}
    tables = {"states": set(spec["states"]), "menus": set(spec["menus"]["menus"]), "commands": set(spec["commands"])}
    errors = []
    rows = {}
    for table, ids in tables.items():
        entries = m.get(table, {})
        for key in entries:
            if key not in ids:
                errors.append(f"{table}: unknown id {key!r}")
        for sid in sorted(ids):
            e = entries.get(sid)
            for t in (e or {}).get("tests", []):
                if t not in stories:
                    errors.append(f"{table} {sid}: unknown story {t!r}")
            rows[(table, sid)] = row_status(e, stories)
    done = sum(1 for v in rows.values() if v == "done")
    for table in tables:
        total = len(tables[table])
        d = sum(1 for (t, _), v in rows.items() if t == table and v == "done")
        print(f"{table}: {d}/{total} done")
    print(f"port map: {done}/{len(rows)} rows done")
    if args.list:
        for (table, sid), v in sorted(rows.items()):
            if v != "done":
                print(f"  {table:<8} {sid:<34} {v}")
    for e in errors:
        print("ERROR", e)
    if args.check and errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
