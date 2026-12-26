"""The parity over the revisions: what a comparison came to, kept per run, and what moved.

An entry is made after a comparison (and its causes): the classes of its screens in the five
groups that are not to be mixed (security, functional, nondeterministic, semantic, cosmetic,
and the same), the causes with where they are to be looked at, and the revisions of the two
implementations. `delta` says of two entries what was fixed, what is new, and what persists;
the cosmetic count and the security count move apart, as they should. The entries are small
(one file a run under build/visual/history), and one is kept in the report of an experiment.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from visual.scorecard import COSMETIC, FUNCTIONAL, NONDET, SAME, SECURITY, SEMANTIC

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "specte-visual-history/1"
GROUPS = {"security": SECURITY, "functional": FUNCTIONAL, "nondeterministic": NONDET,
          "semantic": SEMANTIC, "cosmetic": COSMETIC, "same": SAME}


def grouped(records: list[dict]) -> dict:
    counts = Counter(r["class"] for r in records)
    out = {name: sum(counts[c] for c in classes) for name, classes in GROUPS.items()}
    out["classes"] = dict(sorted(counts.items()))
    return out


def entry(records: list[dict], causes: dict, clusters: list[dict], results: str, runs: dict, revisions: dict, tool: dict) -> dict:
    look = [c for c in causes.get("causes") or [] if c["triage"] in ("fix", "review")]
    return {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "results": results,
            "runs": runs, "revisions": revisions, "screens": len(records),
            "stories": len({r["story"] for r in records}), "groups": grouped(records),
            "clusters": len(clusters), "tool": tool,
            "causes": {c["id"]: {"id": c["id"], "kind": c["kind"], "title": c["title"], "priority": c["priority"], "triage": c["triage"],
                                 "where": c["where"], "screens": c["screens"], "parent": c.get("parent")} for c in causes.get("causes") or []},
            "summary": {"causes": len(look), "roots": (causes.get("summary") or {}).get("roots"),
                        "to_fix": sum(1 for c in look if c["triage"] == "fix"), "to_review": sum(1 for c in look if c["triage"] == "review"),
                        "p0_p1": sum(1 for c in look if c["priority"] <= 1),
                        "recorded": sum(1 for c in causes.get("causes") or [] if c["triage"] == "record")}}


def delta(previous: dict | None, current: dict) -> dict:
    """From one entry to the next: the causes gone (fixed, or the screen is not reached), the
    new ones, those that stay, and what moved in the groups."""
    if not previous:
        return {"first": True}
    was, now = previous.get("causes") or {}, current.get("causes") or {}
    gone = sorted(set(was) - set(now))
    new = sorted(set(now) - set(was))
    stay = sorted(set(now) & set(was))
    return {"from": previous.get("results"), "fixed_or_gone": [was[k] for k in gone], "new": [now[k] for k in new],
            "persisting": len(stay),
            "persisting_smaller": [k for k in stay if now[k]["screens"] < was[k]["screens"]],
            "persisting_larger": [k for k in stay if now[k]["screens"] > was[k]["screens"]],
            "groups_moved": {g: {"was": previous["groups"].get(g), "now": current["groups"].get(g)}
                             for g in GROUPS if previous.get("groups", {}).get(g) != current["groups"].get(g)},
            "revisions_moved": {side: {"was": (previous.get("revisions") or {}).get(side, {}).get("revision"),
                                       "now": (current.get("revisions") or {}).get(side, {}).get("revision")}
                                for side in set(previous.get("revisions") or {}) | set(current.get("revisions") or {})}}


def save(out: Path, one: dict, name: str) -> Path:
    path = out / "history" / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(one, ensure_ascii=False, indent=1) + "\n")
    return path


def entries(out: Path) -> list[dict]:
    folder = out / "history"
    return sorted((json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")), key=lambda e: e.get("at", "")) if folder.is_dir() else []


def said(d: dict, one: dict) -> str:
    lines = [f"history {one['results']}: {one['screens']} screens of {one['stories']} stories; "
             + ", ".join(f"{g} {one['groups'][g]}" for g in ("security", "functional", "nondeterministic", "semantic", "cosmetic", "same"))]
    s = one.get("summary") or {}
    lines.append(f"  causes to look at {s.get('causes')} ({s.get('roots')} roots: {s.get('to_fix')} to fix, {s.get('to_review')} to review, "
                 f"{s.get('p0_p1')} of priority 0 or 1); {s.get('recorded')} recorded as the legacy's own")
    if d.get("first"):
        lines.append("  the first entry")
        return "\n".join(lines)
    lines.append(f"  from {d['from']}: {len(d['fixed_or_gone'])} gone, {len(d['new'])} new, {d['persisting']} persisting "
                 f"({len(d['persisting_smaller'])} smaller, {len(d['persisting_larger'])} larger)")
    for c in d["fixed_or_gone"][:6]:
        lines.append(f"    gone: {c['title'][:110]}")
    for c in d["new"][:8]:
        lines.append(f"    new:  [{c['priority']}] {c['title'][:110]}")
    for g, m in d["groups_moved"].items():
        lines.append(f"    {g}: {m['was']} -> {m['now']}")
    return "\n".join(lines)
