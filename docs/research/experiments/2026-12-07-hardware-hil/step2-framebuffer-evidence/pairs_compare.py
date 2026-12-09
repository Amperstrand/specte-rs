#!/usr/bin/env python3
"""Compare the captures of two pairs_run.py runs shot by shot: figures, differing row bands, a side-by-side PNG.

usage: pairs_compare.py <pairs-dir> <sim-subdir> <board-subdir>
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

sys.path.insert(0, "/root/src/worktrees/specte-rs-hil-spike/python")
from specter_harness.images import compare_images  # noqa: E402

root = Path(sys.argv[1])
runs = {name: json.loads((root / name / "manifest.json").read_text()) for name in sys.argv[2:4]}
(sim_name, sim), (board_name, board) = runs.items()
shots = {name: {(s["story"], s["n"]): s for s in run["shots"]} for name, run in runs.items()}
common = sorted(shots[sim_name].keys() & shots[board_name].keys())
missing = {name: sorted(set(shots[name]) - set(common)) for name in runs}


def bands(img_a: Image.Image, img_b: Image.Image) -> list[list[int]]:
    """Row ranges [y0, y1, x0, x1] in which the two images differ in any channel."""
    mx = ImageChops.difference(img_a, img_b).convert("L")
    width, height = mx.size
    px = mx.load()
    out, start, x0, x1 = [], None, None, None
    for y in range(height + 1):
        cols = [x for x in range(width) for v in [px[x, y]] if v] if y < height else []
        if cols and start is None:
            start, x0, x1 = y, min(cols), max(cols)
        elif cols:
            x0, x1 = min(x0, min(cols)), max(x1, max(cols))
        elif start is not None:
            out.append([start, y - 1, x0, x1])
            start = None
    return out


rows = []
for key in common:
    a, b = shots[sim_name][key], shots[board_name][key]
    name = f"{a['story']}.{a['n']:02d}.{a['label']}.{a['screen']}"
    pa, pb = root / sim_name / a["file"], root / board_name / b["file"]
    if a["screen"] != b["screen"]:
        rows.append({"shot": name, "board_screen": b["screen"], "same_screen": False})
        continue
    loose = compare_images(pa, pb, 32, root / "diffs" / f"{name}.png")
    strict = compare_images(pa, pb, 0)
    ia, ib = Image.open(pa).convert("RGB"), Image.open(pb).convert("RGB")
    same_size = ia.size == ib.size
    if same_size:
        side = Image.new("RGB", (ia.width * 3 + 16, ia.height), (90, 90, 90))
        overlay = Image.open(root / "diffs" / f"{name}.png").convert("RGB")
        side.paste(ia, (0, 0))
        side.paste(ib, (ia.width + 8, 0))
        side.paste(overlay, (ia.width * 2 + 16, 0))
        (root / "side").mkdir(exist_ok=True)
        side.save(root / "side" / f"{name}.png")
    rows.append({"shot": name, "same_screen": True, "title": a.get("title"), "sim_size": list(ia.size),
                 "board_size": list(ib.size), "pct_over_32": round(loose.percent, 3),
                 "pct_any": round(strict.percent, 3), "max_delta": loose.max_channel_delta,
                 "differing_over_32": loose.differing, "bands": bands(ia, ib) if same_size else None,
                 "board_ms": b.get("ms"), "board_bytes": b.get("bytes"), "board_runs": b.get("runs")})
(root / "compare.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
print(f"{'shot':<40} {'screen':<20} {'>32 %':>7} {'any %':>7} {'bands (y0-y1 x0-x1)':<46} {'ms':>6} {'bytes':>6}")
for name, keys in missing.items():
    if keys:
        print(f"only in {name}: " + " ".join(f"{a}.{b:02d}" for a, b in keys))
for r in rows:
    if not r["same_screen"]:
        print(f"{r['shot']:<40} DIFFERENT SCREENS: board shows {r['board_screen']}")
        continue
    bands_s = " ".join(f"{y0}-{y1} {x0}-{x1}" for y0, y1, x0, x1 in (r["bands"] or [])[:4])
    if len(r["bands"] or []) > 4:
        bands_s += f" +{len(r['bands']) - 4}"
    print(f"{r['shot']:<40} {'':<20} {r['pct_over_32']:7.3f} {r['pct_any']:7.3f} {bands_s:<46} {r['board_ms']:6} {r['board_bytes']:6}")
