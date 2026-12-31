#!/usr/bin/env bash
# frontends.sh — the HP job of the both-frontend touch tier of SPECTER-DIFF-FUZZ (leg 3: specte-rs#442
# c8249448863, amperstrand-ops#761), inside the guest (cwd: the checkout ci-jobvm.sh unpacked). Egress
# denied for the whole run (allow.run.list). No gh, no agent, no import: the inputs are the checkout
# and the vendored crates beside it. Pattern: jobs/smoke.sh, jobs/touch_oracle.sh.
#
# What it proves, or honestly does not:
#  - the touch executor (rust/board/device/examples/touch_seq.rs) builds twice offline — the Specter
#    frontend alone, and with the SeedSigner frontend (`--features specte-device/seedsigner`, into a
#    second target dir: cargo overwrites a build's example binary, so one dir cannot hold both) — and
#    each binary's `hello` says which frontends it has (`frontends`) and their displays;
#  - the example's own tests pass in both builds (its SeedSigner tests run under the feature alone);
#  - the Specter profile's tier is the CONTROL: touch.py generate/check, seed 2026-12-31, the Specter
#    build, as smoke.sh runs it — today's behaviour, the arm the frontend field left as it was;
#  - the SeedSigner profile's tier (`touch.py --profile seedsigner`, the second build): a probe of every
#    mode (its way of real taps must reach the class it expects, or the run says so and stops), then
#    generate / check / shrink / machine — PORT-ONLY: no legacy oracle exists for that frontend, so
#    every unbroken case is oracle-gap (NOT_RUN, never parity), and the invariants whose premise is a
#    PIN or digit screen of the Specter spec are said by name as not judged;
#  - the refusals: `--legacy-touch` under the seedsigner profile; the Specter build asked for the
#    seedsigner profile (touch.py refuses); a case naming `frontend: seedsigner` given to the Specter
#    build (the executor's own driver-gap, never a panic).
# One receipt between FRONTENDS-RECEIPT-BEGIN/END. Budget: under 15 minutes with two cold builds.
#
#   FRONTENDS_CASES=40         generated cases of the control (generate adds its directed cases)
#   FRONTENDS_SS_CASES=60      generated cases of the seedsigner profile
#   FRONTENDS_SS_EXAMPLES=40   hypothesis examples of the seedsigner machine run (skipped without hypothesis)
#   FRONTENDS_DRIVER=<bin> FRONTENDS_DRIVER_SS=<bin>   binaries built before: build nothing
set -uo pipefail
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1
t0=$(date +%s)
mkdir -p build
say() { echo "FRONTENDS: $*"; }
# the vendored crates: tarballs beside the checkout, each unpacked beside its own lockfile
for t in vendor.tar rust/board/vendor.tar; do
  d=$(dirname "$t")/$(basename "$t" .tar)
  [ -d "$d" ] || { tar -xf "$t" -C "$(dirname "$t")" && say "unpacked $t ($(ls "$d" | wc -l) crates)"; }
done
say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) mem_kib=$(awk '/MemTotal/{print $2}' /proc/meminfo) user=$(id -un)"
say "checkout $(pwd) head=$(git rev-parse HEAD 2>/dev/null || echo no-git) dirty=$(git status --porcelain 2>/dev/null | wc -l)"
python3 -m venv --system-site-packages .venv || say "venv failed"
PY=.venv/bin/python
say "python $($PY --version) hypothesis=$($PY -c 'import hypothesis; print(hypothesis.__version__)' 2>/dev/null || echo none) (Debian packages of the image; nothing installed)"
ROOT=$PWD
HOST_TARGET=x86_64-unknown-linux-gnu
CONTROL_TARGET="$ROOT/build/cargo-target"
SS_TARGET="$ROOT/build/cargo-target-ss"
TOUCH=${FRONTENDS_DRIVER:-$CONTROL_TARGET/$HOST_TARGET/debug/examples/touch_seq}
TOUCH_SS=${FRONTENDS_DRIVER_SS:-$SS_TARGET/$HOST_TARGET/debug/examples/touch_seq}

