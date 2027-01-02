#!/usr/bin/env bash
# tools/preflight.sh — the one-minute check a reviewer runs before any gate.
#
# What it is for (2027-01-01, #669): two full gates were spent on what a minute would have
# caught, a generated ledger left not regenerated and a tools test left on stale literals, on a
# night when every compile had to be sent to another host. So this runs, with no build and no
# network, what catches those, on a host that cannot run the gate at all (no oracle, no
# cross-compiler, no z3, a disk that is full), and it judges nothing in a new way: every verdict
# is the word of a tool the gate already runs, read where the gate reads it. It changes no file
# of the tree, and no file that judges the work.
#
#   tools/preflight.sh               # the branch against its merge-base with origin/main
#   tools/preflight.sh <merge-base>  # the same, against a commit the reviewer names
#
# One line a result: `ok`, `FAILED`, or `skipped, because` with what the host lacks; the words
# of a tool are indented under the line they explain; the last line is one a reader pastes on a
# pull request. Exit status 1 when a line says FAILED, 2 when the check could not start.
#
# What a reviewer may give the environment:
#   SPECTER_LEGACY_ROOT   the tree of Specter-DIY, whose vendored embit judges a mnemonic: the
#                         harness's own variable, as for the gate. Without it the checks of the
#                         chain that replay a host request cannot run, and say so.
#   PREFLIGHT_SCRATCH    a directory of the session's own where the cargo checks put their
#                         target directory (the directory `scratch.sh new` printed); with
#                         OPENCODE_SESSION_ID and no variable, /tmp/opencode/<session>/preflight.
#   PREFLIGHT_CACHE_GB   the free space that directory's filesystem must have for a build (4).
#   PREFLIGHT_TEST_TIMEOUT  the seconds one file of the tests of the tools may take (the bound of
#                         the gate, times four).
#   PREFLIGHT_SKIP_TESTS  files of the tests of the tools, separated by spaces, that the reviewer
#                         takes out by name; each is then a line that says so (a file that keeps
#                         bounds of its own is red on a host much slower than the gate's).
# Nothing is built where the disk is URGENT (92 % used; the disk watch's line), nor where no
# directory of a session is named: those checks are skipped, and the line says why.
#
# On a shared build host that lets the cargo checks run, the reviewer wraps the command in
# `heavy`, as any call of cargo: nothing here calls `heavy` itself.

set -u
cd "$(dirname "$0")/.." || exit 2
PY=.venv/bin/python
CARGO=$HOME/.cargo/bin/cargo
REGEN_SECONDS=900     # tools/regen.py --check replays the suite more than once on a slow host
CARGO_SECONDS=1800    # a check of the board workspace from a cold target directory
export PYTHONDONTWRITEBYTECODE=1

ok=0 bad=0 aside=0
say() {  # say ok|FAILED|skipped TEXT : one line of a result, counted
  case $1 in
    ok) ok=$((ok + 1)); printf 'ok       %s\n' "$2" ;;
    FAILED) bad=$((bad + 1)); printf 'FAILED   %s\n' "$2" ;;
    skipped) aside=$((aside + 1)); printf 'skipped, because %s\n' "$2" ;;
  esac
}
quote() {  # the last words of a tool, indented, under the line they explain
  printf '%s\n' "$1" | grep -v '^$' | tail -14 | cut -c1-400 | sed 's/^/    /'
}

# ---- where the tree stands -------------------------------------------------------------------------------
if [[ -n ${1-} ]]; then
  base=$(git rev-parse --verify -q "$1^{commit}") || { echo "preflight: not a commit of this repository: $1" >&2; exit 2; }
  base_what=$1
else
  base_what=origin/main
  git show-ref -q --verify refs/remotes/origin/main || base_what=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2> /dev/null)
  [[ -n ${base_what:-} ]] || { echo "preflight: no origin/main and no upstream of HEAD: name the merge-base (tools/preflight.sh <merge-base>)" >&2; exit 2; }
  base=$(git merge-base "$base_what" HEAD) || { echo "preflight: no merge-base of $base_what and HEAD" >&2; exit 2; }
