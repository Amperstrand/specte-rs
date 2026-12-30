#!/usr/bin/env bash
# tools/gate.sh from its first line to its last, on a tree where every tool it calls is a
# stand-in: does the gate say PASS in its three modes when every stand-in answers well, and FAIL
# when one of them does not? (#166)
#
#   tools/test_gate_end_to_end.sh
#
# Nothing here is the real gate: no cargo, no Robot and no simulator is started. The stand-ins
# print what the real ones print at their best, or what a case tells them to, and keep what they
# were asked. The script is the one of the checkout, copied; so this checks it as it stands.
# Bash and the coreutils are all it needs.
#
# The leg on the legacy simulator goes through tools/robot_shards.py since #186. Here that tool
# is a stand-in too, with the contract its own page names: it starts the Robot command the gate
# gives it after `--` (once: one Robot, whatever --robots says), keeps what Robot printed in the
# output directory it was given, and prints the line of the union last, in the shape of Robot's
# own summary, when Robot ended well and printed its summary; else no line in that shape, and
# status 1. It reads no output: that every test ran exactly once, and that the devices are of the
# executor the step names, is the real tool's, and tools/test_gate_legacy_step.sh tries it.
#
# The step of the loopback since 2026-12-12 is a stand-in too: the tool that makes the card and
# rust/board/tools/loopback_shadow.py are answered by the interpreter above, as a case tells
# them to, and the build of the loopback is answered by cargo. tools/test_gate_loopback_step.sh
# tries the step alone, with more cases.
#
# The gate runs no leg of rust_sim since 2026-12-13: its executors are the spec model, the legacy
# simulator and the loopback. Every case says that Robot was not asked for that target, and the
# stand-in of cargo refuses a build, as no step of the gate builds one.
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
[[ -f $gate ]] || { echo "test_gate_end_to_end: $gate is not there"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
work="$tmp/work"
mkdir -p "$work/tools" "$work/.venv/bin" "$work/build" "$work/rust/board" "$work/target/debug" "$tmp/bin" \
  "$work/tests/robot/generated" "$work/spec/stories"
cp "$gate" "$work/tools/gate.sh"
# the files of the tests of the tools (#342): a stand-in for each the list of the gate names (a
# gate without the list names none). The interpreter above answers for a file of Python by its
# name, so its stand-in is empty; a file of the shell is one that ends well.
for t in $(awk '/^tools_tests=\(/{p = 1; next} p && /^\)/{exit} p' "$work/tools/gate.sh" | sed -n 's/^ *"\([^" ]*\)"* *.*/\1/p'); do
  mkdir -p "$work/$(dirname "$t")"
  if [[ $t == *.sh ]]; then
    printf '#!/usr/bin/env bash\necho "3 of 3 cases"\n' > "$work/$t"
  else
    : > "$work/$t"
  fi
done
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$work/tools/netns-exec"   # without the namespace
# the build of the glue of the browser module (#607): a stand-in that keeps what it was asked,
# prints what a case tells it to and ends as told (the real script ends with 3, naming the tool
# the host has not). tools/test_gate_wasm_step.sh tries the step alone, with more cases.
mkdir -p "$work/tools/wasm-emulator"
cat > "$work/tools/wasm-emulator/build.sh" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "${FAKE_WASM_ASKED:-/dev/null}"
printf '%s\n' "${FAKE_WASM_OUT:-1234567 bytes: build/wasm-emulator/target/wasm32-unknown-unknown/release/specte_wasm.wasm}"
exit "${FAKE_WASM_EXIT:-0}"
EOF
cat > "$work/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
# the interpreter of the checkout, answering for every tool the gate calls by its name
printf '%s\n' "$*" >> "${FAKE_PY_ASKED:-/dev/null}"
# a file of the tests of the tools (#342), alone and verbose: as unittest is at its best, or as
# a case says of one file (FAKE_TOOLS_FAIL names it)
if [[ ${1:-} == */test_*.py && ${2:-} == -v ]]; then
  if [[ ${1:-} == "${FAKE_TOOLS_FAIL:-}" ]]; then
    printf 'test_one (...) ... FAIL\n\n----------------------------------------------------------------------\nRan 3 tests in 0.01s\n\nFAILED (failures=1)\n\n======================================================================\nFAIL: test_one (__main__.TheCase.test_one)\n----------------------------------------------------------------------\nTraceback (most recent call last):\nAssertionError: 1 != 2\n\n'
    exit 1
  fi
  printf 'test_one (...) ... ok\n\n----------------------------------------------------------------------\nRan 3 tests in 0.01s\n\nOK\n'
  exit 0
fi
if [[ ${1:-} == *sdcard.py ]]; then exit "${FAKE_CARD_EXIT:-0}"; fi
if [[ ${1:-} == *loopback_shadow.py ]]; then printf '%s\n' "${FAKE_LOOPBACK_OUT:-}"; exit "${FAKE_LOOPBACK_EXIT:-0}"; fi
if [[ ${1:-} == *robot_shards.py ]]; then
  # tools/robot_shards.py run: the stand-in the head of this file names
  [[ ${2:-} == run ]] || exit 0
  shift 2
  outdir=; sources=()
  while (( $# )); do
    [[ $1 == -- ]] && { shift; break; }
    case $1 in
      --outputdir) outdir=$2; shift 2 ;;
      --robots|--last|--executor) shift 2 ;;
      -h|--help) exit 0 ;;
      *) sources+=("$1"); shift ;;
    esac
  done
  mkdir -p "$outdir/shards"
  "$@" --outputdir "$outdir/shards/shard-0" --output "$outdir/shards/shard-0.xml" "${sources[@]}" \
    > "$outdir/shards/shard-0.txt" 2>&1
  code=$?
  last=$(grep -E '^[0-9]+ tests?, [0-9]+ passed, [0-9]+ failed' "$outdir/shards/shard-0.txt" | tail -1)
  if [[ -n $last && $code -eq 0 ]]; then
    echo "shard 1 of 1: $last; exit $code; 0.0 s"
    echo "$last"
    exit 0
  fi
  echo "shard 1 of 1: exit $code; the output of the Robot is not whole"
  echo "robot_shards: the output of the Robot is not whole; nothing stands for the run"
  exit 1
