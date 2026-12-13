#!/usr/bin/env bash
# The Robot step of tools/gate.sh that runs one Robot ("Robot: target=spec"), read from that
# file and run against a robot that is not there: does every run that must fail fail the gate,
# and does a run where every test passed pass it? (#166) The gate runs no step for a target
# rust_sim since 2026-12-13, and this says so.
#
#   tools/test_gate_robot_step.sh
#   KNOWN=1 tools/test_gate_robot_step.sh
#
# The fake robot prints what Robot printed, ends as Robot ended and sleeps when told; it keeps
# what it was asked and what it found. The functions and the constants of the gate are taken
# from before its first step, and the lines of each step from that step, so this checks the
# steps as they stand and not a copy of them. Bash and the coreutils are all it needs.
#
# The leg on the legacy simulator is not here. Since #186 it goes through tools/robot_shards.py,
# and tools/test_gate_legacy_step.sh runs that step with the real tool and a fake Robot.
#
# With KNOWN=1 a line that says `known` is a false green of today: the gate passes where it must
# fail. It is not a failure here, because the step is the gate's until its change lands, and that
# needs the owner's word (docs/research/experiments/2026-12-10-gate-false-greens.md). The day
# the gate fails that case, the test says so: the case is then made a check.
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
[[ -n $prologue && -n $(step_of "Robot: target=spec") ]] || { echo "test_gate_robot_step: the functions or the Robot steps are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work/.venv/bin" "$tmp/work/tools" "$tmp/work/build" "$tmp/work/rust"
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$tmp/work/tools/netns-exec"   # without the namespace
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
if [[ -n ${FAKE_ROBOT_SAW:-} ]]; then env | grep -E '^SPECTER_' | sort > "$FAKE_ROBOT_SAW"; fi
cat "${FAKE_ROBOT_OUT:-/dev/null}"
if [[ -n ${FAKE_ROBOT_HANG:-} ]]; then exec sleep 30; fi
exit "${FAKE_ROBOT_EXIT:-0}"
EOF
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
echo "cargo: the Robot steps of the gate build nothing; asked for: $*" >&2
exit 2
EOF
cat > "$tmp/bin/timeout" <<'EOF'
#!/usr/bin/env bash
# timeout as the step asks for it, in the time of a test: every limit is FAKE_TIMEOUT seconds
exec /usr/bin/timeout "${FAKE_TIMEOUT:-$1}" "${@:2}"
EOF
chmod +x "$tmp/work/.venv/bin/robot" "$tmp/bin/cargo" "$tmp/bin/timeout" "$tmp/work/tools/netns-exec"

# What Robot printed in the run of 2026-12-10T15:01 (its build/gate.log): one summary per suite
# (6 + 24 + 38 + 4), then the summary of the run.
SUITES=$'6 tests, 6 passed, 0 failed\n24 tests, 24 passed, 0 failed\n38 tests, 38 passed, 0 failed\n4 tests, 4 passed, 0 failed'
GOOD_RUN=$(printf '%s\n72 tests, 72 passed, 0 failed\n' "$SUITES")
FAIL_RUN=$'onboarding.recover :: First boot: recover the test mnemonic, host s... | FAIL |\nError: the host did not answer\n72 tests, 71 passed, 1 failed'
CRASH_RUN='OSError: [Errno 28] No space left on device'
SKIP_RUN=$'crawl.019 :: Recorded: Open SD card file                 | SKIP |\nTest skipped using '"'"'robot:skip'"'"' tag.\n72 tests, 71 passed, 0 failed, 1 skipped'
# for what the gate passes on today: a run that stopped after two suites, and one of no test
TWO_SUITES_RUN=$'6 tests, 6 passed, 0 failed\n24 tests, 24 passed, 0 failed'
ZERO_RUN='0 tests, 0 passed, 0 failed'
ONE_SUITE_RUN='6 tests, 6 passed, 0 failed'

# run_step OUTPUT-FILE EXIT : the status of the gate after that Robot step alone ran on that
# run. The step is given what the gate has there: the count of the dry run (EXPECT). With HANG
# set, robot sleeps and the timeout of the step ends it.
run_step() {
  (
    cd "$tmp/work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all
    export expect_tests="$EXPECT"
    export FAKE_ROBOT_OUT="$1" FAKE_ROBOT_EXIT="$2" FAKE_ROBOT_ARGS="$tmp/asked"
    export FAKE_ROBOT_FOUND="$tmp/found" FAKE_ROBOT_SAW="$tmp/saw"
    export FAKE_ROBOT_HANG="${HANG:-}" FAKE_TIMEOUT="${HANG:-}"
    rm -f "$tmp/asked" "$tmp/found" "$tmp/saw"
    printf '== an earlier step\n' > "$LOG"
    eval "$prologue"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}
file() { printf '%s\n' "$2" > "$tmp/$1.out"; echo "$tmp/$1.out"; }

cases=0; bad=0
check() {  # check TARGET NAME OUTPUT-FILE EXIT STATUS-WANTED (0 = the gate passes) [THE GATE'S LOG SAYS]...
  local target="$1" name="$2" out="$3" status="$4" wanted="$5" said was=$bad
  cases=$((cases + 1))
  step_src=$(step_of "Robot: target=$target")
  if [[ -z $step_src ]]; then
    bad=$((bad + 1)); echo "FAIL $target, $name: $gate has no step \"Robot: target=$target\""; return
  fi
  if run_step "$out" "$status"; then got=0; else got=1; fi
  HANG=
  if [[ $got -ne $wanted ]]; then
    bad=$((bad + 1))
    echo "FAIL $target, $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
  else
    for said in "${@:6}"; do
      if ! grep -qF -- "$said" "$tmp/gate.log"; then
        bad=$((bad + 1)); echo "FAIL $target, $name: the log of the gate does not say: $said"
      fi
    done
    [[ $bad -eq $was ]] && echo "ok   $target, $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
# known TARGET NAME OUTPUT-FILE EXIT : a case the gate passes on today where it must fail (a false
# green, #166). Said with KNOWN=1, and never a failure while the step is as it is; the day the
# gate fails it, the line says that the case must become a check.
known() {
  local target="$1" name="$2" out="$3" status="$4"
  [[ ${KNOWN:-} ]] || return 0
  cases=$((cases + 1))
  step_src=$(step_of "Robot: target=$target")
  if run_step "$out" "$status"; then
    echo "known $target, $name: the gate passes it today (a false green, #166)"
  else
    bad=$((bad + 1))
    echo "FAIL $target, $name: the gate fails it today, so it is no false green any more: make it a check"
  fi
  HANG=
}

EXPECT=72
for target in spec; do
  check "$target" "every test passed" "$(file good "$GOOD_RUN")" 0 0 "72 tests, 72 passed, 0 failed"
  EXPECT=1 check "$target" "one test passed (singular summary, dry run expected 1)" "$(file one_test '1 test, 1 passed, 0 failed')" 0 0 "1 test, 1 passed, 0 failed"
  check "$target" "1 test passed when dry run expected 72" "$tmp/one_test.out" 0 1 "GATE FAILED: robot $target (1 test, 1 passed, 0 failed; expected 72 tests from dry run)"
  check "$target" "one suite of the four ran, and the run ended" "$(file one "$ONE_SUITE_RUN")" 0 1 "GATE FAILED: robot $target (6 tests, 6 passed, 0 failed; expected 72 tests from dry run)"
  check "$target" "more tests ran than dry run expected" "$(file extra '73 tests, 73 passed, 0 failed')" 0 1 "GATE FAILED: robot $target (73 tests, 73 passed, 0 failed; expected 72 tests from dry run)"
  check "$target" "a test failed" "$(file fail "$FAIL_RUN")" 0 1 "GATE FAILED: robot $target"
  check "$target" "robot crashed before a summary" "$(file crash "$CRASH_RUN")" 70 1 "no summary" "GATE FAILED: robot $target (exit status 70)"
  check "$target" "robot exited 0 with no summary line" "$(file nosum 'All done without summary')" 0 1 "no summary" "GATE FAILED: robot $target (no summary line)"
  check "$target" "a test was skipped, and the run ended" "$(file skip "$SKIP_RUN")" 0 1 "GATE FAILED: robot $target"
  check "$target" "a test was skipped in robot_shards format" "$(file skip_shards '81 tests, 80 passed, 1 skipped, 0 failed')" 0 1 "81 tests, 80 passed, 1 skipped, 0 failed" "GATE FAILED: robot $target"
  check "$target" "Robot ran nothing (0 tests)" "$(file zero "$ZERO_RUN")" 0 1 "GATE FAILED: robot $target (0 tests ran:"
  check "$target" "summary has fewer passed than total with 0 failed" "$(file mismatch '72 tests, 70 passed, 0 failed')" 0 1 "GATE FAILED: robot $target"
  HANG=1 check "$target" "the timeout of the step ended Robot after two suites" "$(file two "$TWO_SUITES_RUN")" 0 1 "GATE FAILED: robot $target (exit status 124)"
  check "$target" "Robot ended with status 1 after a summary where every test passed" "$tmp/good.out" 1 1 "GATE FAILED: robot $target (exit status 1)"
  EXPECT="" check "$target" "dry run gave no count (expect_tests empty)" "$tmp/good.out" 0 1 "GATE FAILED: robot $target (no expected test count from dry run)"
  cases=$((cases + 1))
  if [[ ! -e $tmp/asked ]]; then
    echo "ok   $target, dry run gave no count: robot was not started"
  else
    bad=$((bad + 1)); echo "FAIL $target, dry run gave no count: robot was started"
  fi
  EXPECT=0 check "$target" "dry run gave 0 count (expect_tests=0)" "$tmp/good.out" 0 1 "GATE FAILED: robot $target (no expected test count from dry run)"

  # stale output files: what the run before left in the output directory is gone when robot starts
  out=$(run_step "$tmp/good.out" 0 && grep -A1 -- '--outputdir' "$tmp/asked" | tail -1)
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
done

# the gate runs no leg of rust_sim: there is no step for it, and the word is in none of the steps
cases=$((cases + 1))
named=$(grep -nE 'SPECTER_TARGET:rust_sim|SPECTER_RUST_SIM|specte-sim' "$gate" | grep -vE '^[0-9]+:[[:space:]]*#')
if [[ -z $(step_of "Robot: target=rust_sim") && -z $named ]]; then
  echo "ok   the gate has no step for rust_sim and names it in no step"
else
  bad=$((bad + 1)); echo "FAIL the gate has a step for rust_sim, or a step names it: ${named:-$(step_of "Robot: target=rust_sim")}"
fi

dry_src=$(step_of "the Robot suites in a dry run")
cases=$((cases + 1))
if [[ -z $dry_src ]]; then
  bad=$((bad + 1)); echo "FAIL dryrun step: $gate has no step \"the Robot suites in a dry run\""
else
  echo "ok   dryrun step is present in $gate"
  run_dry() {
    (
      cd "$tmp/work" || exit 2
      export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all expect_tests=999
      export FAKE_ROBOT_OUT="$1" FAKE_ROBOT_EXIT="$2" FAKE_ROBOT_ARGS="$tmp/asked"
      export FAKE_ROBOT_HANG="${HANG:-}" FAKE_TIMEOUT="${HANG:-}"
      rm -f "$tmp/asked" "$tmp/dry_expect"
      printf '== an earlier step\n' > "$LOG"
      eval "$prologue"
      eval "$dry_src" > /dev/null
      printf '%s' "${expect_tests:-}" > "$tmp/dry_expect"
      exit "$rc"
    )
  }
  check_dry() {
    local name="$1" out="$2" status="$3" wanted="$4" exp="$5" said was=$bad
    cases=$((cases + 1))
    if run_dry "$out" "$status"; then got=0; else got=1; fi
    HANG=
    local got_exp
    got_exp=$(cat "$tmp/dry_expect" 2>/dev/null || true)
    if [[ $got -ne $wanted ]]; then
      bad=$((bad + 1)); echo "FAIL dryrun, $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
    elif [[ $got_exp != "$exp" ]]; then
      bad=$((bad + 1)); echo "FAIL dryrun, $name: expect_tests='$got_exp', expected '$exp'"
    else
      for said in "${@:6}"; do
        if ! grep -qF -- "$said" "$tmp/gate.log"; then
          bad=$((bad + 1)); echo "FAIL dryrun, $name: the log of the gate does not say: $said"
        fi
      done
      [[ $bad -eq $was ]] && echo "ok   dryrun, $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails) (expect_tests='${got_exp}')"
    fi
  }
  check_dry "every suite dry-runs cleanly" "$tmp/good.out" 0 0 "72" "expected on every target: 72 tests, 72 passed, 0 failed"
  cases=$((cases + 1))
  if grep -qx -- "--dryrun" "$tmp/asked" && grep -A1 -- "--output" "$tmp/asked" | tail -1 | grep -qx -- "NONE"; then
    echo "ok   dryrun asks robot for --dryrun and --output NONE"
  else
    bad=$((bad + 1)); echo "FAIL dryrun did not ask robot for --dryrun and --output NONE"
  fi
  check_dry "singular 1 test dry-runs cleanly" "$tmp/one_test.out" 0 0 "1" "expected on every target: 1 test, 1 passed, 0 failed"
  check_dry "non-zero exit after good summary clears inherited expect_tests" "$tmp/good.out" 1 1 "" "GATE FAILED: robot dryrun (exit status 1)"
  check_dry "0 tests fails and clears inherited expect_tests" "$tmp/zero.out" 0 1 "" "GATE FAILED: robot dryrun (0 tests:"
  check_dry "failed test fails" "$tmp/fail.out" 0 1 "" "GATE FAILED: robot dryrun ("
  check_dry "skipped test (Robot format) fails" "$tmp/skip.out" 0 1 "" "GATE FAILED: robot dryrun ("
  check_dry "skipped test (shards format) fails" "$tmp/skip_shards.out" 0 1 "" "GATE FAILED: robot dryrun ("
  check_dry "passed fewer than total fails" "$tmp/mismatch.out" 0 1 "" "GATE FAILED: robot dryrun ("
  check_dry "no summary fails" "$tmp/nosum.out" 0 1 "" "GATE FAILED: robot dryrun (no summary line)"
  HANG=1 check_dry "timeout ends dryrun with status 124" "$tmp/two.out" 0 1 "" "GATE FAILED: robot dryrun (exit status 124)"
fi
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
