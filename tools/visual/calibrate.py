"""The classifier held against what is known (tools/visual/calibration.json).

A case is a real screen of the comparison, named by the cause or the finding that must be
there, with the group of classes it must get and where its cause is to be looked at: the
defects of the port (found, and laid at the port's door), the legacy's own failures (found,
and not laid at the port's door), the differences that are harmless (never called
security-critical, semantic or functional), and the control: one implementation captured
twice, where nothing may be found. The cases name causes by their kind and their templates,
not by story and step, so that they hold from one capture to the next.

The calibration is read after a comparison and its causes (`tools/visual.py calibrate`). A
case whose cause the comparison does not have, because the captures keep no elements, is
said skipped; a case whose cause is not there at all is a failure: a known defect was not
found. What is said of a class is the policy's doing as much as the classifier's: a case that
fails is to be read, not to be edited away.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path

from visual.history import GROUPS

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "tools" / "visual" / "calibration.json"
SCHEMA = "specte-visual-calibration-report/1"
OF_THE_ELEMENTS = ("text_only_a", "text_only_b", "drawn_twice")


def group_of(cls: str) -> str | None:
    return next((name for name, classes in GROUPS.items() if cls in classes), None)


def _screens_of(cause: dict, members: dict, by_key: dict) -> list[dict]:
    keys = {k for cid in cause["clusters"] for k in members.get(cid, ())}
    return [by_key[k] for k in keys if k in by_key]


def judge(case: dict, records: list[dict], causes: list[dict], members: dict, by_key: dict, of_kind: dict,
          looked_at: dict | None = None) -> dict:
    """One case against one comparison: passed, failed or skipped, with what was seen."""
    e = case["expect"]
    out = {"id": case["id"], "category": case["category"], "why": case["why"]}
    if case.get("needs") == "elements" and not any(r.get("tree") for r in records):
        return {**out, "status": "skipped", "said": "the captures keep no elements"}
    if e.get("kind"):
        rs = of_kind.get(e["kind"]) or []
        if not rs:
            return {**out, "status": "skipped", "said": f"no comparison of the kind {e['kind']}"}
        groups = Counter(group_of(r["class"]) for r in rs)
        share = sum(groups[g] for g in e["group"]) / len(rs)
        ok = share >= e.get("fraction", 1.0)
        return {**out, "status": "passed" if ok else "failed", "screens": len(rs), "groups": dict(groups),
                "said": f"{share:.1%} of {len(rs)} screens in {e['group']}" + ("" if ok else f", under {e.get('fraction', 1.0):.0%}")}
    want = e.get("cause") or {}
    matched = [c for c in causes if c["kind"] == want.get("kind")
               and (not want.get("templates") or set(want["templates"]) & set(c["templates"]))]
    placed = [c for c in matched if all(c.get(k) == v for k, v in want.items() if k in ("where", "triage"))]
    rs: list[dict] = []
    if e.get("finding"):
        rs = [r for r in records if any(all(f.get(k) == v for k, v in e["finding"].items()) for f in r.get("findings") or [])]
    if e.get("codes_only"):                 # the screens where nothing but these codes is said
        rs = [r for r in records if r.get("codes") and set(r["codes"]) <= set(e["codes_only"])]
    if want:
        if not matched:
            if want.get("kind") in OF_THE_ELEMENTS and not any(r.get("tree") for r in records):
                return {**out, "status": "skipped", "said": "the captures keep no elements"}
            return {**out, "status": "failed", "said": f"no cause of the kind {want['kind']} was found"}
        if not placed:
            return {**out, "status": "failed", "said": f"found, and looked at as {matched[0]['where']}/{matched[0]['triage']} "
                                                        f"where {want.get('where')}/{want.get('triage')} is known"}
        rs = rs + [r for c in placed for r in _screens_of(c, members, by_key)]
        if e.get("only_cause"):
            # the screens where what there is to look at is of the kinds named (else: of the cause's own root alone)
            at = looked_at or {}
            wanted = set(e.get("kinds")) if e.get("kinds") else None
            alone = [r for r in rs if at.get((r["story"], r["step"], r["phase"], r.get("k", 0)), set()) <= wanted] if wanted \
                else [r for r in rs if {root for root, _ in at.get((r["story"], r["step"], r["phase"], r.get("k", 0)), set())}
                      <= {placed[0]["id"] if not placed[0].get("parent") else placed[0]["parent"]}]
            out["shared_with_other_causes"] = len(rs) - len(alone)
            rs = alone
    if not rs:
        return {**out, "status": "failed", "said": "nothing to judge: no screen of the case"}
    groups = Counter(group_of(r["class"]) for r in rs)
    found = [g for g in e["group"] if groups.get(g)]
    forbidden = [g for g in e.get("not_group", []) if groups.get(g)]
    ok = bool(found) and not forbidden
    said = ", ".join(f"{g} {groups[g]}" for g in GROUPS if groups.get(g))
    return {**out, "status": "passed" if ok else "failed", "screens": len(rs), "groups": dict(groups),
            "cause": placed[0]["title"][:120] if placed else None,
            "said": said + ("" if ok else (f": {', '.join(forbidden)} where it must not be" if forbidden else ": none of the groups it must be in"))}


def calibrate(out: Path, results: str, records: list[dict], causes: dict | None, clusters: list[dict]) -> dict:
    cases = json.loads(CASES.read_text(encoding="utf-8"))["cases"]
    by_key = {(r["story"], r["step"], r["phase"], r.get("k", 0)): r for r in records}
    members = {c["id"]: {(m["story"], m["step"], m["phase"], m.get("k", 0)) for m in c["members"]} for c in clusters}
    of_kind: dict[str, list[dict]] = {}          # comparisons of other kinds, by kind: the control's
    for path in sorted(out.glob("results-*.jsonl")):
        if path.name.endswith("-partial.jsonl"):
            continue
        kind = path.name[len("results-"):].split("-", 1)[0]
        if kind == "same_implementation":
            of_kind[kind] = [r for r in _read(path) if r.get("phase") not in (None, "error")]
    looked_at: dict = {}                        # a screen -> {(root of a cause to look at, its kind)}
    for c in (causes or {}).get("causes") or []:
        if c["triage"] in ("fix", "review"):
            root = c["id"] if not c.get("parent") else c["parent"]
            for r in _screens_of(c, members, by_key):
                looked_at.setdefault((r["story"], r["step"], r["phase"], r.get("k", 0)), set()).add((root, c["kind"]))
    judged = [judge(c, records, (causes or {}).get("causes") or [], members, by_key, of_kind, looked_at) for c in cases]
    counts = Counter(j["status"] for j in judged)
    per = {}
    for j in judged:
        cell = per.setdefault(j["category"], Counter())
        cell[j["status"]] += 1
    return {"schema": SCHEMA, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "of": results,
            "passed": counts.get("passed", 0), "failed": counts.get("failed", 0), "skipped": counts.get("skipped", 0),
            "by_category": {k: dict(v) for k, v in per.items()}, "cases": judged}


def _read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def said(report: dict) -> str:
    lines = [f"calibration of {report['of']}: {report['passed']} passed, {report['failed']} failed, {report['skipped']} skipped"]
    for category, counts in report["by_category"].items():
        lines.append(f"  {category}: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
    for j in report["cases"]:
        if j["status"] != "passed":
            lines.append(f"  {j['status']}: {j['id']} -- {j['said']}")
    return "\n".join(lines)
