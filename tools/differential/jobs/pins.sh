#!/usr/bin/env bash
# pins.sh — the job of the package "toolchain pins + mutation coverage" of SPECTER-DIFF-FUZZ
# (specte-rs#442; amperstrand-ops#761), inside the guest of the v2 image (cwd: the checkout
# ci-jobvm.sh unpacked). The pattern is smoke.sh: the vendored crates unpacked beside their
# lockfiles, one JSON receipt between markers, and no step aborts the job — each prints its rc
# and its `test result:` lines. The image's identity is printed first (/opt/pins/PINS.json, the
# nightly, cargo-mutants, cargo-fuzz). What is measured, in this order:
#   (a) the tests that kill the mutants of screen_entry.rs (23);
#   (b) the proptest of the crate;                         (d) cargo-mutants over a SLICE of
#   (b') the proptest through the public API (the driver);     screen_entry.rs, bounded;
#   (c) the two cargo-fuzz targets, from a COPY of the seed corpus, two minutes each (libFuzzer
#   needs a C++ compiler: without one the step says `skipped: no c++` and the job goes on).
# No step starts unless its estimate ends before PINS_DEADLINE: the launcher ends the job, and
# the receipt is written last. What leaves the VM is the console — the mutants step tees its
# verdicts and prints its progress to it, so a job that is killed still says what it judged.
#
# The environment names what a run measures (leg 3, so that a second slice is a 4-minute job):
#   PINS_SLICE   the `--examine-re` of the mutants step (default: the plan's rows #14–#24)
#   PINS_FILE    a path under rust/ the slice is bound to with `--file` — the regex alone also
#                matched four off-file mutants in pins-9 (recorded there as seen)
#   PINS_ONLY    `mutants`: (a), (b), (b') and (c) are skipped, the mutants step alone runs
#   PINS_JOB     the receipt's job name
set -uo pipefail
# RUSTUP_TOOLCHAIN names the toolchain the image has (1.100.1, the pin of the repository):
# without it rustup reads rust-toolchain.toml and asks static.rust-lang.org. The fuzz step
# drops it and names the nightly itself (`+nightly-2026-12-30`), as cargo-fuzz needs nightly.
export RUSTUP_TOOLCHAIN=1.100.1 PYTHONDONTWRITEBYTECODE=1 CARGO_TARGET_DIR="$PWD/build/cargo-target"
NIGHTLY=nightly-2026-12-30
SLICE=${PINS_SLICE:-'screen_entry\.rs:(119|123|148|149|155):'}
FILE=${PINS_FILE:-}
ONLY=${PINS_ONLY:-}
DEADLINE=${PINS_DEADLINE:-1260}
ROOT=$PWD
t0=$(date +%s)
export PINS_T0=$t0
mkdir -p build
declare -A RC ELAPSED
say() { echo "PINS: $*"; }
el() { echo $(( $(date +%s) - t0 )); }
can() { [ $(( $(date +%s) - t0 + $1 )) -lt "$DEADLINE" ]; }

# the vendored crates: each archive's top directory is `vendor/`, unpacked beside its own
# lockfile, never into another workspace's (the board's is not unpacked: nothing here builds
# the board)
for t in vendor.tar rust/fuzz-driver/fuzz/vendor.tar; do
  d=$(dirname "$t")/vendor
  [ -d "$d" ] || { tar -xf "$t" -C "$(dirname "$t")" && say "unpacked $t ($(ls "$d" | wc -l) crates)"; }
done
# the fuzz crate is its own workspace: the config cargo reads closest to it names its vendor
# (the same replacements; `vendor` relative to that file)
mkdir -p rust/fuzz-driver/fuzz/.cargo && cp .cargo/config.toml rust/fuzz-driver/fuzz/.cargo/config.toml

say "guest $(hostname) $(date -u +%FT%TZ) nproc=$(nproc) mem_kib=$(awk '/MemTotal/{print $2}' /proc/meminfo) user=$(id -un)"
say "checkout $ROOT head=$(git rev-parse HEAD 2>/dev/null || echo no-git) dirty=$(git status --porcelain 2>/dev/null | wc -l)"
say "image pins: $(head -c 600 /opt/pins/PINS.json 2>/dev/null | tr '\n' ' ')"
say "$(rustc +$NIGHTLY --version 2>&1 | head -1) | $(cargo mutants --version 2>&1 | head -1) | $(env -u RUSTUP_TOOLCHAIN cargo +$NIGHTLY fuzz --version 2>&1 | head -1)"
CXX=$(command -v c++ || command -v clang++ || command -v g++ || true)
say "c++ compiler: ${CXX:-none}${CXX:+ ($("$CXX" --version 2>&1 | head -1)}"

