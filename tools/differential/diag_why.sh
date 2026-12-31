#!/usr/bin/env bash
# diag_why.sh — the rows of the unmodified device that fired under the rules of before, read
# inside the guest (SPECTER-DIFF-FUZZ, specte-rs#442 c8249448863; amperstrand-ops#761). On the
# stage it is jobs/diag.sh:  hp-job.sh diag-N <stage> 6 6144 1800 -- bash jobs/diag.sh
#
# plants-2 (2026-12-31 18:02Z, under e5b5be6) fired delete-grows x2 and digit-routed-as-key x3 on
# the control. This runs the same seeded tier on the control and, at every lift the device took
# as a tap, evaluates the two predicates exactly as they were before (the key the event NAMED,
# whatever point the press resolved to; lengths across any screen) beside the ones now: each row
# that fired before is named with its press — the key named, `at`, the point, the device's acks,
# the areas before and after — and whether it still fires. One receipt between the markers.
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target" HOST_TARGET=x86_64-unknown-linux-gnu
mkdir -p build
TOUCH=$CARGO_TARGET_DIR/$HOST_TARGET/debug/examples/touch_seq
for t in vendor.tar rust/board/vendor.tar; do d=$(dirname "$t")/$(basename "$t" .tar); [ -d "$d" ] || tar -xf "$t" -C "$(dirname "$t")"; done
python3 -m venv --system-site-packages .venv
(cd rust/board && cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-why.log") || { tail -5 build/cargo-why.log; exit 1; }
echo "DIAG: built $(date -u +%FT%TZ) sha256=$(sha256sum $TOUCH | cut -c1-16)"
echo "DIAG-RECEIPT-BEGIN"
python3 - "$TOUCH" <<'PY'
import json, sys
sys.path.insert(0, "tools/differential")
import touch

driver = touch.TouchDriver(sys.argv[1])
try:
    rows = touch.check(driver, touch.generate("2026-12-31", 80, ["pin.enter", "numeric.account", "derivation.input"]))
finally:
    driver.stop()


def before(step, prior, pressed):
    """The two predicates as they were before attribution: the key the event named, whatever
    point the press resolved to, and the lengths read across any screen."""
    key, button = pressed[1], pressed[2]
    acks = touch._acks(step)
    legacy = (step.get("screen") or {}).get("screen")
    if key and key.isdigit() and legacy in touch.DIGIT_SCREENS and any(a.get("cmd") == "key" for a in acks):
        return "digit-routed-as-key"
    if key in touch.DELETE_KEYS or button in touch.DELETE_KEYS:
        lengths = sorted(a.get("len", 0) for a in (prior.get("widgets") or {}).get("areas") or [])
        after = sorted(a.get("len", 0) for a in (step.get("widgets") or {}).get("areas") or [])
        if len(lengths) == len(after) and any(y > x for x, y in zip(lengths, after)):
            return "delete-grows"
    return None


def lens(step):
    return [a.get("len", 0) for a in (step.get("widgets") or {}).get("areas") or []]


fired = []
for row in rows:
    trace = (row.get("port") or {}).get("trace") or []
    pressed, prior = None, trace[0]
    for step in trace:
        event, pointer = step.get("event") or {}, step.get("pointer") or {}
        if event.get("t") == "reset":
            pressed = None
        if pointer.get("phase") == "down":
            pressed = (step["step"], event.get("key"), event.get("button"))
        if pointer.get("tap") is True and pressed is not None:
            old = before(step, prior, pressed)
            if old:
                press = (trace[pressed[0]].get("event") or {})
                fired.append({"id": row["id"], "mode": row["mode"], "fired_before": old, "fires_now": old in row["invariants"],
                              "named": [pressed[1], pressed[2]], "at": press.get("at", "center"), "point": [press.get("x"), press.get("y")],
                              "lift_at": [event.get("x"), event.get("y")], "acks": ["%s:%s" % (a.get("cmd"), a.get("ok")) for a in touch._acks(step)],
                              "areas_before": lens(prior), "areas_after": lens(step),
                              "screen_before": (prior.get("screen") or {}).get("screen"), "screen_after": (step.get("screen") or {}).get("screen")})
        if pointer.get("phase") == "up":
            pressed = None
        prior = step

now = touch.tally(rows)["by_invariant"]
print("DIAG: control, the tier now: cases=%d fired=%s" % (len(rows), json.dumps(now, sort_keys=True)))
for item in fired:
    print("DIAG: fired before attribution, not now: %s" % json.dumps(item, sort_keys=True))
print(json.dumps({"format": "specte-diff-fuzz-diag-why/v1", "control_now": now, "cases": len(rows), "fired_before_attribution": fired}, sort_keys=True))
PY
echo "DIAG-RECEIPT-END"