# ---- the two builds of the executor: offline, each into its own target dir
build() { # <name> <target dir> [cargo args…]
  local name=$1 target=$2 b0; shift 2
  b0=$(date +%s)
  if (cd rust/board && CARGO_TARGET_DIR="$target" cargo build --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq "$@" 2> "$ROOT/build/frontends-cargo-$name.log"); then
    say "$name touch_seq built in $(( $(date +%s) - b0 )) s sha256=$(sha256sum "$target/$HOST_TARGET/debug/examples/touch_seq" | cut -c1-64)"
    return 0
  fi
  say "$name touch_seq build FAILED (offline)"; grep -E "^error|^Caused by|No such|failed to" "$ROOT/build/frontends-cargo-$name.log" | head -12 | sed 's/^/FRONTENDS-DETAIL: /'
  return 1
}
if [ -n "${FRONTENDS_DRIVER:-}" ] && [ -x "$TOUCH" ] && [ -x "$TOUCH_SS" ]; then
  CONTROL=given; SS=given; say "drivers given: $TOUCH $TOUCH_SS"
else
  CONTROL=failed; SS=failed
  build control "$CONTROL_TARGET" && CONTROL=built
  build seedsigner "$SS_TARGET" --features specte-device/seedsigner && SS=built
fi
[ "$CONTROL" != failed ] && say "driver (specter build) sha256=$(sha256sum "$TOUCH" | cut -c1-64)"
[ "$SS" != failed ] && say "driver (seedsigner build) sha256=$(sha256sum "$TOUCH_SS" | cut -c1-64)"

# ---- hello of each build, and the executor's own refusals (a case for a frontend the build lacks)
HELLO_CONTROL=NOT_RUN; HELLO_SS=NOT_RUN; GAP_SPECTER_BUILD=NOT_RUN
if [ "$CONTROL" != failed ]; then HELLO_CONTROL=$(printf '{"id":0,"cmd":"hello"}\n' | "$TOUCH" 2>/dev/null | head -1 | cut -c1-300); fi
if [ "$SS" != failed ]; then HELLO_SS=$(printf '{"id":0,"cmd":"hello"}\n' | "$TOUCH_SS" 2>/dev/null | head -1 | cut -c1-300); fi
say "hello (specter build): $HELLO_CONTROL"
say "hello (seedsigner build): $HELLO_SS"
if [ "$CONTROL" != failed ]; then
  GAP=$(printf '%s\n' '{"id":"gap-1","cmd":"touch_seq","v":1,"boot":{"frontend":"seedsigner","state":"home","wallet":"vector","clock_ns":0},"events":[]}' | "$TOUCH" 2>/dev/null | head -1)
  GAP_SPECTER_BUILD=$(printf '%s' "$GAP" | $PY -c 'import json,sys; a=json.loads(sys.stdin.readline())["answer"]; u=a.get("unreachable") or ""; print("gap-said" if u.startswith("driver-gap: frontend \"seedsigner\"") and "feature `seedsigner`" in u else ("NOT_SAID: "+json.dumps(a)[:200]))' 2>/dev/null || echo NOT_SAID)
  say "the specter build asked for frontend seedsigner: $GAP_SPECTER_BUILD"
fi

# ---- the example's own tests: the Specter build (its no-feature gap test) and the seedsigner build
rc_tests_control=NOT_RUN; rc_tests_ss=NOT_RUN
if [ "$CONTROL" != failed ]; then
  (cd rust/board && CARGO_TARGET_DIR="$CONTROL_TARGET" cargo test --locked --offline -q --target $HOST_TARGET -p specte-device --example touch_seq > "$ROOT/build/frontends-tests-control.log" 2>&1); rc_tests_control=$?
  say "example tests (specter build) rc=$rc_tests_control $(grep -E '^test result' build/frontends-tests-control.log | head -1)"