# NAME ESTIMATE-SECONDS COMMAND...: runs it, keeps its log, prints rc, time and test results
step() {
  local name=$1 est=$2; shift 2
  if ! can "$est"; then RC[$name]=SKIPPED_TIME; ELAPSED[$name]=0; say "$name skipped: time (elapsed $(el) s)"; return 0; fi
  local s=$(date +%s)
  "$@" > "build/pins-$name.log" 2>&1; RC[$name]=$?
  ELAPSED[$name]=$(( $(date +%s) - s ))
  say "$name rc=${RC[$name]} in ${ELAPSED[$name]} s: $(grep -E '^test result:' "build/pins-$name.log" | tr '\n' ' ' | sed 's/  */ /g' | cut -c1-600)"
  grep -nE '^error(\[E[0-9]+\])?:|^error: |panicked at|FAILED|^FAILURES|minimal failing|unhandled|unexpected argument|unrecognized|unknown field' -A8 "build/pins-$name.log" | head -72 | sed 's/^/PINS-DETAIL: /'
  return 0
}

if [ "$ONLY" = mutants ]; then
  say "PINS_ONLY=mutants: the tests, the proptests and the fuzz targets are not run in this job (slice: $SLICE${FILE:+, file: $FILE})"
else
# ---- (a) the tests that kill the mutants; (b) the proptest of the crate
step mutants_tests 420 bash -c 'cd rust && cargo test -p specte-model --offline --locked --lib tests::screen_entry_mutants'
step props_model 180 bash -c 'cd rust && cargo test -p specte-model --offline --locked --lib tests::screen_entry_props'
fi

