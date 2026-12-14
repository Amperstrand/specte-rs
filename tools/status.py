#!/usr/bin/env python3
"""Generated status of the project, from artifacts only. Never hand-written.

  .venv/bin/python tools/status.py

First command to run when a session starts (or resumes after a context
compaction): it says what is committed, what the last gate run did, what the
stories cover, what the recording still diverges on, and how much of the spec
the port implements. Nothing here is typed in by hand; stale or missing
artifacts are reported as such.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

from specter_harness.spec import load_spec  # noqa: E402


def sh(cmd: list[str], cwd: Path = ROOT) -> str:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=60).stdout
    except Exception as e:  # noqa: BLE001
        return f"(unavailable: {e})"


def age(path: Path) -> str:
    if not path.exists():
        return "missing"
    secs = int(time.time() - path.stat().st_mtime)
    return f"{secs // 3600}h{secs % 3600 // 60:02d}m old" if secs >= 3600 else f"{secs // 60}m{secs % 60:02d}s old"


def git() -> list[str]:
    head = sh(["git", "log", "--oneline", "-1"]).strip()
    dirty = [l[3:].strip() for l in sh(["git", "status", "--short"]).splitlines() if l.strip()]
    groups: dict[str, int] = {}
    for d in dirty:
        key = "/".join(d.split("/")[:2]) if d.startswith(("docs/", "tests/", "rust/", "spec/")) else d.split("/")[0]
        groups[key] = groups.get(key, 0) + 1
    detail = ", ".join(f"{k} {v}" for k, v in sorted(groups.items())) or "clean"
    return [f"git: {head or '(no commits)'}; uncommitted: {detail}"]


def spec_counts(spec: dict) -> list[str]:
    rec = [s for s in spec["stories"] if "recorded" in (s.get("tags") or [])]
    nightly = [s for s in rec if "edge" in (s.get("tags") or [])]
    hand = [s for s in spec["stories"] if s not in rec]
    return [f"spec: {len(spec['states'])} states, {len(spec['transitions'])} transitions, "
            f"{len(spec['commands'])} host commands; stories: {len(hand)} hand-written, "
            f"{len(rec) - len(nightly)} recorded (gate), {len(nightly)} recorded edges (nightly)"]


def coverage() -> list[str]:
    out = sh([str(ROOT / ".venv/bin/python"), "tools/coverage.py"])
    return [l for l in out.splitlines() if l.startswith(("transitions:", "states:", "host commands:"))]


def last_gate() -> list[str]:
    log = ROOT / "build/gate.log"
    if not log.exists():
        return [f"last gate run: none (build/gate.log {age(log)})"]
    lines = log.read_text().splitlines()
    out = [f"last gate run: {lines[0][9:] if lines and lines[0].startswith('gate run ') else 'unknown time'} ({age(log)})"]
    target, summary = None, None
    for l in lines:
        m = re.match(r"== Robot: target=(\w+)", l)
        if m:
            if target and summary:  # two Robot steps in a row: close the previous one
                out.append(f"  robot {target}: {summary}")
            target, summary = m.group(1), None
        elif target and re.match(r"^\d+ tests, \d+ passed, \d+ failed", l):
            summary = l
        elif l.startswith("== gate result"):
            if target and summary:
                out.append(f"  robot {target}: {summary}")
                target = None
            out.append(f"  {l[3:]}")
        elif l.startswith("GATE FAILED"):
            out.append(f"  {l}")
        elif l.startswith("== ") and target and summary:
            out.append(f"  robot {target}: {summary}")
            target = None
    if target and summary:
        out.append(f"  robot {target}: {summary}")
    if not any("gate result" in o for o in out):
        running = sh(["pgrep", "-f", "tools/gate.sh"]).strip()
        out.append("  (running)" if running else "  (no result line: the run did not finish)")
    return out


def crawl() -> list[str]:
    d = ROOT / "build/crawl/legacy_sim"
    out = []
    c = d / "crawl.json"
    if c.exists():
        j = json.loads(c.read_text())
        out.append(f"recording: {len(j.get('edges', []))} edges, {len(j.get('nodes', {}))} screens ({age(c)})")
    else:
        out.append(f"recording: none (run tools/crawl_legacy.py crawl)")
    m = d / "mismatches.json"
    if m.exists():
        j = json.loads(m.read_text())
        out.append(f"work list: {len(j)} recorded path(s) the spec model does not replay ({age(m)})")
        for it in j[:8]:
            err = (it.get("errors") or [""])[0]
            out.append(f"  - {it.get('id')}: {err[:150]}")
        v = ROOT / "build" / "supervisor" / "firmware_verdicts.json"   # IMP-021
        if v.exists():
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import supervisor  # noqa: E402  (stdlib only; for worklist_signature)
            w = json.loads(v.read_text())
            if w.get("signature") != supervisor.worklist_signature():
                out.append("  firmware verdicts: stale (the work list or the recording changed since they were taken)")
            else:
                got = {k: x for k, x in (w.get("stories") or {}).items() if k in {it.get("id") for it in j}}
                bad = sorted(k for k, x in got.items() if x.get("ok") is False)
                out.append(f"  firmware replays {sum(1 for x in got.values() if x.get('ok') is True)} of {len(j)} of them; "
                           f"does not replay {len(bad)}" + (f" ({', '.join(bad[:8])})" if bad else "") + f" ({age(v)})")
    return out


RENDERED = ROOT / "port" / "rendered.json"


def rendered() -> dict:
    """What the panel draws of every template of the spec, by template: `port/rendered.json`.

    The test `rendered` of specte-render writes the file from the code that draws (the arms of
    the builder of the widgets, rust/model/src/lib.rs, and the pixels of `specte_render::draw`);
    `tools/rendered.py --write` runs it. No tool keeps a list of widget types of its own. Per
    template: `widget_types`, `drawn`, `pending` (a state reaches a widget of the type and no
    arm draws it), `rendered` (no type pending: the verdict of a row keeps this meaning),
    `unreached` (widgets no state of the spec reaches with its default variables) and
    `rows_not_drawn` (label rows of another role than title, note and message that no state
    gives their text: the panel draws one once the model holds a text of its role)."""
    return json.loads(RENDERED.read_text(encoding="utf-8"))["templates"]


def port() -> list[str]:
    """The navigation core (rust/model) interprets every state by construction, so the
    honest port metrics are: states the stories prove (see coverage) and templates
    the renderer can draw completely."""
    templates = rendered()
    partial = {k: v for k, v in ((tid, t["pending"]) for tid, t in templates.items()) if v}
    kinds = sorted({t for v in partial.values() for t in v})
    rows = {tid: t["rows_not_drawn"] for tid, t in templates.items() if t["rows_not_drawn"]}
    unreached = {tid: t["unreached"] for tid, t in templates.items() if t["unreached"]}
    lines = [f"port: templates fully rendered by the panel's renderer (specte-render): {len(templates) - len(partial)}/{len(templates)}; "
             f"pending widget types: {', '.join(kinds)}",
             f"port: label rows no state of the spec gives their text (drawn once the model holds a text of their role): "
             f"{sum(map(len, rows.values()))} over {len(rows)} templates; "
             f"widgets no state reaches with the spec's default variables: {sum(map(len, unreached.values()))} "
             f"over {len(unreached)} templates ({', '.join(sorted(unreached))}); "
             "both read from port/rendered.json, written by the test `rendered` of specte-render",
             "port: states proven on every executor = the coverage numbers above (the Rust model interprets all states)"]
    ev = {}
    if (ROOT / "port/map.json").exists():
        ev = json.loads((ROOT / "port/map.json").read_text(encoding="utf-8")).get("evidence") or {}
    if ev.get("rows_by_status"):
        lines.append("port map: " + ", ".join(f"{n} {s}" for s, n in ev["rows_by_status"].items())
                     + f"; proven by the gate run at {ev.get('gate_run', 'unknown')}; "
                     + f"{ev.get('done_not_rendered', 0)} done rows sit on a screen the panel's renderer does not fully draw")
    return lines


def legacy() -> list[str]:
    """One line for the old -> new map (tools/legacy_map.py); says so when the committed map is stale."""
    import legacy_map
    m = legacy_map.build()
    t = m["summary"]["total"]
    fresh = legacy_map.OUT.exists() and legacy_map.OUT.read_text(encoding="utf-8") == legacy_map.render(m)
    r, p = m["summary"]["renderer"], m["summary"]["port_map"]
    return ["legacy map: " + f"{t['total']} UX items -> " + ", ".join(f"{s} {t[s]}" for s in legacy_map.STATUSES)
            + ("" if fresh else " (spec/legacy-map.json is stale: run tools/legacy_map.py --write)")
            + f"; screen templates rendered completely {r['rendered_completely']}/{r['templates']}; "
            + "port/map.json rows: " + ", ".join(f"{n} {s}" for s, n in p.items())]


def main() -> int:
    spec = load_spec()
    lines = git() + spec_counts(spec) + last_gate() + coverage() + crawl() + port() + legacy()
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