fi
for a in "$@"; do
  case "$a" in
    *compile_spec.py) echo "rust/model/spec.json up to date" ;;
    *legacy_map.py) echo "legacy 8eab8c3db924: 47 UX items -> ported 6, stubbed 30, specified 5, hardware-only 0, missing 6" ;;
    *coverage.py) echo "stories: 130" ;;
    *validate_spec.py) printf '%s\n' "$FAKE_VALIDATE_OUT"; exit "${FAKE_VALIDATE_EXIT:-0}" ;;
    *oracle_identity.py) if [[ -n ${FAKE_ORACLE_OUT:-} ]]; then printf '%s\n' "$FAKE_ORACLE_OUT"; fi; exit "${FAKE_ORACLE_EXIT:-0}" ;;
    *sim_identity.py) printf '%s\n' "$FAKE_IDENTITY_OUT"; exit "${FAKE_IDENTITY_EXIT:-0}" ;;
  esac
done
exit 0
EOF
cat > "$work/.venv/bin/robot" <<'EOF'
#!/usr/bin/env bash
# Robot: keeps what it was asked, prints what a case tells it to
printf '%s\n' "$*" >> "${FAKE_ROBOT_ASKED:-/dev/null}"
if [[ " $* " == *" --dryrun "* ]]; then printf '%s\n' "$FAKE_ROBOT_DRY"; exit "${FAKE_ROBOT_DRY_EXIT:-0}"; fi
case " $* " in
  *" SPECTER_TARGET:legacy_sim "*) printf '%s\n' "$FAKE_ROBOT_LEGACY"; exit "${FAKE_ROBOT_LEGACY_EXIT:-0}" ;;
esac
printf '%s\n' "$FAKE_ROBOT_OUT"
exit 0
EOF
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
# cargo: keeps what it was asked, prints what a case tells it to, ends as told
printf '%s\n' "$*" >> "${FAKE_CARGO_ASKED:-/dev/null}"
case " $* " in
  *" --example loopback "*) printf '%s\n' "$FAKE_CARGO_LOOPBACK"; exit "${FAKE_CARGO_LOOPBACK_EXIT:-0}" ;;
  *" test "*) printf '%s\n' "$FAKE_CARGO_TEST"; exit "${FAKE_CARGO_TEST_EXIT:-0}" ;;
  *" check "*) printf '%s\n' "${FAKE_CARGO_CHECK:-}"; exit "${FAKE_CARGO_CHECK_EXIT:-0}" ;;