# ---- (d) cargo-mutants over a SLICE of screen_entry.rs, bounded by the job itself (25 min).
# Two ways, the second only if the first fails fast: in copies, five at a time, with `--lib`
# among the CARGO args (a copy cannot build the integration tests of `specte-model`, which
# include files of docs/: the baseline of cargo-mutants builds every test target unless the
# cargo args say otherwise — pins-3, pins-8); else in place, serial, which fits now that the
# slice is small (pins-6: in place, the whole file is 2566 mutants under cargo-mutants' own
# grammar and `--file` filters nothing). The slice is the plan's rows #14–#24 (text_row_buffer
# and the head of key_taken: the rows most plausibly among the 17 the stories left alive),
# taken by `--examine-re` on the line numbers of the mutant names. The list is printed first:
# it is the record of what is in scope. Progress goes to the console every 60 s, so a job that
# is killed still says what it judged. 27.1.0 has no `list` subcommand: the flag is `--list`.
HOMECFG=$HOME/.cargo/config.toml
mkdir -p "$HOME/.cargo"
KEPT=0
if [ -f "$HOMECFG" ]; then cp -a "$HOMECFG" "$HOMECFG.pins-orig"; KEPT=1; fi
# the copies carry neither the root config nor docs/: their vendor is named by an absolute path
sed "s|^directory = \"vendor\"$|directory = \"$ROOT/vendor\"|" .cargo/config.toml > "$HOMECFG"
printf '\n# pins job (the copy in the guest only): the unit tests alone judge this run\nadditional_cargo_test_args = ["--lib"]\n' >> rust/.cargo/mutants.toml
cp rust/.cargo/mutants.toml "$ROOT/build/mutants.toml.committed-plus-judge"
LOG="$ROOT/build/pins-mutants_run.log"
VERDICT='^[[:space:]]*(caught|missed|timeout|unviable)\b'
judged() { grep -cE "$VERDICT" "$LOG" 2>/dev/null || echo 0; }
# a run that ended prints "N mutants tested": that is the record of a complete run, whatever
# its exit code (cargo-mutants does not exit 0 when a mutant was missed: pins-9's in-place
# run finished in 240 s with rc 2 and its receipt called it incomplete)
finished() { grep -qE '^[0-9]+ mutants tested' "$LOG" 2>/dev/null; }
BOUND=(); [ -n "$FILE" ] && BOUND=(--file "$FILE")
WAY=none
if can 1100; then
  (cd rust && cargo mutants --list --test-package specte-model "${BOUND[@]}" --examine-re "$SLICE" 2>&1 | tee "$ROOT/build/mutants-list.txt" | cut -c1-230 | head -60 | sed 's/^/PINS-LIST: /')
  say "mutants list rc=${PIPESTATUS[0]} lines=$(wc -l < "$ROOT/build/mutants-list.txt")"
  # one run at a time under the job's own timeout: the job, not the launcher, ends it
  for attempt in copy inplace; do
    : > "$LOG"
    if [ "$attempt" = copy ]; then
      # the baseline of a copy builds the unit tests alone: --lib is a cargo arg here, not a test arg
      # --lib among the CARGO args, and the test args EMPTY: in both, cargo says "cannot be used
      # multiple times" and the run fails fast (pins-9, pins-10, pins-11: rc 4 in 60 s)
      sed -i 's/^additional_cargo_args = .*/additional_cargo_args = ["--offline", "--locked", "--lib"]/' rust/.cargo/mutants.toml
      sed -i 's/^additional_cargo_test_args = .*/additional_cargo_test_args = []/' rust/.cargo/mutants.toml
      # a copy builds from a cold target directory: five at once on six cores did not finish the
      # baseline in 180 s (pins-12: rc 1 at 180 s, no outcomes.json) — three, and 900 s each
      run_mutants() { (cd rust && timeout 1500 cargo mutants --jobs 3 --test-package specte-model "${BOUND[@]}" --timeout 900 --examine-re "$SLICE" --output "$ROOT/build/mutants" 2>&1 | tee "$LOG"); }
    else
      cp "$ROOT/build/mutants.toml.committed-plus-judge" rust/.cargo/mutants.toml
      run_mutants() { (cd rust && timeout 1500 cargo mutants --in-place --test-package specte-model "${BOUND[@]}" --timeout 180 --examine-re "$SLICE" --output "$ROOT/build/mutants-inplace" 2>&1 | tee "$LOG"); }
    fi
    say "mutants_$attempt: $(tail -1 rust/.cargo/mutants.toml) | cargo args: $(grep '^additional_cargo_args' rust/.cargo/mutants.toml)"
    s=$(date +%s)
    run_mutants & MP=$!
    while kill -0 $MP 2>/dev/null; do
      sleep 60
      say "mutants_$attempt progress: $(judged) judged since $(( $(date +%s) - s )) s; last: $(grep -E "$VERDICT" "$LOG" 2>/dev/null | tail -1 | cut -c1-220)"
    done
    wait $MP; RC[mutants_$attempt]=$?
    ELAPSED[mutants_$attempt]=$(( $(date +%s) - s ))
    say "mutants_$attempt rc=${RC[mutants_$attempt]} in ${ELAPSED[mutants_$attempt]} s; $(judged) verdict lines"
    grep -E "Found [0-9]+ mutants|mutants tested|Unmutated baseline|^error|error:|^FAILED" "$LOG" | head -12 | cut -c1-400 | sed 's/^/PINS-MUTANTS: /'
    grep -E "$VERDICT" "$LOG" | cut -c1-260 | sed 's/^/PINS-VERDICT: /' | head -60
    if ! finished; then
      say "mutants_$attempt did not finish (rc ${RC[mutants_$attempt]} in ${ELAPSED[mutants_$attempt]} s): the next way"; continue
    fi
    WAY=$attempt
    say "the way that ran: $attempt (finished: $(finished && echo yes || echo NO))"
    break
  done
  cp -a "$LOG" "$ROOT/build/pins-mutants_run-last.log" 2>/dev/null
  # what the way that ran wrote, said: the files of its output directory and the shape of
  # outcomes.json (the receipt reads it as a list; pins-10/11 found none to read)
  for d in mutants mutants-inplace; do
    [ -d "build/$d" ] && say "output build/$d: $(ls build/$d | tr '\n' ' ' | cut -c1-300) | outcomes.json: $(head -c 400 build/$d/outcomes.json 2>/dev/null | tr '\n' ' ' | sed 's/  */ /g')"
  done
  # the per-mutant lists, from the directory the way that ran wrote (in place writes
  # mutants-inplace/, which pins-9 did not read: its 13 caught mutants left no name)
  for d in mutants mutants-inplace; do
    for f in missed caught unviable timeout; do
      [ -f "build/$d/$f.txt" ] && say "mutants $d/$f ($(wc -l < "build/$d/$f.txt")): $(tr '\n' ';' < "build/$d/$f.txt" | cut -c1-2400)"
    done
  done
  echo "$WAY" > build/pins-way.txt
