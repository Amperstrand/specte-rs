#!/usr/bin/env bash
# Full gate chain for one unit of work. Exit code 0 only if every gate passes.
# The supervisor of the unattended phase calls this; agents never run it themselves.
#
#   tools/gate.sh            all gates
#   tools/gate.sh quick      no legacy simulator (compile check, spec model, Rust model, rust_sim)
#   tools/gate.sh legacy     legacy simulator only
#
# Every Robot target is judged by its LAST summary line ("N tests, N passed, N
# failed"): a run of several suites prints one summary per suite, and an earlier
# version of this script accepted the first one, which hid a failing suite.
# The Rust suites are judged by the exit status of cargo and by the lines of the
# output of that one run, kept in build/gate-cargo-test.log: every test target runs,
# and the log of the whole gate is not searched. An earlier version looked for
# "test result: ok. 1 passed" anywhere in the log, which another suite prints while
# the story replay fails (#90).
# spec/legacy-map.json is generated from the port map and the spec, and the gate
# asks whether it is current: it was stale on main after a landing that added a
# story, and nothing asked (#110). tools/test_gate_legacy_map_step.sh tries the step.
# Since 2026-12-10 (#166) no step passes on less than the answer of that step itself:
#   - a Robot target passes when Robot ends with status 0 and its LAST summary line is the
#     count the dry run of the suites read: as many tests, as many passed, none failed, none
#     skipped. Before, "0 tests, 0 passed, 0 failed" passed a target, and so did a run that
#     its timeout ended after a first suite;
#   - the build of specte-sim is judged by its exit status; the file it made, named in the log
#     with its digest, is the one the suites start;
#   - validate_spec is judged by its own output and its exit status, not by a line looked for
#     in the log of the whole gate;
#   - the legacy simulator is asked, before a suite runs on it, which file it is and which
#     commit of the firmware its frozen application names (tools/sim_identity.py);
#   - a mode that is not all, quick or legacy fails: it ran nothing and passed.
# tools/test_gate_*.sh try every step on stand-ins, and the whole script; the cases and what
# the gate did before are in docs/research/experiments/2026-12-10-gate-false-greens.md.
# build/gate.log is read by tools/status.py.
set -uo pipefail
cd "$(dirname "$0")/.."
mode="${1:-all}"
rc=0
mkdir -p build
LOG="$PWD/build/gate.log"
echo "gate run mode=$mode at=$(date -Is)" > "$LOG"

step() { printf '\n== %s\n' "$1"; printf '\n== %s\n' "$1" >> "$LOG"; }
fail() { echo "GATE FAILED: $1" | tee -a "$LOG"; rc=1; }

# A summary line of Robot as four numbers: "72 tests, 72 passed, 0 failed", ", 1 skipped"
# after it when a test was skipped, and "1 test" when there is one.
SUMMARY='^([0-9]+) tests?, ([0-9]+) passed, ([0-9]+) failed(, ([0-9]+) skipped)?$'
# Skips a target may have. A skipped test proved nothing, so none may; each is named in the log.
SKIP_MAX=0
# expect_tests: the count the dry run of the suites read. sim: the file the build of specte-sim
# made. legacy: set when the legacy simulator said what it is.
expect_tests='' sim='' legacy=''

# last_summary OUTPUT : the last summary line of what Robot printed, or nothing
last_summary() { printf '%s\n' "$1" | grep -E "$SUMMARY" | tail -1; }

# read_summary LINE : the four numbers of a summary line, in TESTS PASSED FAILED SKIPPED
read_summary() {
  TESTS='' PASSED='' FAILED='' SKIPPED=''
  [[ $1 =~ $SUMMARY ]] || return 1
  TESTS=${BASH_REMATCH[1]} PASSED=${BASH_REMATCH[2]} FAILED=${BASH_REMATCH[3]} SKIPPED=${BASH_REMATCH[5]:-0}
}

# every_test_passed [EXPECTED] : whether the summary line read says that every test passed: at
# least one test, none failed, at most SKIP_MAX skipped, and with EXPECTED exactly that many tests
every_test_passed() {
  [[ $TESTS -ge 1 && $FAILED -eq 0 && $SKIPPED -le $SKIP_MAX && $PASSED -eq $((TESTS - SKIPPED)) ]] &&
    [[ -z ${1:-} || $TESTS -eq $1 ]]
}

# identity_of FILE : what makes a file the one a run used
identity_of() { printf '%s bytes, sha256 %s, built %s' "$(stat -c %s "$1")" "$(sha256sum "$1" | cut -d' ' -f1)" "$(stat -c %y "$1" | cut -d. -f1)"; }

# plain OUTPUT : what cargo said that is not a line of JSON: the first 20 lines
plain() { printf '%s\n' "$1" | grep -vE '^\{|^$' | head -20; }

