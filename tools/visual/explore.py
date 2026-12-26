"""A walk of what the stories leave unclicked, bounded: candidates of the port's own screens.

Every screen the stories reach says what can be done on it (the controls the device lists).
What no story ever did from a screen is an edge nobody looked at. This module lists those
edges from the captures of a run (no device is touched to list them), takes the shortest
story that reaches the screen, adds the one control, and captures the candidates on both
implementations into a run of their own (`explore`). What the candidates reach that no story
reached is said to be found anew: by the kind of screen (its template and its legacy class)
and, where the port's map knows it, by the state of the spec.

The walk is bounded by design: one unclicked control a candidate, the known prefixes only, no
depth beyond one step, and a limit on the number of candidates (`--limit`). The candidates are
a session's (build/visual/stories, read with the stories of the spec while they are there);
the command moves them out when it is done, that a later `--all` does not capture them.
"""
from __future__ import annotations

import json
import shutil
import time
from collections import Counter
from pathlib import Path

from visual import stories as S

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "specte-visual-exploration/1"
NOT_A_CONTROL = ("key", "has_value")            # a key of a keypad is not a control to click


def _manifest(out: Path, executor: str, run: str, sid: str) -> dict | None:
    path = out / "captures" / executor / run / sid / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def key_of(snapshot: dict) -> tuple:
    return (snapshot.get("template"), snapshot.get("screen"), tuple(sorted(b.get("text") or "" for b in snapshot.get("buttons") or [])))


def walked(out: Path, run: str, executor: str) -> dict[tuple, dict]:
    """Every screen the stories of the run reached on the executor, and what was done from it."""
    seen: dict[tuple, dict] = {}
    for story in S.all_stories():
        if story["file"].startswith("extra:"):
            continue
        m = _manifest(out, executor, run, story["id"]) or {}
        steps = m.get("steps") or []
        for i, st in enumerate(steps):
            sn = st.get("snapshot")
            if not sn or not sn.get("template"):
                continue
            node = seen.setdefault(key_of(sn), {"key": key_of(sn), "template": sn.get("template"), "screen": sn.get("screen"),
                                                "title": sn.get("title"), "buttons": [b.get("text") for b in sn.get("buttons") or []
                                                                                       if not any(b.get(k) for k in NOT_A_CONTROL)],
                                                "story": story["id"], "step": i, "reached": 0, "tried": set()})
            node["reached"] += 1
            if i + 1 < len(steps) and st.get("action"):
                node["tried"].add((st.get("action"), st.get("arg")))
    return seen


FLOWS = ("core", "host", "keys", "wallets")
SYMBOL = "\ue000"


def spec_edges() -> list[dict]:
    """The transitions of the spec that end in a state no story exercises, each with the class
    of screen its source is (the legacy's class, as the device's snapshot names it) and the
    template when the spec says it. A walk that does not look at them is refused by the
    harness: a control with no transition from the screen is not sent (seen on 2026-12-26)."""
    ports = json.loads((ROOT / "port" / "map.json").read_text(encoding="utf-8"))["states"]
    unvisited = {k for k, v in ports.items() if not v.get("exercised_by")}
    states, edges = {}, []
    for flow in FLOWS:
        doc = json.loads((ROOT / "spec" / "flows" / f"{flow}.json").read_text(encoding="utf-8"))
        states.update({k: dict(v, flow=flow) for k, v in doc["states"].items()})
        edges += [dict(t, flow=flow) for t in doc["transitions"] if t.get("to") in unvisited]
    out = []
    for e in edges:
        source = states.get(e["from"]) or {}
        ui = (source.get("ui") or "").removeprefix("screen:")
        out.append({"from": e["from"], "do": e.get("do"), "arg": e.get("arg"), "when": e.get("when") or "", "to": e["to"],
                    "template": source.get("screen") or ui or None, "flow": e["flow"],
                    "target": (states.get(e["to"]) or {}).get("screen"),
                    "target_class": (states.get(e["to"]) or {}).get("legacy")})
    return sorted(out, key=lambda e: (bool(e["when"]), e["do"] != "click", e["flow"], e["from"]))


def _alike(a: str | None, b: str | None) -> bool:
    """Two names of one kind of screen: the spec names the kind for a state nobody reached
    (`qr_alert`), the device's snapshot the class of the legacy (`QRAlert`)."""
    return bool(a) and bool(b) and "".join(ch for ch in a.lower() if ch.isalpha()) == "".join(ch for ch in b.lower() if ch.isalpha())


def same_label(button: str, arg: str) -> bool:
    """A control as the device lists it and as the spec names the transition: the symbols of
    LVGL are not words, and the spec may name the start of a long label."""
    def plain(t: str) -> str:
        return "".join(ch for ch in t if not SYMBOL <= ch <= "\uf8ff" and ch != " ").lower()

    if not plain(arg):
        return bool(arg) and all(ch in button for ch in arg if SYMBOL <= ch <= "\uf8ff")     # a symbol alone names the key
    return plain(button).startswith(plain(arg)) or plain(arg).startswith(plain(button))


