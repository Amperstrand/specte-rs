#!/usr/bin/env bash
# The step "tools tests:" of tools/gate.sh, read from that file and run against an interpreter
# and files of tests that answer as they are told: does the gate pass where every file of the
# list ended well, and fail for every file that must fail? (#342)
#
#   tools/test_gate_tools_step.sh
#
# The step says one line for each file of the list, and it is tried here as it says: a file is ok
# when unittest ran its tests and ended OK, FAILED when it ended badly, said nothing, ran no
# test, said FAILED, timed out or skipped every test, and skipped, with the reason, where the
# mode gives nothing of what the file needs. The fake interpreter keeps what it was asked, with
# the loopback the step gave, and whether anything came on its standard input. The functions and
# the constants of the gate are taken from before its first step, and the lines of the step from
# that step, so this checks the step as it stands and not a copy of it. Bash and the coreutils
# are all it needs.
#
#   GATE=/path/to/another/tools/gate.sh tools/test_gate_tools_step.sh   to try that gate
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
step_src=$(step_of "tools tests: ")
[[ -n $prologue && -n $step_src ]] || { echo "test_gate_tools_step: the functions or the step are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
work="$tmp/work"
mkdir -p "$work/.venv/bin" "$tmp/bin"
# the list of the gate, as the step reads it: the name of each file and what it needs of the gate
list=$(awk '/^tools_tests=\(/{p = 1; next} p && /^\)/{exit} p' "$gate" | sed -n 's/^ *"\([^"]*\)" *#.*/\1/p')
[[ -n $list ]] || { echo "test_gate_tools_step: $gate names no list of the tests of the tools"; exit 2; }
# a stand-in for each: a file of Python is empty (the interpreter answers for it by its name); a
# file of the shell ends as a case says of one file, and well for the others
while IFS= read -r entry; do
  f=${entry%% *}
  mkdir -p "$work/$(dirname "$f")"
  if [[ $f == *.sh ]]; then
    printf '#!/usr/bin/env bash\nif [[ -n ${FAKE_FILE:-} && $0 == *"$FAKE_FILE" ]]; then echo "FAIL a case"; exit "${FAKE_SH_EXIT:-1}"; fi\necho "3 of 3 cases"\n' > "$work/$f"
  else
    : > "$work/$f"
  fi
done <<<"$list"
cat > "$work/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
# the interpreter of the step: for a file of the tests it prints what unittest prints and ends as
# the case says of that file (FAKE_ANSWER); every other file ends well. It keeps what it was
# asked, with the loopback the step gave, and notes whether anything came on its standard input.
printf '%s %s\n' "$*" "${SPECTE_LOOPBACK:-<no loopback>}" >> "$FAKE_PY_ASKED"
if read -t 2 -r _; then touch "$FAKE_PY_ASKED.stdin-open"; fi
what=ok
[[ ${1:-} == "${FAKE_FILE:-}" ]] && what=${FAKE_ANSWER:-ok}
sep='----------------------------------------------------------------------'
case $what in
  ok) printf 'test_one (...) ... ok\n\n%s\nRan 3 tests in 0.01s\n\nOK\n' "$sep" ;;
  fail) printf 'test_one (...) ... FAIL\n\n%s\nRan 3 tests in 0.01s\n\nFAILED (failures=1)\n\n======================================================================\nFAIL: test_one (__main__.TheCase.test_one)\nAssertionError: 1 != 2\n\n' "$sep"; exit 1 ;;
  silent) ;;
  norun) printf '\n%s\nRan 0 tests in 0.000s\n\nOK\n' "$sep" ;;
  skip) printf 'test_one (...) ... skipped "needs a thing"\ntest_two (...) ... ok\n\n%s\nRan 3 tests in 0.01s\n\nOK (skipped=1)\n' "$sep" ;;
  allskip) printf 'test_one (...) ... skipped "needs a thing"\n\n%s\nRan 1 test in 0.000s\n\nOK (skipped=1)\n' "$sep" ;;
  saidfail) printf '\n%s\nRan 3 tests in 0.01s\n\nFAILED (failures=2)\n' "$sep" ;;
  hang) sleep 40 ;;
esac
exit 0
EOF
cat > "$tmp/bin/timeout" <<'EOF'
#!/usr/bin/env bash
# timeout as the step asks for it, in the time of a test: every limit is FAKE_TIMEOUT seconds (the
# step asks `timeout -k 5 LIMIT COMMAND`: the limit is its third word)
if [[ ${1:-} == -k ]]; then exec /usr/bin/timeout -k 1 "${FAKE_TIMEOUT:-$3}" "${@:4}"; fi
exec /usr/bin/timeout "${FAKE_TIMEOUT:-$1}" "${@:2}"
EOF
chmod +x "$work/.venv/bin/python" "$tmp/bin/timeout"