esac
echo "cargo: not asked for this: $*" >&2
exit 2
EOF
chmod +x "$work/.venv/bin/python" "$work/.venv/bin/robot" "$tmp/bin/cargo" "$work/tools/netns-exec" "$work/tools/wasm-emulator/build.sh"
printf '#!/bin/sh\necho stand-in for the loopback the build made\n' > "$work/target/debug/loopback"
chmod +x "$work/target/debug/loopback"
# two suites and their story files: the step of the loopback takes its stories from the suites
for suite in recorded wallet_types_v1; do
  printf '*** Test Cases ***\n' > "$work/tests/robot/generated/$suite.robot"
  printf '{"stories": []}\n' > "$work/spec/stories/$suite.json"
done

# what the real ones print at their best, from the run of 2026-12-10T15:01 (build/gate.log)
SUITES=$'6 tests, 6 passed, 0 failed\n24 tests, 24 passed, 0 failed\n38 tests, 38 passed, 0 failed\n4 tests, 4 passed, 0 failed'
GOOD_RUN=$(printf '%s\n72 tests, 72 passed, 0 failed\n' "$SUITES")
export FAKE_ROBOT_DRY="$GOOD_RUN" FAKE_ROBOT_OUT="$GOOD_RUN" FAKE_ROBOT_LEGACY="$GOOD_RUN"
export FAKE_ROBOT_LEGACY_EXIT=0 FAKE_ROBOT_DRY_EXIT=0
export FAKE_VALIDATE_OUT='spec: 108 states, 272 transitions, 22 menus, 23 screen templates, 18 host commands, 130 stories
integrity errors: 0, stories failed: 0/130' FAKE_VALIDATE_EXIT=0
export FAKE_CARGO_TEST=$'test result: ok. 31 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.10s\ntest result: ok. 2334 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.86s' FAKE_CARGO_TEST_EXIT=0
export FAKE_ORACLE_OUT='oracle.spec_names: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (rust/model/spec.json, spec/theme.json)
oracle.legacy_tree: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (/root/src/worktrees/specter-diy-oracle-fa39eb7: src, manifests and f469-disco clean, frozen current)
oracle.simulator_names: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (frozen application, asked of the simulator)
oracle.binary: sha256 110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0 (/root/src/worktrees/specter-diy-oracle-fa39eb7/bin/micropython_unix, 2592184 bytes, built 2026-12-12 22:19)
oracle: agree' FAKE_ORACLE_EXIT=0
export FAKE_CARGO_LOOPBACK="{\"reason\":\"compiler-artifact\",\"package_id\":\"specte-device\",\"target\":{\"kind\":[\"example\"],\"name\":\"loopback\"},\"executable\":\"$work/target/debug/loopback\",\"fresh\":true}" FAKE_CARGO_LOOPBACK_EXIT=0
# what the tool of the loopback prints at its best (its run of 2026-12-12, with the counts of the
# stand-ins): its table, then the line of the whole run
GOOD_LOOPBACK="file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs
-----------------------------------------------------------------------------------------------
TOTAL                          72        72       0       0        72      72      0      0   208.3
total 208.3 s, exit 0"
FAILED_LOOPBACK="file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs
-----------------------------------------------------------------------------------------------
TOTAL                          72        71       0       1        72      72      0      0   208.3
; failed: crawl.003: step 3 click: Next is not a button
total 208.3 s, exit 1"
export FAKE_LOOPBACK_OUT="$GOOD_LOOPBACK" FAKE_LOOPBACK_EXIT=0
export FAKE_IDENTITY_OUT='legacy simulator: /root/src/specter-diy, frozen application
binary: sha256 38c55f9d97c4f639a44ce713ae129f31b1453c59a5483fe4da533d3b122af03e, 2588088 bytes
firmware: fa39eb7f9787, the commit the frozen application names
spec names: 8eab8c3db924: drift' FAKE_IDENTITY_EXIT=0

