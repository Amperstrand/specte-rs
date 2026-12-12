#!/usr/bin/env bash
# Full gate chain for one unit of work. Exit code 0 only if every gate passes.
# The supervisor of the unattended phase calls this; agents never run it themselves.
#
#   tools/gate.sh            all gates
#   tools/gate.sh quick      no legacy simulator (compile check, spec model, Rust model, rust_sim)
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
# The build of specte-sim is judged by cargo's exit status, error lines, and the
# executable path reported in its JSON output; on any build failure or missing binary
# the step fails and Robot does not run on a stale binary, and on success Robot runs
# that exact binary via SPECTER_RUST_SIM (#166).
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
# by its lines that say error. A check does not link: the size of the image is not judged here
# (rust/board/tools/build_image.py builds it). tools/test_gate_board_steps.sh tries both steps.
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
# The genuine loopback replays what the three executors judged (#266, #278, #279): the device
# application of rust/board (specte-device::Session, the real wallet) on the host, a card in
# every device, on the stories of the generated suites, beside the verdicts of the three
# output.xml of this run (rust/board/tools/loopback_shadow.py). The step is judged by the exit
# status of the tool and by the TOTAL row of its table: every story it ran passed, none was
# skipped, and it ran as many stories as the gate judged. It runs in mode all only, where the
# three outputs exist, and its line is counted as a suite of the run by tools/manifest.py.
# tools/test_gate_loopback_step.sh tries the step.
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
  step "rust/board: the firmware checks for its target, with and without the wallet"
  for wallet in "" wallet; do
    cout=$(cd rust/board && env -u RUSTUP_TOOLCHAIN cargo check -q --locked -p specte-board --target thumbv7em-none-eabihf ${wallet:+--features wallet} 2>&1); crc=$?
    printf '%s\n' "$cout" > "${LOG%.log}-board-check${wallet:+-$wallet}.log"
    if [[ $crc -ne 0 ]] || printf '%s\n' "$cout" | grep -qE "^error"; then
      printf '%s\n' "$cout" | grep -E "^error" -A 6 | head -20 | tee -a "$LOG"
      fail "firmware check${wallet:+ (wallet)} (exit status $crc)"
    fi
  done
  step "Robot: target=rust_sim (Rust navigation + Slint renderer, private netns)"
  rm -rf build/robot-rust
  bout=$(cd rust && cargo build -q -p specte-sim --message-format=json-render-diagnostics 2>&1); brc=$?
  sim=""
  if [[ $brc -eq 0 ]]; then
    sim=$(printf '%s\n' "$bout" | grep -F '"reason":"compiler-artifact"' | grep -F '"name":"specte-sim"' |
      sed -n 's/.*"executable":"\([^"]*\)".*/\1/p' | tail -1)
  fi
  if [[ $brc -ne 0 ]] || printf '%s\n' "$bout" | grep -qE "^error"; then
    if printf '%s\n' "$bout" | grep -qE "^error"; then
      printf '%s\n' "$bout" | grep -E "^error" -A 6 | head -20 | tee -a "$LOG"
    else
      printf '%s\n' "$bout" | grep -vE '^\{|^$' | head -20 | tee -a "$LOG"
    fi
    fail "cargo build specte-sim (exit status $brc)"
  elif [[ -z $sim ]]; then
    fail "cargo build specte-sim (no executable named in build output)"
  elif [[ ! -x $sim ]]; then
    fail "cargo build specte-sim (executable missing or not runnable: $sim)"
  else
    run_robot "robot rust_sim" 900 env SPECTER_RUST_SIM="$sim" tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE \
      --outputdir build/robot-rust --variable SPECTER_TARGET:rust_sim tests/robot/generated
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
  step "Loopback: the device application on the host replays what the three executors judged (${GATE_LOOPBACKS:-4} loopbacks at once, the real wallet, a fresh card in each)"
  # The genuine loopback is the device application itself (specte-device::Session), built for
  # the host as the tests of rust/board are: the pin of rust/board applies where the directory
  # is, so RUSTUP_TOOLCHAIN is taken away, and --locked is for the lock of that workspace (#268).
  # The binary is the one cargo says it built, as the build of specte-sim is (#166). The card is
  # a fresh image for the run. The stories are those of the generated suites (one suite per story
  # file) and the verdicts are those of the three output.xml of this run, so the step is in mode
  # all only, where the three exist. GATE_LOOPBACKS is how many loopbacks run at once.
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
  # Last, with every executor's output.xml present: the committed port map must be
  # exactly what this gate run proves.
  step "port map rows are what this gate run proves"
  .venv/bin/python tools/gen_port_map.py --check | tee -a "$LOG" || fail "gen_port_map --check"
fi

RESULT="$([[ $rc -eq 0 ]] && echo PASS || echo FAIL)"
printf '\n== gate result: %s\n' "$RESULT"
echo "== gate result: $RESULT" >> "$LOG"
exit $rc