fi
head=$(git rev-parse HEAD)
branch=$(git symbolic-ref --short -q HEAD 2> /dev/null || printf '(detached)')
short_base=$(cut -c1-12 <<< "$base")
dirty=$(git status --porcelain | wc -l)

disk_state() {  # DIR -> "use% STATE FREE_KB", as the disk watch of the fleet reads it (warn at 85, urgent at 92)
  local use free state=OK
  read -r use free < <(df --output=pcent,avail "$1" | awk 'NR == 2 { gsub(/%/, "", $1); print $1, $2 }')
  use=${use:-0}
  (( use >= 85 )) && state=WARN
  (( use >= 92 )) && state=URGENT
  printf '%s %s %s' "$use" "$state" "${free:-0}"
}

# Where a build may go: a directory of the session's own, on a disk that is not URGENT, with room
# for a target directory. Anything missing, nothing is built and the line says what.
SCRATCH=${PREFLIGHT_SCRATCH:-${OPENCODE_SESSION_ID:+/tmp/opencode/$OPENCODE_SESSION_ID/preflight}}
CACHE_GB=${PREFLIGHT_CACHE_GB:-4}
build_why() {  # -> why nothing may be built here; nothing when it may
  local use state free
  [[ -x $CARGO ]] || { printf 'this host has no %s' "$CARGO"; return; }
  [[ -n $SCRATCH && -d $SCRATCH ]] || { printf 'no directory of a session is named for the target directory (PREFLIGHT_SCRATCH=<the directory scratch.sh new printed>)'; return; }
  read -r use state free < <(disk_state "$SCRATCH")
  [[ $state == URGENT ]] && { printf 'the disk is URGENT (%s %% used of the filesystem of %s) and gets no new cache' "$use" "$SCRATCH"; return; }
  (( free >= CACHE_GB * 1024 * 1024 )) || { printf 'the filesystem of %s has %s G free and a target directory wants %s G' "$SCRATCH" "$((free / 1024 / 1024)).$(((free / 1024 / 102) % 10))" "$CACHE_GB"; return; }
}
BUILD_WHY=$(build_why)
# The PATH the chain is given where nothing may be built: tools/rendered.py --check builds by
# cargo and refuses, in its own words, when there is none; the rest of the chain needs Python only.
NOCARGO_PATH=$(tr ':' '\n' <<< "$PATH" | while IFS= read -r dir; do [[ -x $dir/cargo ]] || printf '%s:' "$dir"; done)

pin_of() { sed -n 's/^[[:space:]]*channel[[:space:]]*=[[:space:]]*"\([^"]*\)".*/\1/p' "$1/rust-toolchain.toml" "$1/toolchain.toml" 2> /dev/null | head -1; }
# On a host whose shims force another toolchain over the pin (mise on x280, 2026-12-31), cargo is
# taken from ~/.cargo/bin under RUSTUP_TOOLCHAIN=<the pin>, never from the PATH by name.
toolchain_is_installed() {  # the toolchain of the pin is on this host
  local line
  while read -r line; do [[ $line == "$1"-* ]] && return 0; done < <(env -u RUSTUP_TOOLCHAIN "${CARGO%/*}/rustup" toolchain list 2> /dev/null)
  return 1
}
# cargo_why TEXT -> `lock`, `cache` or `error`: how a call of cargo with --locked --offline failed.
# `lock`: the lock is not what the manifests say (the gate's own reading, #268); `cache`: the
# registry of this host lacks a crate, and the preflight goes to no network; the rest is the tree's.
cargo_why() {
  if grep -qE 'needs to be updated but --locked' <<< "$1"; then printf 'lock'
  elif grep -qE 'no matching package|failed to select a version|attempted to make an HTTP request|offline mode|can.t find crate' <<< "$1"; then printf 'cache'
  else printf 'error'; fi
}
first_error() { grep -m1 -E '^error' <<< "$1" | cut -c1-300; }
say_cargo() {  # WHAT TEXT STATUS : the line of a call of cargo that did not pass
  local why; why=$(cargo_why "$2")
  case $why in
    lock) say FAILED "$1: the lock is not what the manifests say, as the gate reads it (#268): ${3:+exit status $3; }$(first_error "$2")"; quote "$2" ;;
    cache) say skipped "$1: the registry of this host lacks a crate and the preflight goes to no network: $(first_error "$2")" ;;
    *) say FAILED "$1 (exit status $3): $(first_error "$2")"; quote "$2" ;;
  esac
}