else RC[mutants_copy]=SKIPPED_TIME; ELAPSED[mutants_copy]=0; say "mutants skipped: time (elapsed $(el) s)"; fi
rm -f "$HOMECFG"; [ "$KEPT" = 1 ] && mv "$HOMECFG.pins-orig" "$HOMECFG"; say "the config written for the copies is gone ($HOMECFG kept: $KEPT)"

if [ "$ONLY" = mutants ]; then
  say "PINS_ONLY=mutants: the proptest through the driver and the fuzz targets are not run in this job"
else
# ---- (b') the proptest through the public API (the driver: builds the wallet's tree too)
step props_driver 600 bash -c 'cd rust && cargo test -p specte-fuzz-driver --offline --locked --test screen_entry_props'

# ---- (c) the two fuzz targets, from a copy of the seed corpus (the run adds units to it)
if [ -n "$CXX" ]; then
  for target in screen_entry pin_pad; do
    rm -rf "build/corpus-$target"; cp -a "rust/fuzz-driver/fuzz/corpus/$target" "build/corpus-$target"
    step "fuzz_$target" 420 bash -c "cd rust/fuzz-driver/fuzz && env -u RUSTUP_TOOLCHAIN cargo +$NIGHTLY fuzz run $target -- -max_total_time=120 -runs=200000 $ROOT/build/corpus-$target"
    say "fuzz_$target: $(grep -E '^Done |deadly signal|panicked at|ERROR: ' "build/pins-fuzz_$target.log" | tr '\n' ' ' | cut -c1-700)"
  done
else
  say "fuzz skipped: no c++"; RC[fuzz]=SKIPPED_NO_CXX; ELAPSED[fuzz]=0
fi
fi

say "elapsed $(( $(date +%s) - t0 )) s; disk used by build/ $(du -sh build 2>/dev/null | cut -f1)"
for k in "${!RC[@]}"; do echo "$k=${RC[$k]} ${ELAPSED[$k]}"; done > build/pins-rc.txt
echo "PINS-RECEIPT-BEGIN"
python3 - <<'PY'
import json, os, re, subprocess

def load(p):
    try:
        return json.load(open(p))
    except Exception as e:
        return {"error": repr(e)}

def lines(p, prefix):
    try:
        return [l.strip() for l in open(p) if l.startswith(prefix)]
    except Exception:
        return []

def results(name):
    out = []
    for l in lines(f"build/pins-{name}.log", "test result:"):
        m = re.search(r"(\d+) passed; (\d+) failed", l)
        if m:
            out.append({"passed": int(m.group(1)), "failed": int(m.group(2))})
    return out

def failed_tests(name):
    try:
        text = open(f"build/pins-{name}.log", errors="replace").read()
    except Exception:
        return None
    m = re.search(r"^failures:\n(.*?)\n\ntest result", text, re.S | re.M)
    return [l.strip() for l in m.group(1).splitlines() if l.strip() and not l.startswith("-")][:12] if m else []

def fuzz(name):
    p = f"build/pins-{name}.log"
    if not os.path.exists(p):
        return None
    text = open(p, errors="replace").read()
    done = re.findall(r"Done (\d+) runs in (\d+) second", text)
    broke = re.search(r"panicked at [^\n]*\n([^\n]*)", text)
    return {"runs": int(done[-1][0]) if done else None, "seconds": int(done[-1][1]) if done else None,
            "crash": ("deadly signal" in text) or ("panicked at" in text),
            "broke": (broke.group(1)[:900] if broke else None),
            "corpus_files": len(os.listdir(f"build/corpus-{name[5:]}")) if os.path.isdir(f"build/corpus-{name[5:]}") else None}

rc = {}
for line in open("build/pins-rc.txt"):
    k, v = line.rstrip("\n").split("=", 1)
    r, s = v.rsplit(" ", 1)
    rc[k] = {"rc": r, "seconds": int(s)}

VERDICT = re.compile(r"^\s*(caught|missed|timeout|unviable)\b\s+(.*?)(?:\s+in\s+\d+s\b)?\s*$", re.I)

def log_of(name):
    try:
        return open(f"build/{name}", errors="replace").read()
    except Exception:
        return ""

# what the run listed, and what it judged: from outcomes.json where the run wrote it, else
# from the verdict lines of its console (a run the timeout ended writes no outcomes.json)
listed = [l.strip() for l in lines("build/mutants-list.txt", "") if re.search(r"screen_entry\.rs:\d+:", l)]
by = {}
raw = load("build/mutants/outcomes.json")
if not isinstance(raw, list):
    raw = load("build/mutants-inplace/outcomes.json")
