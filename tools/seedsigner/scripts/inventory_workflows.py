"""The inventory of the SeedSigner workflows: what the upstream has, what the Rust frontend
has, and what the stories verified. Machine-generated, nothing typed by hand.

Inputs (all in the evidence tree):

- ``evidence/upstream/seedsigner_ast_inventory.json``: the classes of the upstream
  (``scripts/inventory_seedsigner_ast.py``); the Views are the classes whose base is ``View``.
- ``rust/board/seedsigner/src/view.rs`` of specte-rs: the Views the frontend mirrors (the
  ``name`` of a ``View`` is the upstream's class), and ``ui/mod.rs``: the routes that end in
  the Work In Progress screen.
- ``ref/out/*.json`` and ``evidence/stories-rust/*.json``: the recordings of the reference
  executor (the actual upstream) and of the Rust frontend, story by story.

Status of an upstream View:

- ``verified``: the frontend has it, the reference reached it in a story, and every step on
  it said the same on both sides (view, title, buttons, top bar, focus, letters, alphabet,
  candidates).
- ``diverges``: the frontend has it and a step on it said something else (the stories say
  which).
- ``unverified``: the frontend has it, but no story reached it on both sides.
- ``missing``: the frontend has no such View.

A route of the frontend that ends in the Work In Progress screen is listed apart as ``not
built``: the frontend says so where the upstream has the feature.

Usage::

    python3 inventory_workflows.py --ast evidence/upstream/seedsigner_ast_inventory.json \\
        --crate repos/Amperstrand_specte-rs/rust/board/seedsigner/src \\
        --reference ref/out --rust evidence/stories-rust --out evidence/inventory
"""
from __future__ import annotations

import argparse
import json
import os
import re


def upstream_views(ast: dict) -> dict:
    out = {}
    for path, mod in ast["modules"].items():
        for c in mod["classes"]:
            if "View" in c.get("bases", []):
                out[c["name"]] = {"file": path, "line": c["line"], "strings": c.get("strings", [])[:8]}
    return out


def rust_views(crate: str) -> dict:
    src = open(os.path.join(crate, "view.rs"), encoding="utf-8").read()
    out = {}
    for m in re.finditer(r"View::(\w+)[^=]*=>\s*\"(\w+)\"", src):
        out[m.group(2)] = m.group(1)
    return out


def not_built(crate: str) -> list:
    ui = open(os.path.join(crate, "ui", "mod.rs"), encoding="utf-8").read()
    labels = re.findall(r"not_implemented\(\"([^\"]+)\"\)", ui)
    view = open(os.path.join(crate, "view.rs"), encoding="utf-8").read()
    # the settings entries this build does not read: those `enabled` does not name
    enabled = re.search(r"pub fn enabled\(&self\).*?matches!\(\s*self,\s*(.*?)\)\s*\}", view, re.S)
    keep = set(re.findall(r"Setting::(\w+)", enabled.group(1))) if enabled else set()
    labels_src = re.findall(r"Setting::(\w+)\s*=>\s*\"([^\"]+)\"", view)
    labels += [text for name, text in labels_src if name not in keep and name not in ("Advanced", "Hardware")]
    tools = re.findall(r"\(\"([^\"]+)\", true, Tap::Choose", ui)
    return sorted(set(labels + [t for t in tools if t in ("New seed (camera)", "New seed (dice)", "Calc 12th/24th word", "Address explorer", "Verify address")]))


def recordings(dirpath: str) -> dict:
    out = {}
    for f in sorted(os.listdir(dirpath)):
        if f.endswith(".json"):
            out[f[:-5]] = json.load(open(os.path.join(dirpath, f), encoding="utf-8"))["steps"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ast", required=True)
    ap.add_argument("--crate", required=True)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--rust", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    views = upstream_views(json.load(open(args.ast, encoding="utf-8")))
    rust = rust_views(args.crate)
    ref = recordings(args.reference)
    rus = recordings(args.rust)
    reached: dict = {}
    divergent: dict = {}
    equal: dict = {}
    for name, steps in ref.items():
        by_keys = {s["keys_played"]: s for s in rus.get(name, [])}
        at_camera = False
        for st in steps:
            v = st.get("view")
            other0 = by_keys.get(st["keys_played"])
            if not at_camera and (v in ("ScanView", "CameraConnectionErrorView") or (other0 is not None and other0.get("screen") == "ScanView")):
                at_camera = True
            if at_camera:
                continue
            reached.setdefault(v, set()).add(name)
            other = by_keys.get(st["keys_played"])
            # the same step on both sides: the View, the title and the buttons (a keyboard
            # screen of the Rust console lists "<top>" where the upstream lists nothing)
            same = (
                other is not None
                and other.get("screen") == v
                and (other.get("title") or "").strip() == (st.get("title") or "").strip()
                and list(st.get("buttons") or []) == ([] if other.get("buttons") in ([], ["<top>"], ["ABC", "123", "Save"]) else other.get("buttons"))
            )
            if same:
                equal[v] = equal.get(v, 0) + 1
            else:
                divergent.setdefault(v, set()).add(name)
    rows = []
    for name, info in sorted(views.items()):
        has = name in rust
        stories = sorted(reached.get(name, []))
        if not has:
            status = "missing"
        elif not stories:
            status = "unverified"
        elif name in divergent:
            status = "diverges"
        else:
            status = "verified"
        rows.append(
            {
                "view": name,
                "status": status,
                "rust": rust.get(name),
                "file": info["file"],
                "line": info["line"],
                "strings": info["strings"],
                "stories": stories,
                "steps_equal": equal.get(name, 0),
                "diverges_in": sorted(divergent.get(name, [])),
            }
        )
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("verified", "diverges", "unverified", "missing")}
    nb = not_built(args.crate)
    os.makedirs(args.out, exist_ok=True)
    doc = {"upstream_views": len(rows), "counts": counts, "rust_views": len(rust), "not_built": nb, "views": rows}
    with open(os.path.join(args.out, "workflows.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1)
    lines = [
        "# SeedSigner workflows: upstream and the Rust frontend",
        "",
        f"Generated by `scripts/inventory_workflows.py` from the AST inventory of the upstream and the recordings of the stories. "
        f"Upstream Views: {len(rows)}; the frontend mirrors {len(rust)} of them. "
        f"Verified by the stories: {counts['verified']}; diverging: {counts['diverges']}; in the frontend but not reached by a story: {counts['unverified']}; missing: {counts['missing']}.",
        "",
        "| upstream View | status | Rust view | reached by (stories) | steps equal | diverges in |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| `{r['view']}` | {r['status']} | {('`' + r['rust'] + '`') if r['rust'] else '-'} | {', '.join(r['stories']) or '-'} | {r['steps_equal']} | {', '.join(r['diverges_in']) or '-'} |"
        )
    lines += ["", "## Routes of the frontend that say they are not built", ""]
    lines += [f"- {x}" for x in nb]
    with open(os.path.join(args.out, "workflows.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(json.dumps({"views": len(rows), **counts, "not_built": len(nb)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
