#!/usr/bin/env bash
# The step "wasm:" of tools/gate.sh, read from that file and run against a build script that
# answers as it is told: does the gate build the glue of the browser module for node where the
# host can, say why it cannot where it cannot (and pass — the tests of the tools run the file
# on the tree), and fail for a build that fails? (#607) Does the step stand in mode all only, and
# is the file in the list with its `wasm` token? The functions and the constants of the gate are
# taken from before its first step, and the lines of the step from that step, so this checks the
# step as it stands and not a copy of it. Bash and the coreutils are all it needs.
#
#   tools/test_gate_wasm_step.sh
#
#   GATE=/path/to/another/tools/gate.sh tools/test_gate_wasm_step.sh   to try that gate
set -uo pipefail
cd "$(dirname "$0")/.."

# the gate under test: that of the checkout, or the one GATE names (a gate of main, to see a case fail)
gate=${GATE:-tools/gate.sh}
# step_of TITLE : the lines of the step with that title, up to the next step or to the end of
# the block it is in
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
# everything of the gate before its first step: its functions and its constants
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
step_src=$(step_of "wasm: ")
[[ -n $prologue && -n $step_src ]] || { echo "test_gate_wasm_step: the functions or the step are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
work="$tmp/work"
mkdir -p "$work/tools/wasm-emulator" "$work/rust/board/tools"
# the build script, as the step asks for it: keeps what it was asked, prints what it is told and
# ends as it is told (tools/wasm-emulator/build.sh says which tool is missing and ends with 3)
cat > "$work/tools/wasm-emulator/build.sh" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "${FAKE_BUILD_ARGS:-/dev/null}"
printf '%s\n' "${RUSTUP_TOOLCHAIN-<unset>}" >> "${FAKE_BUILD_ENV:-/dev/null}"
printf '%s\n' "$FAKE_BUILD_OUT"
exit "${FAKE_BUILD_EXIT:-0}"
EOF
chmod +x "$work/tools/wasm-emulator/build.sh"
printf 'import unittest\n' > "$work/rust/board/tools/test_wasm_emulator.py"

cases=0; bad=0
# run_step [VAR=value...] : the status of the gate after the step alone ran
run_step() {
  (
    cd "$work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=all
    export FAKE_BUILD_ARGS="$tmp/build.args" FAKE_BUILD_ENV="$tmp/build.env"
    export FAKE_BUILD_OUT="$bout" FAKE_BUILD_EXIT="${bexit:-0}"
    export RUSTUP_TOOLCHAIN=stable
    if (( $# > 0 )); then export "$@"; fi
    rm -f "$tmp/build.args" "$tmp/build.env"
    printf '== an earlier step\nok earlier\n' > "$LOG"
    eval "$prologue"
    eval "$step_src" > /dev/null
    exit "$rc"
  )
}
# check NAME OUTPUT EXIT STATUS-WANTED (0 = the gate passes) BUILD-ASKED(yes|no) SAID...
check() {
  local name="$1" problems=()
  bout="$2" bexit="$3"; local wanted=$4 asked=$5
  shift 5
  local said=("$@")
  cases=$((cases + 1))
  if run_step; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail) (a false PASS: see docs/research/experiments/2026-12-10-gate-false-greens.md)")
  fi
  local ran=no; [[ -s $tmp/build.args ]] && ran=yes
  if [[ $ran != "$asked" ]]; then
    problems+=("the build script $([[ $ran == yes ]] && echo 'is asked to run' || echo 'is not asked to run'), it must $([[ $asked == yes ]] && echo be || echo 'not be')")
  fi
  for s in "${said[@]}"; do
    grep -qF -- "$s" "$tmp/gate.log" || problems+=("the log of the gate does not say: $s")
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

BUILT=$'== the target wasm32-unknown-unknown in the toolchain 1.100.1\n== wasm-bindgen --target nodejs -> build/wasm-emulator/nodejs\n1234567 bytes: build/wasm-emulator/target/wasm32-unknown-unknown/release/specte_wasm.wasm\nALL BUILT: build/wasm-emulator'
NO_TARGET="the toolchain 1.100.1 has no target wasm32-unknown-unknown: rustup target add wasm32-unknown-unknown --toolchain 1.100.1"
NO_CLANG="no clang for the C of secp256k1-sys: set CC_wasm32_unknown_unknown"
NO_AR="no llvm-ar for the C of secp256k1-sys: set AR_wasm32_unknown_unknown"
NO_BINDGEN="no wasm-bindgen CLI: cargo install wasm-bindgen-cli --version 0.2.130 --locked"
COMPILE="error: could not compile \`specte-wasm\` (lib) due to 3 previous errors"

check "the host can build: the glue is built, the gate passes, its size in the log" "$BUILT" 0 0 yes \
  "wasm glue: built (1234567 bytes)"
cases=$((cases + 1))
if grep -qxF -- "--nodejs" "$tmp/build.args"; then echo "ok   the step asks the build script for the glue of node only (--nodejs)"
else bad=$((bad + 1)); echo "FAIL the step does not ask the build script for --nodejs (got: $(cat "$tmp/build.args"))"; fi
cases=$((cases + 1))
if [[ $(cat "$tmp/build.env") == "<unset>" ]]; then echo "ok   the step unsets RUSTUP_TOOLCHAIN, so the pin of rust/board applies"
else bad=$((bad + 1)); echo "FAIL the build script saw RUSTUP_TOOLCHAIN=$(cat "$tmp/build.env")"; fi
cases=$((cases + 1))
if [[ $(awk '/^== wasm: /{p = 1} p' "$tmp/gate.log" | grep -c "^wasm glue: built") -eq 1 ]]; then
  echo "ok   the line of the step is in the log once, under its heading"
else
  bad=$((bad + 1)); echo "FAIL the log of the gate does not hold the line of the step exactly once, under its heading"
fi

check "the toolchain has not the target: skipped, with the script's reason, and the gate passes" \
  "== the target wasm32-unknown-unknown in the toolchain 1.100.1
$NO_TARGET" 3 0 yes \
  "skipped, $NO_TARGET: the glue of the browser module"
check "no clang: skipped, with the reason" "== the C compiler of the target
$NO_CLANG" 3 0 yes \
  "skipped, $NO_CLANG: the glue of the browser module"
check "no llvm-ar: skipped, with the reason" "== the C compiler of the target
$NO_AR" 3 0 yes \
  "skipped, $NO_AR: the glue of the browser module"
check "no wasm-bindgen CLI: skipped, with the reason" "== the version of wasm-bindgen the lock resolved for the crate
$NO_BINDGEN" 3 0 yes \
  "skipped, $NO_BINDGEN: the glue of the browser module"
check "the script ends with 3 and says nothing: skipped, and the log says it said nothing" "" 3 0 yes \
  "skipped, it said nothing: the glue of the browser module"

check "the build fails with the tools there: the error is in the log, and the gate fails" \
  "== cargo build -p specte-wasm
$COMPILE" 101 1 yes \
  "$COMPILE" "GATE FAILED: wasm glue (build.sh --nodejs exit status 101)"
check "the build ends with 1 and says nothing: the gate fails" "" 1 1 yes \
  "GATE FAILED: wasm glue (build.sh --nodejs exit status 1)"
mv "$work/tools/wasm-emulator/build.sh" "$tmp/build.sh"
check "the build script is not in the tree: the gate fails" "" 127 1 no \
  "GATE FAILED: wasm glue (build.sh --nodejs exit status 127)"
mv "$tmp/build.sh" "$work/tools/wasm-emulator/build.sh"

# the step stands in mode all only (the full gate): its title is between the `if` of mode all and its `fi`
cases=$((cases + 1))
where=$(awk -v t='  step "wasm: ' 'index($0, t) == 1 {print (inall ? "all-only" : "every-mode"); exit} /^if \[\[ "\$mode" == all \]\]; then$/ {inall = 1} /^fi$/ {inall = 0}' "$gate")
if [[ $where == all-only ]]; then echo "ok   the step is in mode all only"
else bad=$((bad + 1)); echo "FAIL the step is not inside the block of mode all (got: $where)"; fi
# the file is in the list of the tests of the tools, with its token
cases=$((cases + 1))
if grep -qF '"rust/board/tools/test_wasm_emulator.py wasm"' "$gate" && [[ -f rust/board/tools/test_wasm_emulator.py ]]; then
  echo "ok   test_wasm_emulator.py is in tools_tests with the token wasm"
else
  bad=$((bad + 1)); echo "FAIL test_wasm_emulator.py is not in tools_tests with the token wasm"
fi
# the token is named where the list says what a file can need
cases=$((cases + 1))
if grep -qF -- '`wasm` the glue of the browser module for node' "$gate"; then
  echo "ok   the comment of the list names the token"
else
  bad=$((bad + 1)); echo "FAIL the comment of the list does not name the token wasm"
fi

echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
