"""The time the wallet's calls took on each image, from the journeys' reports: `!status` as it was
read after the journey that recovered the vector (the first calls) and after `generate`.
Usage: w2-timing.py <label>=<dir> ..."""

import json
import sys

rows = []
for spec in sys.argv[1:]:
    label, d = spec.split("=", 1)
    j = json.load(open(f"{d}/journey.json"))
    by = {r["name"]: r for r in j["journeys"]}
    out = {"label": label, "ok": j["ok"], "image": by["identity"]["said"]["image"]}
    for name in ("recover", "register", "session", "reset", "generate", "again", "words24", "export-more", "derivation"):
        out[name] = by[name]["seconds"]
    first = by["recover"]["status_after"]["crypto"]
    gen = by["generate"]["status_after"]["crypto"]
    out["load_mnemonic_ms"] = first["load_mnemonic"]["last_us"] / 1000
    out["review_ms"] = first["review"]["last_us"] / 1000
    out["sign_ms"] = first["sign"]["last_us"] / 1000
    out["answer_ms"] = first["answer"]["last_us"] / 1000
    out["review2_ms"] = gen["review"]["last_us"] / 1000
    out["sign2_ms"] = gen["sign"]["last_us"] / 1000
    out["boot_s"] = by["session"].get("boot_seconds")
    out["parse_ms"] = None
    rows.append(out)

cols = [("label", 14), ("ok", 5), ("load_mnemonic_ms", 9), ("review_ms", 8), ("sign_ms", 8), ("review2_ms", 8), ("sign2_ms", 8),
        ("answer_ms", 8), ("recover", 8), ("register", 8), ("generate", 8), ("export-more", 11), ("derivation", 10), ("words24", 8), ("boot_s", 6)]
print(" | ".join(c.rjust(w) for c, w in cols))
for r in rows:
    cells = []
    for c, w in cols:
        v = r[c]
        cells.append((f"{v:.0f}" if isinstance(v, float) and c.endswith("_ms") else f"{v:.2f}" if isinstance(v, float) else str(v)).rjust(w))
    print(" | ".join(cells))
print()
for r in rows:
    print(r["label"], r["image"])
