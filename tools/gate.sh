#!/usr/bin/env bash
# Full gate chain for one unit of work. Exit code 0 only if every gate passes.
# The supervisor of the unattended phase calls this; agents never run it themselves.
#
#   tools/gate.sh            all gates
#   tools/gate.sh quick      no legacy simulator and no loopback (compile checks, spec model, Rust model, the board workspace)
#   tools/gate.sh legacy     legacy simulator only
#
# Every Robot target is judged by its exit status (0) and its LAST summary line
# ("N tests, N passed, 0 failed", with N >= 1, N == expect_tests from the dry run of the suites,
# passed == N, 0 failed and 0 skipped): a run of several suites prints one summary per suite,
# and an earlier version of this script accepted the first one, which hid a failing suite, and
# accepted 0 tests, partial runs, timeouts or non-zero exits (#90, #166).
# validate_spec.py is judged by its own exit status and its own final summary line
# ("integrity errors: 0, stories failed: 0/M" with M >= 1), not by searching the whole
# gate log (#166).
# The gate runs no leg of rust_sim (the Slint simulator, rust/sim) since 2026-12-13: its three
# executors are the spec model, the legacy simulator and the loopback. The build of the loopback
# is judged by cargo's exit status, error lines, and the executable path reported in its JSON
# output; on any build failure or missing binary the step fails and its tool runs no stale
# binary, and on success the tool is given that exact binary (#166).
# The Rust suites are judged by the exit status of cargo and by the lines of the
# output of that one run, kept in build/gate-cargo-test.log: every test target runs,
# and the log of the whole gate is not searched. An earlier version looked for
# "test result: ok. 1 passed" anywhere in the log, which another suite prints while
# the story replay fails (#90).
# spec/legacy-map.json is generated from the port map and the spec, and the gate
# asks whether it is current: it was stale on main after a landing that added a
# story, and nothing asked (#110). tools/test_gate_legacy_map_step.sh tries the step.
# port/obligations.json and docs/coordination/OBLIGATIONS.md are generated from the tree
# and from port/ledger.json, and the gate asks whether they are what the tree gives
# (#145). tools/test_gate_obligations_step.sh tries the step.
# rust/board is a workspace of its own, and the gate ran nothing of it (#192): its host tests,
# where 23 of the 28 proofs of the four security invariants stand (#145), and the check of the
# firmware for its target were seen by hand only. The host tests are judged as the Rust suites
# are, from build/gate-board-host-test.log; the firmware by the exit status of cargo check and
# by its lines that say error. One image is checked, the default one: the real wallet is a
# default feature of specte-board since 2026-12-13 (the owner's decision, #50 7680190870), and
# a build on the recorded answers (--no-default-features) is checked by no step. A check does
# not link: the size of the image is not judged here (rust/board/tools/build_image.py builds it).
# tools/test_gate_board_steps.sh tries both steps.
# build/gate.log is read by tools/status.py.
# The leg on the legacy simulator runs on several Robots at once (tools/robot_shards.py, #186):
# one output stands for them all, and it is written only when every test of the suites ran
# exactly once. tools/test_gate_legacy_step.sh tries the step.
# Before the legacy suite runs, tools/oracle_identity.py asks the simulator which binary and
# frozen firmware commit it runs and holds them against the spec (#82). The step is judged by
# the exit status of the tool and by its own answer, held to what the step is for: the file and
# its digest, the commit of a frozen application asked of the simulator, and the verdict line
# "oracle: agree" (#166). No legacy suite runs on a simulator that was not identified.
# tools/test_gate_oracle_step.sh tries the step.
# A mode that is not all, quick or legacy fails before anything runs (#166).
# The genuine loopback replays what the two Robot executors judged, the spec model and the
# legacy simulator (#266, #278, #279): the device application of rust/board
# (specte-device::Session, the real wallet) on the host, a card in every device, on the stories
# of the generated suites, beside the verdicts of the two output.xml of this run
# (rust/board/tools/loopback_shadow.py). The step is judged by the exit status of the tool and by
# the TOTAL row of its table: every story it ran passed, none was skipped, and it ran as many
# stories as the gate judged. It runs in mode all only, where the two outputs exist, and its
# line is counted as a suite of the run by tools/manifest.py.
# tools/test_gate_loopback_step.sh tries the step.
# The tests of the tools run in every mode since 2026-12-14 (#342): in two days two of them stood
# red on main while every gate was green. The fast ones are an explicit list in this script, one
# line each with its measure, and never a glob; each file runs alone, with nothing on its standard
# input, under a timeout, and the step says one line of it: ok, FAILED, or skipped, because. A test
# a file skipped is counted apart and never as a pass; a file where no test ran is FAILED; a file
# that needs what the mode does not give (the loopback, the oracle) is skipped, and the log says
# why. The slow ones are the nightly's (NIGHTLY_TOOLS in tools/supervisor.py). The lines of the
# step are in no shape a reader of build/gate.log takes for a Robot summary, and its own log,
# build/gate-tools-tests.log, is read by no tool. tools/test_gate_tools_step.sh tries the step.
# Before them, in mode all, the step "wasm:" builds the glue of the browser module for node where
# the host can (#607), and says why where it cannot. tools/test_gate_wasm_step.sh tries the step.
set -uo pipefail
cd "$(dirname "$0")/.."
mode="${1-all}"
rc=0
mkdir -p build
LOG="$PWD/build/gate.log"
echo "gate run mode=$mode at=$(date -Is)" > "$LOG"
# The oracle of a gate run is the pristine checkout of the commit the spec names (#180, on the
# owner's word of 2026-12-12): a clone of the legacy firmware at that commit, with every
# submodule where its superproject names it, and its simulator built there. The tree at
# /root/src/specter-diy stays as it is and no step of a gate run reads it. A root named in the
# environment wins; the step "legacy oracle is what the spec names" says when it is not the
# oracle the spec names, and the gate is red then.
export SPECTER_LEGACY_ROOT="${SPECTER_LEGACY_ROOT:-/root/src/worktrees/specter-diy-oracle-fa39eb7}"

