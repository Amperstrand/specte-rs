#!/usr/bin/env bash
# plants.sh — the controls of the touch tier, inside the guest (SPECTER-DIFF-FUZZ, ops #761).
# The unmutated tree is built and checked first: nothing may fire on it. Then each plant of
# tools/differential/plants.py is applied to this disposable checkout, the executor is rebuilt,
# the same seeded tier is run, and the plant is reverted. One receipt between markers:
# killed / caught / survived / unbuildable / unapplied, kept apart. Egress: the tool's default
# list; the builds are --offline.
#
# The same job as tools/hp-qual/specter-diff-fuzz/jobs/plants.sh (amperstrand-ops) with what
# plants-1b (2026-12-31) showed it lacked: a plant that broke other invariants than its own is
# `caught`, not a `survived` (stale-release-is-a-tap fired delete-grows x2 and
# digit-routed-as-key x3 and was read as a survivor); every phase counts the rows in which a
# tap landed (a tier that never taps is silent for nothing); the sources are checked restored.
set -uo pipefail
# RUSTUP_TOOLCHAIN names the toolchain the image has (1.100.1, the repository's pin): without it
# rustup reads rust-toolchain.toml and asks static.rust-lang.org (3 decisions on 2026-12-31)
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target" HOST_TARGET=x86_64-unknown-linux-gnu
mkdir -p build
TOUCH=$CARGO_TARGET_DIR/$HOST_TARGET/debug/examples/touch_seq
for t in vendor.tar rust/board/vendor.tar; do d=$(dirname "$t")/$(basename "$t" .tar); [ -d "$d" ] || tar -xf "$t" -C "$(dirname "$t")"; done
python3 -m venv --system-site-packages .venv
MODES=${PLANT_MODES:-pin.enter,numeric.account,derivation.input}
echo "PLANTS: guest $(hostname) $(date -u +%FT%TZ) build start"
if (cd rust/board && cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-plant.log"); then
  echo "PLANTS: control built in $SECONDS s sha256=$(sha256sum $TOUCH | cut -c1-64)"
else
  echo "PLANTS: control build FAILED"; tail -3 build/cargo-plant.log; echo "PLANTS-RECEIPT-BEGIN"; echo '{"control_build": false}'; echo "PLANTS-RECEIPT-END"; exit 0
fi
echo "PLANTS-RECEIPT-BEGIN"
python3 - "$MODES" "$TOUCH" <<'PY'
import hashlib, json, os, subprocess, sys, time
sys.path.insert(0, "tools/differential")
import plants
modes, touch = sys.argv[1], sys.argv[2]
PY_ = ".venv/bin/python"

def tier(tag):
    subprocess.run([PY_, "tools/differential/touch.py", "generate", "--seed", "2026-12-31", "--cases", os.environ.get("PLANT_CASES", "80"),
                    "--modes", modes, "--out", "build/plant-cases.jsonl"], capture_output=True)
    out = subprocess.run([PY_, "tools/differential/touch.py", "check", "--driver", touch, "--cases-file", "build/plant-cases.jsonl",
                          "--out", "build/plant-rows-%s.jsonl" % tag], capture_output=True, text=True)
    try:
        said = json.loads(out.stdout)
    except ValueError:
        return {"error": (out.stderr or out.stdout)[-300:]}, []
    rows = []
    try:
        rows = [json.loads(l) for l in open("build/plant-rows-%s.jsonl" % tag) if l.strip()]
    except Exception:
        rows = []
    return said, rows

def build(crate="specte-device"):
    """A real rebuild: the touched crate's outputs are removed first, so a source written in
    the same second as the last build is never taken for fresh (2026-12-31, plants-1: the first
    plant "survived" in 3.6 s — cargo had not rebuilt it)."""
    log = open("build/cargo-plant.log", "w")
    subprocess.run(["cargo", "clean", "--target", os.environ["HOST_TARGET"], "-p", crate], cwd="rust/board", stderr=log)
    rc = subprocess.run(["cargo", "build", "--locked", "--offline", "-q", "--target", os.environ["HOST_TARGET"], "-p", "specte-device", "--example", "touch_seq"],
                        cwd="rust/board", stderr=log).returncode
    log.close()
    return rc == 0

def crate_of(plant):
    return "specte-model" if plant["file"].startswith("rust/model/") else "specte-device"

def tapped(row):
    """The first step at which the device took a lift as a tap, with what it said and the areas after."""
    for step in (row.get("port") or {}).get("trace") or []:
        pointer = step.get("pointer") or {}
        if pointer.get("tap") is True:
            return {"event": step.get("event"), "acks": [a for a in step.get("said") or [] if isinstance(a, dict) and a.get("event") == "ack"],
                    "areas": (step.get("widgets") or {}).get("areas")}
    return None

def taps_of(rows):
    """How many rows tapped at all, and the first three taps: a tier's reachability, said with its verdicts."""
    hits = [(row["id"], tapped(row)) for row in rows]
    hits = [(i, t) for i, t in hits if t]
    return {"rows_with_a_tap": len(hits), "of": len(rows), "first": [{"id": i, **t} for i, t in hits[:3]]}

def digests():
    return {p["file"]: hashlib.sha256(open(p["file"], "rb").read()).hexdigest()[:16] for p in plants.PLANTS}

before = digests()
control_digest = subprocess.getoutput("sha256sum %s | cut -c1-16" % touch)
control, control_rows = tier("control")
control_fired = control.get("by_invariant") or {}
rows = []
for plant in plants.PLANTS:
    t0 = time.time()
    said = plants.apply(".", plant["name"])
    if not said.get("applied"):
        rows.append({"plant": plant["name"], "class": "unapplied", "why": said.get("why")})
        continue
    built = build(crate_of(plant))
    digest = subprocess.getoutput("sha256sum %s | cut -c1-16" % touch)
    if not built:
        lines = [l for l in open("build/cargo-plant.log").read().splitlines() if l.startswith("error")]
        rows.append({"plant": plant["name"], "class": "unbuildable", "error": (lines[-1] if lines else "")[:160], "seconds": round(time.time() - t0, 1)})
        plants.revert(".")
        continue
    tally, plant_rows = tier(plant["name"])
    fired = tally.get("by_invariant") or {}
    killed = sorted(set(plant["expect"]) & set(fired))
    # killed: its own invariant fired. caught: other invariants fired — the tier is not silent
    # there, but the invariant written for the plant is not the one that saw it. survived:
    # nothing fired. unbuildable and unapplied are not kills.
    kind = "killed" if killed else ("caught" if fired else "survived")
    rows.append({"plant": plant["name"], "class": kind, "expected": plant["expect"], "fired": fired,
                 "cases": tally.get("cases", tally.get("error")), "seconds": round(time.time() - t0, 1), "binary_sha256_16": digest,
                 "rebuilt": digest != control_digest, "taps": taps_of(plant_rows)})
    plants.revert(".")
after = digests()
print(json.dumps({"format": "specte-diff-fuzz-plants/v1", "modes": modes, "cases_per_tier": int(os.environ.get("PLANT_CASES", "80")),
                  "control_invariants": control_fired, "control_silent": not control_fired,
                  "control_cases": control.get("cases", control.get("error")), "control_binary_sha256_16": control_digest,
                  "control_taps": taps_of(control_rows),
                  "plants": rows, "sources_restored": before == after and not os.path.exists(plants.REGISTRY),
                  "note": "a plant caught by its own invariant is killed; one that broke other invariants is caught (not a kill, not a survivor); "
                          "one the tier does not catch survived and the tier is blind there; unbuildable and unapplied are not kills"}, indent=1, sort_keys=True))
PY
echo "PLANTS-RECEIPT-END"
