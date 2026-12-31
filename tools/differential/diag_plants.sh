#!/usr/bin/env bash
# diag_plants.sh — why a planted control of the touch tier was not caught, read inside the guest
# (SPECTER-DIFF-FUZZ, specte-rs#442 c8249448863; amperstrand-ops#761). On the stage it is
# jobs/diag2.sh:  hp-job.sh diag-2 <stage> 6 6144 1800 -- bash jobs/diag2.sh
#
# For the control tree, then `delete-adds` and `pin-drawn-unmasked` each applied by the registry
# (plants.py apply / revert) with the executor rebuilt: the directed cases of the tier step by
# step — the event, the pointer's phase and `tap`, what the device said, each text area's masking,
# length and fingerprint decoded — the delete case as the tier generates it and with an empty
# reading between the digit and the key, and the cross-case map `touch.masked_leaks` reads
# ((mode, length) -> fingerprints). One receipt between the markers. Egress: the tool's default
# list; the builds are --offline.
set -uo pipefail
# RUSTUP_TOOLCHAIN names the toolchain the image has (the repository's pin): without it rustup
# reads rust-toolchain.toml and asks static.rust-lang.org
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target" HOST_TARGET=x86_64-unknown-linux-gnu
mkdir -p build
TOUCH=$CARGO_TARGET_DIR/$HOST_TARGET/debug/examples/touch_seq
for t in vendor.tar rust/board/vendor.tar; do d=$(dirname "$t")/$(basename "$t" .tar); [ -d "$d" ] || tar -xf "$t" -C "$(dirname "$t")"; done
python3 -m venv --system-site-packages .venv
(cd rust/board && cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-diag.log") || { tail -5 build/cargo-diag.log; exit 1; }
echo "DIAG: built $(date -u +%FT%TZ) sha256=$(sha256sum $TOUCH | cut -c1-16)"
echo "DIAG-RECEIPT-BEGIN"
.venv/bin/python - "$TOUCH" <<'PY'
import hashlib, json, os, subprocess, sys
sys.path.insert(0, "tools/differential")
import plants, touch
TOUCH = sys.argv[1]
MODES = ["pin.enter", "numeric.account", "derivation.input"]
POLL, SETTLE, UP = {"t": "poll"}, {"t": "clock", "ns": 450_000_000}, {"t": "up"}

def fnv(text):
    h = 0xcbf29ce484222325
    for byte in text.encode("utf-8"):
        h = ((h ^ byte) * 0x100000001b3) % (1 << 64)
    return "%016x" % h

# what a fingerprint may be: the digits, a mask character, and the legacy's and the theme's glyphs
KNOWN = {fnv(s): s for s in [str(d) for d in range(10)] + ["".join(c * n) for c in "\u25cf*\u2022\u2219" for n in (1, 2, 3)] + ["\uf053", "\uf00d"]}
print("DIAG: legend: " + " ".join("%s=%s" % (s.encode("unicode_escape").decode(), p[:6]) for p, s in KNOWN.items() if len(s) < 3))

def build(clean):
    log = open("build/cargo-diag.log", "a")
    if clean:
        subprocess.run(["cargo", "clean", "--target", os.environ["HOST_TARGET"], "-p", "specte-model"], cwd="rust/board", stderr=log)
    rc = subprocess.run(["cargo", "build", "--locked", "--offline", "-q", "--target", os.environ["HOST_TARGET"], "-p", "specte-device", "--example", "touch_seq"],
                        cwd="rust/board", stderr=log).returncode
    log.close()
    return rc == 0

def areas(step):
    said = []
    for a in (step.get("widgets") or {}).get("areas") or []:
        text = KNOWN.get(a.get("print"), (a.get("print") or "?")[:6])
        said.append("%s%d:%s" % ("M" if a.get("masked") else "U", a.get("len", 0), text.encode("unicode_escape").decode()))
    return ";".join(said)

def show(step):
    e, p = step.get("event") or {}, step.get("pointer") or {}
    if e.get("t") == "boot":
        return "boot{%s}" % areas(step)
    name = e.get("key") or e.get("button") or ""
    name = "=" + name.encode("unicode_escape").decode() if name else ""
    where = "@%s,%s" % (e["x"], e["y"]) if "x" in e else ""
    lost = " UNRESOLVED" if e.get("unresolved") is not None else ""
    acks = ",".join("%s:%s" % (a.get("cmd"), "ok" if a.get("ok") else "ERR") for a in touch._acks(step)) or "-"
    return "%s%s%s%s>%s%s[%s]{%s}" % (e.get("t"), name, where, lost, p.get("phase"), ":TAP" if p.get("tap") else "", acks, areas(step))

def run(driver, mode, events):
    return driver.run(mode, events, {**touch.MODES[mode], "wallet": "vector", "clock_ns": 0})

def one(driver, tag, mode, events, label):
    """The directed case step by step; the answer is returned (diag2-1 read `areas_` None: the
    caller wants the last step's areas, and this printed and returned nothing)."""
    a = run(driver, mode, events)
    if "trace" not in a:
        print("DIAG: %s %s %s: %s" % (tag, mode, label, json.dumps(a)[:200]))
        return a
    print("DIAG: %s %-16s %-26s %s" % (tag, mode, label, " ".join(show(s) for s in a["trace"])))
    return a

def escaped(keys):
    return ",".join(k.encode("unicode_escape").decode() for k in keys)

def masked_map(rows):
    """The map `touch.masked_leaks` reads, with the number of fingerprints per (mode, length)."""
    seen = {}
    for row in rows:
        for step in (row.get("port") or {}).get("trace") or []:
            for area in (step.get("widgets") or {}).get("areas") or []:
                if area.get("masked") and area.get("len", 0) > 0:
                    seen.setdefault((row["mode"], area["len"]), {}).setdefault(area.get("print"), []).append(row["id"])
    return seen

def digests():
    return {p["file"]: hashlib.sha256(open(p["file"], "rb").read()).hexdigest()[:16] for p in plants.PLANTS}

out = {"format": "specte-diff-fuzz-diag/v1", "before": digests(), "phases": {}}
for tag in ["control", "delete-adds", "pin-drawn-unmasked"]:
    if tag != "control":
        said = plants.apply(".", tag)
        if not said.get("applied"):
            print("DIAG: %s NOT APPLIED: %s" % (tag, said))
            continue
    ok = build(tag != "control")
    digest = subprocess.getoutput("sha256sum %s | cut -c1-16" % TOUCH)
    print("DIAG: === %s built=%s sha=%s" % (tag, ok, digest))
    phase = {"built": ok, "binary_sha256_16": digest}
    if not ok:
        print("DIAG: build failed: " + " | ".join(l for l in open("build/cargo-diag.log").read().splitlines() if l.startswith("error"))[-300:])
        plants.revert(".")
        out["phases"][tag] = phase
        continue
    driver = touch.TouchDriver(TOUCH)
    try:
        g = {m: touch.probe(driver, m) for m in MODES}
        digits = {m: sorted({r[4] for r in g[m].get("keys", []) if r[4] and r[4].isdigit()}) for m in MODES}
        deletes = {m: sorted({r[4] for r in g[m].get("keys", []) if r[4] in touch.DELETE_KEYS}) for m in MODES}
        for m in MODES:
            buttons = sorted({r[4] for r in g[m].get("buttons", []) if r[4]})
            print("DIAG: %s keys %-16s digits=%s deletes=%s buttons=%s" % (tag, m, "".join(digits[m]), escaped(deletes[m]), escaped(buttons)))
        # 1. the masked pad: each digit key tapped after the settle, and two digits with an empty
        #    reading between them — the pair the masking property needs
        shown = {}
        for d in digits["pin.enter"]:
            a = one(driver, tag, "pin.enter", [POLL, SETTLE, {"t": "down", "key": d, "at": "center"}, UP], "digit %s" % d)
            shown[d] = (a or {}).get("trace", [{}])[-1].get("widgets", {}).get("areas")
        one(driver, tag, "pin.enter", [POLL, SETTLE, {"t": "down", "key": digits["pin.enter"][0], "at": "center"}, UP, POLL,
                                       {"t": "down", "key": digits["pin.enter"][-1], "at": "center"}, UP], "two digits %s poll %s" % (digits["pin.enter"][0], digits["pin.enter"][-1]))
        phase["pin_area_by_digit"] = {d: [(a.get("masked"), a.get("len"), KNOWN.get(a.get("print"), (a.get("print") or "")[:6]).encode("unicode_escape").decode()) for a in areas_] for d, areas_ in shown.items()}
        # 2. the delete case as the tier generates it, and with an empty reading between the digit
        #    and the key
        for m in ["numeric.account", "derivation.input"]:
            d0 = digits[m][0]
            for k in deletes[m]:
                a = one(driver, tag, m, [POLL, SETTLE, {"t": "down", "key": d0, "at": "center"}, UP, {"t": "down", "key": k, "at": "center"}, UP], "as generated %s,%s" % (d0, k.encode("unicode_escape").decode()))
                b = one(driver, tag, m, [POLL, SETTLE, {"t": "down", "key": d0, "at": "center"}, UP, POLL, {"t": "down", "key": k, "at": "center"}, UP], "with a poll %s,%s" % (d0, k.encode("unicode_escape").decode()))
                phase["%s %s" % (m, k.encode("unicode_escape").decode())] = {"as_generated": touch.violations(a), "with_a_poll": touch.violations(b)}
        # 3. the whole tier: what it says, and the map the cross-case property reads
        cases = touch.generate("2026-12-31", 80, MODES)
        rows = touch.check(driver, cases)
        seen = masked_map(rows)
        phase["tally"] = touch.tally(rows).get("by_invariant")
        phase["masked_map"] = {"%s/%d" % k: {"prints": len(p), "rows": sum(len(v) for v in p.values()),
                                             "first": " ".join("%s x%d" % (KNOWN.get(pr, (pr or "?")[:6]).encode("unicode_escape").decode(), len(v)) for pr, v in list(p.items())[:6])} for k, p in sorted(seen.items())}
        print("DIAG: %s masked map: %s" % (tag, json.dumps(phase["masked_map"], sort_keys=True)))
        print("DIAG: %s tally: %s" % (tag, json.dumps(phase["tally"], sort_keys=True)))
    finally:
        driver.stop()
    plants.revert(".")
    out["phases"][tag] = phase
out["after"] = digests()
out["restored"] = out["before"] == out["after"] and not os.path.exists(plants.REGISTRY)
print("DIAG: sources restored: %s" % out["restored"])
print(json.dumps(out, sort_keys=True))
PY
echo "DIAG-RECEIPT-END"