step() { printf '\n== %s\n' "$1"; printf '\n== %s\n' "$1" >> "$LOG"; }
fail() { echo "GATE FAILED: $1" | tee -a "$LOG"; rc=1; }
# run_robot NAME TIMEOUT COMMAND... : run Robot and require exit 0 and a final summary with
# at least one test, all passed, 0 failed, 0 skipped, and the exact count the dry run of the
# suites read (expect_tests, #166).
# What the command said of its shards and of a run that is not whole goes to the log with the
# failures; where it printed no summary, the log says what it said last (#186).
run_robot() {
  local name="$1" limit="$2" out status last re='^([0-9]+) tests?, ([0-9]+) passed, ([0-9]+) failed$'
  shift 2
  if ! [[ ${expect_tests:-} =~ ^[1-9][0-9]*$ ]]; then
    fail "$name (no expected test count from dry run)"
    return
  fi
  out=$(timeout "$limit" "$@" 2>&1); status=$?
  printf '%s\n' "$out" | grep -E "FAIL \||SKIP \||tests?,|robot_shards:|shard [0-9]+ of [0-9]+" | tail -12 >> "$LOG"
  last=$(printf '%s\n' "$out" | grep -E "^[0-9]+ tests?, [0-9]+ passed, [0-9]+ (failed|skipped)" | tail -1)
  echo "${last:-no summary: robot crashed or timed out after ${limit}s; it said last: $(printf '%s\n' "$out" | tail -1)}" | tee -a "$LOG"
  if [[ $status -ne 0 ]]; then
    fail "$name (exit status $status)"
  elif [[ -z $last ]]; then
    fail "$name (no summary line)"
  elif ! [[ $last =~ $re ]]; then
    fail "$name ($last)"
  elif [[ ${BASH_REMATCH[1]} -lt 1 ]]; then
    fail "$name (0 tests ran: $last)"
  elif [[ ${BASH_REMATCH[3]} -ne 0 || ${BASH_REMATCH[2]} -ne ${BASH_REMATCH[1]} ]]; then
    fail "$name ($last)"
  elif [[ ${BASH_REMATCH[1]} -ne $expect_tests ]]; then
    fail "$name ($last; expected $expect_tests tests from dry run)"
  fi
}
# run_loopback NAME TIMEOUT COMMAND... : run the loopback shadow (rust/board/tools/loopback_shadow.py)
# and require exit status 0. The tool answers 0 when every story it ran passed on the loopback
# and no verdict of the gate differs, 1 when a story failed there, 2 when a verdict differs, 3
# when there was no run to compare with: each of the others fails the gate here too. Its table
# is then judged as the summary line of Robot is: the TOTAL row must say that every story it
# ran passed, that none was skipped or failed, and that the gate judged as many stories as it
# ran. The lines that name a story go to the log; the whole output is kept in build/gate-loopback.log.
run_loopback() {
  local name="$1" limit="$2" out status row ran passed skipped failed judged skip last
  local re='^([0-9]+) tests?, ([0-9]+) passed, ([0-9]+) failed$'
  shift 2
  out=$(timeout "$limit" "$@" 2>&1); status=$?
  printf '%s\n' "$out" > "${LOG%.log}-loopback.log"
  printf '%s\n' "$out" | grep -E "^; (failed|differs): |^not a run: |^TOTAL" | tail -24 >> "$LOG"
  # the TOTAL row of the tool's table, read by the names of its columns
  row=$(printf '%s\n' "$out" | awk '/^file +stories/ { for (i = 1; i <= NF; i++) col[$i] = i; next }
    $1 == "TOTAL" && "stories" in col { print $(col["stories"]), $(col["lb_pass"]), $(col["lb_skip"]), $(col["lb_fail"]), $(col["gate_in"]); exit }')
  read -r ran passed skipped failed judged <<<"${row:-0 0 0 0 0}"
  skip=""; [[ $skipped -gt 0 ]] && skip=" $skipped skipped,"
  last="$ran tests, $passed passed,$skip $failed failed"
  echo "$last" | tee -a "$LOG"
  if [[ $status -ne 0 ]]; then
    fail "$name (exit status $status)"
  elif [[ -z $row ]]; then
    fail "$name (no summary row: it said last: $(printf '%s\n' "$out" | tail -1))"
  elif ! [[ $last =~ $re ]]; then
    fail "$name ($last)"
  elif [[ $ran -lt 1 ]]; then
    fail "$name (0 stories ran: $last)"
  elif [[ $failed -ne 0 || $passed -ne $ran ]]; then
    fail "$name ($last)"
  elif [[ $ran -ne $judged ]]; then
    fail "$name ($ran stories ran, and the gate judged $judged: $last)"
  fi
}

# ---- the tests of the tools (#342) -------------------------------------------------------------------
# A file of the tests goes in the list of the gate when the worst of three runs alone is under
# this many seconds. Thirty is the word the lane argued from its table (2026-12-14): the slowest
# file of the list took under half of it at rest, so that a gate under the load of its own steps
# (#320) is not red from a file that is fast at rest. Above it a file is the nightly's
# (NIGHTLY_TOOLS of tools/supervisor.py).
TOOLS_TEST_SECONDS=30
# Each file runs alone, with nothing on its standard input, under this many seconds.
TOOLS_TEST_TIMEOUT=120
# The tests of the tools that no gate ran before 2026-12-14 (#342) and that are the gate's: one
# line each, with the median and the worst of three runs alone (2026-12-14, a host that carried
# the build of another lane) and, after the name of the file, what it takes from the gate:
# `loopback` is the binary the step "Loopback:" built, `oracle` the legacy simulator the gate
# names (SPECTER_LEGACY_ROOT), `wasm` the glue of the browser module for node that the step
# "wasm:" built in mode all where the host could (#607; the file finds it under
# build/wasm-emulator/nodejs itself, and its tests of the module skip where it is not); a file
# with none of them needs the tree and the interpreter only.
# Never a glob: a new file is weighed before it grows the gate.
tools_tests=(
  "rust/board/tools/test_animated_redraw.py loopback oracle"  # 13.2 s / 13.3 s: Xvfb, zbarimg, the oracle
  "rust/board/tools/test_build_image.py"                      # 0.1 s / 0.1 s
  "rust/board/tools/test_card_record.py"                      # 0.1 s / 0.1 s
  "rust/board/tools/test_fb_window.py loopback"               # 1.5 s / 1.5 s: Xvfb; builds the window by cargo
  "rust/board/tools/test_hw_worker.py"                        # 0.1 s / 0.2 s
  "rust/board/tools/test_javacard_seat.py"                    # 0.0 s / 0.1 s: one test needs the bench host
  "rust/board/tools/test_loopback_console.py loopback"        # 0.3 s / 0.4 s
  "rust/board/tools/test_loopback_line.py loopback"           # 1.8 s / 1.8 s
  "rust/board/tools/test_loopback_shadow.py"                  # 0.3 s / 0.3 s
  "rust/board/tools/test_loopback_shard.py"                   # 0.3 s / 0.3 s
  "rust/board/tools/test_power_cycle.py"                      # 3.8 s / 3.9 s
  "rust/board/tools/test_qr_evidence.py"                      # 4.9 s / 5.6 s: one test needs a Python with embit
  "rust/board/tools/test_qr_payloads.py"                      # 0.2 s / 0.2 s
  "rust/board/tools/test_qr_sign.py oracle"                   # 4.0 s / 5.5 s: zbarimg
  "rust/board/tools/test_requirements.py"                     # 2.8 s / 3.1 s
  "rust/board/tools/test_sdcard.py loopback oracle"           # 5.6 s / 5.7 s
  "rust/board/tools/test_sdhost.py loopback oracle"           # 0.8 s / 0.9 s
  "rust/board/tools/test_second_host.py"                      # 0.1 s / 0.1 s
  "rust/board/tools/test_sparrow_card.py loopback"            # 0.8 s / 0.9 s
  "rust/board/tools/test_stepped_clock.py loopback"           # 1.0 s / 1.1 s
  "rust/board/tools/test_story_report.py"                     # 1.6 s / 2.3 s
  "rust/board/tools/test_trusted_reader_library.py"            # 0.1 s / 0.1 s: the interpreter with Robot, nothing else
  "rust/board/tools/test_usb_sign.py"                         # 1.1 s / 1.1 s
  "rust/board/tools/test_vsatochip_runner.py"                  # 2.1 s / 2.1 s: the runner of the lane with stand-ins on the PATH; sockets on the loopback, no card
  "rust/board/tools/test_wasm_emulator.py wasm"                # 3 s / 3 s on the tree; 41 s / 95 s with the glue the step "wasm:" built (the whole suite on the module; 150 s seen on a host that carried other builds): node; the owner's word of 2026-12-30, #607
  "tools/test_gate_wasm_step.sh"                              # 0.1 s / 0.1 s: this step, tried as the others are
  "tools/differential/test_orchestrator.py"                  # 8.8 s / 9.0 s: the verdicts, the ledger, the tags, the cases and the curve, on answers made in the test
  "tools/differential/test_orchestrator_run.py oracle"       # 6.7 s / 6.9 s: the driver of the port, which `cargo test` builds, and the oracle, on a fixed handful of cases
  "tools/legacy_sim/test_fb_dump.py oracle"                   # 3.2 s / 3.2 s
  "tools/specgen/test_card_files.py"                          # 0.1 s / 0.1 s
  "tools/specgen/test_errors.py"                              # 0.5 s / 0.5 s
  "tools/specgen/test_host_commands.py oracle"                # 0.2 s / 0.3 s
  "tools/specgen/test_host_frame.py oracle"                   # 0.1 s / 0.2 s
  "tools/specgen/test_identity.py oracle"                     # 7.2 s / 8.4 s
  "tools/specgen/test_input_screens.py"                       # 0.1 s / 0.2 s
  "tools/specgen/test_numeric_bounds.py"                      # 0.5 s / 0.6 s
  "tools/specgen/test_request_end.py oracle"                  # 0.2 s / 0.2 s
  "tools/specgen/test_saved_file_name.py"                     # 0.3 s / 0.3 s
  "tools/specgen/test_templated_click.py"                     # 0.3 s / 0.3 s
  "tools/specgen/test_verify_tier.py"                         # 0.1 s / 0.2 s
  "tools/specgen/test_wallet_name_after_request.py oracle"    # 0.2 s / 0.2 s
  "tools/specgen/test_wallet_policy_line.py"                  # 0.1 s / 0.1 s
  "tools/specgen/test_ways_back.py"                           # 0.4 s / 0.4 s
  "tools/test_coordinator_watch.py"                           # 0.1 s / 0.1 s
  "tools/test_gate_board_steps.sh"                            # 0.1 s / 0.1 s
  "tools/test_gate_cargo_step.sh"                             # 0.1 s / 0.1 s
  "tools/test_gate_check_steps.sh"                            # 0.1 s / 0.1 s
  "tools/test_gate_end_to_end.sh"                             # 13.3 s / 13.5 s: gates of stand-ins, in three modes
  "tools/test_gate_legacy_map_step.sh"                        # 2.0 s / 2.0 s
  "tools/test_gate_legacy_step.sh"                            # 4.1 s / 4.6 s
  "tools/test_gate_loopback_step.sh"                          # 1.4 s / 1.4 s
  "tools/test_gate_obligations_step.sh"                       # 5.6 s / 5.6 s
  "tools/test_gate_oracle_step.sh"                            # 1.3 s / 1.3 s
  "tools/test_gate_robot_step.sh"                             # 2.4 s / 2.5 s
  "tools/test_gate_tmp_dir.sh"                                # 0.3 s / 0.3 s
  "tools/test_gate_tools_step.sh"                             # 7.1 s / 7.1 s: this step, tried as the others are
  "tools/test_gate_validate_spec_step.sh"                     # 0.1 s / 0.1 s
  "tools/test_gen_port_map.py"                                # 0.1 s / 0.1 s
  "tools/test_harness_waits.py"                               # 1.8 s / 2.3 s
  "tools/test_land.sh"                                        # 1.5 s / 1.7 s
  "tools/test_manifest.py"                                    # 0.7 s / 0.8 s
  "tools/test_obligations.py oracle"                          # 1.9 s / 1.9 s
  "tools/test_oracle_identity.py"                             # 4.0 s / 4.1 s
  "tools/test_regen.py oracle"                                # 4.0 s / 4.0 s
  "tools/test_robot_shards.py"                                # 6.5 s / 9.0 s
  "tools/test_run_stories.py oracle"                          # 0.7 s / 0.7 s
  "tools/test_second_reader.py"                               # 0.2 s / 0.3 s
  "tools/test_serial_board.py"                                # 9.6 s / 9.6 s
  "tools/test_supervisor_nightly.py"                          # 0.1 s / 0.1 s
  "tools/test_timings.py"                                     # 0.3 s / 0.3 s
  "tools/test_ur_patch_guard.py"                              # 0.1 s / 0.2 s: one test reads this tree
)
# Named, and in neither list (docs/verification.md says the same):
# - the nightly's, over the threshold: rust/board/tools/test_usb_wire.py (194.5 s to 199.7 s; red
#   in one of three runs, `test_the_wire_is_back_after_the_device_starts_over`: connection
#   refused after a start-over, on a host that carried a build), rust/board/tools/test_scanner_sign.py
#   (30.6 s to 35.5 s), tools/research/test_mutate_model.py (51.1 s to 65.1 s): NIGHTLY_TOOLS of
#   tools/supervisor.py.
# - tools/test_harness_confirm.py (5.7 s): red in one of three runs under a load of one busy
#   process per CPU (test_two_taps_when_the_device_shows_two_screens: no popup screen came within
#   2.0 s), green in three at rest (2026-12-14); the gate's when its wait is no bound of the clock.
# - tools/rewrite-harness/tests/test_*.py (six files): they need pytest, which the interpreter of
#   the repository does not carry, and the tool is deferred by D14.
# - tools/rewrite-harness/examples/**/test_*.py (six files): the worked examples of that tool,
#   the inputs of its tests, not tests of this repository.
# - python/ holds no test_*.py.
# tools_say VERDICT FILE [DETAIL] : one line for one file of the tests, to the console and to
# the log of the gate: `ok FILE (...)`, `FAILED FILE (...)`, or `skipped, because ...: FILE`.
tools_say() {
  if [[ $1 == skipped ]]; then
    printf 'skipped, %s: %s\n' "${3-}" "$2" | tee -a "$LOG"
  else
    printf '%-8s %s%s\n' "$1" "$2" "${3:+ ($3)}" | tee -a "$LOG"
  fi
}
# tools_test FILE NEEDS : runs one file of the tests alone and says one line of it. Ends with 0
# when the file is ok, 1 when it failed, 2 when the step skipped it. A file of Python is judged
# as a run of unittest is: its exit status, its line "Ran N tests" and its last line; a test the
# file skipped is said with its reason and counted apart, and a file where no test passed is
# FAILED. A file of the shell is judged by its exit status. What each file said is kept in
# build/gate-tools-tests.log.
tools_test() {
  local file="$1" needs="${2-}" began out status count secs last why reason skipped
  local envv=(PYTHONDONTWRITEBYTECODE=1) tlog="${LOG%.log}-tools-tests.log"
  if [[ $needs == *loopback* && -z ${TOOLS_LOOPBACK:-} ]]; then
    tools_say skipped "$file" "because the gate builds no loopback in mode $mode"
    return 2
  fi
  if [[ $needs == *oracle* && $mode == quick ]]; then
    tools_say skipped "$file" "because the gate asks nothing of the legacy oracle in mode $mode"
    return 2
  fi
  if [[ ! -f $file ]]; then
    tools_say FAILED "$file" "the file is not in the tree"
    return 1
  fi
  printf '\n== %s\n' "$file" >> "$tlog"
  began=$SECONDS
  if [[ $file == *.sh ]]; then
    out=$(timeout -k 5 "$TOOLS_TEST_TIMEOUT" bash "$file" < /dev/null 2>&1); status=$?
    printf '%s\n' "$out" >> "$tlog"
    last=$(printf '%s\n' "$out" | grep -v '^$' | tail -1)
    if [[ $status -eq 0 ]]; then
      tools_say ok "$file" "$((SECONDS - began)) s; ${last:-it said nothing}"
    else
      tools_say FAILED "$file" "exit status $status: ${last:-it said nothing}"
      return 1
    fi
  else
    [[ -n ${TOOLS_LOOPBACK:-} ]] && envv+=(SPECTE_LOOPBACK="$TOOLS_LOOPBACK")
    out=$(env "${envv[@]}" timeout -k 5 "$TOOLS_TEST_TIMEOUT" .venv/bin/python "$file" -v < /dev/null 2>&1); status=$?
    printf '%s\n' "$out" >> "$tlog"
    count=$(printf '%s\n' "$out" | sed -n 's/^Ran \([0-9]*\) tests\? in \([0-9.]*\)s$/\1 \2/p' | tail -1)
    read -r count secs <<<"${count:-}"
    last=$(printf '%s\n' "$out" | grep -v '^$' | tail -1)
    why=$(printf '%s\n' "$out" | grep -E '^(FAIL|ERROR): ' | sed 's/ (.*//' | sort -u | head -3 | paste -sd ';')
    if [[ $status -eq 124 || $status -eq 137 ]]; then
      tools_say FAILED "$file" "timed out after ${TOOLS_TEST_TIMEOUT}s; it said last: $last"
      return 1
    elif [[ $status -ne 0 ]]; then
      tools_say FAILED "$file" "exit status $status: ${why:-$last}"
      return 1
    elif [[ -z $count ]]; then
      tools_say FAILED "$file" "no line of a run of unittest: ${last:-it said nothing}"
      return 1
    elif [[ $count -eq 0 ]]; then
      tools_say FAILED "$file" "no test ran: ${last:-it said nothing}"
      return 1
    elif [[ $last != OK* ]]; then
      tools_say FAILED "$file" "${why:-$last}"
      return 1
    fi
    tools_tests_ran=$((tools_tests_ran + count))
    if [[ $last == "OK (skipped="* ]]; then
      skipped="${last#OK (skipped=}"; skipped="${skipped%)}"
      reason=$(printf '%s\n' "$out" | grep -m1 '\.\.\. skipped ' | sed 's/.*\.\.\. skipped //')
      tools_tests_skipped=$((tools_tests_skipped + skipped))
      if [[ $count -eq $skipped ]]; then
        tools_say FAILED "$file" "$skipped tests skipped and none passed: ${reason:-no reason given}"
        return 1
      fi
      tools_say ok "$file" "$count tests, $secs s; $skipped skipped: ${reason:-no reason given}"
    else
      tools_say ok "$file" "$count tests, $secs s"
    fi
  fi
  return 0
}
# tools_tests_run : the step. One line for each file of the list, in the order of the list, then
# the line of the whole step. The loopback is the one the step "Loopback:" built, in mode all
# only (the binary cargo said it built, #166); nowhere else, whatever the environment holds; a
# file that needs it is skipped elsewhere.
tools_tests_run() {
  local entry file needs code files=0 good=0 bad=0 aside=0
  if [[ $mode == all ]]; then TOOLS_LOOPBACK="${lb:-}"; else TOOLS_LOOPBACK=""; fi
  tools_tests_ran=0
  tools_tests_skipped=0
  : > "${LOG%.log}-tools-tests.log"
  for entry in "${tools_tests[@]}"; do
    read -r file needs <<<"$entry"
    files=$((files + 1))
    tools_test "$file" "$needs"; code=$?
    case $code in 0) good=$((good + 1)) ;; 2) aside=$((aside + 1)) ;; *) bad=$((bad + 1)) ;; esac
  done
  echo "tools tests: $files files, $good ok, $bad FAILED, $aside skipped by the step; $tools_tests_ran tests, $((tools_tests_ran - tools_tests_skipped)) passed, $tools_tests_skipped skipped by a test" | tee -a "$LOG"
  if [[ $bad -gt 0 ]]; then
    fail "tools tests ($bad of $files files; the lines above name them)"
  fi
}

