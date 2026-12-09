#!/usr/bin/env python3
"""Mutation check of the story tiers: which seeded defects do the stories notice?

  .venv/bin/python tools/specgen/mutate.py --defects /path/to/seeded_defects.py
  .venv/bin/python tools/specgen/mutate.py --defects ... --json build/specgen/mutation.json

The defect definitions are reused, unmodified, from the improvement session's tool
(docs/research/experiments/seeded_defects.py): each one edits a copy of the tree (the spec
tables or the Python harness). For every mutant this tool replays, in the Python model:

  - the integrity check of tools/validate_spec.py,
  - the committed stories, with the harness's check (a `buttons` expectation is a subset test),
  - the generated stories, with the same check,
  - the generated stories again, with the harness's check plus the whole button list (what a
    `buttons_exact` expectation would see; the stories themselves carry the subset form).

A mutant is killed by a tier when one of its stories fails. Nothing of the tree itself is
touched: every mutant lives in its own directory under $SPECGEN_SCRATCH (by default
<system temp dir>/specte-specgen/mutants).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRATCH = Path(os.environ.get("SPECGEN_SCRATCH") or Path(tempfile.gettempdir()) / "specte-specgen" / "mutants")


def _worker(tree: Path) -> dict:
    sys.path[:0] = [str(tree / "python"), str(ROOT / "tools"), str(ROOT / "tools/specgen")]
    import specter_harness.spec  # noqa: F401  (the mutated harness, if the mutant edits it)
    from specter_harness.spec import SpecError, load_spec
    import validate_spec  # the judging tool, used read-only
    import explore

    spec = load_spec(tree / "spec")
    t0 = time.time()
    integrity = validate_spec.integrity(spec)
    out = {"integrity": len(integrity), "integrity_first": integrity[:3], "tiers": {}}
    stories = spec["stories"]
    tiers = {"committed": [s for s in stories if "generated" not in s.get("tags", [])],
             "generated": [s for s in stories if "generated" in s.get("tags", [])]}
    for name, group in tiers.items():
        killers = []
        first = None
        for s in group:
            errs = validate_spec.replay(spec, s)
            if errs:
                killers.append(s["id"])
                first = first or f"{s['id']}: {errs[0][:200]}"
        out["tiers"][name] = {"stories": len(group), "killed_by": killers, "first": first}
    # the whole button list, against the model's own screen
    killers, first = [], None
    for s in tiers["generated"]:
        variables = dict(s.get("setup", {}).get("vars", {}))
        variables["test_mnemonic"] = True
        m, _, _ = explore.replay(spec, variables, [])
        for i, st in enumerate(s["steps"]):
            want = st.get("expect") or {}
            try:
                snap = explore._apply(spec, m, st)
            except SpecError as e:
                killers.append(s["id"])
                first = first or f"{s['id']} step {i}: {e}"
                break
            have = [b["text"] for b in snap.get("buttons") or []]
            if "buttons" in want and list(want["buttons"]) != have:
                killers.append(s["id"])
                extra = [b for b in have if b not in want["buttons"]]
                first = first or (f"{s['id']} step {i}: buttons {have} instead of {want['buttons']}"
                                  + (f" (extra {extra})" if extra else ""))
                break
    # the exact tier includes everything the harness's check kills
    killers = sorted(set(killers) | set(out["tiers"]["generated"]["killed_by"]))
    out["tiers"]["generated_exact"] = {"stories": len(tiers["generated"]), "killed_by": killers, "first": first}
    out["seconds"] = round(time.time() - t0, 1)
    return out


def _fresh(dir_: Path | None = None) -> Path:
    tree = Path(tempfile.mkdtemp(prefix="tree-", dir=SCRATCH if dir_ is None else dir_))
    (tree / "spec").mkdir()
    for f in (ROOT / "spec").iterdir():
        if f.is_file() and f.suffix == ".json":
            shutil.copy2(f, tree / "spec" / f.name)
    for sub in ("flows", "stories"):
        shutil.copytree(ROOT / "spec" / sub, tree / "spec" / sub)
    (tree / "python").mkdir()
    shutil.copytree(ROOT / "python" / "specter_harness", tree / "python" / "specter_harness",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (tree / "rust/model/src").mkdir(parents=True)   # some mutants also edit the Rust model
    shutil.copy2(ROOT / "rust/model/src/lib.rs", tree / "rust/model/src/lib.rs")
    return tree


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--defects", help="path of the seeded_defects.py of the improvement session")
    ap.add_argument("--worker", help=argparse.SUPPRESS)
    ap.add_argument("--json")
    ap.add_argument("--keep", action="store_true", help="keep the mutant trees")
    args = ap.parse_args()
    if not args.worker and not args.defects:
        ap.error("--defects is required")
    if args.worker:
        try:
            print(json.dumps(_worker(Path(args.worker)), ensure_ascii=False))
        except Exception:  # report, never hide a crashed worker
            print(json.dumps({"crash": traceback.format_exc()[-1500:]}))
        return 0
    SCRATCH.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("seeded_defects", args.defects)
    defects = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(defects)
    rows = []
    baseline = _fresh()
    rc = subprocess.run([sys.executable, __file__, "--worker", str(baseline)], capture_output=True, text=True)
    base = json.loads(rc.stdout.strip().splitlines()[-1]) if rc.stdout.strip() else {"crash": rc.stderr[-800:]}
    rows.append({"id": "none", "class": "unmutated tree", "description": "baseline", **base})
    if not args.keep:
        shutil.rmtree(baseline, ignore_errors=True)
    for mid, cls, fn in defects.MUTANTS:
        tree = _fresh()
        rec = {"id": mid, "class": cls}
        try:
            rec["description"] = fn(tree)
        except defects.NotApplicable as e:
            rec["not_applicable"] = str(e)
            rows.append(rec)
            shutil.rmtree(tree, ignore_errors=True)
            continue
        except Exception:
            rec["crash"] = traceback.format_exc()[-800:]
            rows.append(rec)
            continue
        rc = subprocess.run([sys.executable, __file__, "--worker", str(tree)], capture_output=True, text=True)
        if rc.stdout.strip():
            rec.update(json.loads(rc.stdout.strip().splitlines()[-1]))
        else:
            rec["crash"] = rc.stderr[-800:]
        rec["tree"] = str(tree) if args.keep else ""
        if not args.keep:
            shutil.rmtree(tree, ignore_errors=True)
        rows.append(rec)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    # report
    names = ("committed", "generated", "generated_exact")
    print(f"{'id':<6} {'integrity':>9} " + " ".join(f"{n:>16}" for n in names) + "  class")
    for r in rows:
        if "tiers" not in r:
            print(f"{r['id']:<6} {'-':>9} " + " ".join(f"{r.get('not_applicable', r.get('crash', '-'))[:16]:>16}" for n in names))
            continue
        cells = []
        for n in names:
            t = r["tiers"][n]
            cells.append(f"{'killed by ' + str(len(t['killed_by'])) if t['killed_by'] else 'ALIVE':>16}")
        print(f"{r['id']:<6} {r['integrity']:>9} " + " ".join(cells) + f"  {r['class'][:60]}")
    for r in rows:
        for n in names:
            if r.get("tiers", {}).get(n, {}).get("first"):
                print(f"  {r['id']} {n}: {r['tiers'][n]['first']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
