#!/usr/bin/env bash
# The step "legacy oracle is what the spec names" and its gate on "Robot: target=legacy_sim"
# in tools/gate.sh, read from that file and run against stand-ins: does the gate pass only when
# tools/oracle_identity.py ends with status 0 and its answer names the file and its digest, the
# commit of a frozen application asked of the simulator, and one verdict line "oracle: agree";
# and does no legacy suite run otherwise? (#166)
#
#   tools/test_gate_oracle_step.sh
#
# The functions of the gate are taken from before its first step, and the lines of the two
# steps from those steps, so this checks the steps as they stand and not a copy of them.
# Bash and the coreutils are all it needs.
set -uo pipefail
cd "$(dirname "$0")/.."
real_timeout=$(command -v timeout)

gate=${GATE:-tools/gate.sh}
step_of() { awk -v t="  step \"$1" 'index($0, t) == 1 {p = 1} p && (/^  step "/ || /^[^[:space:]]/) && index($0, t) != 1 {exit} p{print}' "$gate"; }
prologue=$(awk '/^(step "|if \[\[ "\$mode")/{exit} {print}' "$gate" | grep -vE '^(cd |mkdir |LOG=|echo "gate run|mode=|rc=0)')
oracle_src=$(step_of "legacy oracle is what the spec names")
legacy_src=$(step_of "Robot: target=legacy_sim")
[[ -n $prologue && -n $oracle_src && -n $legacy_src ]] || { echo "test_gate_oracle_step: the functions or the legacy steps are not in $gate"; exit 2; }

. tools/gate_test_tmp.sh || exit 1
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/work/.venv/bin" "$tmp/work/tools" "$tmp/work/build"
printf '#!/usr/bin/env bash\nexec "$@"\n' > "$tmp/work/tools/netns-exec"
cat > "$tmp/work/.venv/bin/python" <<'EOF'
#!/usr/bin/env bash
case "${1:-}" in
  *oracle_identity.py)
    if [[ -n ${FAKE_ORACLE_STDERR:-} ]]; then
      printf '%s\n' "$FAKE_ORACLE_STDERR" >&2
    fi
    if [[ -n ${FAKE_ORACLE_OUT:-} ]]; then
      printf '%s\n' "$FAKE_ORACLE_OUT"
    fi
    if [[ -n ${FAKE_ORACLE_AFTER:-} ]]; then
      printf '%s\n' "$FAKE_ORACLE_AFTER" >&2
    fi
    if [[ -n ${FAKE_ORACLE_HANG:-} ]]; then exec sleep 30; fi
    exit "${FAKE_ORACLE_EXIT:-0}"
    ;;
  *robot_shards.py)
    printf '%s\n' "$*" > "${FAKE_SHARDS_CALLED:-/dev/null}"
    printf '%s\n' '72 tests, 72 passed, 0 failed'
    exit 0
    ;;
