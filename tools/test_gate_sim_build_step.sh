#!/usr/bin/env bash
# The step of tools/gate.sh that builds specte-sim ("specte-sim is built and identified"), read
# from that file with the Robot step that follows it and run against a cargo that is not there:
# is the exit status of the build read, does a binary of an earlier build stay untouched when
# the build dies, and is the file a run starts the one the build made? (#166)
#
#   tools/test_gate_sim_build_step.sh
#
# The fake cargo prints what cargo printed and ends as cargo ended; the fake robot keeps what
# it was asked, what it saw in the environment, and what the log of the gate held when it
# started. The functions and the constants of the gate are taken from before its first step,
# and the lines of the two steps from those steps, so this checks them as they stand and not a
# copy of them. Bash and the coreutils are all it needs.
#
# The second half of the cases is what the gate passed on before 2026-12-10:
# docs/research/experiments/2026-12-10-gate-false-greens.md. GATE names another gate to read,
# and against the gate of main those cases say that it passes.
set -uo pipefail
cd "$(dirname "$0")/.."

gate=${GATE:-tools/gate.sh}   # the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
note=docs/research/experiments/2026-12-10-gate-false-greens.md   # what the gate did before, case by case
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
build_src=$(step_of "specte-sim is built and identified")
run_src=$(step_of "Robot: target=rust_sim")
if [[ -z $build_src ]]; then   # before the change, the build is the first lines of the Robot step of rust_sim
  build_src=$run_src; run_src=""