# run_robot NAME TIMEOUT COMMAND... : run Robot. The target passes only when Robot ends with
# status 0 and its LAST summary line says what the dry run of the suites read (expect_tests):
# as many tests, as many passed, none failed, at most SKIP_MAX skipped. A run of several suites
# prints one summary per suite; only the last one counts (#90, #166).
run_robot() {
  local name="$1" limit="$2" out status last
  shift 2
  if [[ -z $expect_tests ]]; then   # nothing to hold a run against: the dry run failed, and said so
    fail "$name: the dry run of the suites gave no count to hold a run against"
    return
  fi
  out=$(timeout "$limit" "$@" 2>&1); status=$?
  printf '%s\n' "$out" | grep -E "\| (FAIL|SKIP) \||tests," | tail -12 >> "$LOG"
  last=$(last_summary "$out")
  echo "${last:-no summary: robot crashed or timed out after ${limit}s}" | tee -a "$LOG"
  if [[ $status -ne 0 ]]; then
    fail "$name: robot ended with status $status, not 0 (124: its timeout of ${limit}s ended it)"
  elif ! read_summary "$last"; then
    fail "$name: no summary: robot crashed or timed out after ${limit}s"
  elif ! every_test_passed "$expect_tests"; then
    fail "$name: $last, where ${expect_tests} tests, ${expect_tests} passed, 0 failed and at most $SKIP_MAX skipped were expected"
  fi
}

if [[ "$mode" != all && "$mode" != quick && "$mode" != legacy ]]; then
  fail "unknown mode '$mode': all, quick or legacy"
else
  # Every mode runs Robot, so every mode starts with what the suites hold, read once by Robot
  # itself: the count every target is held against.
  step "the Robot suites in a dry run: the count every target is held against"
  rm -rf build/robot-dryrun
  dout=$(.venv/bin/robot --dryrun --pythonpath python --log NONE --report NONE \
    --outputdir build/robot-dryrun tests/robot/generated 2>&1); drc=$?
  printf '%s\n' "$dout" | grep -E "$SUMMARY|\| (FAIL|SKIP) \|" | tail -12 >> "$LOG"
  last=$(last_summary "$dout")
  if [[ $drc -eq 0 ]] && read_summary "$last" && every_test_passed; then
    expect_tests=$TESTS
    echo "expected on every target: $TESTS tests, $TESTS passed, 0 failed" | tee -a "$LOG"
  else
    echo "expected on every target: no count (${last:-no summary}; robot ended with status $drc)" | tee -a "$LOG"
    fail "the Robot suites in a dry run"
  fi
fi