if [[ "$mode" != all && "$mode" != quick && "$mode" != legacy ]]; then
  fail "unknown mode '$mode': all, quick or legacy"
else
  # Every mode runs Robot, so every mode starts with what the suites hold, read once by Robot
  # itself: the count every target is held against (#166). --output NONE leaves no output.xml
  # under build/: tools/manifest.py would refuse a dry run's (no device was started). Only the
  # tests that did not dry-run cleanly go to the log: a line of the log in the shape of a
  # summary is a run's, never a dry run's.
  step "the Robot suites in a dry run: the count every target is held against"
  expect_tests=""
  dout=$(timeout 120 .venv/bin/robot --dryrun --pythonpath python --output NONE --log NONE --report NONE \
    tests/robot/generated 2>&1); drc=$?
  printf '%s\n' "$dout" | grep -E "FAIL \||SKIP \|" | tail -12 >> "$LOG"
  dlast=$(printf '%s\n' "$dout" | grep -E "^[0-9]+ tests?, [0-9]+ passed, [0-9]+ (failed|skipped)" | tail -1)
  dre='^([0-9]+) tests?, ([0-9]+) passed, ([0-9]+) failed$'
  if [[ $drc -ne 0 ]]; then
    echo "expected on every target: no count (${dlast:-no summary}; robot ended with status $drc)" | tee -a "$LOG"
    fail "robot dryrun (exit status $drc)"
  elif [[ -z $dlast ]]; then
    echo "expected on every target: no count (no summary; robot ended with status $drc)" | tee -a "$LOG"
    fail "robot dryrun (no summary line)"
  elif ! [[ $dlast =~ $dre ]]; then
    echo "expected on every target: no count ($dlast)" | tee -a "$LOG"
    fail "robot dryrun ($dlast)"
  elif [[ ${BASH_REMATCH[1]} -lt 1 ]]; then
    echo "expected on every target: no count ($dlast)" | tee -a "$LOG"
    fail "robot dryrun (0 tests: $dlast)"
  elif [[ ${BASH_REMATCH[3]} -ne 0 || ${BASH_REMATCH[2]} -ne ${BASH_REMATCH[1]} ]]; then
    echo "expected on every target: no count ($dlast)" | tee -a "$LOG"
    fail "robot dryrun ($dlast)"
  else
    expect_tests="${BASH_REMATCH[1]}"
    echo "expected on every target: $dlast" | tee -a "$LOG"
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
  step "obligations ledger is what the tree gives"
  # Generated from the tree and from port/ledger.json. A landing that moves the port map, a
  # story or the registry without writing it again leaves main with a ledger that is wrong (#145).
  # A ledger that owes more than the committed one is written only with --accept-additions.
  # What is stale, or why the tool refuses, is said on stderr: both streams go to the log.
  .venv/bin/python tools/obligations.py --check 2>&1 | tee -a "$LOG" || fail "obligations --check"
  step "coverage of the spec by the stories (informational)"
  .venv/bin/python tools/coverage.py | tee -a "$LOG"
  step "spec integrity + story replay in the spec model"
  vout=$(.venv/bin/python tools/validate_spec.py 2>&1); vrc=$?
  printf '%s\n' "$vout" >> "$LOG"
  vlast=$(printf '%s\n' "$vout" | tail -1)
  printf '%s\n' "$vlast"
  if [[ $vrc -ne 0 ]]; then
    fail "validate_spec (exit status $vrc)"
  elif ! printf '%s\n' "$vlast" | grep -qE '^integrity errors: [0-9]+, stories failed: [0-9]+/[0-9]+$'; then
    fail "validate_spec (missing summary line)"
  elif printf '%s\n' "$vlast" | grep -qE '/0$'; then
    fail "validate_spec (0 stories checked: $vlast)"
  elif ! printf '%s\n' "$vlast" | grep -qE '^integrity errors: 0, stories failed: 0/[1-9][0-9]*$'; then
    fail "validate_spec (non-zero counts: $vlast)"
  fi
  step "Robot: target=spec"
  rm -rf build/robot-spec
  run_robot "robot spec" 900 .venv/bin/robot --pythonpath python --log NONE --report NONE \
    --outputdir build/robot-spec tests/robot/generated
  step "Python spec model: the table of what it answers the host is what the tree says"
  # docs/research/experiments/2026-12-10-host-session-matrix/python-spec-model.md is written
  # and compared by this script, which first holds what the model must answer in every place of
  # a session: the refusal where the device is not unlocked (#143).
  .venv/bin/python tools/host_session_matrix.py --check | tee -a "$LOG" || fail "host_session_matrix --check"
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
  step "rust/board: the host tests of the board workspace (card, device, render)"
  # The pin of rust/board (rust-toolchain.toml) applies where the directory is; RUSTUP_TOOLCHAIN
  # in the environment would stand in for it, so it is taken away. --locked: a pull request that
  # adds a dependency to a crate the board links and leaves rust/board/Cargo.lock as it was is
  # red (#268). Judged as the step above is, from the file of that one run.
  cout=$(cd rust/board && env -u RUSTUP_TOOLCHAIN cargo test -q --locked --no-fail-fast --target x86_64-unknown-linux-gnu -p specte-card -p specte-device -p specte-render 2>&1); crc=$?
  printf '%s\n' "$cout" > "${LOG%.log}-board-host-test.log"
  printf '%s\n' "$cout" | grep -E "test result|FAILED|  - " | tee -a "$LOG"
  if [[ $crc -ne 0 ]]; then
    printf '%s\n' "$cout" | grep -E "^error" -A 6 | head -20 | tee -a "$LOG"
    fail "board host tests (exit status $crc)"
  elif grep -qE "test result: FAILED|--- FAILED" "${LOG%.log}-board-host-test.log"; then
    fail "board host tests (a FAILED line)"
  elif ! grep -qE "^test result: ok\. [1-9]" "${LOG%.log}-board-host-test.log"; then
    fail "board host tests (no test passed)"
  fi
  step "rust/board: the firmware checks for its target, the default image with the wallet"
  cout=$(cd rust/board && env -u RUSTUP_TOOLCHAIN cargo check -q --locked -p specte-board --target thumbv7em-none-eabihf 2>&1); crc=$?
  printf '%s\n' "$cout" > "${LOG%.log}-board-check.log"
  if [[ $crc -ne 0 ]] || printf '%s\n' "$cout" | grep -qE "^error"; then
    printf '%s\n' "$cout" | grep -E "^error" -A 6 | head -20 | tee -a "$LOG"
    fail "firmware check (exit status $crc)"
  fi
