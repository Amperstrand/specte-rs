#!/usr/bin/env python3
"""Render capability-map.json to capability-map.md. No dependencies.

Output: a matrix (capability x project: status and first entry point), one section per
capability with the implementations, and at the end the worked examples.
Also prints a validation summary (counts per status and confidence) to stdout.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "capability-map.json")
DST = os.path.join(HERE, "capability-map.md")

STATUS_ORDER = ["present", "partial", "absent", "not established"]


def first_entry_point(impl):
    eps = impl.get("entry_points") or []
    if not eps:
        return "-"
    ep = eps[0]
    text = "%s: %s" % (ep["path"], ep["symbol"])
    if "line" in ep:
        text += " (line %d)" % ep["line"]
    return text


def cell(impl):
    if impl is None:
        return "missing"
    return "**%s**<br>%s" % (impl.get("status", "?"), first_entry_point(impl).replace("|", "\\|"))


def bullet(items):
    return ["".join("- %s" % item) for item in items] if items else []


def render_capability(cap_id, cap, projects):
    out = []
    out.append("## %s" % cap_id)
    out.append("")
    out.append(cap.get("summary", ""))
    out.append("")
    impls = cap.get("implementations", {})
    for project in projects:
        impl = impls.get(project)
        if impl is None:
            out.append("### %s" % project)
            out.append("")
            out.append("No entry.")
            out.append("")
            continue
        head = "%s - %s (%s, commit %s)" % (
            project, impl.get("status", "?"), impl.get("confidence", "?"), impl.get("commit", "?"))
        out.append("### %s" % head)
        out.append("")
        out.append(impl.get("summary", ""))
        out.append("")
        if impl.get("how"):
            out.append(impl["how"])
            out.append("")
        eps = impl.get("entry_points") or []
        if eps:
            out.append("Entry points:")
            out.append("")
            for ep in eps:
                line = "- `%s` - %s" % (ep["path"], ep["symbol"])
                if "line" in ep:
                    line += " (line %d)" % ep["line"]
                if "commit" in ep:
                    line += " - commit %s" % ep["commit"]
                out.append(line)
            out.append("")
        for key, label in (("libraries", "Libraries"), ("tests", "Tests"), ("quirks", "Quirks")):
            if impl.get(key):
                out.append("%s:" % label)
                out.extend(bullet(impl[key]))
                out.append("")
        if impl.get("same_as"):
            out.append("Same as:")
            out.extend(bullet("%s: %s" % (s["project"], s["shared"]) for s in impl["same_as"]))
            out.append("")
        if impl.get("evidence"):
            out.append("Evidence: %s" % impl["evidence"])
            out.append("")
        if impl.get("related"):
            out.append("Related: %s" % ", ".join("`%s`" % r for r in impl["related"]))
            out.append("")
    return out


def main():
    with open(SRC, "r", encoding="utf-8") as f:
        data = json.load(f)
    projects = [k for k in data.get("projects", {}).keys()]
    caps = data.get("capabilities", {})
    cap_ids = [k for k in caps.keys() if not k.startswith("_")]
    out = []
    out.append("# Capability map (schema %s, generated %s)" % (data.get("schema"), data.get("generated")))
    out.append("")
    out.append("## Projects")
    out.append("")
    for name, p in data.get("projects", {}).items():
        out.append("- **%s**: %s" % (name, p.get("repository", "")))
        for key in ("commit", "branch", "path", "language", "hardware", "licence", "wallet_crate"):
            if p.get(key):
                out.append("  - %s: %s" % (key, p[key]))
        for note in p.get("notes", []):
            out.append("  - note: %s" % note)
    out.append("")
    out.append("## Matrix")
    out.append("")
    out.append("| Capability | " + " | ".join(projects) + " |")
    out.append("|---|" + "---|" * len(projects))
    for cap_id in cap_ids:
        impls = caps[cap_id].get("implementations", {})
        out.append("| %s | %s |" % (cap_id, " | ".join(cell(impls.get(p)) for p in projects)))
    out.append("")
    out.append("## Capabilities")
    out.append("")
    for cap_id in cap_ids:
        out.extend(render_capability(cap_id, caps[cap_id], projects))
    out.append("## Worked examples")
    out.append("")
    examples = data.get("worked_examples", [])
    side = os.path.join(HERE, "worked-examples.json")
    if not examples and os.path.exists(side):
        with open(side, "r", encoding="utf-8") as f:
            examples = json.load(f)
    for ex in examples:
        out.append("### (%s) %s" % (ex.get("id"), ex.get("question")))
        out.append("")
        for para in ex.get("answer", []):
            out.append(para)
            out.append("")
    text = "\n".join(out).rstrip() + "\n"
    with open(DST, "w", encoding="utf-8") as f:
        f.write(text)

    counts = {}
    conf = {}
    per_project = {}
    for cap_id in cap_ids:
        for project, impl in caps[cap_id].get("implementations", {}).items():
            counts[impl.get("status")] = counts.get(impl.get("status"), 0) + 1
            conf[impl.get("confidence")] = conf.get(impl.get("confidence"), 0) + 1
            done = per_project.setdefault(project, 0)
            per_project[project] = done + (0 if impl.get("status") == "not established" else 1)
    print("capabilities: %d (%d ids with an implementation)" % (len(cap_ids), sum(1 for c in cap_ids if caps[c].get("implementations"))))
    print("implementations per project: %s" % ", ".join("%s %d" % (p, per_project.get(p, 0)) for p in projects))
    for status in STATUS_ORDER:
        print("status %s: %d" % (status, counts.get(status, 0)))
    for c in sorted(conf):
        print("confidence %s: %d" % (c, conf[c]))
    print("json bytes: %d, md bytes: %d" % (os.path.getsize(SRC), os.path.getsize(DST)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
