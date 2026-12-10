#!/usr/bin/env bash
# The Robot steps of tools/gate.sh ("Robot: target=spec", "... = rust_sim", "... = legacy_sim"),
# read from that file and run against a robot that is not there: does every run that must fail
# fail the gate, and does a run where every test passed pass it? (#166)
#
#   tools/test_gate_robot_step.sh
#
# The fake robot prints what Robot printed, ends as Robot ended and sleeps when told; it keeps
# what it was asked and what it found. The functions and the constants of the gate are taken
# from before its first step, and the lines of each step from that step, so this checks the
# steps as they stand and not a copy of them. Bash and the coreutils are all it needs.
#
# The second half of the cases is what the gate passed on before 2026-12-10:
# docs/research/experiments/2026-12-10-gate-false-greens.md. GATE names another gate to read,
# and against the gate of main those cases say that it passes.
set -uo pipefail
cd "$(dirname "$0")/.."

gate=${GATE:-tools/gate.sh}   # the gate under test: that of the checkout, or the one GATE names
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
[[ -n $prologue && -n $(step_of "Robot: target=spec") ]] || { echo "test_gate_robot_step: the functions or the Robot steps are not in $gate"; exit 2; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work/.venv/bin" "$tmp/work/tools" "$tmp/work/build" "$tmp/work/rust"
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$tmp/work/tools/netns-exec"   # without the namespace
printf '#!/bin/sh\necho stand-in for the file a build step names\n' > "$tmp/specte-sim"; chmod +x "$tmp/specte-sim"
cat > "$tmp/work/.venv/bin/robot" <<'EOF'
#!/usr/bin/env bash
# the run a step is given: what it was asked, what it found, what Robot printed, how Robot ended
printf '%s\n' "$@" > "${FAKE_ROBOT_ARGS:-/dev/null}"
prev=""
for a in "$@"; do
  if [[ $prev == --outputdir && -n ${FAKE_ROBOT_FOUND:-} ]]; then
    if [[ -e $a ]]; then echo there; else echo gone; fi > "$FAKE_ROBOT_FOUND"
  fi
  prev=$a
done
cat "${FAKE_ROBOT_OUT:-/dev/null}"
if [[ -n ${FAKE_ROBOT_HANG:-} ]]; then exec sleep 30; fi
exit "${FAKE_ROBOT_EXIT:-0}"
EOF
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
cat "${FAKE_CARGO_OUT:-/dev/null}"
exit "${FAKE_CARGO_EXIT:-0}"
EOF
cat > "$tmp/bin/timeout" <<'EOF'
#!/usr/bin/env bash
# timeout as the step asks for it, in the time of a test: every limit is FAKE_TIMEOUT seconds
exec /usr/bin/timeout "${FAKE_TIMEOUT:-$1}" "${@:2}"
EOF
chmod +x "$tmp/work/.venv/bin/robot" "$tmp/bin/cargo" "$tmp/bin/timeout" "$tmp/work/tools/netns-exec"

# What Robot printed in the run of 2026-12-10T15:01 (its build/gate.log): one summary per suite
# (6 + 24 + 38 + 4), then the summary of the run.
SUITES=$(printf '%s\n' '6 tests, 6 passed, 0 failed' '24 tests, 24 passed, 0 failed' \
  '38 tests, 38 passed, 0 failed' '4 tests, 4 passed, 0 failed')
GOOD_RUN=$(printf '%s\n72 tests, 72 passed, 0 failed\n' "$SUITES")
FAIL_RUN=$(printf '%s\n' 'onboarding.recover :: First boot: recover the test mnemonic, host s... | FAIL |' \
  'Error: the host did not answer' '72 tests, 71 passed, 1 failed')
CRASH_RUN='OSError: [Errno 28] No space left on device'
SKIP_RUN=$(printf '%s\n' 'crawl.019 :: Recorded: Open SD card file                 | SKIP |' \
  "Test skipped using 'robot:skip' tag." '72 tests, 71 passed, 0 failed, 1 skipped')
ZERO_RUN='0 tests, 0 passed, 0 failed'
ONE_SUITE_RUN=$'6 tests, 6 passed, 0 failed\n6 tests, 6 passed, 0 failed'
TWO_SUITES_RUN=$'6 tests, 6 passed, 0 failed\n24 tests, 24 passed, 0 failed'
ONE_TEST_RUN='1 test, 1 passed, 0 failed'

# run_step OUTPUT-FILE EXIT : the status of the gate after that Robot step alone ran on that
# run. The step is given what the gate has there: the count the dry run of the suites gave
# (EXPECT), a file a build step named (sim), and that the legacy simulator was identified
# (legacy). With HANG set, robot sleeps and the timeout of the step ends it.
run_step() {
  (
    cd "$tmp/work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all
    export FAKE_ROBOT_OUT="$1" FAKE_ROBOT_EXIT="$2" FAKE_ROBOT_ARGS="$tmp/asked"
    export FAKE_ROBOT_FOUND="$tmp/found" FAKE_CARGO_EXIT="${FAKE_CARGO_EXIT:-0}"
    export FAKE_ROBOT_HANG="${HANG:-}" FAKE_TIMEOUT="${HANG:-}"
    rm -f "$tmp/asked" "$tmp/found"
    printf '== an earlier step\n' > "$LOG"
    eval "$prologue"
    expect_tests=$EXPECT   # what the dry run of the suites read
    sim="$tmp/specte-sim" legacy=1   # as the build step and the identity step leave them
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}
file() { printf '%s\n' "$2" > "$tmp/$1.out"; echo "$tmp/$1.out"; }

cases=0; bad=0
check() {  # check TARGET NAME OUTPUT-FILE EXIT STATUS-WANTED (0 = the gate passes) [THE GATE'S LOG SAYS]...
  local target="$1" name="$2" out="$3" status="$4" wanted="$5" said hang problems=()
  cases=$((cases + 1))
  hang=${HANG:-}; HANG=
  step_src=$(step_of "Robot: target=$target")
  if [[ -z $step_src ]]; then
    bad=$((bad + 1)); echo "FAIL $target, $name: $gate has no step \"Robot: target=$target\""; return
  fi
  if run_step "$out" "$status"; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
  fi
  for said in "${@:6}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $target, $name: ${problems[*]}"
  else
    echo "ok   $target, $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
EXPECT=72   # what the dry run of the suites read: 72 tests
for target in spec rust_sim legacy_sim; do
  check "$target" "every test passed" "$(file good "$GOOD_RUN")" 0 0 "72 tests, 72 passed, 0 failed"
  check "$target" "a test failed" "$(file fail "$FAIL_RUN")" 0 1 "72 tests, 71 passed, 1 failed" "GATE FAILED: robot $target"
  check "$target" "robot crashed before a summary" "$(file crash "$CRASH_RUN")" 70 1 "no summary"
  check "$target" "a test was skipped, and the run ended" "$(file skip "$SKIP_RUN")" 0 1 "72 tests, 71 passed, 0 failed, 1 skipped" "GATE FAILED: robot $target"

  # stale output files: what the run before left in the output directory is gone when robot starts
  out=$(grep -A1 -- '--outputdir' "$tmp/asked" | tail -1)
  cases=$((cases + 1))
  if [[ -z $out ]]; then
    bad=$((bad + 1)); echo "FAIL $target, the output directory: robot was not asked for one"
  else
    mkdir -p "$tmp/work/$out"; echo '<robot/>' > "$tmp/work/$out/output.xml"
    if run_step "$tmp/good.out" 0 && [[ $(cat "$tmp/found") == gone ]]; then
      echo "ok   $target, the output directory of an earlier run is gone when robot starts: the gate passes"
    else
      bad=$((bad + 1)); echo "FAIL $target, the output directory of an earlier run is still there when robot starts"
    fi
    rm -rf "$tmp/work/$out"
  fi

  # what the gate passed on before 2026-12-10
  check "$target" "robot ran nothing" "$(file zero "$ZERO_RUN")" 0 1 "GATE FAILED: robot $target"
  check "$target" "one suite of the four ran, where the suites hold 72" "$(file one "$ONE_SUITE_RUN")" 0 1 "GATE FAILED: robot $target"
  check "$target" "robot ended with status 1 after a summary where every test passed" "$(file good "$GOOD_RUN")" 1 1 "GATE FAILED: robot $target"
  HANG=1 check "$target" "the timeout of the step ended robot after two suites" "$(file two "$TWO_SUITES_RUN")" 0 1 "GATE FAILED: robot $target"
  check "$target" "a test was skipped: the log names the test" "$(file skip "$SKIP_RUN")" 0 1 "| SKIP |"
done
EXPECT=''   # the dry run of the suites gave no count
check spec "the dry run gave no count: a run where every test passed" "$(file good "$GOOD_RUN")" 0 1 "GATE FAILED: robot spec"
EXPECT=1    # the suites hold one test
check spec "one test in the suites, and it passed" "$(file one_test "$ONE_TEST_RUN")" 0 0
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