if isinstance(raw, list):
    for o in raw:
        if not isinstance(o, dict) or not isinstance(o.get("mutant"), dict):
            continue
        m = o["mutant"]
        scenario = (o.get("scenario") or {}).get("name")
        key = m.get("name") or "{}:{}".format(m.get("file"), m.get("line"))
        if key in by and scenario == "build":
            continue
        out = o.get("outcome")
        kind = out if isinstance(out, str) else (list(out.keys())[0] if isinstance(out, dict) and out else "unknown")
        by[key] = {"mutant": key, "line": m.get("line"), "replacement": o.get("replacement"), "outcome": str(kind).lower(),
                   "caught_by": o.get("caught_by") if isinstance(o.get("caught_by"), dict) else None}
if not by:
    text = log_of("pins-mutants_run-last.log") or log_of("pins-mutants_run.log")
    for l in text.splitlines():
        m = VERDICT.search(l)
        if m:
            name = m.group(2).strip()
            line = re.search(r"screen_entry\.rs:(\d+):", name)
            by[name] = {"mutant": name, "line": int(line.group(1)) if line else None, "replacement": None,
                        "outcome": m.group(1).lower(), "caught_by": None}
mutants = sorted(by.values(), key=lambda x: (x["line"] or 0, x["mutant"]))
totals = {}
for m in mutants:
    totals[m["outcome"]] = totals.get(m["outcome"], 0) + 1
lists = {}
for d in ("mutants", "mutants-inplace"):
    for n in ("missed", "caught", "unviable", "timeout"):
        if os.path.exists(f"build/{d}/{n}.txt"):
            lists[n] = open(f"build/{d}/{n}.txt", errors="replace").read().splitlines()
run_keys = [k for k in rc if k.startswith("mutants_")]
# the way that ran is the job's own record (build/pins-way.txt), not a zero exit code:
# cargo-mutants exits non-zero when a mutant is missed, which is a result, not a failure
try:
    way = open("build/pins-way.txt").read().strip() or None
except Exception:
    way = None
complete = (way in ("copy", "inplace")) and len(mutants) >= len(listed)
receipt = {
    "format": "specte-diff-fuzz-receipt/v1", "job": os.environ.get("PINS_JOB", "pins"), "lane": "SPECTER-DIFF-FUZZ", "ops_issue": 761,
    "guest": {"host": subprocess.getoutput("hostname"), "user": subprocess.getoutput("id -un"), "nproc": os.cpu_count()},
    "port": {"head": subprocess.getoutput("git rev-parse HEAD 2>/dev/null"), "dirty": subprocess.getoutput("git status --porcelain 2>/dev/null | wc -l")},
    "image": load("/opt/pins/PINS.json"),
    "steps": rc,
    "tests": {n: {"results": results(n), "failed": failed_tests(n)} for n in ("mutants_tests", "props_model", "props_driver") if os.path.exists(f"build/pins-{n}.log")},
    "mutants": {"scope": os.environ.get("PINS_SCOPE", "a slice of screen_entry.rs by a regex on the mutants' line numbers (119, 123, 148, 149, 155): kill-plan rows #14-#24"),
                "examine_re": os.environ.get("PINS_SLICE", "screen_entry\\.rs:(119|123|148|149|155):"), "file": os.environ.get("PINS_FILE") or None,
                "only": os.environ.get("PINS_ONLY") or None,
                "judge": "cargo test -p specte-model --lib (the unit tests of the crate), in copies five at a time or in place",
                "complete": complete, "way": way, "judged": len(mutants), "listed": len(listed), "listed_names": listed[:60],
                "totals": totals, "missed": lists.get("missed"), "caught": lists.get("caught"), "unviable": lists.get("unviable"), "timeout": lists.get("timeout"),
                "outcomes": mutants},
    "fuzz": {n: fuzz(n) for n in ("fuzz_screen_entry", "fuzz_pin_pad") if os.path.exists(f"build/pins-{n}.log")},
    "elapsed_s": int(subprocess.getoutput("date +%s")) - int(os.environ.get("PINS_T0", "0")) if os.environ.get("PINS_T0") else None,
}
print(json.dumps(receipt, indent=1, sort_keys=True))
PY
echo "PINS-RECEIPT-END"
