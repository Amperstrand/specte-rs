#!/usr/bin/env bash
# touch_oracle.sh — the HP job of the legacy side of `touch_seq`, inside the guest (cwd: the
# checkout ci-jobvm.sh unpacked). Egress denied for the whole run (allow.run.list). No gh, no
# agent, no import: the inputs are the checkout, the vendored crates beside it and the image's
# own oracle (/opt/legacy, built from the pin). Pattern: jobs/smoke.sh.
#
# What it proves, or honestly does not: that the MicroPython of tools/differential/touch_boot.py
# boots in the pinned oracle and answers `hello` (the simulator class of test_touch_oracle.py —
# SKIPPED, so NOT_RUN, where the oracle is missing); that the stdlib tests pass; and what
# `touch.py check --legacy-touch` says of generated cases over input.passphrase, numeric.account,
# derivation.input and mnemonic.recover — pin.enter and pin.setup.choose only when the pad's
# shuffled order was verified at boot (the oracle answers `unreachable` for them otherwise: a
# gap, never a guess). One receipt between TOUCH-ORACLE-RECEIPT-BEGIN/END.
#
# Nothing of the ORACLE is built: it is in the image at /opt/legacy/CURRENT. The port's own
# driver (the touch_seq example) is built offline as smoke.sh builds it — unless TOUCH_DRIVER
# names a binary already built. Port 8787 must be free (TOUCH_NETNS=1 prefixes the commands that
# need it with tools/netns-exec, where the guest allows a network namespace).
#
#   TOUCH_CASES=40        generated cases over the four modes (the directed ones are added by generate)
#   TOUCH_PIN_CASES=10    generated cases over pin.* once the pad verified
#   TOUCH_DRIVER=<bin>    use a driver built before, build nothing
#   TOUCH_NETNS=1         run the simulator commands inside tools/netns-exec
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target"
MODES=${TOUCH_MODES:-input.passphrase,numeric.account,derivation.input,mnemonic.recover}
PIN_MODES=pin.enter,pin.setup.choose
t0=$(date +%s)
mkdir -p build
say() { echo "TOUCH-ORACLE: $*"; }
# the vendored crates: tarballs beside the checkout, each unpacked beside its own lockfile
for t in vendor.tar rust/board/vendor.tar; do
  d=$(dirname "$t")/$(basename "$t" .tar)
  [ -d "$d" ] || { tar -xf "$t" -C "$(dirname "$t")" && say "unpacked $t ($(ls "$d" | wc -l) crates)"; }
done
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) mem_kib=$(awk '/MemTotal/{print $2}' /proc/meminfo) user=$(id -un)"
say "checkout $(pwd) head=$(git rev-parse HEAD 2>/dev/null || echo no-git) dirty=$(git status --porcelain 2>/dev/null | wc -l)"
# ---- the oracle: the image's, checked against its identity file
ORACLE=$(cat /opt/legacy/CURRENT 2>/dev/null || echo /no/oracle)
ID=/opt/legacy/ORACLE-IDENTITY.json
ORACLE_MATCH=none
if [ -f "$ID" ] && [ -x "$ORACLE/bin/micropython_unix" ]; then
  now=$(sha256sum "$ORACLE/bin/micropython_unix" | cut -c1-64)
  said=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["commit"], d["micropython_unix_sha256"], d.get("binary_says"), d.get("reached_by",""))' "$ID")
  ORACLE_MATCH=$([ "$now" = "$(echo "$said" | cut -d' ' -f2)" ] && echo MATCH || echo MISMATCH)
  say "oracle identity: $said"
  say "oracle binary now: $now $ORACLE_MATCH"
  export SPECTER_LEGACY_ROOT="$ORACLE"
else
  say "oracle MISSING: $ORACLE — the simulator class and every legacy comparison are NOT_RUN"
  unset SPECTER_LEGACY_ROOT || true
  ORACLE_MATCH=missing
fi
python3 -m venv --system-site-packages .venv || say "venv failed"
PY=.venv/bin/python
NETNS=""
[ "${TOUCH_NETNS:-0}" = 1 ] && [ -x tools/netns-exec ] && NETNS="tools/netns-exec"
say "python $($PY --version) netns='${NETNS:-none}'"
# ---- the port's driver: built offline unless given
TOUCH=${TOUCH_DRIVER:-build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq}
HOST_TARGET=x86_64-unknown-linux-gnu
DRIVER=NOT_RUN
if [ -n "${TOUCH_DRIVER:-}" ] && [ -x "$TOUCH" ]; then
  DRIVER=given
