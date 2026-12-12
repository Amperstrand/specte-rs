#!/usr/bin/env bash
# The step "Rust model replays the stories" of tools/gate.sh, read from that file and run
# against a cargo that is not there: does the step fail for every run that must fail, and
# pass for the ones that may pass? (#90)
#
#   tools/test_gate_cargo_step.sh
#
# The fake cargo prints what cargo printed in the log of the issue, exits as cargo did,
# and keeps what it was asked. The lines of the step and its two functions are taken from
# tools/gate.sh itself, so this checks the step as it stands and not a copy of it.
set -uo pipefail
cd "$(dirname "$0")/.."

gate=tools/gate.sh
step_src=$(awk '/^  step "Rust model replays the stories"/{p=1} p && /^  step "/ && !/Rust model replays/{exit} p{print}' "$gate")
funcs=$(grep -E '^(step|fail)\(\)' "$gate")
[[ -n $step_src && -n $funcs ]] || { echo "test_gate_cargo_step: the step or its functions are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin"
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
# the run the step is given: what it was asked, what cargo printed, and how cargo ended
printf '%s\n' "$@" > "${FAKE_CARGO_ARGS:-/dev/null}"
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
# The suites pass, and 200 KB are said after the line that says so: a pipe into `grep -q`
# is closed by grep once it has that line, and the writer ends with a signal.
LONG_RUN=$(printf '%s\n' "$GOOD_RUN"; head -c 200000 /dev/zero | tr '\0' 'x' | fold -w 120)

# run_step OUTPUT EXIT : the status of the gate after the step alone ran on that run
run_step() {
  (
    export PATH="$tmp/bin:$PATH" FAKE_CARGO_OUT="$1" FAKE_CARGO_EXIT="$2" FAKE_CARGO_ARGS="$tmp/asked"
    export LOG="$tmp/gate.log" rc=0
    # what an earlier step left in the log of the gate: a line that says a suite passed
    printf '== an earlier step\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n' > "$LOG"
    eval "$funcs"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}

file() { printf '%s' "$2" > "$tmp/$1.out"; echo "$tmp/$1.out"; }
cases=0; bad=0
check() {  # check NAME OUTPUT-FILE EXIT STATUS-WANTED(0 = the gate passes) [THE GATE'S LOG SAYS]
  local name="$1" out="$2" status="$3" wanted="$4" said="${5:-}"
  cases=$((cases + 1))
  if run_step "$out" "$status"; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    bad=$((bad + 1)); echo "FAIL $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
  elif [[ -n $said ]] && ! grep -qF -- "$said" "$tmp/gate.log"; then
    bad=$((bad + 1)); echo "FAIL $name: the log of the gate does not say: $said"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}
check "the run of the issue: another suite prints the line, the replay fails" "$(file issue "$ISSUE_RUN")" 101 1 "test result: FAILED. 0 passed; 1 failed"
check "every suite passes" "$(file good "$GOOD_RUN")" 0 0
check "cargo ends well but a suite prints FAILED" "$(file quiet "$ISSUE_RUN")" 0 1
check "no suite ran, and an earlier step left a line that says one passed" "$(file none "")" 0 1
check "a build error, with no FAILED line" "$(file build "error: could not compile \`specte-model\`")" 101 1 "error: could not compile"
check "cargo ends badly after every suite passed" "$(file dead "$GOOD_RUN")" 101 1
check "every suite passes, and 200 KB are said after the line that says so" "$(file long "$LONG_RUN")" 0 0
cases=$((cases + 1))
if grep -qx -- "--no-fail-fast" "$tmp/asked"; then
  echo "ok   cargo is asked for every suite, even after one failed (--no-fail-fast)"
else
  bad=$((bad + 1)); echo "FAIL cargo is not asked for --no-fail-fast"
fi
echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
