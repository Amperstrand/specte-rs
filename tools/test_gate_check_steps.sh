#!/usr/bin/env bash
# The steps of tools/gate.sh that end in "--check" (the compiled spec, the generated suites, the
# port map, the rows of the port map), read from that file and run against an interpreter that is
# not there: does a check that ends badly fail the gate, and does one that passes let it go on?
# (#166; the legacy map has its own test, tools/test_gate_legacy_map_step.sh, on a real tree)
#
#   tools/test_gate_check_steps.sh
#
# The fake interpreter prints what a check printed and ends as the check ended. The functions and
# the constants of the gate are taken from before its first step, and the lines of each step from
# that step, so this checks the steps as they stand and not a copy of them. Bash and the coreutils
# are all it needs.
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
[[ -n $prologue ]] || { echo "test_gate_check_steps: the functions are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/work/.venv/bin" "$tmp/work/build"
cat > "$tmp/work/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
# an interpreter that is not there: prints what the check printed, ends as the check ended
printf '%s\n' "$FAKE_PY_OUT"
exit "${FAKE_PY_EXIT:-0}"
EOF
chmod +x "$tmp/work/.venv/bin/python"

# run_step : the status of the gate after that step alone ran
run_step() {
  (
    cd "$tmp/work" || exit 2
    export LOG="$tmp/gate.log" rc=0 mode=all FAKE_PY_OUT="$pyout" FAKE_PY_EXIT="$pyexit"
    printf '== an earlier step\n' > "$LOG"
    eval "$prologue"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}

cases=0; bad=0
check() {  # check TITLE FAILED-AS OUTPUT EXIT STATUS-WANTED (0 = the gate passes) [THE GATE'S LOG SAYS]...
  local title="$1" failed_as="$2" pyout="$3" pyexit="$4" wanted="$5" said problems=()
  cases=$((cases + 1))
  step_src=$(step_of "$title")
  if [[ -z $step_src ]]; then
    bad=$((bad + 1)); echo "FAIL $title: $gate has no step \"$title\""; return
  fi
  if run_step; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
  fi
  for said in "${@:6}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $title: ${problems[*]}"
  else
    echo "ok   $title, $([[ $wanted -eq 0 ]] && echo 'the check passes' || echo 'the check ends badly'): the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
while IFS=$'\t' read -r title failed_as; do   # TITLE <tab> what the gate calls it when it fails
  check "$title" "$failed_as" "up to date" 0 0 "up to date"
  check "$title" "$failed_as" "STALE: the generated file is not what the tree gives" 1 1 "STALE: the generated file" "GATE FAILED: $failed_as"
  check "$title" "$failed_as" "" 137 1 "GATE FAILED: $failed_as"
done <<'STEPS'
compiled spec is up to date	compile_spec --check
generated Robot suites are up to date	gen_robot --check
port map has no dangling references	port_map --check
port map rows are what this gate run proves	gen_port_map --check
STEPS
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