else
  tb0=$(date +%s)
  if (cd rust/board && cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq 2> "$OLDPWD/build/cargo-touch.log"); then
    DRIVER=built; say "touch_seq built in $(( $(date +%s) - tb0 )) s"
  else
    say "touch_seq build FAILED (offline)"; grep -E "^error|^Caused by|No such|failed to" build/cargo-touch.log | head -8 | sed 's/^/TOUCH-ORACLE-DETAIL: /'; DRIVER=failed
  fi
fi
[ "$DRIVER" != failed ] && say "driver sha256=$(sha256sum "$TOUCH" | cut -c1-64)"
# ---- the tests: stdlib alone, and the simulator class when the oracle is there (else skipped)
$PY tools/differential/test_touch_oracle.py -v > build/test_touch_oracle.log 2>&1; rc_tests=$?
say "test_touch_oracle rc=$rc_tests $(grep -E '^Ran [0-9]+ tests' build/test_touch_oracle.log); $(tail -1 build/test_touch_oracle.log)"
grep -E "^(FAIL|ERROR): " -A12 build/test_touch_oracle.log | grep -E "^(FAIL|ERROR): |Error|assert|File \"tools|skip" | head -40 | sed 's/^/TOUCH-ORACLE-DETAIL: /'
# ---- the cases and the comparison
rc_gen=NOT_RUN; rc_check=NOT_RUN; rc_gen_pin=NOT_RUN; PIN=NOT_RUN
if [ "$DRIVER" != failed ] && [ "$DRIVER" != NOT_RUN ]; then
  $PY tools/differential/touch.py generate --seed 2026-12-31 --cases "${TOUCH_CASES:-40}" --modes "$MODES" --out build/touch-oracle-cases.jsonl > build/touch-oracle-generate.log 2>&1; rc_gen=$?
  say "generate: rc=$rc_gen $(tr -d '\n' < build/touch-oracle-generate.log | cut -c1-200)"
  if [ -n "${SPECTER_LEGACY_ROOT:-}" ]; then
    # pin.* only if the pad's shuffled order verified at boot: the oracle says so itself
    PIN=$($PY - <<'PY' 2>&1 | tail -1
import json, os, sys
sys.path.insert(0, "tools/differential")
import touch_oracle as to
side = to.LegacyTouch()
side.start()
try:
    hello = side.hello or {"unreachable": side.gap}
    probe = to.probe(side, "pin.enter")
    ok = isinstance(probe, dict) and "unreachable" not in probe
    print(json.dumps({"verified": ok, "hello": hello.get("pin_pad"), "why": probe.get("unreachable") if not ok else None, "keys": len(probe.get("keys", [])) if ok else 0}))
finally:
    side.stop()
PY
)
    say "pin pad: $PIN"
    if echo "$PIN" | grep -q '"verified": true'; then
      $PY tools/differential/touch.py generate --seed 2026-12-31 --cases "${TOUCH_PIN_CASES:-10}" --modes "$PIN_MODES" --out build/touch-oracle-cases-pin.jsonl >> build/touch-oracle-generate.log 2>&1; rc_gen_pin=$?
      [ "$rc_gen_pin" = 0 ] && cat build/touch-oracle-cases-pin.jsonl >> build/touch-oracle-cases.jsonl
    fi
  fi
  if [ "$rc_gen" = 0 ]; then
    tc0=$(date +%s)
    $NETNS $PY tools/differential/touch.py check --driver "$TOUCH" --cases-file build/touch-oracle-cases.jsonl --legacy-touch \
        --sim-log build/touch-oracle-sim.log --out build/touch-oracle-rows.jsonl > build/touch-oracle-check.log 2>&1; rc_check=$?
    say "check --legacy-touch rc=$rc_check in $(( $(date +%s) - tc0 )) s: $(tr -d '\n' < build/touch-oracle-check.log | cut -c1-600)"
    # the end of a failed run's output: the exception, whole (a cut-off traceback names no cause)
    if [ "$rc_check" != 0 ]; then grep -vE "^\s*$" build/touch-oracle-check.log | tail -14 | cut -c1-300 | sed 's/^/TOUCH-ORACLE-DETAIL: check: /'; fi
    # what the simulator itself said on its own console (exceptions inside callbacks, trace_sim's
    # and touch_boot's own notes): nothing of the guest comes back, so it is said here
    [ -s build/touch-oracle-sim.log ] && grep -nE "Traceback|Error|error|\[trace\]|\[touch\]|Exception|Segmentation" build/touch-oracle-sim.log | head -30 | cut -c1-300 | sed 's/^/TOUCH-ORACLE-DETAIL: sim: /'
    # the first gaps the rows name, whole: a gap says why
    $PY - <<'PY2' 2>&1 | head -20 | sed 's/^/TOUCH-ORACLE-DETAIL: gap: /'
