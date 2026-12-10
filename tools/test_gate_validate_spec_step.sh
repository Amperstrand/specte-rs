#!/usr/bin/env bash
# The step "spec integrity + story replay in the spec model" of tools/gate.sh, read from that
# file and run against a validate_spec that is not there: is the step judged by its own output
# and its exit status, and by nothing an earlier step left in the log of the gate? (#166)
#
#   tools/test_gate_validate_spec_step.sh
#
# The fake interpreter prints what validate_spec printed and ends as validate_spec ended. The
# functions and the constants of the gate are taken from before its first step, and the lines of
# the step from the step itself, so this checks the step as it stands and not a copy of it.
# Bash and the coreutils are all it needs.
#
# The second half of the cases is what the gate passed on before 2026-12-10 (a line looked for
# in the whole log, an exit status not read): docs/research/experiments/2026-12-10-gate-false-greens.md.
# GATE names another gate to read, and against the gate of main those cases say that it passes.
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

tmp=$(mktemp -d)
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

# what the gate passed on before 2026-12-10
EARLIER='== an earlier step'
check "validate_spec ends with status 1 after a run where every story replayed" "$GOOD_RUN" 1 1 "GATE FAILED: validate_spec (exit status 1)"
check "a story fails, after a first line where none had" $'integrity errors: 0, stories failed: 0/130\nintegrity errors: 0, stories failed: 1/130' \
  0 1 "GATE FAILED: validate_spec"
check "the last line says that nothing was replayed" $'spec: 108 states, 272 transitions, 22 menus, 23 screen templates, 18 host commands, 130 stories\nintegrity errors: 0, stories failed: 0/0' \
  0 1 "GATE FAILED: validate_spec"
EARLIER=$'== an earlier step\nintegrity errors: 0, stories failed: 0/130'
check "validate_spec says nothing, and an earlier step left the good line in the log" "" 0 1 "GATE FAILED: validate_spec"
EARLIER='== an earlier step'
check "validate_spec is killed after its good line" "$GOOD_RUN" 137 1 "GATE FAILED: validate_spec (exit status 137)"
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
