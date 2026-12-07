#!/usr/bin/env python3
"""Replay a crawler recording's candidate stories on the legacy firmware itself.

  python3 replay_stories.py <tree> <out.json> [sample]

A recorded story is a valid oracle only if the firmware still does what was
recorded. For every candidate story of the recording (tools/crawl_legacy.py,
recorded_stories) this records: whether the spec model replays it, whether its
path joins edges recorded in different semantic contexts (a splice), and
whether the firmware replays it step by step. All spec-model divergences and
all spliced candidates are replayed; `sample` others are taken evenly.
"""
import json
import sys
from pathlib import Path

tree = Path(sys.argv[1])
out = Path(sys.argv[2])
sample = int(sys.argv[3]) if len(sys.argv) > 3 else 15
sys.path.insert(0, str(tree / "python"))
sys.path.insert(0, str(tree / "tools"))

import validate_spec  # noqa: E402
import crawl_legacy as C  # noqa: E402
from specter_harness.expectations import check_expectation  # noqa: E402
from specter_harness.spec import load_spec  # noqa: E402

spec = load_spec()

ctx = json.loads((C.OUT_DIR / "crawl.json").read_text())
cands, info = C.recorded_stories(ctx, 40, 60)
paths = C.bfs_paths(ctx, ctx["root"])
edges = ctx["edges"]
uncovered = {id(e) for e in edges if e.get("to")}
cover = []
options = sorted((p for p in paths.values() if p), key=len, reverse=True)
while uncovered and len(cover) < 40:
    best, gain = None, 0
    for p in options:
        g = sum(1 for e in p if id(e) in uncovered)
        if g > gain:
            best, gain = p, g
    if best is None:
        break
    cover.append(best)
    uncovered -= {id(e) for e in best}
covered = {id(e) for p in cover for e in p}
edge_paths = []
for e in edges:
    if len(edge_paths) >= 60:
        break
    src = paths.get(e["from"])
    if id(e) in covered or not e.get("to") or src is None:
        continue
    edge_paths.append(src + [e])
allp = [(f"crawl.{i + 1:03d}", p) for i, p in enumerate(cover)] + [(f"edge.{i + 1:03d}", p) for i, p in enumerate(edge_paths)]


def spliced(path: list, network: bool) -> bool:
    """The edge after a join was recorded on a screen whose content differs from the one the edge before it led to."""
    for a, b in zip(path, path[1:]):
        if C.sid_semantic(a["snap"], network) != C.sid_semantic(b.get("from_snap"), network):
            return True
    return False


def via_differs(path: list) -> int:
    """Joins where the edge recorded after the join was reached by another action than the edge before it."""
    n = 0
    for a, b in zip(path, path[1:]):
        prev = [e for e in edges if e.get("session") == b.get("session") and e.get("to") == b["from"] and e["session_index"] < b["session_index"]]
        if prev and C.ckey(prev[-1]["steps"]) != C.ckey(a["steps"]):
            n += 1
    return n


for i, e in enumerate(edges):
    e["session_index"] = i

rows = []
for sid, path in allp:
    rows.append({"id": sid, "tier": sid.split(".")[0], "path": path,
                 "spliced_semantic": spliced(path, True), "spliced_content": spliced(path, False), "mode_joins": via_differs(path)})

stories = {s["id"]: s for s in cands}
for r in rows:
    r["spec_errors"] = validate_spec.replay(dict(spec, stories=[stories[r["id"]]]), stories[r["id"]])
    r["spec_ok"] = not r["spec_errors"]
chosen = [r for r in rows if not r["spec_ok"] or r["spliced_semantic"]]
rest = [r for r in rows if r not in chosen]
step = max(1, len(rest) // sample)
chosen += rest[::step][:sample]
print(f"{tree.name}: {len(rows)} candidates, replaying {len(chosen)} on the firmware ({len(rows) - len(rest)} divergent or spliced)", flush=True)
results = []
for r in chosen:
    st = stories[r["id"]]
    res = {k: v for k, v in r.items() if k != "path"}
    d = None
    try:
        d = C.new_session()
        C.boot(d, {"boot_sids": set(), "boot_screens": []})
        res["firmware_ok"] = True
        for i, step in enumerate(st["steps"][2:], start=2):
            C.perform(d, [{"do": step["action"], **{k: v for k, v in step.items() if k not in ("action", "expect")}}])
            snap = C.observe(d)
            errs = check_expectation(snap, step.get("expect", {}))
            if errs:
                res.update(firmware_ok=False, step=i, action={k: v for k, v in step.items() if k != "expect"},
                           expect=step.get("expect"), shown=C.short(snap), errors=errs)
                break
    except Exception as ex:  # noqa: BLE001
        res.update(firmware_ok=None, error=f"{type(ex).__name__}: {str(ex)[:160]}")
    finally:
        if d is not None:
            try:
                d.close()
            except Exception:  # noqa: BLE001
                pass
    results.append(res)
    print(f"  {r['id']} spec {'ok  ' if r['spec_ok'] else 'DIFF'} splice {'S' if r['spliced_semantic'] else '-'} firmware "
          f"{'ok' if res.get('firmware_ok') else 'FAIL ' + str(res.get('shown', res.get('error')))[:90]}", flush=True)

out.write_text(json.dumps({"tree": tree.name, "identity": C.IDENTITY, "candidates": len(rows), "results": results,
                           "all": [{k: v for k, v in r.items() if k != "path"} for r in rows]}, indent=1, ensure_ascii=False))
ok = [x for x in results if x.get("firmware_ok") is True]
print(f"{tree.name}: firmware replays {len(ok)} of {len(results)}; of the {sum(1 for x in results if not x['spec_ok'])} spec-divergent: "
      f"{sum(1 for x in results if not x['spec_ok'] and x.get('firmware_ok') is True)} replay on the firmware", flush=True)