import json
seen = set()
for line in open("build/touch-oracle-rows.jsonl"):
    try:
        row = json.loads(line)
    except ValueError:
        continue
    legacy = row.get("legacy") if isinstance(row.get("legacy"), dict) else {}
    why = str(legacy.get("unreachable") or "")[:400]
    for step in legacy.get("trace") or []:
        if isinstance(step, dict) and step.get("unreachable"):
            why = why or str(step["unreachable"])[:400]
    if why and why not in seen:
        seen.add(why)
        print("%s: %s" % (row.get("mode"), why))
PY2
    # what the comparison found, said in the console (the receipt may fail: this may not):
    # every finding by mode and place, counted, then the first ones whole
    $PY - <<'PY3' 2>&1 | head -60 | cut -c1-700 | sed 's/^/TOUCH-ORACLE-DETAIL: finding: /'
import json
rows = [json.loads(l) for l in open("build/touch-oracle-rows.jsonl") if l.strip()]
places, by_mode = {}, {}
for row in rows:
    mode = row.get("mode")
    by_mode.setdefault(mode, {}).setdefault(row.get("verdict"), []).append(row["id"])
    if row.get("divergence"):
        d = row["divergence"]
        places.setdefault((mode, d.get("path")), []).append(row["id"])
for mode in sorted(by_mode):
    print("%s: %s" % (mode, json.dumps({v: len(ids) for v, ids in sorted(by_mode[mode].items())}, sort_keys=True)))
for (mode, path), ids in sorted(places.items(), key=lambda kv: (-len(kv[1]), kv[0][0], str(kv[0][1])))[:24]:
    first = next(r for r in rows if r["id"] == ids[0])
    d = first["divergence"]
    print("%d x %s %s (first %s, compared %s): port=%s legacy=%s" % (len(ids), mode, path, ids[0], first.get("compared_steps"), json.dumps(d.get("port"))[:120], json.dumps(d.get("legacy"))[:120]))
print("parity: %s" % json.dumps(sorted(i for m in by_mode for i in by_mode[m].get("parity", []))))
PY3
  fi
else
  say "check --legacy-touch NOT_RUN (no driver)"
fi
say "elapsed $(( $(date +%s) - t0 )) s; disk used by build/ $(du -sh build 2>/dev/null | cut -f1)"
echo "TOUCH-ORACLE-RECEIPT-BEGIN"
python3 - "$rc_tests" "$rc_gen" "$rc_gen_pin" "$rc_check" "$DRIVER" "$ORACLE_MATCH" "$PIN" "$t0" <<'PY'
import hashlib, json, os, re, subprocess, sys, time
rc_tests, rc_gen, rc_gen_pin, rc_check, driver, oracle_match, pin, t0 = sys.argv[1:9]
def sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None
def load_json(p):
    try:
        return json.load(open(p))
    except Exception:
        return None
def load_jsonl(p):
    try:
        return [json.loads(l) for l in open(p) if l.strip()]
    except Exception:
        return []
rows = load_jsonl("build/touch-oracle-rows.jsonl")
modes = sorted({r.get("mode") for r in rows})
invariants = {}
for r in rows:
    for name in r.get("invariants") or []:
        invariants[name] = invariants.get(name, 0) + 1
# what the test run said of itself: how many ran, how many failed, errored or were skipped
test_said = {"ran": None, "last": None, "failed": None, "errors": None, "skipped": None}
try:
    text = open("build/test_touch_oracle.log", errors="replace").read()
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    test_said["ran"] = next((l for l in lines if l.startswith("Ran ")), None)
    test_said["last"] = lines[-1][:200] if lines else None
    for key, pattern in (("ran", r"Ran (\d+) test"), ("failed", r"failures=(\d+)"), ("errors", r"errors=(\d+)"), ("skipped", r"skipped=(\d+)")):
        found = re.search(pattern, text)
        if found:
            test_said[key] = int(found.group(1))
    test_said["failed"] = test_said["failed"] or 0
    test_said["errors"] = test_said["errors"] or 0
    test_said["skipped"] = test_said["skipped"] or 0
except Exception as e:
    test_said["error"] = repr(e)