# run_step [VAR=value...] : the status of the gate after the step alone ran. MODE is the mode of
# the gate, LB the loopback its step "Loopback:" built (there is none in the other modes).
run_step() {
  (
    cd "$work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 FAKE_PY_ASKED="$tmp/asked"
    export mode="${MODE:-all}"
    # only mode all builds a loopback: the step "Loopback:" leaves its path in lb there. A gate
    # started with lb in its environment (as this step starts tools/test_gate_end_to_end.sh) must
    # not take it for one in the other modes: LB_INHERITED=1 puts it there on purpose.
    if [[ $mode == all && -n ${LB:-} ]]; then export lb="$LB"; elif [[ -n ${LB:-} && ${LB_INHERITED:-} == 1 ]]; then export lb="$LB"; else unset lb; fi
    if (( $# > 0 )); then export "$@"; fi
    rm -f "$tmp/asked" "$tmp/asked.stdin-open"
    rm -rf "$work/build"
    # what earlier steps left in the log of the gate: a line that says a whole suite passed
    printf '== an earlier step\n109 tests, 109 passed, 0 failed\n' > "$LOG"
    eval "$prologue"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}

cases=0; bad=0
SAID=()
# check NAME STATUS-WANTED (0 = the gate passes) [VAR=value...]: SAID holds what the log must say
check() {
  local name="$1" said problems=()
  wanted=$2
  shift 2
  cases=$((cases + 1))
  if run_step "$@"; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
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
# of the list: the files, those that need the loopback or the oracle, those of Python, and one of each
files=$(printf '%s\n' "$list" | wc -l)
pyfiles=$(printf '%s\n' "$list" | grep -c '\.py')
flagged=$(printf '%s\n' "$list" | grep -c ' loopback\| oracle')
plain_py=$(printf '%s\n' "$list" | grep '\.py' | grep -vc ' loopback\| oracle')
lb_files=$(printf '%s\n' "$list" | grep -c ' loopback')
a_py=$(printf '%s\n' "$list" | grep '\.py' | head -1 | cut -d' ' -f1)
a_sh=$(printf '%s\n' "$list" | grep '\.sh' | head -1 | cut -d' ' -f1)
a_oracle=$(printf '%s\n' "$list" | grep ' oracle' | grep -v ' loopback' | head -1 | cut -d' ' -f1)
a_lb=$(printf '%s\n' "$list" | grep ' loopback' | head -1 | cut -d' ' -f1)
tests=$((pyfiles * 3))
printf -v OK_LINE '%-8s' ok
printf -v BAD_LINE '%-8s' FAILED
# the loopback the step "Loopback:" built: a file the step hands to the files that need it
LB="$work/loopback-the-step-built"
touch "$LB"
red="GATE FAILED: tools tests (1 of $files files; the lines above name them)"

# every file ended well, in mode all, with the loopback the gate built
SAID=("tools tests: $files files, $files ok, 0 FAILED, 0 skipped by the step; $tests tests, $tests passed, 0 skipped by a test"
      "$OK_LINE $a_py (3 tests, 0.01 s)")
LB="$LB" check "every file ended well, with the loopback the gate built" 0 <<< "input for nobody"
cases=$((cases + 1))
if [[ $(grep -cE '^(ok|FAILED) +|skipped, because ' "$tmp/gate.log") -eq $files ]] \
    && [[ -z $(diff <(grep -E '^(ok|FAILED) +|skipped, because ' "$tmp/gate.log" | sed -E 's/^(ok|FAILED) +//; s/^skipped, because .*: //; s/ \(.*//') \
                         <(printf '%s\n' "$list" | cut -d' ' -f1)) ]] \
    && [[ $(grep -c -- " $LB" "$tmp/asked") -eq $pyfiles ]] && [[ ! -e $tmp/asked.stdin-open ]] \
    && [[ -s $tmp/gate-tools-tests.log ]] && grep -qF "== $a_py" "$tmp/gate-tools-tests.log"; then
  echo "ok   the log says one line for each file of the list, in its order; each got the loopback the gate built and nothing on its standard input; what they said is kept"
else
  bad=$((bad + 1)); echo "FAIL the lines of the files, the loopback handed to them, their standard input or their own log are not as the step says"
fi

# the modes that build no loopback, or ask nothing of the oracle: the files that need them are
# skipped, the log says why, and the others run
MODE=quick check "mode quick builds no loopback and asks nothing of the oracle: those files are skipped, and said so" 0
SAID=()
cases=$((cases + 1))
if [[ $(grep -c '^skipped, because the gate builds no loopback in mode quick: ' "$tmp/gate.log") -eq $lb_files ]] \
    && grep -qF "skipped, because the gate asks nothing of the legacy oracle in mode quick: $a_oracle" "$tmp/gate.log" \
    && [[ $(grep -c '^skipped, because ' "$tmp/gate.log") -eq $flagged ]] \
    && grep -qF "tools tests: $files files, $((files - flagged)) ok, 0 FAILED, $flagged skipped by the step; $((plain_py * 3)) tests, $((plain_py * 3)) passed, 0 skipped by a test" "$tmp/gate.log" \
    && ! grep -q 'loopback-the-step-built' "$tmp/asked"; then
  echo "ok   mode quick: one line skipped, with its reason, for each file that needs the loopback or the oracle; the others ran without a loopback"
else
  bad=$((bad + 1)); echo "FAIL mode quick does not skip, with the reason, the files that need the loopback or the oracle"
fi
MODE=legacy check "mode legacy builds no loopback: those files are skipped, and the oracle's run" 0
SAID=()
cases=$((cases + 1))
cases=$((cases + 1))
if [[ $(grep -c '^skipped, because the gate builds no loopback in mode legacy: ' "$tmp/gate.log") -eq $lb_files ]] \
    && [[ $(grep -c '^skipped, because ' "$tmp/gate.log") -eq $lb_files ]] \
    && grep -qF "$OK_LINE $a_oracle (3 tests, 0.01 s)" "$tmp/gate.log"; then
  echo "ok   mode legacy: the files that need the loopback are skipped with the reason, and those that need the oracle ran"
else
  bad=$((bad + 1)); echo "FAIL mode legacy does not skip the files that need the loopback, or does not run those of the oracle"
fi
# a loopback left in the environment is not one the gate built: a mode that builds none hands
# none to the files (as when this step starts tools/test_gate_end_to_end.sh, which starts gates)
MODE=quick LB_INHERITED=1 run_step > /dev/null
cases=$((cases + 1))
if grep -qF "skipped, because the gate builds no loopback in mode quick: $a_lb" "$tmp/gate.log" \
    && ! grep -q 'loopback-the-step-built' "$tmp/asked"; then
  echo "ok   a loopback left in the environment is not taken for one the gate built, in a mode that builds none"
else
  bad=$((bad + 1)); echo "FAIL a loopback left in the environment is handed to the files in a mode that builds none"
fi

# a file that must fail, each way a file can
LB="$LB"
SAID=("$BAD_LINE $a_py (exit status 1: FAIL: test_one)" "$red")
FAKE_FILE=$a_py FAKE_ANSWER=fail check "a file fails: the gate is red and names the file and its test" 1
SAID=("$BAD_LINE $a_py (no line of a run of unittest: it said nothing)" "$red")
FAKE_FILE=$a_py FAKE_ANSWER=silent check "false green refused: a file says nothing and ends 0" 1
SAID=("$BAD_LINE $a_py (no test ran: OK)" "$red")
FAKE_FILE=$a_py FAKE_ANSWER=norun check "false green refused: a file ran no test and ends 0" 1
SAID=("$BAD_LINE $a_py (FAILED (failures=2))" "$red")
FAKE_FILE=$a_py FAKE_ANSWER=saidfail check "false green refused: a file says FAILED and ends 0" 1
SAID=("$BAD_LINE $a_py (1 tests skipped and none passed: \"needs a thing\")" "$red")
FAKE_FILE=$a_py FAKE_ANSWER=allskip check "false green refused: a file skipped its only test and ends 0" 1
SAID=("$BAD_LINE $a_py (timed out after 120s; it said last:" "$red")
FAKE_FILE=$a_py FAKE_ANSWER=hang FAKE_TIMEOUT=1 check "a file hangs: the step ends it, the gate is red and names the file" 1
SAID=("$BAD_LINE $a_sh (exit status 1: FAIL a case)" "$red")
FAKE_FILE=$a_sh FAKE_SH_EXIT=1 check "a file of the shell fails: the gate is red and names the file" 1
rm -f "$work/$a_py"
SAID=("$BAD_LINE $a_py (the file is not in the tree)" "$red")
check "a file of the list is not in the tree: the gate is red and names it" 1
: > "$work/$a_py"

# a test a file skipped is said and counted apart, and is no pass: the others make the file ok
SAID=("$OK_LINE $a_py (3 tests, 0.01 s; 1 skipped: \"needs a thing\")"
      "tools tests: $files files, $files ok, 0 FAILED, 0 skipped by the step; $tests tests, $((tests - 1)) passed, 1 skipped by a test")
FAKE_FILE=$a_py FAKE_ANSWER=skip check "a file skipped one of its tests: the gate passes, and the line says which and why" 0

# the step is the one of the gate under test, not a copy: a gate without it is refused
cases=$((cases + 1))
if GATE=/dev/null bash "$0" > "$tmp/other.log" 2>&1; then
  bad=$((bad + 1)); echo "FAIL a gate without the step is not refused"
else
  if grep -qF "test_gate_tools_step: the functions or the step are not in /dev/null" "$tmp/other.log"; then
    echo "ok   a gate without the functions or the step is refused before anything runs"
  else
    bad=$((bad + 1)); echo "FAIL a gate without the step is refused, but not with the reason: $(head -1 "$tmp/other.log")"
  fi
fi

echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