fi
if [ "$SS" != failed ]; then
  (cd rust/board && CARGO_TARGET_DIR="$SS_TARGET" cargo test --locked --offline -q --target $HOST_TARGET -p specte-device --features specte-device/seedsigner --example touch_seq > "$ROOT/build/frontends-tests-ss.log" 2>&1); rc_tests_ss=$?
  say "example tests (seedsigner build) rc=$rc_tests_ss $(grep -E '^test result' build/frontends-tests-ss.log | head -1)"
  grep -E "^test .* FAILED|panicked at|^  left:|^ right:|^---- " build/frontends-tests-ss.log | head -24 | cut -c1-300 | sed 's/^/FRONTENDS-DETAIL: /'
fi

# ---- the control: the Specter profile's tier on the Specter build, as smoke.sh runs it
CONTROL_MODES=${FRONTENDS_CONTROL_MODES:-pin.enter,input.passphrase,numeric.account,mnemonic.recover}
rc_control=NOT_RUN
if [ "$CONTROL" != failed ]; then
  $PY tools/differential/touch.py generate --driver "$TOUCH" --seed 2026-12-31 --cases "${FRONTENDS_CASES:-40}" --modes "$CONTROL_MODES" --out build/frontends-control-cases.jsonl > build/frontends-control-generate.log 2>&1; rc_control=$?
  if [ "$rc_control" = 0 ]; then
    $PY tools/differential/touch.py check --driver "$TOUCH" --cases-file build/frontends-control-cases.jsonl --out build/frontends-control-rows.jsonl > build/frontends-control-check.log 2>&1; rc_control=$?
    say "control (specter-diy) generate+check rc=$rc_control: $(tr -d '\n' < build/frontends-control-check.log | cut -c1-500)"
  else
    say "control generate FAILED rc=$rc_control: $(tr -d '\n' < build/frontends-control-generate.log | cut -c1-400)"
  fi
fi

