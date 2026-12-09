#!/usr/bin/env python3
"""Save the stories a crawler recording offers for which the spec model and the firmware differ.

  python3 export_divergences.py <out.json> <tree>=<replay.json> [<tree>=<replay.json> ...]

For each tree (a copy of the repository with the crawler patch, holding its recording under
build/crawl/legacy_sim/) the candidate stories are built again with the crawler's own
function, and every story whose verdict in <replay.json> is "spec model differs, firmware
replays" is written with its steps. Without this file the six paths of Experiment A could be
had again only by a new crawl of thirteen minutes.
"""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1])
kept = []
for arg in sys.argv[2:]:
    name, replay = arg.split("=")
    tree = Path(name).resolve()
    sys.path[:0] = [str(tree / "python"), str(tree / "tools")]
    for m in [k for k in list(sys.modules) if k in ("validate_spec", "crawl_legacy") or k.startswith("specter_harness")]:
        del sys.modules[m]
    import validate_spec  # noqa: E402
    import crawl_legacy as C  # noqa: E402
    from specter_harness.spec import load_spec  # noqa: E402

    verdicts = {r["id"]: r for r in json.loads(Path(replay).read_text())["results"]}
    cands, _ = C.recorded_stories(json.loads((C.OUT_DIR / "crawl.json").read_text()), 40, 60)
    spec = load_spec()
    for st in cands:
        v = verdicts.get(st["id"])
        if not v or v["spec_ok"] or v.get("firmware_ok") is not True:
            continue
        kept.append({
            "id": st["id"],
            "arm": tree.name, "identity": C.IDENTITY, "title": f"firmware path the spec model does not replay ({st['id']}, {tree.name})",
            "clicks": [s.get("label") for s in st["steps"] if s.get("action") == "click"],
            "steps": st["steps"], "spec_errors": v["spec_errors"], "firmware": "replayed step by step on the legacy simulator, 2026-12-06",
        })
        print(f"{tree.name} {st['id']}: " + " > ".join(str(x) for x in kept[-1]["clicks"])[:150])
distinct = len({tuple(k["clicks"]) for k in kept})
out.write_text(json.dumps({
    "$comment": "Recorded stories that fail in the spec model and replay on the legacy simulator (2026-12-06, "
                "trees of 3009a11 with the crawler patch). Input of IMP-020: each becomes a hand-written story "
                "with the firmware's expectation. Steps are in the format of spec/stories/*.json.",
    "distinct_paths": distinct, "stories": kept}, indent=1, ensure_ascii=False) + "\n")
print(f"{out.name}: {len(kept)} stories, {distinct} distinct paths")