if [[ "$mode" == all || "$mode" == quick ]]; then
  step "compiled spec is up to date"
  .venv/bin/python tools/compile_spec.py --check | tee -a "$LOG" || fail "compile_spec --check"
  step "generated Robot suites are up to date"
  .venv/bin/python tools/gen_robot.py --check | tee -a "$LOG" || fail "gen_robot --check"
  step "port map has no dangling references"
  .venv/bin/python tools/port_map.py --check | tee -a "$LOG" || fail "port_map --check"
  step "legacy map is what the tree gives"
  # Made from the port map and the spec. A story that lands changes it, and a landing
  # that does not write it again leaves main with a map that is wrong (#110, #115).
  .venv/bin/python tools/legacy_map.py --check | tee -a "$LOG" || fail "legacy_map --check"
  step "coverage of the spec by the stories (informational)"
  .venv/bin/python tools/coverage.py | tee -a "$LOG"
  step "spec integrity + story replay in the spec model"
  # Judged by the output of this run and by its exit status: not by a line looked for in the
  # log of the whole gate, where a line of an earlier step could stand for it, and not through
  # a pipe into tail, which loses the exit status (#166).
  vout=$(.venv/bin/python tools/validate_spec.py 2>&1); vrc=$?
  printf '%s\n' "$vout" >> "$LOG"
  printf '%s\n' "$vout" | tail -1
  if [[ $vrc -ne 0 ]]; then
    fail "validate_spec (exit status $vrc)"
  elif ! printf '%s\n' "$vout" | tail -1 | grep -qE "^integrity errors: 0, stories failed: 0/[1-9][0-9]*$"; then
    fail "validate_spec (its last line does not say that every story replayed)"
  fi
  step "Robot: target=spec"
  rm -rf build/robot-spec
  run_robot "robot spec" 900 .venv/bin/robot --pythonpath python --log NONE --report NONE \
    --outputdir build/robot-spec tests/robot/generated
  step "Rust model replays the stories"
  # The whole output of cargo is read from its own file: not from the log of the gate,
  # where a line of an earlier step could stand for it, and not through a pipe into
  # `grep -q`, which a long output ends with a signal once grep has its answer (#90).
  cout=$(cd rust && cargo test -q --no-fail-fast 2>&1); crc=$?
  printf '%s\n' "$cout" > "${LOG%.log}-cargo-test.log"
  printf '%s\n' "$cout" | grep -E "test result|FAILED|  - " | tee -a "$LOG"
  if [[ $crc -ne 0 ]]; then
    # what cargo said first: a target that did not build says why there
    printf '%s\n' "$cout" | grep -E "^error" -A 6 | head -20 | tee -a "$LOG"
    fail "cargo test (exit status $crc)"
  elif grep -qE "test result: FAILED|--- FAILED" "${LOG%.log}-cargo-test.log"; then
    fail "cargo test (a FAILED line)"
  elif ! grep -qE "^test result: ok\. [1-9]" "${LOG%.log}-cargo-test.log"; then
    fail "cargo test (no test passed)"
  fi
  step "specte-sim is built and identified"
  # The exit status of the build is read: a build that dies (killed, out of memory, no space
  # left) prints no line that begins with "error", and an earlier version of this script then
  # ran the binary that was there before (#166). cargo says itself which file it made. That
  # file is named here with its digest, and is the one the suites start (SPECTER_RUST_SIM):
  # the harness would otherwise start a file of the checkout, or one the environment names.
  bout=$(cd rust && cargo build -q -p specte-sim --message-format=json 2>&1); brc=$?
  sim=""
  # (the build script of the package is made first, and is a file too: it is not the simulator)
  [[ $brc -eq 0 ]] && sim=$(printf '%s\n' "$bout" | grep -F '"name":"specte-sim"' |
    sed -n 's/.*"executable":"\([^"]*\)".*/\1/p' | tail -1)
  if [[ $brc -ne 0 || -z $sim || ! -x $sim ]]; then
    plain "$bout" | tee -a "$LOG"
    [[ $brc -eq 0 ]] || fail "cargo build specte-sim (exit status $brc)"
    [[ -n $sim ]] || fail "cargo build specte-sim said which file it made: no line names one"
    [[ -z $sim || -x $sim ]] || fail "the file cargo made is not there: $sim"
    sim=""
  else
    echo "specte-sim: $sim ($(identity_of "$sim"))" | tee -a "$LOG"
  fi
  step "Robot: target=rust_sim (Rust navigation + Slint renderer, private netns)"
  rm -rf build/robot-rust
  # Nothing runs on a binary of an earlier build: without the file this build made, the step fails.
  if [[ -n $sim ]]; then
    run_robot "robot rust_sim" 900 env SPECTER_RUST_SIM="$sim" tools/netns-exec .venv/bin/robot --pythonpath python \
      --log NONE --report NONE --outputdir build/robot-rust --variable SPECTER_TARGET:rust_sim tests/robot/generated
  else
    fail "robot rust_sim: specte-sim was not built"
  fi
fi

if [[ "$mode" == all || "$mode" == legacy ]]; then
  step "the legacy simulator is identified before its run"
  # Which file, with which digest, and which commit of the firmware its frozen application
  # names: asked of the simulator itself, once, before a suite runs on it, and written into the
  # log. A simulator that does not start, that carries no frozen application or that is older
  # than a file it freezes ends the gate here (#166). The answer is held to what the step is
  # for: it names the file and its digest.
  iout=$(tools/netns-exec .venv/bin/python tools/sim_identity.py 2>&1); irc=$?
  printf '%s\n' "$iout" | tee -a "$LOG"
  if [[ $irc -ne 0 ]]; then
    fail "the identity of the legacy simulator (exit status $irc)"
  elif ! printf '%s\n' "$iout" | grep -qE '^binary: /.+, sha256 [0-9a-f]{64}, '; then
    fail "the identity of the legacy simulator: its answer names no file and no digest"
  else
    legacy=1
  fi

  step "Robot: target=legacy_sim (real MicroPython firmware, private netns)"
  rm -rf build/robot-legacy
  # Nothing runs on a simulator that could not be identified.
  if [[ -n $legacy ]]; then
    run_robot "robot legacy_sim" 1700 env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
      .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir build/robot-legacy \
      --variable SPECTER_TARGET:legacy_sim tests/robot/generated
  else
    fail "robot legacy_sim: the simulator was not identified"
  fi
fi

if [[ "$mode" == all ]]; then
  # Last, with every executor's output.xml present: the committed port map must be
  # exactly what this gate run proves.
  step "port map rows are what this gate run proves"
  .venv/bin/python tools/gen_port_map.py --check | tee -a "$LOG" || fail "gen_port_map --check"
fi

RESULT="$([[ $rc -eq 0 ]] && echo PASS || echo FAIL)"
printf '\n== gate result: %s\n' "$RESULT"
echo "== gate result: $RESULT" >> "$LOG"
exit $rc