# ---- the SeedSigner profile's tier: port-only, on the seedsigner build
SS_MODES=${FRONTENDS_SS_MODES:-home,power.options,seed.load,seed.mnemonic.entry,seed.mnemonic.entry.24,tools,settings}
rc_ss_gen=NOT_RUN; rc_ss_check=NOT_RUN; rc_ss_shrink=NOT_RUN; rc_ss_machine=NOT_RUN
REFUSAL_LEGACY=NOT_RUN; REFUSAL_WRONG_BUILD=NOT_RUN
if [ "$SS" != failed ]; then
  for m in $(echo "$SS_MODES" | tr ',' ' '); do
    $PY tools/differential/touch.py probe --driver "$TOUCH_SS" --profile seedsigner --mode "$m" > "build/frontends-ss-probe-$m.json" 2>&1
    say "seedsigner probe $m: $(tr -d '\n' < "build/frontends-ss-probe-$m.json" | cut -c1-420)"
  done
  $PY tools/differential/touch.py generate --driver "$TOUCH_SS" --profile seedsigner --seed 2026-12-31 --cases "${FRONTENDS_SS_CASES:-60}" --modes "$SS_MODES" --out build/frontends-ss-cases.jsonl > build/frontends-ss-generate.log 2>&1; rc_ss_gen=$?
  say "seedsigner generate rc=$rc_ss_gen: $(tr -d '\n' < build/frontends-ss-generate.log | cut -c1-400)"
  if [ "$rc_ss_gen" = 0 ]; then
    $PY tools/differential/touch.py check --driver "$TOUCH_SS" --profile seedsigner --cases-file build/frontends-ss-cases.jsonl --out build/frontends-ss-rows.jsonl > build/frontends-ss-check.log 2>&1; rc_ss_check=$?
    say "seedsigner check rc=$rc_ss_check: $(tr -d '\n' < build/frontends-ss-check.log | cut -c1-700)"
    # the refusals: --legacy-touch under the seedsigner profile (one sentence, non-zero), and the
    # Specter build asked for the seedsigner profile (its hello has no such frontend)
    $PY tools/differential/touch.py check --driver "$TOUCH_SS" --profile seedsigner --cases-file build/frontends-ss-cases.jsonl --legacy-touch > build/frontends-ss-refusal.log 2>&1; rc_ref=$?
    REFUSAL_LEGACY=$([ "$rc_ref" != 0 ] && grep -q "no legacy oracle exists for the SeedSigner frontend" build/frontends-ss-refusal.log && echo refused || echo NOT_REFUSED)
    say "check --legacy-touch --profile seedsigner: $REFUSAL_LEGACY (rc=$rc_ref) $(tr -d '\n' < build/frontends-ss-refusal.log | cut -c1-200)"
    if [ "$CONTROL" != failed ]; then
      $PY tools/differential/touch.py probe --driver "$TOUCH" --profile seedsigner --mode home > build/frontends-ss-wrongbuild.log 2>&1; rc_wrong=$?
      REFUSAL_WRONG_BUILD=$([ "$rc_wrong" != 0 ] && grep -q "was not built with the seedsigner frontend" build/frontends-ss-wrongbuild.log && echo refused || echo NOT_REFUSED)
      say "the specter build under --profile seedsigner: $REFUSAL_WRONG_BUILD (rc=$rc_wrong) $(tr -d '\n' < build/frontends-ss-wrongbuild.log | cut -c1-200)"
    fi
    # the first case that broke an invariant, shrunk: the demonstration that a finding minimizes
    FIRST=$($PY - <<'PY'
import json
for line in open("build/frontends-ss-rows.jsonl"):
    row = json.loads(line)
    if row.get("invariants"):
        print(json.dumps({"id": row["id"], "mode": row["mode"], "profile": row.get("profile"), "boot": row["case"].get("boot"), "events": row["case"]["events"]}, separators=(",", ":")))
        break
PY
)
    if [ -n "$FIRST" ]; then
      KEEP=$($PY -c 'import json,sys; r=[json.loads(l) for l in open("build/frontends-ss-rows.jsonl")]; print(next(x["invariants"][0] for x in r if x.get("invariants")))')
      $PY tools/differential/touch.py shrink --driver "$TOUCH_SS" --profile seedsigner --case "$FIRST" --keep "$KEEP" > build/frontends-ss-shrink.json 2>&1; rc_ss_shrink=$?
      say "seedsigner shrink ($KEEP) rc=$rc_ss_shrink: $(tr -d '\n' < build/frontends-ss-shrink.json | cut -c1-400)"
    else
      say "seedsigner shrink: no case broke an invariant in this run (NOT_RUN)"
    fi
    # Hypothesis drives the mnemonic keyboard (the screen with keys); without the package it is NOT_RUN
    $PY tools/differential/touch.py machine --driver "$TOUCH_SS" --profile seedsigner --mode "${FRONTENDS_SS_MACHINE_MODE:-seed.mnemonic.entry}" --max-examples "${FRONTENDS_SS_EXAMPLES:-40}" --steps 10 --seed 1 > build/frontends-ss-machine.json 2>&1; rc_ss_machine=$?
    say "seedsigner machine (${FRONTENDS_SS_MACHINE_MODE:-seed.mnemonic.entry}) rc=$rc_ss_machine: $(tr -d '\n' < build/frontends-ss-machine.json | cut -c1-300) $(grep -E 'Error|hypothesis' build/frontends-ss-machine.json | tail -1 | cut -c1-240)"
  fi
fi
say "elapsed $(( $(date +%s) - t0 )) s; disk used by build/ $(du -sh build 2>/dev/null | cut -f1)"
echo "FRONTENDS-RECEIPT-BEGIN"
python3 - "$rc_tests_control" "$rc_tests_ss" "$rc_control" "$rc_ss_gen" "$rc_ss_check" "$rc_ss_shrink" "$rc_ss_machine" \
  "$REFUSAL_LEGACY" "$REFUSAL_WRONG_BUILD" "$GAP_SPECTER_BUILD" "$CONTROL" "$SS" "$TOUCH" "$TOUCH_SS" "$t0" <<'PY'
import hashlib, json, os, re, subprocess, sys, time
rc_tests_control, rc_tests_ss, rc_control, rc_ss_gen, rc_ss_check, rc_ss_shrink, rc_ss_machine, refusal_legacy, refusal_wrong, gap_specter, control, ss, touch, touch_ss, t0 = sys.argv[1:15]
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
def hello(binary):
    try:
        line = subprocess.run([binary], input='{"id":0,"cmd":"hello"}\n', capture_output=True, text=True, timeout=30).stdout.splitlines()[0]
        answer = json.loads(line)["answer"]
        return {k: answer.get(k) for k in ("commands", "frontends", "display", "wallet", "seam")}
    except Exception as e:
        return {"unreachable": repr(e)}
