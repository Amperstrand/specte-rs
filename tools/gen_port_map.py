#!/usr/bin/env python3
"""Rows of port/map.json, generated from evidence (never hand-written status).

  python3 tools/gen_port_map.py            # write port/map.json from the last gate run
  python3 tools/gen_port_map.py --check    # exit 1 when the committed map is not what the evidence gives
  python3 tools/gen_port_map.py --list     # rows no story exercises, and rows no gate run proves
  python3 tools/gen_port_map.py --replay-only   # write without a gate run (nothing is proven then)

What a story exercises comes from its replay through the spec model and from its host
requests, with the same attribution tools/legacy_map.py uses. Whether it proves anything
comes from the last gate run: a story counts for a row only when it passed on the spec
model, on the loopback and on legacy_sim (build/robot-{spec,legacy}/output.xml and
build/loopback-shadow/result.json, written by tools/gate.sh). A story that only replays in
the model is listed under `exercised_by`.

So a row that `tools/port_map.py` counts as done names a Rust module, a UI element and a
story that passed on every executor. Without the gate outputs the tool refuses to write:
nothing is proven, and the committed map must not be replaced by that.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "tools"))

from coverage import key  # noqa: E402
from legacy_map import replay_stories  # noqa: E402
from port_map import MAP, row_status  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402
from status import RENDERED_WIDGET_TYPES  # noqa: E402

EXECUTORS = (("spec", "spec"), ("legacy", "legacy_sim"))
LOOPBACK = "build/loopback-shadow/result.json"  # the step `Loopback:` of the gate: the device application itself
PROVERS = ("spec", "loopback", "legacy_sim")
RUST_MODULE = "rust/model"  # the interpreter of the spec; feature crates do not exist yet
TARGETS = {
    "core": "rust/model (navigation, guards) + crates yet to be created",
    "renderers": {
        "embedded-graphics": {
            "status": "in progress",
            "priority": 1,
            "reason": "no allocator, smallest boards; the one renderer since 2026-12-12 (D11)",
            "note": "rust/board/render: specte-render draws the view model of specte_model::snapshot_widgets for the firmware, "
                    "the window and the loopback, from one framebuffer",
        },
    },
}


def gate_results() -> dict[str, set[str]] | None:
    """Story -> executors it passed in the last gate run; None when a run is missing.

    The loopback is the device application on the host (`specte-device::Session`, the real
    wallet, a card in every device); its verdict of a story is in the result of the step
    `Loopback:` of the gate. The gate runs no leg of rust_sim since 2026-12-13, and the crate that
    answered it, `rust/sim`, is deleted (D16).
    """
    per: dict[str, set[str]] = {}
    for folder, name in EXECUTORS:
        f = ROOT / "build" / f"robot-{folder}" / "output.xml"
        if not f.exists():
            return None
        for t in ET.parse(f).getroot().iter("test"):
            st = t.find("status")
            if st is not None and st.get("status") == "PASS":
                per.setdefault(t.get("name"), set()).add(name)
    f = ROOT / LOOPBACK
    if not f.exists():
        return None
    for sid, v in json.loads(f.read_text(encoding="utf-8")).get("stories", {}).items():
        if v.get("loopback") == "pass":
            per.setdefault(sid, set()).add("loopback")
    return per


def gate_run_at() -> str | None:
    """When the gate run whose outputs are under build/ started (first line of build/gate.log)."""
    log = ROOT / "build" / "gate.log"
    if not log.exists():
        return None
    m = re.search(r"at=(\S+)", log.read_text(encoding="utf-8", errors="replace").splitlines()[0])
    return m.group(1) if m else None


def is_done(e: dict) -> bool:
    """The rule of tools/port_map.row_status with every story known."""
    return bool(e.get("rust")) and bool(e.get("ui")) and bool(e.get("tests"))


def without_gate_run(m: dict) -> dict:
    """The map without the time of its gate run: a newer run with the same results proves the same rows."""
    m = json.loads(json.dumps(m))
    m.get("evidence", {}).pop("gate_run", None)
    return m


def build(replay_only: bool = False) -> dict:
    spec = load_spec()
    old = json.loads(MAP.read_text(encoding="utf-8")) if MAP.exists() else {}
    screens = json.loads((ROOT / "spec" / "screens.json").read_text(encoding="utf-8"))["screens"]
    pending = {tid: sorted({w["type"] for w in t.get("widgets", []) if w["type"] not in RENDERED_WIDGET_TYPES})
               for tid, t in screens.items()}

    # What every story exercises, by model replay and by its host requests.
    fired, seen = replay_stories(spec)
    by_key = {key(t): t for t in spec["transitions"]}
    stories_of_state: dict[str, list[str]] = {}
    for sid, ss in seen.items():
        for s in ss:
            stories_of_state.setdefault(str(s), []).append(str(sid))

    def menu_stories(mid: str) -> list[str]:
        out = {sid for sid, ks in fired.items() if any(by_key.get(k, {}).get("push") == mid for k in ks)}
        out |= {sid for sid, ss in seen.items() if any(spec["states"].get(x, {}).get("menu") == mid for x in ss)}
        return sorted(out)

    stories_of_command: dict[str, list[str]] = {}
    for story in spec["stories"]:
        for step in story["steps"]:
            if step.get("action") == "host":
                head = step["request"].split(" ")[0]
                for c in (head, head.split("&")[0]):
                    if c in spec["commands"]:
                        stories_of_command.setdefault(c, []).append(story["id"])

    results = None if replay_only else gate_results()
    proven = {sid for sid, ex in (results or {}).items() if set(PROVERS) <= ex}

    def row(ui, exercised, source, **extra) -> dict:
        exercised = sorted(set(exercised))
        r = {"rust": RUST_MODULE, "ui": ui, "tests": [s for s in exercised if s in proven],
             "exercised_by": exercised, "source": source}
        r.update(extra)
        return r

    states = {}
    for sid, st in sorted(spec["states"].items()):
        tpl = st.get("screen")
        extra = {}
        if tpl in pending:
            extra["rendered"] = not pending[tpl]
            if pending[tpl]:
                extra["pending_widget_types"] = pending[tpl]
        states[sid] = row(f"screen:{tpl}" if tpl else None, stories_of_state.get(sid, []), st.get("source"), **extra)

    menus = {}
    for mid, menu in sorted(spec["menus"]["menus"].items()):
        tpls = sorted({x["screen"] for x in spec["states"].values() if x.get("menu") == mid and x.get("screen")})
        lacks = sorted({w for t in tpls for w in pending.get(t, [])})
        menus[mid] = row(",".join(f"screen:{t}" for t in tpls) or None, menu_stories(mid), menu.get("source"),
                         rendered=bool(tpls) and not lacks, **({"pending_widget_types": lacks} if lacks else {}))

    commands = {}
    for cid, cmd in sorted(spec["commands"].items()):
        commands[cid] = row("host-session", stories_of_command.get(cid, []), cmd.get("source"))

    story_ids = {s["id"] for s in spec["stories"]}
    rows = [("states", i, e) for i, e in states.items()] + [("menus", i, e) for i, e in menus.items()] \
        + [("commands", i, e) for i, e in commands.items()]
    by_status = Counter(row_status(e, story_ids) for _, _, e in rows)
    evidence = {
        "proof": ("last gate run: a story proves a row only when it passed on the spec model, on the loopback and "
                  "on legacy_sim (build/robot-{spec,legacy}/output.xml and build/loopback-shadow/result.json, "
                  "written by tools/gate.sh); gate_run is when that run started"
                  if results else "none: no gate outputs under build/, so no story proves anything"),
        "gate_run": gate_run_at() or "unknown",
        "stories": len(story_ids),
        "proven_stories": len(proven),
        "rows_by_status": dict(sorted(by_status.items())),
        # A done row names a proving story; its screen may still need a widget the panel's
        # renderer does not draw, which tools/legacy_map.py reports per UX item.
        "done_not_rendered": sum(1 for _, _, e in rows if is_done(e) and e.get("rendered") is False),
    }
    return {"$comment": "Generated by tools/gen_port_map.py; do not edit. Rust module, UI element and the stories "
                        "that prove each spec row (see tools/port_map.py).",
            "description": old.get("description", "").split(" Filled in")[0],
            "evidence": evidence, "targets": TARGETS,
            "states": states, "commands": commands, "menus": menus}


def summary(m: dict, list_rows: bool) -> None:
    ev = m["evidence"]
    print(f"proof: {ev['proof']}")
    print(f"stories: {ev['stories']}, proven on every executor: {ev['proven_stories']}")
    for table in ("states", "commands", "menus"):
        rows = m[table]
        done = [e for e in rows.values() if is_done(e)]
        exercised = sum(1 for e in rows.values() if e["exercised_by"])
        not_drawn = sum(1 for e in done if e.get("rendered") is False)
        print(f"{table}: {len(rows)} rows, done {len(done)} ({not_drawn} of them on a screen the panel's renderer "
              f"does not fully draw), exercised {exercised}, never exercised {len(rows) - exercised}")
        if list_rows:
            for i, e in rows.items():
                if not e["tests"]:
                    why = "no gate run proves its stories: " + ", ".join(e["exercised_by"]) if e["exercised_by"] \
                        else "no story exercises it"
                    print(f"  {table:<8} {i:<36} {why}")
    print("rows by status:", ev["rows_by_status"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--replay-only", action="store_true")
    args = ap.parse_args()
    if args.check:
        if gate_results() is None:
            print("no gate outputs under build/ (tools/gate.sh writes them): cannot check the port map")
            return 2
        fresh = build()
        committed = json.loads(MAP.read_text(encoding="utf-8")) if MAP.exists() else None
        if committed is None or without_gate_run(committed) != without_gate_run(fresh):
            print("port/map.json is not what the evidence gives: run tools/gen_port_map.py")
            summary(fresh, False)
            return 1
        summary(fresh, args.list)
        return 0
    if gate_results() is None and not args.replay_only:
        print("no gate outputs under build/ (tools/gate.sh writes them): nothing is proven, not writing. "
              "Use --replay-only to generate without proof.")
        return 2
    m = build(replay_only=args.replay_only)
    MAP.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"written to {MAP.relative_to(ROOT)}")
    summary(m, args.list)
    return 0


if __name__ == "__main__":
    sys.exit(main())