# ---- 1. the generated chain, as tools/regen.py --check holds it --------------------------------------------
declare -A STEP_TEXT=()
regen_check() {
  local out status began=$SECONDS verdict line name code item text names=() failed_list could=0 regen_bad=0 board_pin
  [[ -x $PY ]] || { say skipped "1 regen --check: $PY is not in this tree (docs/development.md, Before the first command)"; return; }
  board_pin=$(pin_of rust/board)
  if [[ -z $BUILD_WHY ]]; then  # a build is allowed: the chain gets the cargo of the pin and the directory of the session
    out=$(env PYTHONUNBUFFERED=1 PATH="${CARGO%/*}:$PATH" RUSTUP_TOOLCHAIN=$board_pin CARGO_TARGET_DIR=$SCRATCH/target timeout -k 5 "$REGEN_SECONDS" "$PY" tools/regen.py --check 2>&1); status=$?
  else
    out=$(env PYTHONUNBUFFERED=1 PATH=$NOCARGO_PATH timeout -k 5 "$REGEN_SECONDS" "$PY" tools/regen.py --check 2>&1); status=$?
  fi
  STEP_TEXT=(); name=
  while IFS= read -r line; do  # what each check of the chain said, kept under its name
    if [[ $line == '== [check] '* ]]; then
      name=${line#'== [check] '}; name=${name%%:*}; names+=("$name"); STEP_TEXT[$name]=
    elif [[ $line == regen:\ * ]]; then name=
    elif [[ -n $name ]]; then STEP_TEXT[$name]+=${line}$'\n'; fi
  done <<< "$out"
  verdict=$(grep -E '^regen: (OK|FAILED|refused)' <<< "$out" | tail -1)
  if [[ -z $verdict ]]; then
    say FAILED "1 regen --check: it said no verdict (exit status $status): $(grep -v '^$' <<< "$out" | tail -1 | cut -c1-300)"; quote "$out"
    return
  fi
  failed_list=$(sed -E 's/^regen: FAILED check step\(s\): //' <<< "$verdict" | sed 's/, /\n/g')
  while IFS= read -r item; do  # a check that did not pass: what the host lacks, or what the tree owes
    [[ -z $item ]] && continue
    name=$(sed -E 's/ \(exit [0-9]+\)$//' <<< "$item"); code=$(sed -n -E 's/.*\(exit ([0-9]+)\)$/\1/p' <<< "$item")
    text=${STEP_TEXT[$name]-}
    if grep -qF 'cargo is not on the PATH' <<< "$text"; then
      could=$((could + 1)); say skipped "1 regen --check: $name — the chain was given no cargo ($BUILD_WHY), and the check builds specte-render by cargo"
    elif grep -qE "the legacy's tree is not at" <<< "$text"; then
      could=$((could + 1)); say skipped "1 regen --check: $name — $(grep -m1 -o -E "RuntimeError: the legacy's tree is not at [^:]*" <<< "$text" | sed 's/^RuntimeError: //'), and its vendored embit judges a mnemonic (SPECTER_LEGACY_ROOT names the tree of Specter-DIY, as for the gate)"
    else
      regen_bad=$((regen_bad + 1)); say FAILED "1 regen --check: $name (exit $code): $(grep -v '^$' <<< "$text" | tail -1 | cut -c1-300)"; quote "$text"
    fi
  done <<< "$failed_list"
  # port/map.json is proven only by a run of the gate under build/: where there is none, the chain
  # leaves that check out without a word, and the line here says so.
  if [[ -z ${STEP_TEXT["port map (gate evidence)"]+x} ]]; then
    say skipped "1 regen --check: port map (gate evidence) — build/ holds no run of the gate, and only a run proves port/map.json"
  fi
  if [[ $verdict == 'regen: OK ('* ]]; then
    say ok "1 regen --check: ${#names[@]} checks passed in $((SECONDS - began)) s"
  elif (( regen_bad > 0 )); then
    say FAILED "1 regen --check: $regen_bad of ${#names[@]} checks failed, $could could not run on this host (the lines above say which)"
  else
    say ok "1 regen --check: $(( ${#names[@]} - could )) of ${#names[@]} checks passed in $((SECONDS - began)) s; $could could not run on this host (the lines above say which)"
  fi
  # The ledger is what a gate was spent on: its check is Python's alone, and always has a line.
  if [[ -n ${STEP_TEXT[obligations]+x} ]]; then
    grep -qE '^obligations \(' <<< "$failed_list" || say ok "1 obligations: the ledger is what the tree gives (tools/obligations.py --check)"
  else
    out=$(timeout -k 5 "$REGEN_SECONDS" "$PY" tools/obligations.py --check 2>&1); status=$?
    if (( status == 0 )); then say ok "1 obligations: the ledger is what the tree gives (tools/obligations.py --check, run alone)"
    elif grep -qE "the legacy's tree is not at" <<< "$out"; then say skipped "1 obligations: $(grep -m1 -o -E "RuntimeError: the legacy's tree is not at [^:]*" <<< "$out" | sed 's/^RuntimeError: //'), and its vendored embit judges a mnemonic (SPECTER_LEGACY_ROOT names the tree of Specter-DIY, as for the gate)"
    else say FAILED "1 obligations (exit status $status): $(grep -v '^$' <<< "$out" | tail -1 | cut -c1-300)"; quote "$out"; fi
  fi
}

# ---- 2. the lock of each workspace is what its manifests say ----------------------------------------------
cargo_metadata() {  # WORKSPACE
  local ws=$1 pin out status
  pin=$(pin_of "$ws")
  [[ -n $pin ]] || { say skipped "2 $ws: the tree pins no toolchain ($ws/rust-toolchain.toml)"; return; }
  [[ -x $CARGO ]] || { say skipped "2 $ws: this host has no $CARGO"; return; }
  toolchain_is_installed "$pin" || { say skipped "2 $ws: the pinned toolchain $pin is not installed on this host, and the preflight goes to no network"; return; }
  out=$(cd "$ws" && RUSTUP_TOOLCHAIN=$pin "$CARGO" metadata --locked --offline --format-version 1 2>&1 > /dev/null); status=$?
  if (( status == 0 )); then say ok "2 $ws: cargo metadata --locked --offline ($pin)"
  else say_cargo "2 $ws: cargo metadata --locked --offline" "$out" "$status"; fi
}

# ---- 3. the Python and the shell the branch adds or changes compile ----------------------------------------
# What `python -m py_compile` compiles, without the .pyc: py_compile writes one whatever
# PYTHONDONTWRITEBYTECODE says, and the check leaves nothing in the tree.
syntax_check() {
  local f out n=0 bad_n=0 pyx=$PY changed=()
  [[ -x $PY ]] || pyx=python3
  while IFS= read -r f; do [[ -f $f ]] && changed+=("$f"); done < <(git diff --name-only --no-renames --diff-filter=AM "$base" HEAD -- '*.py' '*.sh')
  if (( ${#changed[@]} == 0 )); then say ok "3 py_compile and bash -n: the branch adds or changes no Python or shell file over $short_base"; return; fi
  for f in "${changed[@]}"; do
    n=$((n + 1))
    if [[ $f == *.sh ]]; then
      if ! out=$(bash -n "$f" 2>&1); then bad_n=$((bad_n + 1)); say FAILED "3 bash -n: $f: $(head -1 <<< "$out")"; fi
    elif ! out=$("$pyx" -c 'import sys
for name in sys.argv[1:]:
    try:
        with open(name, "rb") as handle:
            compile(handle.read(), name, "exec")
    except SyntaxError as err:
        print(f"{name}:{err.lineno}: {err.msg}")
        sys.exit(1)
    except OSError as err:
        print(f"{name}: {err.strerror}")
        sys.exit(1)' "$f" 2>&1); then bad_n=$((bad_n + 1)); say FAILED "3 py_compile: $f: $(head -1 <<< "$out")"; fi
  done
  if (( bad_n == 0 )); then say ok "3 py_compile and bash -n: $n files"
  else say FAILED "3 py_compile and bash -n: $bad_n of $n files (the lines above name them)"; fi
}

# ---- 4. the tests of the tools that need the tree and the interpreter only -------------------------------
# The files of the gate's list tools_tests (tools/gate.sh, read here and never changed) that
# need no build: the gate names after a file what it takes from one (`loopback`, `oracle`,
# `wasm`), and a file with none of them is run here as the gate runs it — alone, with nothing on
# its standard input, under the gate's timeout, judged by its exit status, its line "Ran N tests"
# and its last line. rust/board/tools/test_wasm_emulator.py is given `wasm` for its suite on the
# module the gate built; its first classes read the tree alone, so it runs here with
# SPECTE_WASM_GLUE naming no file, which skips the module's tests as a tree without the build does.
# The bound of the gate is for the hosts of the gate: on a host that cannot run it the same file
# can take ten times longer (x280, 2027-01-01: rust/board/tools/test_requirements.py takes 3 s
# there and 36 s to 51 s here), and a timeout would be the host's word, not the tree's. The bound
# here is four times the gate's; PREFLIGHT_TEST_TIMEOUT names another. A file that a bound of
# its own ends before that (a gate of stand-ins: exit status 124) is skipped with the reason.
TOOLS_TEST_TIMEOUT=$(sed -n 's/^TOOLS_TEST_TIMEOUT=\([0-9][0-9]*\).*/\1/p' tools/gate.sh)
tools_tests_list() {
  awk '/^tools_tests=\(/{on = 1; next} on && /^\)/{exit} on' tools/gate.sh \
    | sed -E -e 's/[[:space:]]+#.*$//' -e 's/^ *"//' -e 's/" *$//' -e 's/[[:space:]]+$//' | grep -v '^$'
}
tools_test() {  # FILE [VAR=VALUE] : one file of the tests; ends with 1 when it failed
  local file=$1 extra=${2-} out status count secs last why reason began envv=(PYTHONDONTWRITEBYTECODE=1) t=${PREFLIGHT_TEST_TIMEOUT:-$(( ${TOOLS_TEST_TIMEOUT:-120} * 4 ))}
  began=$SECONDS
  if [[ ! -f $file ]]; then say FAILED "4 $file (the file is not in the tree)"; return 1; fi
  if [[ $file == *.sh ]]; then
    out=$(timeout -k 5 "$t" bash "$file" < /dev/null 2>&1); status=$?
    if (( status == 0 )); then say ok "4 $file ($((SECONDS - began)) s)"; return 0; fi
    # 124 before the bound here is a bound of the file's own (a gate of stand-ins, under the clock
    # of a host faster than this one): the host's word, not the tree's.
    if (( status == 124 && SECONDS - began < t )); then say skipped "a bound of its own ended the file on this host (exit status 124 after $((SECONDS - began)) s; the bound here is ${t} s): 4 $file"; return 2; fi
    say FAILED "4 $file (exit status $status: $(grep -v '^$' <<< "$out" | tail -1 || printf 'it said nothing'))"; quote "$out"; return 1
  fi
  [[ -n $extra ]] && envv+=("$extra")
  out=$(env "${envv[@]}" timeout -k 5 "$t" "$PY" "$file" -v < /dev/null 2>&1); status=$?
  count=$(sed -n 's/^Ran \([0-9]*\) tests\? in \([0-9.]*\)s$/\1 \2/p' <<< "$out" | tail -1)
  read -r count secs <<< "${count:-}"
  last=$(grep -v '^$' <<< "$out" | tail -1)
  why=$(grep -E '^(FAIL|ERROR): ' <<< "$out" | sed 's/ (.*//' | sort -u | head -3 | paste -sd ';')
  if (( status == 124 || status == 137 )); then say FAILED "4 $file (timed out after ${t}s; it said last: $last)"; quote "$out"; return 1; fi
  if (( status != 0 )); then say FAILED "4 $file (exit status $status: ${why:-$last})"; quote "$out"; return 1; fi
  if [[ -z $count ]]; then say FAILED "4 $file (no line of a run of unittest: ${last:-it said nothing})"; quote "$out"; return 1; fi
  if (( count == 0 )); then say FAILED "4 $file (no test ran: ${last:-it said nothing})"; quote "$out"; return 1; fi
  if [[ $last != OK* ]]; then say FAILED "4 $file (${why:-$last})"; quote "$out"; return 1; fi
  if [[ $last == "OK (skipped="* ]]; then
    reason=$(grep -m1 '\.\.\. skipped ' <<< "$out" | sed 's/.*\.\.\. skipped //')
    local aside_n=${last#OK (skipped=}; aside_n=${aside_n%)}
    if (( count == aside_n )); then say FAILED "4 $file ($aside_n tests skipped and none passed: ${reason:-no reason given})"; quote "$out"; return 1; fi
    say ok "4 $file ($count tests, $secs s; $aside_n skipped: ${reason:-no reason given})"
  else
    say ok "4 $file ($count tests, $secs s)"
  fi
  return 0
}
tools_tests() {
  local entry file needs began=$SECONDS files=0 good=0 taken=0 wasm_seen=
  [[ -x $PY ]] || { say skipped "4 tools tests: $PY is not in this tree (docs/development.md, Before the first command)"; return; }
  while IFS= read -r entry; do
    read -r file needs <<< "$entry"
    [[ -z $file || -n $needs ]] && continue
    files=$((files + 1))
    case ${PREFLIGHT_SKIP_TESTS:-} in *" $file "*|"$file "*|*" $file"|"$file")
      taken=$((taken + 1)); say skipped "the reviewer took it out by name (PREFLIGHT_SKIP_TESTS): 4 $file"; continue ;; esac
    tools_test "$file" < /dev/null; case $? in 0) good=$((good + 1)) ;; 2) taken=$((taken + 1)) ;; esac
    [[ $file == rust/board/tools/test_wasm_emulator.py ]] && wasm_seen=1
  done < <(tools_tests_list)
  if [[ -z $wasm_seen ]]; then
    files=$((files + 1)); tools_test rust/board/tools/test_wasm_emulator.py SPECTE_WASM_GLUE=/no-glue-of-the-preflight/specte_wasm.js < /dev/null; case $? in 0) good=$((good + 1)) ;; 2) taken=$((taken + 1)) ;; esac
  fi
  if (( good + taken == files )); then say ok "4 tools tests on the tree: $files files in $((SECONDS - began)) s${taken:+; $taken taken out by the reviewer, said above}"
  else say FAILED "4 tools tests on the tree: $((files - good)) of $files files (the lines above name them)"; fi
}

# ---- 5. no secret in the commits the branch adds ----------------------------------------------------------
leak_check() {
  local count out status began=$SECONDS
  count=$(git rev-list --count "$base..HEAD")
  if (( count == 0 )); then say skipped "5 gitleaks: the branch adds no commit over $short_base"; return; fi
  command -v gitleaks > /dev/null 2>&1 || { say skipped "5 gitleaks: it is not on this host"; return; }
  out=$(gitleaks detect --source . --log-opts="$base..HEAD" --no-banner --redact < /dev/null 2>&1); status=$?
  if (( status == 0 )); then say ok "5 gitleaks: no leak in the $count commits over $short_base"
  elif (( status == 1 )); then say FAILED "5 gitleaks: leaks found in the $count commits over $short_base (redacted; the findings are below)"; quote "$out"
  else say skipped "5 gitleaks: it did not run (exit status $status): $(grep -v '^$' <<< "$out" | tail -1 | cut -c1-200)"; fi
}

# ---- 6. the board workspace checks, for the host and for the firmware's target --------------------------
# Only where a build may go (build_why): the two checks the gate makes of rust/board, as checks.
cargo_check() {  # LABEL ARGS... : one cargo check of rust/board under its pin, offline and locked
  local label=$1; shift
  local pin out status began=$SECONDS
  pin=$(pin_of rust/board)
  out=$(cd rust/board && RUSTUP_TOOLCHAIN=$pin CARGO_TARGET_DIR=$SCRATCH/target timeout -k 5 "$CARGO_SECONDS" "$CARGO" check -q --locked --offline "$@" 2>&1); status=$?
  if (( status == 0 )); then say ok "6 cargo check of rust/board, $label ($pin, $((SECONDS - began)) s)"
  else say_cargo "6 cargo check of rust/board, $label" "$out" "$status"; fi
}
cargo_checks() {
  local pin
  if [[ -n $BUILD_WHY ]]; then say skipped "6 cargo check of rust/board, for the host and for thumbv7em-none-eabihf: $BUILD_WHY"; return; fi
  pin=$(pin_of rust/board)
  toolchain_is_installed "$pin" || { say skipped "6 cargo check of rust/board: the pinned toolchain $pin is not installed on this host, and the preflight goes to no network"; return; }
  mkdir -p "$SCRATCH/target"
  cargo_check "for the host (the tests of specte-card, specte-device and specte-render: what the gate's host step compiles)" --tests -p specte-card -p specte-device -p specte-render
  if env -u RUSTUP_TOOLCHAIN "${CARGO%/*}/rustup" target list --toolchain "$pin" --installed 2> /dev/null | grep -qx thumbv7em-none-eabihf; then
    cargo_check "for thumbv7em-none-eabihf (the gate's own check of the firmware)" -p specte-board --target thumbv7em-none-eabihf
  else
    say skipped "6 cargo check of rust/board for thumbv7em-none-eabihf: the target is not installed for $pin on this host, and the preflight goes to no network (rustup target add thumbv7em-none-eabihf --toolchain $pin makes it)"
  fi
}

# ---- the run -----------------------------------------------------------------------------------------------
read -r disk_use disk_name _ < <(disk_state "${SCRATCH:-.}")
printf 'preflight: %s at %s, %s uncommitted path(s), against %s (%s); %s; the disk of %s %s %% used, %s\n' \
  "$branch" "$(cut -c1-12 <<< "$head")" "$dirty" "$short_base" "$base_what" "$(date -u +%Y-%m-%dT%H:%MZ)" \
  "${SCRATCH:-the tree}" "$disk_use" "$disk_name"
regen_check
cargo_metadata rust
cargo_metadata rust/board
syntax_check
tools_tests
leak_check
cargo_checks
printf 'preflight %s@%s over %s, %s: %d ok, %d FAILED, %d skipped, in %d s on %s (the disk %s %% used, %s)\n' \
  "$branch" "$(cut -c1-12 <<< "$head")" "$short_base" "$(date -u +%Y-%m-%dT%H:%MZ)" "$ok" "$bad" "$aside" "$SECONDS" "$(hostname)" "$disk_use" "$disk_name"
(( bad > 0 )) && exit 1
exit 0
