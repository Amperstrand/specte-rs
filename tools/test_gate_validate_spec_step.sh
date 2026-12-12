#!/usr/bin/env bash
# The step "spec integrity + story replay in the spec model" of tools/gate.sh, read from that
# file and run against a validate_spec that is not there: is the step judged by its own output
# and its exit status, and by nothing an earlier step left in the log of the gate? (#166)
#
#   tools/test_gate_validate_spec_step.sh
#   KNOWN=1 tools/test_gate_validate_spec_step.sh
#
# The fake interpreter prints what validate_spec printed and ends as validate_spec ended. The
# functions and the constants of the gate are taken from before its first step, and the lines of
# the step from the step itself, so this checks the step as it stands and not a copy of it.
# Bash and the coreutils are all it needs.
#
# A case the gate gets wrong today (the exit status of validate_spec is not read: the line is
# looked for in the whole log of the gate) is said with KNOWN=1 as a false green, never a failure
# here: the step is the gate's until its change lands, which needs the owner's word
# (docs/research/experiments/2026-12-10-gate-false-greens.md).
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
step_src=$(step_of "spec integrity + story replay in the spec model")
[[ -n $prologue && -n $step_src ]] || { echo "test_gate_validate_spec_step: the functions or the step are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/work/.venv/bin" "$tmp/work/build"
cat > "$tmp/work/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
# an interpreter that is not there: prints what validate_spec printed, ends as validate_spec ended
printf '%s\n' "$FAKE_PY_OUT"
exit "${FAKE_PY_EXIT:-0}"
EOF
chmod +x "$tmp/work/.venv/bin/python"

# what validate_spec printed in the run of 2026-12-10T15:01 (its build/gate.log), shortened
GOOD_LINE='integrity errors: 0, stories failed: 0/130'
GOOD_RUN=$'spec: 108 states, 272 transitions, 22 menus, 23 screen templates, 18 host commands, 130 stories\nstory onboarding.new_key: ok\nstory host.sign_confirm: ok\nintegrity errors: 0, stories failed: 0/130'
BAD_RUN=$'spec: 108 states, 272 transitions, 22 menus, 23 screen templates, 18 host commands, 130 stories\nstory edge.xpub-repeat: FAIL\n  - the model answers error: User cancelled\nintegrity errors: 0, stories failed: 1/130'
CRASH_RUN=$'spec: 108 states, 272 transitions, 22 menus, 23 screen templates, 18 host commands, 130 stories\nTraceback (most recent call last):\n  File "tools/validate_spec.py", line 169, in main\nIndexError: list index out of range'

# run_step : the status of the gate after the step alone ran. The log of the gate holds EARLIER,
# what the steps before it wrote.
run_step() {
  (
    cd "$tmp/work" || exit 2
    export LOG="$tmp/gate.log" rc=0 mode=all
    export FAKE_PY_OUT="$pyout" FAKE_PY_EXIT="$pyexit"
    printf '%s\n' "$EARLIER" > "$LOG"
    eval "$prologue"
    eval "$step_src" > "$devnull"
    exit "$rc"
  )
}
: > "$tmp/console"
devnull="$tmp/console"

cases=0; bad=0
check() {  # check NAME OUTPUT EXIT STATUS-WANTED (0 = the gate passes) [THE GATE'S LOG SAYS]...
  local name="$1" pyout="$2" pyexit="$3" wanted="$4" said problems=()
  cases=$((cases + 1))
  : > "$devnull"
  if run_step; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
  fi
  for said in "${@:5}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
EARLIER='== an earlier step'
check "the stories replay" "$GOOD_RUN" 0 0 "$GOOD_LINE" "story onboarding.new_key: ok"
check "a story fails to replay" "$BAD_RUN" 1 1 "GATE FAILED: validate_spec"
check "validate_spec crashes before its summary" "$CRASH_RUN" 1 1 "GATE FAILED: validate_spec"
EARLIER=$'== an earlier step\nintegrity errors: 0, stories failed: 3/130'
check "an earlier step left the line of a failing run in the log, and this step is good" "$GOOD_RUN" 0 0
# known NAME OUTPUT EXIT : a run the gate passes on today where it must fail (a false green, #166).
# Said with KNOWN=1, and never a failure while the step is as it is; the day the gate fails it,
# the line says that the case must become a check.
known() {
  local name="$1" pyout="$2" pyexit="$3"
  [[ ${KNOWN:-} ]] || return 0
  cases=$((cases + 1))
  : > "$devnull"
  if run_step; then
    echo "known $name: the gate passes it today (a false green, #166)"
  else
    bad=$((bad + 1))
    echo "FAIL $name: the gate fails it today, so it is no false green any more: make it a check"
  fi
}
EARLIER='== an earlier step'
known "validate_spec ends with status 1 after a summary where every story passed" "$GOOD_RUN" 1
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