fi

if [[ "$mode" == all || "$mode" == legacy ]]; then
  # The legacy oracle the gate trusts, said and held against the spec (#82): which commit the
  # spec names, which the legacy tree and its frozen application name, the digest of the binary.
  # Asked once, before a suite runs on the simulator, and written into the log. The answer is
  # held to what the step is for (#166): the step passes only when the tool ends with status 0,
  # its answer names the file and its digest, names the commit of a frozen application that it
  # asked of the simulator, and its verdict line says "oracle: agree".
  step "legacy oracle is what the spec names"
  legacy_oracle_ok=""
  iout=$(tools/netns-exec env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout -k 10 120 .venv/bin/python \
    tools/oracle_identity.py 2>&1); irc=$?
  printf '%s\n' "$iout" | tee -a "$LOG"
  if [[ $irc -ne 0 ]]; then
    fail "oracle identity (exit status $irc)"
  elif ! printf '%s\n' "$iout" | grep -qE '^oracle\.binary: sha256 [0-9a-f]{64} \(.+, [0-9]+ bytes, built '; then
    fail "oracle identity (its answer names no file and no digest)"
  elif ! printf '%s\n' "$iout" | grep -qE '^oracle\.simulator_names: [0-9a-f]{7,64} \(frozen application, asked of the simulator\)$'; then
    fail "oracle identity (its answer names no commit of a frozen application, asked of the simulator)"
  elif [[ $(printf '%s\n' "$iout" | grep -E '^oracle: ') != "oracle: agree" ]]; then
    fail "oracle identity (its verdict line does not say: oracle: agree)"
  else
    legacy_oracle_ok=1
  fi
  step "Robot: target=legacy_sim (real MicroPython firmware, up to ${GATE_ROBOTS:-4} Robots at once, each in a private netns)"
  # One leg, several Robots at once (#186): the leg was seven tenths of the gate and one Robot
  # waits a second and a half around each story for one simulator. tools/robot_shards.py reads
  # every test of the suites with Robot's own parser, deals them (by the seconds of the last
  # gate in this checkout, else in the order of the suites), starts one Robot a shard in a netns
  # of its own, and clears build/robot-legacy after reading the seconds in it. It prints the
  # line of the union last, in the shape of Robot's own summary, so run_robot judges it as it
  # judged one Robot: and the union is written only when every test ran exactly once and
  # nothing else did, else no line in that shape is printed and the leg is red. The devices of
  # the run must be of the executor the step names: a Robot started without its variable
  # answers from the spec model and passes the whole suite in a second.
  # GATE_ROBOTS=1 is the leg on one Robot. Nothing runs on a simulator that was not identified.
  if [[ -n ${legacy_oracle_ok:-} ]]; then
    run_robot "robot legacy_sim" 1700 .venv/bin/python tools/robot_shards.py run --robots "${GATE_ROBOTS:-4}" \
      --executor legacy_sim --outputdir build/robot-legacy tests/robot/generated -- \
      env SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
      .venv/bin/robot --pythonpath python --log NONE --report NONE --variable SPECTER_TARGET:legacy_sim
  else
    fail "robot legacy_sim (the oracle was not identified)"
  fi