fi
[[ -n $prologue && -n $build_src ]] || { echo "test_gate_sim_build_step: the functions or the steps are not in $gate"; exit 2; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work/.venv/bin" "$tmp/work/tools" "$tmp/work/build" "$tmp/work/rust" "$tmp/work/target/debug"
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$tmp/work/tools/netns-exec"   # without the namespace
printf '#!/bin/sh\necho the file the build made\n' > "$tmp/work/target/debug/specte-sim"; chmod +x "$tmp/work/target/debug/specte-sim"
cat > "$tmp/work/.venv/bin/robot" <<'EOF'
#!/usr/bin/env bash
# the run the step is given: what it was asked, what it saw, what Robot printed, how Robot ended
printf '%s\n' "$@" > "${FAKE_ROBOT_ARGS:-/dev/null}"
if [[ -n ${FAKE_ROBOT_SAW:-} ]]; then env | grep -E '^SPECTER_' | sort > "$FAKE_ROBOT_SAW"; fi
if [[ -n ${FAKE_ROBOT_LOG:-} ]]; then cp "$LOG" "$FAKE_ROBOT_LOG"; fi
cat "${FAKE_ROBOT_OUT:-/dev/null}"
exit "${FAKE_ROBOT_EXIT:-0}"
EOF
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
# a build that prints what it was told and ends as it was told
printf '%s\n' "$FAKE_CARGO_OUT"
exit "${FAKE_CARGO_EXIT:-0}"
EOF
chmod +x "$tmp/work/.venv/bin/robot" "$tmp/bin/cargo" "$tmp/work/tools/netns-exec"
printf '%s\n' '6 tests, 6 passed, 0 failed' '72 tests, 72 passed, 0 failed' > "$tmp/good.out"
built="$tmp/work/target/debug/specte-sim"                      # the file the build made
digest=$(sha256sum "$built" | cut -d' ' -f1)
# What cargo says when it builds specte-sim (the shape of what cargo 1.100 printed for a package
# with a build script): the script it builds first, with no executable; then the simulator, with one.
artifact() {
  printf '%s\n' '{"reason":"compiler-artifact","package_id":"path+file:///x/rust/sim#specte-sim@0.1.0","manifest_path":"/x/rust/sim/Cargo.toml","target":{"kind":["custom-build"],"crate_types":["bin"],"name":"build-script-build","src_path":"/x/rust/sim/build.rs","edition":"2021"},"executable":null,"fresh":true}' \
    '{"reason":"build-script-executed","package_id":"path+file:///x/rust/sim#specte-sim@0.1.0","out_dir":"/x/target/debug/build/specte-sim/d921/out"}'
  printf '%s\n' '{"reason":"compiler-artifact","package_id":"path+file:///x/rust/sim#specte-sim@0.1.0","manifest_path":"/x/rust/sim/Cargo.toml","target":{"kind":["bin"],"crate_types":["bin"],"name":"specte-sim","src_path":"/x/rust/sim/src/main.rs","edition":"2021"},"profile":{},"features":[],"filenames":["'"$1"'"],"executable":"'"$1"'","fresh":true}' \
    '{"reason":"build-finished","success":true}'
}

# run_step : the status of the gate after the build step, and the Robot step after it, ran.
run_step() {
  (
    cd "$tmp/work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all
    export FAKE_ROBOT_OUT="$tmp/good.out" FAKE_ROBOT_ARGS="$tmp/asked" FAKE_ROBOT_SAW="$tmp/saw" FAKE_ROBOT_LOG="$tmp/seen.log"
    export FAKE_CARGO_OUT="$cout" FAKE_CARGO_EXIT="$cexit"
    rm -f "$tmp/asked" "$tmp/saw" "$tmp/seen.log"
    printf '== an earlier step\n' > "$LOG"
    eval "$prologue"
    expect_tests=72 legacy=1   # what the dry run of the suites read; the legacy simulator was identified
    eval "$build_src" > /dev/null
    [[ -z $run_src ]] || eval "$run_src" > /dev/null
    exit "$rc"
  )
}

cases=0; bad=0
# check NAME CARGO-OUTPUT CARGO-EXIT STATUS-WANTED (0 = the gate passes) ROBOT(yes|no) [THE GATE'S LOG SAYS]...
# Before the call, a case may set: OTHER (the environment names another simulator), SAW (a
# line of the environment robot is given), BEFORE (a line the log of the gate held when robot
# started).
check() {
  local name="$1" cout="$2" cexit="$3" wanted="$4" asked="$5" said problems=()
  cases=$((cases + 1))
  if [[ -n ${OTHER:-} ]]; then export SPECTER_RUST_SIM=/elsewhere/specte-sim; OTHER=; else unset SPECTER_RUST_SIM; fi
  if run_step; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false $([[ $wanted -eq 0 ]] && echo FAIL || echo PASS): see $note)")
  fi
  if [[ ( -e $tmp/asked && $asked == no ) || ( ! -e $tmp/asked && $asked == yes ) ]]; then
    problems+=("robot $([[ -e $tmp/asked ]] && echo 'is asked to run' || echo 'is not asked to run'), it must $([[ $asked == yes ]] && echo be || echo 'not be')")
  fi
  for said in "${@:6}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  if [[ -n ${SAW:-} ]]; then
    grep -qxF -- "$SAW" "$tmp/saw" 2> /dev/null || problems+=("robot is not given: $SAW")
  fi
  if [[ -n ${BEFORE:-} ]]; then
    grep -qF -- "$BEFORE" "$tmp/seen.log" 2> /dev/null || problems+=("before robot started, the log of the gate did not say: $BEFORE")
  fi
  SAW= BEFORE=
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), robot $([[ -e $tmp/asked ]] && echo runs || echo 'does not run')"
  fi
}
BEFORE="$digest" check "the build passes" "$(artifact "$built")" 0 0 yes "$built" "$digest"
check "the build prints an error line" 'error: could not compile `specte-sim` (bin) due to 1 previous error' 101 1 no \
  "error: could not compile" "GATE FAILED: cargo build specte-sim (exit status 101)"

# what the gate passed on before 2026-12-10
check "the build is killed and prints nothing" "" 137 1 no "GATE FAILED: cargo build specte-sim (exit status 137)"
check "the build is killed after a warning" 'warning: unused variable: `x`' 137 1 no "warning: unused variable" "GATE FAILED: cargo build specte-sim"
check "the build passes and names no file" "" 0 1 no "GATE FAILED: cargo build specte-sim"
check "the build names a file that is not there" "$(artifact /elsewhere/specte-sim)" 0 1 no "GATE FAILED"
OTHER=1 SAW="SPECTER_RUST_SIM=$built" check "the environment names another simulator: robot starts the file the build made" "$(artifact "$built")" 0 0 yes
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