# run_gate [MODE] : the exit status of the gate; its log in $tmp/work/build/gate.log
run_gate() {
  (
    cd "$work" || exit 2
    export PATH="$tmp/bin:$PATH" FAKE_PY_ASKED="$tmp/py.asked" FAKE_ROBOT_ASKED="$tmp/robot.asked" FAKE_CARGO_ASKED="$tmp/cargo.asked" FAKE_WASM_ASKED="$tmp/wasm.asked"
    : > "$tmp/py.asked"; : > "$tmp/robot.asked"; : > "$tmp/cargo.asked"; : > "$tmp/wasm.asked"
    if [[ $# -eq 0 ]]; then
      bash tools/gate.sh > "$tmp/console" 2>&1
    else
      bash tools/gate.sh "$1" > "$tmp/console" 2>&1
    fi
  )
}
asked() { grep -cF -- "$1" "$tmp/robot.asked"; }   # how many Robot runs were asked for this

cases=0; bad=0
# ask_of TARGET : what a Robot run of that target is asked. spec is the default of the suites, so
# its run names no variable: it is known by its output directory.
ask_of() { case "$1" in spec) echo "build/robot-spec" ;; *) echo "SPECTER_TARGET:$1 " ;; esac; }
check() {  # check NAME MODE STATUS-WANTED RESULT-WANTED [TARGET | -TARGET]...
  #   TARGET: Robot ran on it; -TARGET: Robot was not asked to
  local name="$1" mode="$2" wanted="$3" result="$4" target got last problems=()
  cases=$((cases + 1))
  if [[ $mode == "<default>" ]]; then
    if run_gate; then got=0; else got=$?; fi
  else
    if run_gate "$mode"; then got=0; else got=$?; fi
  fi
  last=$(grep -E '^== gate result:' "$work/build/gate.log" | tail -1)
  [[ $got -eq $wanted ]] || problems+=("the gate ends with status $got, it must end with $wanted")
  [[ $last == "== gate result: $result" ]] || problems+=("the last result line of its log is '${last:-none}', it must be '== gate result: $result'")
  for target in "${@:5}"; do
    if [[ $target == -?* ]]; then
      [[ $(asked "$(ask_of "${target#-}")") -eq 0 ]] || problems+=("Robot was asked for target ${target#-}")
    else
      [[ $(asked "$(ask_of "$target")") -ge 1 ]] || problems+=("Robot was not asked for target $target")
    fi
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: $last, status $got"
  fi
}
check "mode all, every stand-in answers well" all 0 PASS spec legacy_sim
check "mode quick, every stand-in answers well" quick 0 PASS spec -legacy_sim
check "mode legacy, every stand-in answers well" legacy 0 PASS -spec legacy_sim
# the tests of the tools (#342): one line for each file of the list; a file that fails is named
# by the gate, and a file that needs what the mode does not give is skipped, and said so
FAKE_TOOLS_FAIL=tools/test_regen.py check "a test of the tools fails: the gate is red and names the file" all 1 FAIL spec legacy_sim
if grep -qE "^FAILED +tools/test_regen\.py \(exit status 1: FAIL: test_one\)$" "$work/build/gate.log" \
    && grep -qF "GATE FAILED: tools tests (1 of " "$work/build/gate.log"; then
  echo "ok   the log of the gate names the file of the tests of the tools that failed"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the file of the tests of the tools that failed"
fi
cases=$((cases + 1))
run_gate quick
cases=$((cases + 1))
if grep -qF "skipped, because the gate builds no loopback in mode quick: rust/board/tools/test_sdcard.py" "$work/build/gate.log" \
    && grep -qF "skipped, because the gate asks nothing of the legacy oracle in mode quick: tools/specgen/test_identity.py" "$work/build/gate.log" \
    && grep -qE "^ok +tools/specgen/test_card_files\.py \(3 tests, " "$work/build/gate.log"; then
  echo "ok   mode quick says of each file of the tests of the tools that needs the loopback or the oracle that it was skipped, and why"
else
  bad=$((bad + 1)); echo "FAIL mode quick does not say why the files of the tests of the tools that need the loopback or the oracle were skipped"
fi
# the glue of the browser module (#607): built in mode all where the host can; a build that fails
# with the tools there is red; a host that cannot says why and passes, the file of the module's
# tests running on the tree; no build of it in the other modes
FAKE_WASM_EXIT=1 FAKE_WASM_OUT='error: could not compile `specte-wasm` (lib) due to 3 previous errors' \
  check "the build of the glue fails with the tools there: the gate is red" all 1 FAIL spec legacy_sim
cases=$((cases + 1))
if grep -qF "GATE FAILED: wasm glue (build.sh --nodejs exit status 1)" "$work/build/gate.log" \
    && grep -qF 'error: could not compile `specte-wasm`' "$work/build/gate.log"; then
  echo "ok   the log of the gate names the build of the glue that failed, and its error"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the build of the glue that failed"
fi
FAKE_WASM_EXIT=3 FAKE_WASM_OUT='no clang for the C of secp256k1-sys: set CC_wasm32_unknown_unknown' \
  check "the host cannot build the glue: the step says why, and the gate passes" all 0 PASS spec legacy_sim
cases=$((cases + 1))
if grep -qF 'skipped, no clang for the C of secp256k1-sys: set CC_wasm32_unknown_unknown: the glue of the browser module' "$work/build/gate.log" \
    && grep -qE '^ok +rust/board/tools/test_wasm_emulator\.py \(3 tests, ' "$work/build/gate.log"; then
  echo "ok   without the glue the file of the module's tests still runs, on the tree"
else
  bad=$((bad + 1)); echo "FAIL without the glue the step does not say why, or the file of the module's tests does not run"
fi
unset FAKE_WASM_EXIT FAKE_WASM_OUT
run_gate quick
cases=$((cases + 1))
if [[ ! -s $tmp/wasm.asked ]] && ! grep -qF '== wasm: ' "$work/build/gate.log"; then
  echo "ok   mode quick builds no glue of the browser module"
else
  bad=$((bad + 1)); echo "FAIL mode quick builds the glue of the browser module"
fi
FAKE_ROBOT_LEGACY=${SUITES}$'\n72 tests, 71 passed, 1 failed' check "a story fails on legacy_sim" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: robot legacy_sim" "$work/build/gate.log"; then
  echo "ok   the log of the gate names the step that failed"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the step that failed"
fi
cases=$((cases + 1))
FAKE_VALIDATE_EXIT=1 check "false green refused: validate_spec exits 1 after good summary" quick 1 FAIL spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: validate_spec (exit status 1)" "$work/build/gate.log"; then
  echo "ok   the log of the gate names validate_spec exit status 1"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name validate_spec exit status 1"
fi
cases=$((cases + 1))
# the gate runs no leg of rust_sim: in every mode nothing builds specte-sim, no Robot runs on
# that target, its output directory is asked of no one, and its log has no heading for it
for mode in all quick legacy; do
  run_gate "$mode"
  cases=$((cases + 1))
  if ! grep -qF "specte-sim" "$tmp/cargo.asked" && ! grep -qF "SPECTER_TARGET:rust_sim" "$tmp/robot.asked" \
      && ! grep -qF "robot-rust" "$tmp/robot.asked" && ! grep -qF "== Robot: target=rust_sim" "$work/build/gate.log"; then
    echo "ok   mode $mode asks for no build of specte-sim and no Robot run on rust_sim"
  else
    bad=$((bad + 1)); echo "FAIL mode $mode builds specte-sim or runs Robot on rust_sim"
  fi
done
cases=$((cases + 1))
FAKE_ROBOT_OUT="0 tests, 0 passed, 0 failed" check "false green refused: Robot reports 0 tests" quick 1 FAIL spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: robot spec (0 tests ran:" "$work/build/gate.log"; then
  echo "ok   the log of the gate names robot spec 0 tests ran"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name robot spec 0 tests ran"
fi
cases=$((cases + 1))
FAKE_ROBOT_OUT="6 tests, 6 passed, 0 failed" check "false green refused: partial Robot run (6 of 72) fails on spec" quick 1 FAIL spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: robot spec (6 tests, 6 passed, 0 failed; expected 72 tests from dry run)" "$work/build/gate.log"; then
  echo "ok   the log of the gate names the dry-run count mismatch on spec"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the dry-run count mismatch on spec"
fi
cases=$((cases + 1))
FAKE_ROBOT_LEGACY="6 tests, 6 passed, 0 failed" check "false green refused: partial Robot run (6 of 72) fails on legacy_sim" legacy 1 FAIL -spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: robot legacy_sim (6 tests, 6 passed, 0 failed; expected 72 tests from dry run)" "$work/build/gate.log"; then
  echo "ok   the log of the gate names the dry-run count mismatch on legacy_sim"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the dry-run count mismatch on legacy_sim"
fi
cases=$((cases + 1))
FAKE_ROBOT_DRY_EXIT=1 check "dry run fails (exit 1): no target Robot runs" all 1 FAIL -spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: robot dryrun (exit status 1)" "$work/build/gate.log" \
    && grep -qF "GATE FAILED: robot spec (no expected test count from dry run)" "$work/build/gate.log"; then
  echo "ok   the log of the gate names dryrun exit status 1 and blocks Robot targets"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name dryrun exit status 1"
fi
cases=$((cases + 1))
FAKE_ROBOT_DRY="0 tests, 0 passed, 0 failed" check "dry run reports 0 tests: no target Robot runs" quick 1 FAIL -spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: robot dryrun (0 tests:" "$work/build/gate.log"; then
  echo "ok   the log of the gate names dryrun 0 tests"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name dryrun 0 tests"
fi
cases=$((cases + 1))
FAKE_ORACLE_EXIT=1 FAKE_ORACLE_OUT='oracle: DIFFERS: mismatch' check "oracle identity fails (exit 1): legacy_sim does not run" legacy 1 FAIL -spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: oracle identity (exit status 1)" "$work/build/gate.log" \
    && grep -qF "GATE FAILED: robot legacy_sim (the oracle was not identified)" "$work/build/gate.log"; then
  echo "ok   the log of the gate names oracle identity exit 1 and refuses legacy_sim"
else
  bad=$((bad + 1));   echo "FAIL the log of the gate does not name oracle identity exit 1 and legacy_sim refusal"
fi
cases=$((cases + 1))
FAKE_ORACLE_EXIT=1 check "false green refused: oracle identity exits 1 after a complete agreeing answer: legacy_sim does not run" legacy 1 FAIL -spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: oracle identity (exit status 1)" "$work/build/gate.log" \
    && grep -qF "GATE FAILED: robot legacy_sim (the oracle was not identified)" "$work/build/gate.log"; then
  echo "ok   the log of the gate holds oracle identity to its exit status, not to its answer alone"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate did not hold oracle identity to its exit status"
fi
cases=$((cases + 1))
FAKE_ORACLE_OUT="" FAKE_ORACLE_EXIT=0 check "false green refused: oracle identity exits 0 with empty output and blocks legacy_sim" legacy 1 FAIL -spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: oracle identity (its answer names no file and no digest)" "$work/build/gate.log" \
    && grep -qF "GATE FAILED: robot legacy_sim (the oracle was not identified)" "$work/build/gate.log"; then
  echo "ok   the log of the gate refuses silent exit 0 from oracle identity"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate did not refuse silent exit 0 from oracle identity"
fi
cases=$((cases + 1))
FAKE_ORACLE_OUT='oracle.spec_names: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (rust/model/spec.json, spec/theme.json)
oracle.legacy_tree: fa39eb7f9787c59a2a7f47e7970b2f281be606cd (/root/src/worktrees/specter-diy-oracle-fa39eb7: src, manifests and f469-disco clean, frozen current)
oracle.simulator_names: not asked
oracle.binary: sha256 110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0 (/root/src/worktrees/specter-diy-oracle-fa39eb7/bin/micropython_unix, 2592184 bytes, built 2026-12-12 22:19)
oracle: agree on what was read (the simulator was not asked)' check "false green refused: oracle identity --no-ask output blocks legacy_sim" all 1 FAIL spec -rust_sim -legacy_sim
if grep -qF "GATE FAILED: oracle identity (its answer names no commit of a frozen application, asked of the simulator)" "$work/build/gate.log"; then
  echo "ok   the log of the gate refuses --no-ask output from oracle identity"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate did not refuse --no-ask output from oracle identity"
fi
cases=$((cases + 1))
check "omitted mode defaults to all" "<default>" 0 PASS spec -rust_sim legacy_sim
for bad_mode in bogus "" --help; do
  label=${bad_mode:-<empty>}
  check "unknown mode '$label' fails before anything runs" "$bad_mode" 1 FAIL -spec -rust_sim -legacy_sim
  if grep -qF "GATE FAILED: unknown mode '$bad_mode': all, quick or legacy" "$work/build/gate.log" \
      && [[ ! -s $tmp/py.asked && ! -s $tmp/robot.asked && ! -s $tmp/cargo.asked ]]; then
    echo "ok   unknown mode '$label': logged the reason and ran no tool"
  else
    bad=$((bad + 1)); echo "FAIL unknown mode '$label': missing log line or a tool ran"
  fi
  cases=$((cases + 1))
done
# the step of the loopback: in mode all, and in no other mode
check "mode all runs the loopback, every stand-in answers well" all 0 PASS spec -rust_sim legacy_sim
if awk '/^== Loopback: /{p = 1} /^== port map rows/{p = 0} p' "$work/build/gate.log" | grep -qxF "72 tests, 72 passed, 0 failed" \
    && grep -qF "loopback_shadow.py --loopback $work/target/debug/loopback" "$tmp/py.asked" \
    && grep -qF -- "--gate-dir build --stories spec/stories/recorded.json spec/stories/wallet_types_v1.json" "$tmp/py.asked"; then
  cases=$((cases + 1)); echo "ok   mode all: the loopback replays the stories of the suites beside the verdicts of this run, and the log of the gate counts it"
else
  bad=$((bad + 1)); echo "FAIL mode all: the step of the loopback did not run as it must"
fi
check "mode quick does not run the loopback" quick 0 PASS spec -rust_sim -legacy_sim
if grep -qF "rust/board/tools/loopback_shadow.py --loopback" "$tmp/py.asked" || grep -qF "== Loopback: " "$work/build/gate.log"; then
  bad=$((bad + 1)); echo "FAIL mode quick runs the loopback, where the verdicts of the two Robot executors are not all there"
else
  cases=$((cases + 1)); echo "ok   mode quick does not ask the loopback"
fi
check "mode legacy does not run the loopback" legacy 0 PASS -spec -rust_sim legacy_sim
if grep -qF "rust/board/tools/loopback_shadow.py --loopback" "$tmp/py.asked" || grep -qF "== Loopback: " "$work/build/gate.log"; then
  bad=$((bad + 1)); echo "FAIL mode legacy runs the loopback, where the verdicts of the two Robot executors are not all there"
else
  cases=$((cases + 1)); echo "ok   mode legacy does not ask the loopback"
fi
FAKE_LOOPBACK_OUT="$FAILED_LOOPBACK" FAKE_LOOPBACK_EXIT=1 check "a story fails on the loopback" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: loopback (exit status 1)" "$work/build/gate.log" && grep -qF "; failed: crawl.003: step 3 click: Next is not a button" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names the step that failed and the story that failed in it"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the loopback step and the story"
fi
FAKE_LOOPBACK_EXIT=2 check "the verdicts of the loopback differ from those of the executors" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: loopback (exit status 2)" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names loopback exit status 2"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name loopback exit status 2"
fi
FAKE_LOOPBACK_OUT="not a run: gate output.xml missing under build" FAKE_LOOPBACK_EXIT=3 check "the loopback has no run of the two Robot executors to stand beside" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: loopback (exit status 3)" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names loopback exit status 3"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name loopback exit status 3"
fi
FAKE_LOOPBACK_OUT="$FAILED_LOOPBACK" check "false green refused: the tool of the loopback exits 0 but its row says a story failed" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: loopback (72 tests, 71 passed, 1 failed)" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names the counts of the loopback"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the counts of the loopback"
fi
FAKE_LOOPBACK_OUT="" check "false green refused: the tool of the loopback exits 0 and prints no table" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: loopback (no summary row" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names loopback no summary row"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name loopback no summary row"
fi
FAKE_CARGO_LOOPBACK="" FAKE_CARGO_LOOPBACK_EXIT=137 check "false green refused: the build of the loopback is killed (exit 137)" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: cargo build loopback (exit status 137)" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names cargo build loopback exit status 137"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name cargo build loopback exit status 137"
fi
FAKE_CARD_EXIT=1 check "false green refused: the card of the loopback is not made" all 1 FAIL spec -rust_sim legacy_sim
if grep -qF "GATE FAILED: loopback (no card image: sdcard.py make)" "$work/build/gate.log"; then
  cases=$((cases + 1)); echo "ok   the log of the gate names the card that was not made"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not name the card that was not made"
fi
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