def tests_said(name):
    out = {"rc": {"control": rc_tests_control, "seedsigner": rc_tests_ss}[name], "ran": None, "result": None, "failed_tests": []}
    try:
        text = open("build/frontends-tests-%s.log" % name, errors="replace").read()
        ran = re.search(r"running (\d+) tests?", text)
        res = re.search(r"test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored", text)
        out["ran"] = int(ran.group(1)) if ran else None
        if res:
            out["result"] = {"ok": res.group(1) == "ok", "passed": int(res.group(2)), "failed": int(res.group(3)), "ignored": int(res.group(4))}
        out["failed_tests"] = re.findall(r"^test (\S+) \.\.\. FAILED", text, re.M)[:12]
        if not res:
            out["tail"] = [l[:200] for l in text.splitlines() if l.strip()][-4:]
    except Exception as e:
        out["error"] = repr(e)
    return out
def tally(path):
    rows = load_jsonl(path)
    by_verdict, by_invariant, by_mode, verdicts_by_mode = {}, {}, {}, {}
    taps = rows_with_tap = 0
    for r in rows:
        v = "known" if r.get("known") else r.get("verdict")
        by_verdict[v] = by_verdict.get(v, 0) + 1
        verdicts_by_mode.setdefault(str(r.get("mode")), {}).setdefault(v, []).append(r["id"])
        for n in r.get("invariants") or []:
            by_invariant[n] = by_invariant.get(n, 0) + 1
        t = sum(1 for s in (r.get("port") or {}).get("trace") or [] if isinstance(s, dict) and isinstance(s.get("pointer"), dict) and s["pointer"].get("tap") is True)
        taps += t
        rows_with_tap += 1 if t else 0
    return {"cases": len(rows), "by_verdict": by_verdict, "by_invariant": by_invariant, "taps": taps, "rows_with_tap": rows_with_tap,
            "by_mode": {m: {v: len(ids) for v, ids in sorted(d.items())} for m, d in sorted(verdicts_by_mode.items())},
            "not_judged": sorted({n for r in rows for n in r.get("not_judged") or []}),
            "profiles": sorted({str(r.get("profile")) for r in rows})}
def check_log(path):
    # the check's own summary (tally + invariants judged / not judged), when it printed one
    try:
        return json.load(open(path))
    except Exception:
        return None
probes = {}
for name in sorted(os.listdir("build")) if os.path.isdir("build") else []:
    if name.startswith("frontends-ss-probe-") and name.endswith(".json"):
        mode = name[len("frontends-ss-probe-"):-len(".json")]
        said = load_json("build/" + name)
        if isinstance(said, dict) and "unreachable" in said:
            probes[mode] = {"reached": None, "unreachable": str(said.get("unreachable"))[:300]}
        elif isinstance(said, dict):
            probes[mode] = {"reached": said.get("reached"), "keys": len(said.get("keys") or []), "buttons": len(said.get("buttons") or []),
                            "areas": len(said.get("areas") or []), "way": len(said.get("way") or [])}
        else:
            probes[mode] = {"reached": None, "unreachable": "no probe output"}
def shrink_said():
    said = load_json("build/frontends-ss-shrink.json")
    if not isinstance(said, dict):
        return None if os.path.exists("build/frontends-ss-shrink.json") is False else {"unreachable": "no shrink output"}
    return {k: said.get(k) for k in ("shrunk", "tried", "invariants", "verdict", "profile")} | {"events": len(said.get("events") or [])}