esac
echo "fake python: unexpected args: $*" >&2
exit 2
EOF
cat > "$tmp/bin/timeout" <<'EOF'
#!/usr/bin/env bash
# timeout, with the limit a case names (FAKE_TIMEOUT): the real one, reached by its path
args=()
while (( $# )); do
  if [[ $1 == -k ]]; then args+=("$1" "$2"); shift 2
  elif [[ $1 == -* ]]; then args+=("$1"); shift
  else break
  fi
done
limit="$1"; shift
exec "$REAL_TIMEOUT" "${args[@]}" "${FAKE_TIMEOUT:-$limit}" "$@"
EOF
chmod +x "$tmp/work/tools/netns-exec" "$tmp/work/.venv/bin/python" "$tmp/bin/timeout"

DIGEST="110c0373f306faae114b52df3507407ba7b0f1ce45c38c582931616a7c6206f0"
COMMIT="fa39eb7f9787c59a2a7f47e7970b2f281be606cd"
TREE="oracle.legacy_tree: ${COMMIT} (/root/src/worktrees/specter-diy-oracle-fa39eb7: src, manifests and f469-disco clean, frozen current)"
BINARY="oracle.binary: sha256 ${DIGEST} (/root/src/worktrees/specter-diy-oracle-fa39eb7/bin/micropython_unix, 2592184 bytes, built 2026-12-12 22:19)"
FACTS="oracle.spec_names: ${COMMIT} (rust/model/spec.json, spec/theme.json)
${TREE}"
GOOD_ORACLE="${FACTS}
oracle.simulator_names: ${COMMIT} (frozen application, asked of the simulator)
${BINARY}
oracle: agree"

NO_ASK_ORACLE="${FACTS}
oracle.simulator_names: not asked
${BINARY}
oracle: agree on what was read (the simulator was not asked)"

# what tools/oracle_identity.py said of a simulator that names no commit before this unit (#166)
NONE_COMMIT_ORACLE="${FACTS}
oracle.simulator_names: None (frozen application, asked of the simulator)
${BINARY}
oracle: agree"

# what it says since
NO_COMMIT_ORACLE="${FACTS}
oracle.simulator_names: could not be read (the simulator named no commit)
${BINARY}
oracle: could not be read: the commit the application the simulator runs names"

SOURCE_ORACLE="${FACTS}
oracle.simulator_names: ${COMMIT} (source application, asked of the simulator)
${BINARY}
oracle: agree"

SHORT_COMMIT_ORACLE="${FACTS}
oracle.simulator_names: fa39eb (frozen application, asked of the simulator)
${BINARY}
oracle: agree"

SHORT_DIGEST_ORACLE="${FACTS}
oracle.simulator_names: ${COMMIT} (frozen application, asked of the simulator)
oracle.binary: sha256 110c0373 (/root/src/worktrees/specter-diy-oracle-fa39eb7/bin/micropython_unix, 2592184 bytes, built 2026-12-12 22:19)
oracle: agree"

DIFFERS_EXIT0_ORACLE="${GOOD_ORACLE%oracle: agree}oracle: DIFFERS: the application the simulator runs names fa39eb8 and the spec names fa39eb7"

NO_VERDICT_ORACLE="${FACTS}
oracle.simulator_names: ${COMMIT} (frozen application, asked of the simulator)
${BINARY}"

TWO_VERDICTS_ORACLE="${GOOD_ORACLE}
oracle: DIFFERS: a second verdict line"

DIFFERS_EXIT1_ORACLE="oracle.spec_names: ${COMMIT} (rust/model/spec.json, spec/theme.json)
oracle.legacy_tree: ${COMMIT} (/root/src/specter-diy: src, manifests and f469-disco changed, frozen current)
oracle.simulator_names: ${COMMIT} (frozen application, asked of the simulator)
oracle.binary: sha256 38c55f9d97c4f639a44ce713ae129f31b1453c59a5483fe4da533d3b122af03e (/root/src/specter-diy/bin/micropython_unix, 2588088 bytes, built 2026-12-09 11:57)
oracle: DIFFERS: /root/src/specter-diy has changes under src, manifests and f469-disco that the commit does not name: f469-disco"

run_steps() {
  (
    cd "$tmp/work" || exit 2
    export PATH="$tmp/bin:$PATH" LOG="$tmp/gate.log" rc=0 mode=legacy expect_tests=72 REAL_TIMEOUT="$real_timeout"
    export legacy_oracle_ok="${INHERIT_OK:-}"
    export FAKE_ORACLE_OUT="$oout" FAKE_ORACLE_EXIT="$oexit" FAKE_ORACLE_STDERR="${OERR:-}" FAKE_ORACLE_AFTER="${OAFTER:-}"
    export FAKE_ORACLE_HANG="${HANG:-}" FAKE_TIMEOUT="${HANG:-}"
    export FAKE_SHARDS_CALLED="$tmp/shards.called"
    rm -f "$tmp/shards.called"
    printf '== an earlier step\n' > "$LOG"
    eval "$prologue"
    eval "$oracle_src" > /dev/null
    eval "$legacy_src" > /dev/null
    exit "$rc"
  )
}

cases=0; bad=0
check() {  # check NAME ORACLE-OUT ORACLE-EXIT STATUS-WANTED SHARDS(yes|no) [THE GATE'S LOG SAYS]...
  local name="$1" oout="$2" oexit="$3" wanted="$4" shards="$5" said problems=()
  cases=$((cases + 1))
  if run_steps; then got=0; else got=1; fi
  HANG= OERR= OAFTER= INHERIT_OK=
  if [[ $got -ne $wanted ]]; then
    problems+=("the gate $([[ $got -eq 0 ]] && echo passes || echo fails), it must $([[ $wanted -eq 0 ]] && echo pass || echo fail)")
  fi
  if [[ ( -e $tmp/shards.called && $shards == no ) || ( ! -e $tmp/shards.called && $shards == yes ) ]]; then
    problems+=("legacy_sim $([[ -e $tmp/shards.called ]] && echo 'ran' || echo 'did not run'), it must $([[ $shards == yes ]] && echo 'run' || echo 'not run')")
  fi
  for said in "${@:6}"; do
    grep -qF -- "$said" "$tmp/gate.log" || problems+=("the log of the gate does not say: $said")
  done
  if (( ${#problems[@]} )); then
    bad=$((bad + 1)); echo "FAIL $name: ${problems[*]}"
  else
    echo "ok   $name: the gate $([[ $got -eq 0 ]] && echo passes || echo fails)"
  fi
}

NOT_IDENTIFIED="GATE FAILED: robot legacy_sim (the oracle was not identified)"
check "valid oracle output passes and runs legacy_sim" "$GOOD_ORACLE" 0 0 yes \
  "oracle.binary: sha256 ${DIGEST}" \
  "oracle.simulator_names: ${COMMIT} (frozen application, asked of the simulator)" \
  "oracle: agree"
OERR="ResourceWarning: unclosed <socket.socket fd=3>" check "a warning on stderr before a good answer fails nothing" "$GOOD_ORACLE" 0 0 yes "oracle: agree"
OAFTER="Exception ignored in: <_io.TextIOWrapper name='stderr'>" check "a warning on stderr after a good answer fails nothing" "$GOOD_ORACLE" 0 0 yes "oracle: agree"
check "oracle DIFFERS (exit 1) fails and blocks legacy_sim" "$DIFFERS_EXIT1_ORACLE" 1 1 no \
  "GATE FAILED: oracle identity (exit status 1)" "$NOT_IDENTIFIED"
check "oracle answers well but ends with status 1 (it died after its answer): fails and blocks legacy_sim" "$GOOD_ORACLE" 1 1 no \
  "GATE FAILED: oracle identity (exit status 1)" "$NOT_IDENTIFIED"
check "oracle unreadable (exit 2) fails and blocks legacy_sim" "oracle: could not be read: the simulator binary" 2 1 no \
  "GATE FAILED: oracle identity (exit status 2)" "$NOT_IDENTIFIED"
check "oracle names no commit (exit 2, the words of tools/oracle_identity.py) fails and blocks legacy_sim" "$NO_COMMIT_ORACLE" 2 1 no \
  "oracle.simulator_names: could not be read (the simulator named no commit)" \
  "GATE FAILED: oracle identity (exit status 2)" "$NOT_IDENTIFIED"
HANG=1 check "oracle timeout (exit 124) fails and blocks legacy_sim" "" 0 1 no \
  "GATE FAILED: oracle identity (exit status 124)" "$NOT_IDENTIFIED"
OERR="Traceback: netns-exec failed" check "oracle stderr crash is logged and blocks legacy_sim" "" 1 1 no \
  "Traceback: netns-exec failed" \
  "GATE FAILED: oracle identity (exit status 1)" "$NOT_IDENTIFIED"
check "exit 0 with empty output fails and blocks legacy_sim" "" 0 1 no \
  "GATE FAILED: oracle identity (its answer names no file and no digest)" "$NOT_IDENTIFIED"
check "exit 0 with --no-ask output fails and blocks legacy_sim" "$NO_ASK_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its answer names no commit of a frozen application, asked of the simulator)" \
  "$NOT_IDENTIFIED"
check "exit 0 with None firmware commit fails and blocks legacy_sim" "$NONE_COMMIT_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its answer names no commit of a frozen application, asked of the simulator)" \
  "$NOT_IDENTIFIED"
check "exit 0 with source application fails and blocks legacy_sim" "$SOURCE_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its answer names no commit of a frozen application, asked of the simulator)" \
  "$NOT_IDENTIFIED"
check "exit 0 with a short commit fails and blocks legacy_sim" "$SHORT_COMMIT_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its answer names no commit of a frozen application, asked of the simulator)" \
  "$NOT_IDENTIFIED"
check "exit 0 with truncated sha256 digest fails and blocks legacy_sim" "$SHORT_DIGEST_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its answer names no file and no digest)" "$NOT_IDENTIFIED"
check "exit 0 whose verdict line is DIFFERS fails and blocks legacy_sim" "$DIFFERS_EXIT0_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its verdict line does not say: oracle: agree)" "$NOT_IDENTIFIED"
check "exit 0 with no verdict line fails and blocks legacy_sim" "$NO_VERDICT_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its verdict line does not say: oracle: agree)" "$NOT_IDENTIFIED"
check "exit 0 with two verdict lines fails and blocks legacy_sim" "$TWO_VERDICTS_ORACLE" 0 1 no \
  "GATE FAILED: oracle identity (its verdict line does not say: oracle: agree)" "$NOT_IDENTIFIED"
INHERIT_OK=1 check "inherited legacy_oracle_ok=1 is cleared when oracle fails" "$DIFFERS_EXIT1_ORACLE" 1 1 no \
  "GATE FAILED: oracle identity (exit status 1)" "$NOT_IDENTIFIED"

echo "$((cases - bad)) of $cases cases"
[[ $bad -eq 0 ]]
