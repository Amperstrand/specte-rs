#!/usr/bin/env bash
# The step "Rust model replays the stories" of tools/gate.sh, read from that file and run
# against a cargo that is not there: does the step fail for every run that must fail, and
# pass for the one that may pass? (#90)
#
#   tools/test_gate_cargo_step.sh
#
# The fake cargo prints what cargo printed in the log of the issue, and exits as cargo did.
# The lines of the step and its two functions are taken from tools/gate.sh itself, so this
# checks the step as it stands and not a copy of it.
set -uo pipefail
cd "$(dirname "$0")/.."

gate=tools/gate.sh
step_src=$(awk '/^  step "Rust model replays the stories"/{p=1} p && /^  step "/ && !/Rust model replays/{exit} p{print}' "$gate")
funcs=$(grep -E '^(step|fail)\(\)' "$gate")
[[ -n $step_src && -n $funcs ]] || { echo "test_gate_cargo_step: the step or its functions are not in $gate"; exit 2; }

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
# the run the step is given: what cargo printed, and how it ended
cat "${FAKE_CARGO_OUT:-/dev/null}"
exit "${FAKE_CARGO_EXIT:-0}"
EOF
chmod +x "$tmp/bin/cargo"

# The run of the issue (gate run at=2026-12-09T18:01:32+01:00): another suite has one test
# and prints the line the old check looked for; the story replay fails.
read -r -d '' ISSUE_RUN <<'EOF' || true
test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 5.23s

failures:

stories_replay_in_the_model --- FAILED
  - edge.xpub-repeat passes through 3 stand-ins; tests/fallbacks.json keeps 0

test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.58s
EOF
GOOD_RUN=$'test result: ok. 26 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n\ntest result: ok. 52 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.12s\n\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.11s'

# run_step OUTPUT EXIT : the exit status of the gate after the step alone ran on that run
run_step() {
  (
    export PATH="$tmp/bin:$PATH" FAKE_CARGO_OUT="$1" FAKE_CARGO_EXIT="$2"
    export LOG="$tmp/gate.log" rc=0
    : > "$LOG"
    eval "$funcs"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}

file() { printf '%s' "$2" > "$tmp/$1.out"; echo "$tmp/$1.out"; }
cases=0; bad=0
check() {  # check NAME OUTPUT-FILE EXIT STATUS-WANTED(0 = the gate passes)
  cases=$((cases + 1))
  if run_step "$2" "$3"; then got=0; else got=1; fi
  if [[ $got -ne $4 ]]; then
    bad=$((bad + 1)); echo "FAIL $1: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $4 -eq 0 ]] && echo pass || echo fail)"
  else
    echo "ok   $1: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
check "the run of the issue: another suite prints the line, the replay fails" "$(file issue "$ISSUE_RUN")" 101 1
check "every suite passes" "$(file good "$GOOD_RUN")" 0 0
check "cargo ends well but a suite prints FAILED" "$(file quiet "$ISSUE_RUN")" 0 1
check "no suite ran" "$(file none "")" 0 1
check "a build error, with no FAILED line" "$(file build "error: could not compile \`specte-model\`")" 101 1
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
