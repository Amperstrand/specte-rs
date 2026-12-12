#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")/.."

gate=${GATE:-tools/gate.sh}
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
funcs=$(grep -E '^(step|fail)\(\)' "$gate")
host_src=$(step_of "rust/board: the host tests")
fw_src=$(step_of "rust/board: the firmware checks")
[[ -n $funcs && -n $host_src && -n $fw_src ]] || { echo "test_gate_board_steps: the steps or their functions are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work/rust/board" "$tmp/work/build"
cat > "$tmp/bin/cargo" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "${FAKE_CARGO_ARGS:-/dev/null}"
printf '%s\n' "${RUSTUP_TOOLCHAIN-<unset>}" >> "${FAKE_CARGO_ENV:-/dev/null}"
if [[ "${FAKE_FAIL_ON:-}" == wallet && " $* " == *" --features wallet "* ]]; then
  printf '%s\n' "${FAKE_CARGO_FAIL_OUT:-}"
  exit "${FAKE_CARGO_FAIL_EXIT:-101}"
fi
if [[ "${FAKE_FAIL_ON:-}" == plain && " $* " != *" --features "* ]]; then
  printf '%s\n' "${FAKE_CARGO_FAIL_OUT:-}"
  exit "${FAKE_CARGO_FAIL_EXIT:-101}"
fi
if [[ -n ${FAKE_CARGO_OUT_FILE:-} ]]; then
  cat "$FAKE_CARGO_OUT_FILE"
elif [[ -n ${FAKE_CARGO_OUT:-} ]]; then
  printf '%s\n' "$FAKE_CARGO_OUT"
fi
exit "${FAKE_CARGO_EXIT:-0}"
EOF
chmod +x "$tmp/bin/cargo"

GOOD_RUN=$'test result: ok. 14 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.12s\n\ntest result: ok. 210 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.88s'
FAIL_RUN=$'test result: ok. 14 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.12s\n\ntest result: FAILED. 209 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.88s'

run_step() {
  local src="$1"; shift
  (
    cd "$tmp/work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/work/build/gate.log" rc=0
    export FAKE_CARGO_ARGS="$tmp/asked" FAKE_CARGO_ENV="$tmp/env"
    export RUSTUP_TOOLCHAIN=stable
    if (( $# > 0 )); then export "$@"; fi
    : > "$tmp/asked"; : > "$tmp/env"
    printf '== an earlier step\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n' > "$LOG"
    eval "$funcs"
    eval "$src" > /dev/null
    exit "$rc"
  )
}

file() { printf '%s' "$2" > "$tmp/$1.out"; echo "$tmp/$1.out"; }
cases=0; bad=0

check_host() {
  local name="$1" out="$2" status="$3" wanted="$4" said="${5:-}"
  cases=$((cases + 1))
  if run_step "$host_src" "FAKE_CARGO_OUT_FILE=$out" "FAKE_CARGO_EXIT=$status"; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    bad=$((bad + 1)); echo "FAIL $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
  elif [[ -n $said ]] && ! grep -qF -- "$said" "$tmp/work/build/gate.log"; then
    bad=$((bad + 1)); echo "FAIL $name: the log of the gate does not say: $said"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

check_host "host tests: every suite passes" "$(file good "$GOOD_RUN")" 0 0
check_host "host tests: a suite fails and cargo exits 101" "$(file fail "$FAIL_RUN")" 101 1 "GATE FAILED: board host tests (exit status 101)"
check_host "host tests: cargo ends well but a suite prints FAILED" "$(file quiet "$FAIL_RUN")" 0 1 "GATE FAILED: board host tests (a FAILED line)"
check_host "host tests: no suite ran, earlier step left ok line" "$(file none "")" 0 1 "GATE FAILED: board host tests (no test passed)"
check_host "host tests: build error with no FAILED line" "$(file build "error: could not compile \`specte-device\`")" 101 1 "error: could not compile"
check_host "host tests: cargo ends badly after suites passed" "$(file dead "$GOOD_RUN")" 101 1

run_step "$host_src" "FAKE_CARGO_OUT_FILE=$(file args "$GOOD_RUN")" "FAKE_CARGO_EXIT=0"
for need in "--locked" "--no-fail-fast" "--target x86_64-unknown-linux-gnu" "-p specte-card -p specte-device -p specte-render"; do
  cases=$((cases + 1))
  if grep -qF -- "$need" "$tmp/asked"; then
    echo "ok   host tests ask cargo for $need"
  else
    bad=$((bad + 1)); echo "FAIL host tests do not ask cargo for $need (got: $(cat "$tmp/asked"))"
  fi
done
cases=$((cases + 1))
if [[ "$(cat "$tmp/env")" == "<unset>" ]]; then
  echo "ok   host tests unset RUSTUP_TOOLCHAIN so rust-toolchain.toml applies"
else
  bad=$((bad + 1)); echo "FAIL host tests saw RUSTUP_TOOLCHAIN=$(cat "$tmp/env")"
fi

check_fw() {
  local name="$1" wanted="$2" said="$3"; shift 3
  cases=$((cases + 1))
  if run_step "$fw_src" "$@"; then got=0; else got=1; fi
  if [[ $got -ne $wanted ]]; then
    bad=$((bad + 1)); echo "FAIL $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)"
  elif [[ -n $said ]] && ! grep -qF -- "$said" "$tmp/work/build/gate.log"; then
    bad=$((bad + 1)); echo "FAIL $name: the log of the gate does not say: $said"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

check_fw "firmware check: both plain and wallet pass" 0 "" "FAKE_CARGO_EXIT=0"
cases=$((cases + 1))
if [[ $(wc -l < "$tmp/asked") -eq 2 ]] \
  && grep -qF -- "check -q --locked -p specte-board --target thumbv7em-none-eabihf" "$tmp/asked" \
  && grep -qF -- "check -q --locked -p specte-board --target thumbv7em-none-eabihf --features wallet" "$tmp/asked"; then
  echo "ok   firmware check runs twice: without and with --features wallet, --locked, thumbv7em-none-eabihf"
else
  bad=$((bad + 1)); echo "FAIL firmware check args wrong: $(cat "$tmp/asked")"
fi
cases=$((cases + 1))
if [[ "$(tr '\n' ' ' < "$tmp/env")" == "<unset> <unset> " ]]; then
  echo "ok   firmware check unsets RUSTUP_TOOLCHAIN on both runs"
else
  bad=$((bad + 1)); echo "FAIL firmware check saw RUSTUP_TOOLCHAIN: $(cat "$tmp/env")"
fi

check_fw "firmware check: plain fails" 1 "GATE FAILED: firmware check (exit status 101)" \
  "FAKE_FAIL_ON=plain" "FAKE_CARGO_FAIL_OUT=error: could not compile \`specte-board\`" "FAKE_CARGO_FAIL_EXIT=101"
check_fw "firmware check: wallet fails while plain passes" 1 "GATE FAILED: firmware check (wallet) (exit status 101)" \
  "FAKE_FAIL_ON=wallet" "FAKE_CARGO_FAIL_OUT=error: could not compile \`specte-board\`" "FAKE_CARGO_FAIL_EXIT=101"
check_fw "firmware check: exit 0 with error line fails" 1 "error: could not compile" \
  "FAKE_CARGO_OUT=error: could not compile \`specte-board\`" "FAKE_CARGO_EXIT=0"
check_fw "firmware check: killed without error line fails" 1 "GATE FAILED: firmware check (exit status 137)" \
  "FAKE_FAIL_ON=plain" "FAKE_CARGO_FAIL_OUT=" "FAKE_CARGO_FAIL_EXIT=137"

echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
