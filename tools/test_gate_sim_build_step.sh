#!/usr/bin/env bash
# The step of tools/gate.sh that builds specte-sim (the first lines of "Robot: target=rust_sim"),
# read from that file and run against a cargo that is not there: does a build that fails fail the
# gate, and does a build that passes let the run go on? (#166)
#
#   tools/test_gate_sim_build_step.sh
#
# The fake cargo prints what cargo printed, ends as cargo ended; the fake robot keeps what it
# was asked and which SPECTER_RUST_SIM it saw. The functions and the constants of the gate are
# taken from before its first step, and the lines of the step from that step, so this checks
# the step as it stands and not a copy of it. Bash and the coreutils are all it needs.
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
build_src=$(step_of "Robot: target=rust_sim")
[[ -n $prologue && -n $build_src ]] || { echo "test_gate_sim_build_step: the functions or the step are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work/.venv/bin" "$tmp/work/tools" "$tmp/work/build" "$tmp/work/rust" "$tmp/work/target/debug"
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$tmp/work/tools/netns-exec"   # without the namespace
built="$tmp/work/target/debug/specte-sim"
printf '#!/bin/sh\necho the file the build made\n' > "$built"
chmod +x "$built"
nonexec="$tmp/work/target/debug/specte-sim-nonexec"
printf '#!/bin/sh\necho not executable\n' > "$nonexec"
chmod -x "$nonexec"
cat > "$tmp/work/.venv/bin/robot" <<'EOF'
#!/usr/bin/env bash
# the run the step is given: what it was asked, what it saw, what Robot printed, how Robot ended
printf '%s\n' "$@" > "${FAKE_ROBOT_ARGS:-/dev/null}"
if [[ -n ${FAKE_ROBOT_SAW:-} ]]; then env | grep -E '^SPECTER_' | sort > "$FAKE_ROBOT_SAW"; fi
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
artifact() {
  printf '%s\n' \
    '{"reason":"compiler-artifact","package_id":"specte-sim","target":{"kind":["custom-build"],"name":"build-script-build"},"executable":null,"fresh":true}' \
    '{"reason":"compiler-artifact","package_id":"specte-sim","target":{"kind":["bin"],"name":"specte-sim"},"executable":"'"$1"'","fresh":true}' \
    '{"reason":"build-finished","success":true}'
}

# run_step : the status of the gate after the step alone ran
run_step() {
  (
    cd "$tmp/work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all expect_tests=72
    export SPECTER_RUST_SIM="/stale/earlier/specte-sim"
    export FAKE_ROBOT_OUT="$tmp/good.out" FAKE_ROBOT_ARGS="$tmp/asked" FAKE_ROBOT_SAW="$tmp/saw"
    export FAKE_CARGO_OUT="$cout" FAKE_CARGO_EXIT="$cexit"
    rm -f "$tmp/asked" "$tmp/saw"
    printf '== an earlier step\n' > "$LOG"
    eval "$prologue"
    eval "$build_src" > /dev/null
    exit "$rc"
  )
}

cases=0; bad=0
check() {  # check NAME CARGO-OUTPUT CARGO-EXIT STATUS-WANTED (0 = the gate passes) ROBOT(yes|no) [THE GATE'S LOG SAYS]...
  local name="$1" cout="$2" cexit="$3" wanted="$4" asked="$5" said problems=()
  cases=$((cases + 1))
  if run_step; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
  fi
  if [[ ( -e $tmp/asked && $asked == no ) || ( ! -e $tmp/asked && $asked == yes ) ]]; then
    problems+=("robot $([[ -e $tmp/asked ]] && echo 'is asked to run' || echo 'is not asked to run'), it must $([[ $asked == yes ]] && echo be || echo 'not be')")
  fi
  if [[ -n ${SAW:-} ]]; then
    grep -qxF -- "$SAW" "$tmp/saw" 2>/dev/null || problems+=("robot was not given: $SAW")
    SAW=
  fi
  for said in "${@:6}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
SAW="SPECTER_RUST_SIM=$built" check "the build passes and robot runs the built binary (not a stale env binary)" "$(artifact "$built")" 0 0 yes
check "the build prints an error line" 'error: could not compile `specte-sim` (bin) due to 1 previous error' 101 1 no "error: could not compile" "GATE FAILED: cargo build specte-sim (exit status 101)"
check "a build that dies with exit 137 without a line that begins with error" "" 137 1 no "GATE FAILED: cargo build specte-sim (exit status 137)"
check "a build where cargo is missing (exit 127)" "bash: cargo: command not found" 127 1 no "command not found" "GATE FAILED: cargo build specte-sim (exit status 127)"
check "the build exits 0 but prints an error line" 'error: could not compile `specte-sim` (bin)' 0 1 no "error: could not compile" "GATE FAILED: cargo build specte-sim"
check "the build exits 0 without naming a specte-sim executable" "" 0 1 no "GATE FAILED: cargo build specte-sim (no executable named"
check "the build exits 0 naming a missing binary" "$(artifact "$tmp/work/target/debug/missing-sim")" 0 1 no "GATE FAILED: cargo build specte-sim (executable missing or not runnable"
check "the build exits 0 naming a non-executable binary" "$(artifact "$nonexec")" 0 1 no "GATE FAILED: cargo build specte-sim (executable missing or not runnable"
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
