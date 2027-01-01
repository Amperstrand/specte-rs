#!/usr/bin/env python3
"""Prints the first divergent steps of the stories named (or of every story of the
comparison directory): what the upstream drew and what the frontend drew.

    python3 tools/krux/first.py <comparison dir> [name ...] [--n 3]
"""
import json, os, sys
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from compare import compare_step

out = sys.argv[1]
args = [a for a in sys.argv[2:] if not a.startswith("--")]
n = 3
if "--n" in sys.argv:
    n = int(sys.argv[sys.argv.index("--n") + 1])
    args = [a for a in args if a != str(n)]
names = args or sorted(s["name"] for s in json.load(open(os.path.join(out, "summary.json")))["stories"] if "steps" in s)
for name in names:
    rp, fp = os.path.join(out, "reference", name + ".json"), os.path.join(out, "frontend", name + ".json")
    if not (os.path.exists(rp) and os.path.exists(fp)):
        print("==", name, "no recording on one side"); continue
    ref = json.load(open(rp))["steps"]; fe = json.load(open(fp))["steps"]
    shown = equal = 0
    for i in range(max(len(ref), len(fe))):
        if i >= len(ref) or i >= len(fe):
            print(f"  step {i+1}: one side has no step"); break
        missing, extra = compare_step(ref[i]["draws"], fe[i]["draws"])
        if not missing and not extra:
            equal += 1; continue
        if shown < n:
            f = fe[i]["snapshot"]
            print(f"  step {i+1} {ref[i]['input']} | fe {f.get('state')} {f.get('note')} | {(f.get('title') or '')[:40]!r} {(f.get('message') or '')[:60]!r}")
            for k in missing[:5]: print("     upstream", k)
            for k in extra[:5]: print("     frontend", k)
        shown += 1
    print(f"== {name}: {equal} of {len(ref)} steps equal, {shown} divergent")
