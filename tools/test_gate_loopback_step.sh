#!/usr/bin/env bash
# The step "Loopback:" of tools/gate.sh, read from that file and run against a cargo and an
# interpreter that answer as they are told: does the gate pass where the loopback replayed what
# the two Robot executors judged (the spec model and the legacy simulator) and every story
# passed, and fail for every run that must fail? (#266, #278, #279) The build of the loopback is
# tried here as the build of the simulator was (#166): the binary the tool is given is the one
# cargo says it built, and a build that fails fails the step.
#
#   tools/test_gate_loopback_step.sh
#
# The fake python keeps what it was asked: for the tool that makes the card it ends as told, and
# for the tool of the shadow it prints what a case tells it to (the table of the tool, with the
# lines that name a story) and ends as told. The functions and the constants of the gate are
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
step_src=$(step_of "Loopback: ")
[[ -n $prologue && -n $step_src ]] || { echo "test_gate_loopback_step: the functions or the step are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
work="$tmp/work"
mkdir -p "$tmp/bin" "$work/.venv/bin" "$work/tools" "$work/rust/board" "$work/target/debug" \
  "$work/tests/robot/generated" "$work/spec/stories"
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$work/tools/netns-exec"   # without the namespace
built="$work/target/debug/loopback"
printf '#!/bin/sh\necho the file the build made\n' > "$built"
chmod +x "$built"
nonexec="$work/target/debug/loopback-nonexec"
printf '#!/bin/sh\necho not executable\n' > "$nonexec"
chmod -x "$nonexec"
# the six suites the gate runs, and a story file for each: the step takes its stories from the first
for suite in divergences_v1 legacy_v1 qr_payloads_v1 recorded wallet_types_v1 ways_back_v1; do
  printf '*** Test Cases ***\n' > "$work/tests/robot/generated/$suite.robot"
  printf '{"stories": []}\n' > "$work/spec/stories/$suite.json"
done
cat > "$work/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
# the interpreter of the step: keeps what it was asked; the tool that makes the card ends as it
# is told, and the tool of the shadow prints what it is told and ends as it is told
printf '%s\n' "$*" >> "${FAKE_PY_ASKED:-/dev/null}"
if [[ ${1:-} == *sdcard.py ]]; then exit "${FAKE_CARD_EXIT:-0}"; fi
if [[ ${1:-} == *loopback_shadow.py ]]; then
  [[ -n ${FAKE_SLEEP:-} ]] && sleep "$FAKE_SLEEP"
  printf '%s\n' "${FAKE_LOOPBACK_OUT:-}"
  exit "${FAKE_LOOPBACK_EXIT:-0}"
fi
exit 0
EOF
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
# a build that keeps what it was asked, prints what it was told and ends as it was told
printf '%s\n' "$*" >> "${FAKE_CARGO_ARGS:-/dev/null}"
printf '%s\n' "${RUSTUP_TOOLCHAIN-<unset>}" >> "${FAKE_CARGO_ENV:-/dev/null}"
printf '%s\n' "$FAKE_CARGO_OUT"
exit "${FAKE_CARGO_EXIT:-0}"
EOF
cat > "$tmp/bin/timeout" <<'EOF'
#!/usr/bin/env bash
# timeout as the step asks for it, in the time of a test: every limit is FAKE_TIMEOUT seconds
exec /usr/bin/timeout "${FAKE_TIMEOUT:-$1}" "${@:2}"
EOF
chmod +x "$work/.venv/bin/python" "$tmp/bin/cargo" "$tmp/bin/timeout" "$work/tools/netns-exec"

# what the build of the loopback says, with the executable it names
artifact() {
  printf '%s\n' \
    '{"reason":"compiler-artifact","package_id":"specte-device","target":{"kind":["lib"],"name":"specte-device"},"executable":null,"fresh":true}' \
    '{"reason":"compiler-artifact","package_id":"specte-device","target":{"kind":["example"],"crate_types":["bin"],"name":"loopback"},"executable":"'"$1"'","fresh":true}' \
    '{"reason":"build-finished","success":true}'
}
# what the tool of the shadow prints, with the counts a case gives it: its table, whose TOTAL
# row is what the step judges, then the lines a case names, then the line of the whole run
table() {  # table STORIES PASSED SKIPPED FAILED JUDGED EXIT-CODE [LINE...]
  local stories=$1 passed=$2 skip=$3 failed=$4 judged=$5 code=$6
  shift 6
  printf '%s\n' \
    "file                     stories  lb_pass lb_skip lb_fail  gate_in g_pass g_fail differ    secs" \
    "-----------------------------------------------------------------------------------------------" \
    "recorded.json                 $stories        $passed       $skip       $failed        $judged      $passed      0      0    49.5" \
    "-----------------------------------------------------------------------------------------------" \
    "TOTAL                         $stories        $passed       $skip       $failed        $judged      $passed      0      0   208.3" \
    "$@" "total 208.3 s, exit $code"
}
GOOD=$(table 109 109 0 0 109 0)

# run_step [VAR=value...] : the status of the gate after the step alone ran
run_step() {
  (
    cd "$work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all
    export FAKE_PY_ASKED="$tmp/asked" FAKE_CARGO_ARGS="$tmp/cargo.args" FAKE_CARGO_ENV="$tmp/cargo.env"
    if [[ -v COUT ]]; then export FAKE_CARGO_OUT="$COUT"; else export FAKE_CARGO_OUT="$(artifact "$built")"; fi
    export FAKE_CARGO_EXIT="${CEXIT:-0}"
    export FAKE_LOOPBACK_OUT="$lout" FAKE_LOOPBACK_EXIT="${lexit:-0}"
    export RUSTUP_TOOLCHAIN=stable
    # a case that names no knob must find none: the gate that runs this file may have
    # been started with GATE_LOOPBACKS=2 or GATE_ROBOTS=1, and that is not this case's
    unset GATE_ROBOTS GATE_LOOPBACKS
    if (( $# > 0 )); then export "$@"; fi
    rm -f "$tmp/asked" "$tmp/cargo.args" "$tmp/cargo.env"
    rm -rf "$work/build"
    # what an earlier step left in the log of the gate: a line that says a whole suite passed
    printf '== an earlier step\n109 tests, 109 passed, 0 failed\n' > "$LOG"
    eval "$prologue"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}

cases=0; bad=0
SAID=()
check() {  # check NAME TOOL-OUTPUT TOOL-EXIT STATUS-WANTED (0 = the gate passes) TOOL-ASKED(yes|no) [VAR=value...]
  #   what the log of the gate must say: each word of SAID. COUT and CEXIT say what the build
  #   printed and how it ended, when they are not the good build.
  local name="$1" said problems=()
  lout="$2" lexit="$3" wanted=$4 asked=$5
  shift 5
  cases=$((cases + 1))
  if run_step "$@"; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
  fi
  local ran=no; grep -qF loopback_shadow.py "$tmp/asked" 2>/dev/null && ran=yes
  if [[ $ran != "$asked" ]]; then
    problems+=("the tool of the shadow $([[ $ran == yes ]] && echo 'is asked to run' || echo 'is not asked to run'), it must $([[ $asked == yes ]] && echo be || echo 'not be')")
  fi
  for said in "${SAID[@]}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  SAID=()
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

SAID=("109 tests, 109 passed, 0 failed")
check "the loopback replayed what the gate judged, and every story passed" "$GOOD" 0 0 yes
lout="$GOOD" lexit=0; run_step > /dev/null
cases=$((cases + 1))
# the line an earlier step left is before the heading of the step: the one after it is the step's own
if [[ $(awk '/^== Loopback: /{p = 1} p' "$tmp/gate.log" | grep -cxF "109 tests, 109 passed, 0 failed") -eq 1 ]]; then
  echo "ok   the line of the step is in the log once, under its heading"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not hold the line of the step exactly once, under its heading"
fi
for need in "build -q --locked -p specte-device --example loopback --target x86_64-unknown-linux-gnu" \
    "--message-format=json-render-diagnostics"; do
  cases=$((cases + 1))
  if grep -qF -- "$need" "$tmp/cargo.args"; then echo "ok   the step asks cargo for: $need"
  else bad=$((bad + 1)); echo "FAIL the step does not ask cargo for: $need (got: $(cat "$tmp/cargo.args"))"; fi
done
cases=$((cases + 1))
if [[ $(cat "$tmp/cargo.env") == "<unset>" ]]; then
  echo "ok   the step unsets RUSTUP_TOOLCHAIN, so the pin of rust/board applies"
else
  bad=$((bad + 1)); echo "FAIL the step saw RUSTUP_TOOLCHAIN=$(cat "$tmp/cargo.env")"
fi
cases=$((cases + 1))
if grep -qF -- "rust/board/tools/sdcard.py make build/loopback-shadow/card.img --size 8" "$tmp/asked"; then
  echo "ok   the card is a fresh image the step makes for the run"
else
  bad=$((bad + 1)); echo "FAIL the card is not made as the step says (got: $(head -1 "$tmp/asked"))"
fi
asked=$(grep -F loopback_shadow.py "$tmp/asked")
for need in "--loopback $built --sd build/loopback-shadow/card.img --gate-dir build" \
    "--stories spec/stories/divergences_v1.json spec/stories/legacy_v1.json spec/stories/qr_payloads_v1.json spec/stories/recorded.json spec/stories/wallet_types_v1.json spec/stories/ways_back_v1.json" \
    "--shards 4 --pacing events --out build/loopback-shadow"; do
  cases=$((cases + 1))
  if [[ $asked == *"$need"* ]]; then echo "ok   the tool of the shadow is asked: $need"
  else bad=$((bad + 1)); echo "FAIL the tool of the shadow is not asked: $need (got: $asked)"; fi
done
cases=$((cases + 1))
if grep -qF "lb_pass lb_skip lb_fail" "$tmp/gate-loopback.log" 2>/dev/null; then
  echo "ok   the whole output of the tool is kept in the log of the loopback (build/gate-loopback.log in the gate)"
else
  bad=$((bad + 1)); echo "FAIL the log of the loopback does not hold the output of the tool"
fi

SAID=("; failed: wallet_types.taproot_recommended: step 2 click: the button is not there" "109 tests, 108 passed, 1 failed" "GATE FAILED: loopback (exit status 1)")
check "a story failed on the loopback: the line of the tool, the counts, and the gate fails" \
  "$(table 109 108 0 1 109 1 '; failed: wallet_types.taproot_recommended: step 2 click: the button is not there')" 1 1 yes
SAID=("; differs: crawl.003: gate pass on legacy_sim, spec, loopback fail" "GATE FAILED: loopback (exit status 2)")
check "the verdicts differ: exit 2, and the story is named in the log" \
  "$(table 109 108 0 1 109 2 '; differs: crawl.003: gate pass on legacy_sim, spec, loopback fail')" 2 1 yes
NOT_A_RUN="not a run: gate output.xml missing under build (robot-legacy/output.xml): the gate did not run on spec, legacy_sim"
SAID=("$NOT_A_RUN" "GATE FAILED: loopback (exit status 3)")
check "not a run: one of the two outputs is missing" "$NOT_A_RUN" 3 1 yes
SAID=("GATE FAILED: loopback (109 tests, 108 passed, 1 failed)")
check "the tool exits 0 but its row says that a story failed" "$(table 109 108 0 1 109 0)" 0 1 yes
SAID=("GATE FAILED: loopback (109 tests, 108 passed, 1 skipped, 0 failed)")
check "the tool exits 0 but its row says that a story was skipped" "$(table 109 108 1 0 109 0)" 0 1 yes
SAID=("GATE FAILED: loopback (no summary row")
check "the tool exits 0 and prints no table" "nothing came of it" 0 1 yes
SAID=("GATE FAILED: loopback (0 stories ran: 0 tests, 0 passed, 0 failed)")
check "the tool exits 0 and ran no story" "$(table 0 0 0 0 0 0)" 0 1 yes
SAID=("GATE FAILED: loopback (169 stories ran, and the gate judged 109: 169 tests, 169 passed, 0 failed)")
check "the tool ran more stories than the gate judged" "$(table 169 169 0 0 109 0)" 0 1 yes
SAID=("GATE FAILED: loopback (109 stories ran, and the gate judged 72: 109 tests, 109 passed, 0 failed)")
check "the tool ran fewer stories than the gate judged" "$(table 109 109 0 0 72 0)" 0 1 yes
SAID=("GATE FAILED: loopback (exit status 124)")
check "the tool was killed by the limit of the step after it printed its table" "$GOOD" 0 1 yes FAKE_SLEEP=5 FAKE_TIMEOUT=1

COUT='error: could not compile `specte-device` (example "loopback") due to 1 previous error' CEXIT=101
SAID=("error: could not compile" "GATE FAILED: cargo build loopback (exit status 101)")
check "the build prints an error line" "$COUT" 0 1 no
COUT="bash: cargo: command not found" CEXIT=127
SAID=("GATE FAILED: cargo build loopback (exit status 127)")
check "the build where cargo is missing (exit 127)" "$COUT" 0 1 no
COUT="" CEXIT=137
SAID=("GATE FAILED: cargo build loopback (exit status 137)")
check "a build that dies with exit 137 without a line that begins with error" "$COUT" 0 1 no
COUT='error: could not compile `specte-device` (example "loopback")' CEXIT=0
SAID=("GATE FAILED: cargo build loopback (exit status 0)")
check "the build exits 0 but prints an error line" "$COUT" 0 1 no
COUT="" CEXIT=0
SAID=("GATE FAILED: cargo build loopback (no executable named in build output)")
check "the build exits 0 without naming a loopback executable" "$COUT" 0 1 no
COUT=$(artifact "$work/target/debug/missing-loopback") CEXIT=0
SAID=("GATE FAILED: cargo build loopback (executable missing or not runnable")
check "the build exits 0 naming a missing binary" "$COUT" 0 1 no
COUT=$(artifact "$nonexec") CEXIT=0
SAID=("GATE FAILED: cargo build loopback (executable missing or not runnable")
check "the build exits 0 naming a non-executable binary" "$COUT" 0 1 no
COUT='{"reason":"compiler-artifact","package_id":"specte-render","target":{"kind":["example"],"crate_types":["bin"],"name":"window"},"executable":"'"$built"'","fresh":true}' CEXIT=0
SAID=("GATE FAILED: cargo build loopback (no executable named in build output)")
check "the build names a binary of another name" "$COUT" 0 1 no
unset COUT CEXIT

SAID=("GATE FAILED: loopback (no card image: sdcard.py make)")
check "the card is not made" "$GOOD" 0 1 no FAKE_CARD_EXIT=1

mv "$work/spec/stories/ways_back_v1.json" "$tmp/ways_back_v1.json"
SAID=("GATE FAILED: loopback (the suite ways_back_v1.robot names no story file: spec/stories/ways_back_v1.json)")
check "a suite names no story file" "$GOOD" 0 1 yes
cases=$((cases + 1))
if grep -F loopback_shadow.py "$tmp/asked" | grep -qF ways_back_v1.json; then
  bad=$((bad + 1)); echo "FAIL the suite without a story file is given to the tool all the same"
else
  echo "ok   the suite without a story file is not given to the tool"
fi
mv "$tmp/ways_back_v1.json" "$work/spec/stories/ways_back_v1.json"

check "GATE_LOOPBACKS=2: two loopbacks at once" "$GOOD" 0 0 yes GATE_LOOPBACKS=2
cases=$((cases + 1))
if grep -F loopback_shadow.py "$tmp/asked" | grep -qF -- "--shards 2 --pacing events"; then
  echo "ok   GATE_LOOPBACKS=2 is what the tool was asked"
else
  bad=$((bad + 1)); echo "FAIL GATE_LOOPBACKS=2: the tool was not asked for two loopbacks (got: $(grep -F loopback_shadow.py "$tmp/asked"))"
fi

echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