def candidates(seen: dict[tuple, dict], edges: list[dict], limit: int) -> list[dict]:
    """A candidate for each edge into an unvisited state: the shortest story that reaches a
    screen of the edge's source with the control the spec names, and that one control."""
    out, taken = [], set()
    for edge in edges:
        if edge["do"] != "click":
            continue
        for node in sorted(seen.values(), key=lambda n: (n["step"], -n["reached"], n["story"])):
            if node["template"] != edge["template"]:
                continue
            button = next((b for b in node["buttons"] if same_label(b, edge["arg"] or "")), None)
            if button is None:
                continue
            key = (node["key"], button)
            if key not in taken:
                out.append({"story": node["story"], "step": node["step"], "button": button, "template": node["template"],
                            "screen": node["screen"], "reached": node["reached"], "edge": edge})
                taken.add(key)
            break
    return out[:limit]


def candidate_stories(picks: list[dict], by_id: dict[str, dict]) -> list[dict]:
    out = []
    for n, pick in enumerate(picks, 1):
        story = by_id[pick["story"]]
        steps = [{k: v for k, v in st.items() if k in ("action", "label", "value", "request", "confirm", "arg")}
                 for st in story["steps"][:pick["step"] + 1] if "action" in st] + [{"action": "click", "label": pick["button"]}]
        edge = pick.get("edge") or {}
        out.append({"id": f"explore-{n:03d}", "title": f"from {pick['story']} step {pick['step']} ({pick['screen']}): click {pick['button']}"
                    + (f" to {edge['to']}" if edge else ""),
                    "tags": ["explore"], "setup": story.get("setup"), "steps": steps})
    return out


def report(out: Path, run: str, known_run: str, picks: list[dict], seconds: float, errors_of: int = 0) -> dict:
    """What the candidates reached: the edges into states no story exercises, taken and not
    taken, and whether the screen of the state was seen."""
    known = set(walked(out, known_run, "rust_renderer")) | set(walked(out, known_run, "legacy_sim"))
    seen_there = {(n["template"], n["title"]) for group in (walked(out, known_run, "rust_renderer"), walked(out, known_run, "legacy_sim"))
                  for n in group.values()}
    unvisited = sorted(k for k, v in (json.loads((ROOT / "port" / "map.json").read_text(encoding="utf-8")).get("states") or {}).items()
                       if not v.get("exercised_by"))
    rows, errors, found = [], [], []
    for n in range(1, len(picks) + 1):
        pick = picks[n - 1]
        edge = pick.get("edge") or {}
        m = _manifest(out, "rust_renderer", run, f"explore-{n:03d}")
        if not m:
            errors.append(f"explore-{n:03d}: not captured")
            continue
        if m.get("error"):
            errors.append(f"explore-{n:03d} ({edge.get('from')} click {pick['button']} -> {edge.get('to')}): {str(m['error'])[:140]}")
        last = [st for st in m.get("steps") or [] if (st.get("snapshot") or {}).get("template")]
        sn = (last[-1].get("snapshot") if last else {}) or {}
        row = {"candidate": f"explore-{n:03d}", "story": pick["story"], "step": pick["step"], "button": pick["button"],
               "from": edge.get("from"), "to": edge.get("to"), "when": edge.get("when"), "error": bool(m.get("error")),
               "screen": {"template": sn.get("template"), "screen": sn.get("screen"), "title": sn.get("title")},
               "new_to_the_stories": bool(sn) and (key_of(sn) not in known or (sn.get("template"), sn.get("title")) not in seen_there),
               "reached_the_state": bool(sn) and bool(edge)
               and any(_alike(sn.get("screen"), t) or _alike(sn.get("template"), t) for t in (edge.get("target_class"), edge.get("target")))
               and (sn.get("template"), sn.get("title")) not in seen_there}
        rows.append(row)
        if row["reached_the_state"]:
            found.append(edge.get("to"))
    states_before = len(unvisited)
    return {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run": run, "known_run": known_run,
            "candidates": len(picks), "seconds": round(seconds, 1), "captured_with_an_error": errors_of,
            "errors": errors, "rows": rows,
            "states_in_spec": states_before + sum(1 for _ in walked_states()),
            "states_not_walked_before": states_before, "states_not_walked_after": sorted(set(unvisited) - set(found)),
            "states_found": sorted(set(found)), "screens_new_to_the_stories": sum(1 for r in rows if r["new_to_the_stories"])}


def walked_states() -> list:
    ports = json.loads((ROOT / "port" / "map.json").read_text(encoding="utf-8")).get("states") or {}
    return [k for k, v in ports.items() if v.get("exercised_by")]


def said(rep: dict) -> str:
    before, after = rep["states_not_walked_before"], len(rep["states_not_walked_after"])
    lines = [f"exploration: {rep['candidates']} candidates captured in {rep['seconds']} s ({rep['captured_with_an_error']} executor-runs "
             f"stopped on an error); {before - after} states of the spec reached that no story reaches",
             f"  states of the spec: {rep['states_in_spec']}, not walked by the stories: {before}, after the walk: {after}",
             f"  screens no story reached: {rep['screens_new_to_the_stories']}; found: {', '.join(rep['states_found']) or 'none'}"]
    for r in rep["rows"]:
        if r["reached_the_state"] or r["new_to_the_stories"] or not r["error"]:
            s = r["screen"]
            lines.append(f"    {'reached ' if r['reached_the_state'] else 'seen    ' if r['new_to_the_stories'] else 'same    '} "
                         f"{r['candidate']} {r['from']} click {r['button']!r} -> {r['to']}: {s['template']} / {s['screen']} {str(s['title'])[:36]!r}")
    for e in rep["errors"][:8]:
        lines.append(f"    error: {e}")
    return "\n".join(lines)