fi

if [[ "$mode" == all ]]; then
  step "Loopback: the device application on the host replays what the spec model and the legacy simulator judged (${GATE_LOOPBACKS:-4} loopbacks at once, the real wallet, a fresh card in each)"
  # The genuine loopback is the device application itself (specte-device::Session), built for
  # the host as the tests of rust/board are: the pin of rust/board applies where the directory
  # is, so RUSTUP_TOOLCHAIN is taken away, and --locked is for the lock of that workspace (#268).
  # The binary is the one cargo says it built (#166). The card is a fresh image for the run. The
  # stories are those of the generated suites (one suite per story file) and the verdicts are
  # those of the two output.xml of this run, the spec model's and the legacy simulator's, so the
  # step is in mode all only, where the two exist. GATE_LOOPBACKS is how many loopbacks run at once.
  rm -rf build/loopback-shadow
  lout=$(cd rust/board && env -u RUSTUP_TOOLCHAIN cargo build -q --locked -p specte-device --example loopback \
    --target x86_64-unknown-linux-gnu --message-format=json-render-diagnostics 2>&1); lrc=$?
  lb=""
  if [[ $lrc -eq 0 ]]; then
    lb=$(printf '%s\n' "$lout" | grep -F '"reason":"compiler-artifact"' | grep -F '"name":"loopback"' |
      sed -n 's/.*"executable":"\([^"]*\)".*/\1/p' | tail -1)
  fi
  if [[ $lrc -ne 0 ]] || printf '%s\n' "$lout" | grep -qE "^error"; then
    if printf '%s\n' "$lout" | grep -qE "^error"; then
      printf '%s\n' "$lout" | grep -E "^error" -A 6 | head -20 | tee -a "$LOG"
    else
      printf '%s\n' "$lout" | grep -vE '^\{|^$' | head -20 | tee -a "$LOG"
    fi
    fail "cargo build loopback (exit status $lrc)"
  elif [[ -z $lb ]]; then
    fail "cargo build loopback (no executable named in build output)"
  elif [[ ! -x $lb ]]; then
    fail "cargo build loopback (executable missing or not runnable: $lb)"
  else
    lstories=()
    for suite in tests/robot/generated/*.robot; do
      story="spec/stories/${suite##*/}"; story="${story%.robot}.json"
      if [[ -f $story ]]; then lstories+=("$story"); else fail "loopback (the suite ${suite##*/} names no story file: $story)"; fi
    done
    mkdir -p build/loopback-shadow
    if ! .venv/bin/python rust/board/tools/sdcard.py make build/loopback-shadow/card.img --size 8 >> "$LOG" 2>&1; then
      fail "loopback (no card image: sdcard.py make)"
    elif [[ ${#lstories[@]} -gt 0 ]]; then
      run_loopback "loopback" 900 tools/netns-exec .venv/bin/python rust/board/tools/loopback_shadow.py \
        --loopback "$lb" --sd build/loopback-shadow/card.img --gate-dir build \
        --stories "${lstories[@]}" --shards "${GATE_LOOPBACKS:-4}" --pacing events --out build/loopback-shadow
    fi
  fi
  # Last, with the output.xml of every executor of the gate present: the committed port map must be
  # exactly what this gate run proves.
  step "port map rows are what this gate run proves"
  .venv/bin/python tools/gen_port_map.py --check | tee -a "$LOG" || fail "gen_port_map --check"
fi

# The glue of the browser module for node (#607, the owner's word of 2026-12-30): where the host
# can build it, the step builds it before the tests of the tools, and test_wasm_emulator.py replays
# the whole story suite on the module; where it cannot, the step says why and passes — the file
# runs on the tree, and its tests of the module skip with their reason. tools/wasm-emulator/
# build.sh --nodejs needs what the pin does not give: the target wasm32-unknown-unknown in the
# pinned toolchain, a clang with an llvm-ar for the C of secp256k1-sys, and the wasm-bindgen CLI
# at the version the lock names; it names the one that is missing and ends with 3. A build that
# fails with all of them there fails the gate, as a build of the loopback does. RUSTUP_TOOLCHAIN
# is taken away, as for the loopback (#268). tools/test_gate_wasm_step.sh tries this step alone.
if [[ "$mode" == all ]]; then
  step "wasm: the glue of the browser module for node, where this host can build it (tools/wasm-emulator/build.sh --nodejs; the tests of the tools replay the suite on it)"
  wasm_out=$(env -u RUSTUP_TOOLCHAIN tools/wasm-emulator/build.sh --nodejs 2>&1); wasm_rc=$?
  wasm_why=$(printf '%s\n' "$wasm_out" | grep -v '^== ' | grep -v '^$' | tail -1)
  if [[ $wasm_rc -eq 0 ]]; then
    printf 'wasm glue: built (%s)\n' "$(printf '%s\n' "$wasm_out" | sed -n 's/^\([0-9]* bytes\): .*/\1/p' | tail -1)" | tee -a "$LOG"
  elif [[ $wasm_rc -eq 3 ]]; then
    printf 'skipped, %s: the glue of the browser module (test_wasm_emulator.py runs on the tree; its tests of the module skip)\n' "${wasm_why:-it said nothing}" | tee -a "$LOG"
  else
    printf '%s\n' "$wasm_out" | grep -v '^== ' | tail -20 | tee -a "$LOG"
    fail "wasm glue (build.sh --nodejs exit status $wasm_rc)"
  fi
fi

# The tests of the tools (#342), in the three modes: the fast ones, each alone. A file that needs
# the loopback runs in mode all, where the step above built it; a file that needs the oracle runs
# where the gate names one; elsewhere the step skips the file, and the log says so. A file that
# needs the glue of the browser module (`wasm`) runs in every mode: on the module where the step
# above built it, on the tree otherwise.
if [[ "$mode" == all || "$mode" == quick || "$mode" == legacy ]]; then
  step "tools tests: the fast tests of the tools, each alone (${#tools_tests[@]} files, at most ${TOOLS_TEST_TIMEOUT} s each)"
  tools_tests_run
fi

RESULT="$([[ $rc -eq 0 ]] && echo PASS || echo FAIL)"
printf '\n== gate result: %s\n' "$RESULT"
echo "== gate result: $RESULT" >> "$LOG"
exit $rc
