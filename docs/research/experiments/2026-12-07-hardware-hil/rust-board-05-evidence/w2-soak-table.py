"""The runs of the journeys on the image of main over the window, as a table for report 5:
each run's begin, what it took to recover a key, 24 words, to make a key, and its verdict."""
import json, sys
O = "/tmp/opencode/mission"
RUNS = [("after the write", "w2-board-run"), ("after a write", "w2-cand-main"),
        ("after a write", "w2-cand-main2"), ("after a write", "w2-cand-main3"),
        ("after a write", "w2-main-back-3"), ("after a write", "w2-main-back-4")]
RUNS += [("a reset alone, three in a row", f"w2-soak/run-{n}") for n in (1, 2, 3)]
RUNS += [("a reset alone, every 40 minutes", f"w2-soak2/run-{n}") for n in range(1, 8)]
rows = []
for label, d in RUNS:
    try:
        j = json.load(open(f"{O}/{d}/journey.json"))
    except FileNotFoundError:
        continue
    js = j["journeys"]; n = {r["name"]: r for r in js}
    ok = [r["name"] for r in js if r["ok"]]
    known = [r["name"] for r in js if not r["ok"] and r.get("known")]
    fail = [r["name"] for r in js if not r["ok"] and not r.get("known")]
    said = n["identity"].get("said") or {}
    rows.append((label, j["began"][11:16] + "Z", len(ok), known, fail, n["recover"]["seconds"], n["words24"]["seconds"], n["generate"]["seconds"], said.get("image", {}).get("crc32"), said.get("image_unit")))
for r in rows:
    print("| " + " | ".join(str(x) if not isinstance(x, float) else f"{x:.1f}" for x in r) + " |")
rec = [r[5] for r in rows]; w24 = [r[6] for r in rows]; gen = [r[7] for r in rows]
print(f"runs={len(rows)} all11={all(r[2] == 11 and r[3] == ['passphrase'] and not r[4] for r in rows)} recover={min(rec):.2f}..{max(rec):.2f} words24={min(w24):.2f}..{max(w24):.2f} generate={min(gen):.1f}..{max(gen):.1f} first={rows[0][1]} last={rows[-1][1]} crcs={sorted(set(r[8] for r in rows))} units={sorted(set(str(r[9]) for r in rows))}", file=sys.stderr)