def tally(mode):
    mine = [r for r in rows if r.get("mode") == mode]
    verdicts = sorted({r.get("verdict") for r in mine})
    out = {"cases": len(mine), "by_verdict": {v: sum(1 for r in mine if r.get("verdict") == v) for v in verdicts},
           "compared_steps": sum(r.get("compared_steps", 0) for r in mine)}
    # a gap's reason, counted: what the simulator said, never only "a silence"
    reasons = {}
    for r in mine:
        legacy = r.get("legacy") or {}
        said = str(legacy.get("unreachable"))[:300] if legacy.get("unreachable") else None
        if said is None and r.get("verdict") == "oracle-gap":
            whats = sorted({str(w.get("what")) for w in r.get("world") or [] if isinstance(w, dict)})
            said = "; ".join(whats)[:300] or "no reason named"
        # a string key: a receipt is JSON with sorted keys, and None does not sort with str
        # (toracle-5's receipt died on it)
        said = said or "(not a gap)"
        reasons[said] = reasons.get(said, 0) + 1
    out["gap_reasons"] = reasons
    return out
divergences = [{"id": r["id"], "mode": r.get("mode"), **r["divergence"]} for r in rows if r.get("divergence")][:40]
world = {}
for r in rows:
    for w in r.get("world") or []:
        if isinstance(w, dict):
            hit = world.setdefault(w.get("what"), {"rows": 0, "first_step": w.get("step"), "port": w.get("port"), "legacy": w.get("legacy"), "legacy_on": w.get("legacy_on"), "why": w.get("why")})
            hit["rows"] += 1
gaps = sorted({str((r.get("legacy") or {}).get("unreachable"))[:160] for r in rows if isinstance(r.get("legacy"), dict) and (r["legacy"].get("unreachable") or any(isinstance(s, dict) and s.get("unreachable") for s in r["legacy"].get("trace") or []))})
try:
    pin = json.loads(pin) if pin.startswith("{") else {"verified": False, "why": pin}
except Exception:
    pin = {"verified": False, "why": pin}
receipt = {
    "format": "specte-diff-fuzz-receipt/v1", "job": os.getenv("TOUCH_JOB") or "touch-oracle", "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761, "specte_rs_issue": 442,
    "guest": {"host": subprocess.getoutput("hostname"), "user": subprocess.getoutput("id -un"), "nproc": os.cpu_count()},
    "oracle": {"identity": load_json("/opt/legacy/ORACLE-IDENTITY.json"), "binary_vs_identity": oracle_match},
    "port": {"head": subprocess.getoutput("git rev-parse HEAD 2>/dev/null"), "driver": driver,
             "driver_sha256": sha(os.getenv("TOUCH_DRIVER") or "build/cargo-target/x86_64-unknown-linux-gnu/debug/examples/touch_seq")},
    "tool": {name: sha("tools/differential/" + name) for name in ("touch_boot.py", "touch_oracle.py", "test_touch_oracle.py", "touch.py")},
    "tests": {"test_touch_oracle": rc_tests, "ran": test_said["ran"], "last_line": test_said["last"],
              "failed": test_said["failed"], "errors": test_said["errors"], "skipped": test_said["skipped"]},
    "touch": {"generate_rc": rc_gen, "generate_pin_rc": rc_gen_pin, "check_rc": rc_check,
              "tally": load_json("build/touch-oracle-check.log") if os.path.exists("build/touch-oracle-check.log") else None,
              "invariants": invariants, "pin_pad": pin, "by_mode": {m: tally(m) for m in modes},
              "divergences": divergences, "world_differences_named": world, "oracle_gaps": gaps,
              "clock": "not injectable in the legacy simulator: a clock event is observed and moves nothing"},
    "not_run": [step for step, ok in (("test_touch_oracle", rc_tests not in ("NOT_RUN",)), ("generate", rc_gen not in ("NOT_RUN",)),
                                       ("check --legacy-touch", rc_check not in ("NOT_RUN",))) if not ok],
    "artifacts": {name: {"sha256": sha("build/" + name), "bytes": os.path.getsize("build/" + name) if os.path.exists("build/" + name) else 0}
                  for name in ("touch-oracle-cases.jsonl", "touch-oracle-cases-pin.jsonl", "touch-oracle-rows.jsonl", "test_touch_oracle.log", "touch-oracle-sim.log")},
    "elapsed_s": int(time.time()) - int(t0),
    "egress": "denied for the whole run (allow.run.list)",
}
print(json.dumps(receipt, indent=1, sort_keys=True, default=str))
PY
echo "TOUCH-ORACLE-RECEIPT-END"