receipt = {
    "format": "specte-diff-fuzz-receipt/v1", "job": os.getenv("FRONTENDS_JOB") or "frontends", "lane": "SPECTER-DIFF-FUZZ", "leg": 3,
    "ops_issue": 761, "specte_rs_issue": 442,
    "guest": {"host": subprocess.getoutput("hostname"), "user": subprocess.getoutput("id -un"), "nproc": os.cpu_count()},
    "port": {"head": subprocess.getoutput("git rev-parse HEAD 2>/dev/null")},
    "builds": {
        "specter": {"how": control, "sha256": sha(touch) if control != "failed" else None, "hello": hello(touch) if control != "failed" else "NOT_RUN"},
        "seedsigner": {"how": ss, "feature": "specte-device/seedsigner", "target_dir": "build/cargo-target-ss", "sha256": sha(touch_ss) if ss != "failed" else None,
                       "hello": hello(touch_ss) if ss != "failed" else "NOT_RUN"},
    },
    "tool": {name: sha(name) for name in ("tools/differential/touch.py", "tools/differential/jobs/frontends.sh", "rust/board/device/examples/touch_seq.rs")},
    "tests": {"example_specter_build": tests_said("control"), "example_seedsigner_build": tests_said("seedsigner")},
    "control_specter_diy": {"rc": rc_control, "seed": "2026-12-31", "legacy_touch": "not asked (the port alone, as smoke.sh)",
                            "tally": tally("build/frontends-control-rows.jsonl") if os.path.exists("build/frontends-control-rows.jsonl") else None,
                            "check_said": check_log("build/frontends-control-check.log")},
    "seedsigner": {"rc": {"generate": rc_ss_gen, "check": rc_ss_check, "shrink": rc_ss_shrink, "machine": rc_ss_machine},
                   "port_only": "no legacy oracle exists for the SeedSigner frontend: every unbroken case is oracle-gap (NOT_RUN, never parity)",
                   "probes": probes,
                   "tally": tally("build/frontends-ss-rows.jsonl") if os.path.exists("build/frontends-ss-rows.jsonl") else None,
                   "check_said": check_log("build/frontends-ss-check.log"),
                   "machine": ({k: (load_json("build/frontends-ss-machine.json") or {}).get(k) for k in ("mode", "profile", "max_examples", "steps", "invariant_checks", "broke", "invariants")}
                               if os.path.exists("build/frontends-ss-machine.json") else "NOT_RUN"),
                   "shrink": shrink_said()},
    "refusals": {"check_legacy_touch_under_seedsigner": refusal_legacy, "specter_build_under_seedsigner_profile": refusal_wrong,
                 "executor_gap_for_a_frontend_the_build_lacks": gap_specter},
    "not_run": [step for step, ok in (("example tests (specter build)", rc_tests_control not in ("NOT_RUN",)), ("example tests (seedsigner build)", rc_tests_ss not in ("NOT_RUN",)),
                                      ("control generate+check", rc_control not in ("NOT_RUN",)), ("seedsigner generate", rc_ss_gen not in ("NOT_RUN",)),
                                      ("seedsigner check", rc_ss_check not in ("NOT_RUN",)), ("seedsigner shrink", rc_ss_shrink not in ("NOT_RUN",)),
                                      ("seedsigner machine", rc_ss_machine not in ("NOT_RUN",)),
                                      ("refusal --legacy-touch", refusal_legacy not in ("NOT_RUN",)), ("refusal wrong build", refusal_wrong not in ("NOT_RUN",)))
                 if not ok],
    "artifacts": {name: {"sha256": sha("build/" + name), "bytes": os.path.getsize("build/" + name) if os.path.exists("build/" + name) else 0}
                  for name in ("frontends-control-cases.jsonl", "frontends-control-rows.jsonl", "frontends-ss-cases.jsonl", "frontends-ss-rows.jsonl",
                               "frontends-ss-shrink.json", "frontends-ss-machine.json", "frontends-ss-refusal.log", "frontends-ss-wrongbuild.log",
                               "frontends-tests-control.log", "frontends-tests-ss.log")},
    "elapsed_s": int(time.time()) - int(t0),
    "egress": "denied for the whole run (allow.run.list); both builds --locked --offline; nothing installed",
}
print(json.dumps(receipt, indent=1, sort_keys=True, default=str))
PY
echo "FRONTENDS-RECEIPT-END"
