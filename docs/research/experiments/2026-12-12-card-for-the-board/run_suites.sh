#!/bin/bash
# The story suites on the loopback with the real wallet and a card: one console per suite,
# each connection (each story) with a fresh copy of the seed image, kept to be read back with
# verify_run.py afterwards.
#
#     run_suites.sh <checkout> <where to keep the run> <label of the run> [suite ...]
#
# The suites: recorded, edges and wallet_types (the three of tools/run_stories.py), and
# ways_back (the stories of #190, by their file). One console per suite, on 127.0.0.1 alone,
# on the ports 7101 and up; every console is ended with the run, at a signal too, and a
# console is still on its port after the run only if the script could not end it: the last
# line says so. Nothing stays running.
# A copy of that script for the note of 2026-12-12 (card-for-the-board), with the spec the
# loopback says today: the board of `main` is a port of fa39eb7 of the legacy, not of 8eab8c3,
# and with the spec of the original nothing runs (`identity: ... nothing ran`). The header
# aside, the line of SPEC is all that differs (`diff` says so).
# SPECTER_LEGACY_ROOT names the tree of the legacy (the harness reads its bip39),
# CARGO_TARGET_DIR the build directory. The example is built here; SPECTE_LOOPBACK is not
# read. Every build and every run is under a memory ceiling (ceiling.sh): without one the
# script refuses.
set -u
CHECKOUT=$(readlink -f "$1"); KEEP=$2; LABEL=$3; shift 3
. "$(dirname "$0")/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
SUITES=${*:-recorded edges wallet_types ways_back}
FIRST_PORT=${FIRST_PORT:-7101}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
export PYTHONDONTWRITEBYTECODE=1
ceiling_needed
command -v ss > /dev/null || { echo "REFUSED: ss is needed to end a console by its port" >&2; exit 2; }
LOOPBACK_OF_RUN=$KEEP/
: "${SPECTER_LEGACY_ROOT:?set SPECTER_LEGACY_ROOT (legacy_root.sh makes a root)}"
if ss -ltn 2>/dev/null | awk '{ print $4 }' | grep -q -E "[:.]($FIRST_PORT)\$"; then
  echo "REFUSED: port $FIRST_PORT is taken on this host (FIRST_PORT= chooses another)"; ss -ltn | grep -E ":$FIRST_PORT\b"; exit 2
fi
cd "$CHECKOUT/rust/board" || exit 1
under 6G cargo build -q -p specte-device --example loopback --target x86_64-unknown-linux-gnu || exit 1
BIN=$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback
PY=$CHECKOUT/.venv/bin/python
mkdir -p "$KEEP"
# the binary is kept under its label: it is what was driven, and the next build replaces the other
cp "$BIN" "$KEEP/loopback-$LABEL"
sha256sum "$KEEP/loopback-$LABEL" | cut -c1-64 > "$KEEP/loopback-$LABEL.sha256"
cd "$CHECKOUT" || exit 1
SPEC=fa39eb7f9787c59a2a7f47e7970b2f281be606cd
how() { case $1 in ways_back) echo "--stories spec/stories/ways_back_v1.json" ;; *) echo "--suite $1" ;; esac; }
# The console on a port is the process that listens on 127.0.0.1 and that port. It is not
# the job the script started: `under` runs it in a subshell, and the PID of the job is the
# subshell's (on 2026-12-10 four consoles stayed on their ports after the run for that
# reason). The port is looked at before the run begins, not taken: a console is ended only if its
# command line is the console of this run.
listener_of() {
  ss -ltnp 2>/dev/null | awk -v port="$1" '$4 == "127.0.0.1:" port' | sed -n 's/.*pid=\([0-9][0-9]*\).*/\1/p' | head -1
}
stop_port() {
  local pid
  pid=$(listener_of "$1")
  [ -n "$pid" ] || return 0
  # only a console of this run is ended: the port is looked at before the run, not taken
  case "$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null)" in
    *loopback_console.py*"$LOOPBACK_OF_RUN"*) ;;
    *) echo "REFUSED: the process on the port $1 (pid $pid) is not a console of this run: left alone" >&2; return 1;;
  esac
  kill "$pid" 2>/dev/null
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$pid" 2>/dev/null || return 0
    sleep 0.2
  done
  kill -9 "$pid" 2>/dev/null
}
RUNS=()
# the consoles end with the run, at a signal too
stop_consoles() {
  local port=$FIRST_PORT
  for SUITE in $SUITES; do
    stop_port "$port"
    port=$((port + 1))
  done
}
trap 'stop_consoles; exit 130' INT TERM HUP
trap stop_consoles EXIT
PORT=$FIRST_PORT
for SUITE in $SUITES; do
  mkdir -p "$KEEP/$SUITE/images"
  under 6G "$PY" rust/board/tools/loopback_console.py --loopback "$KEEP/loopback-$LABEL" --real --sd "$KEEP/seed.img" --sd-keep "$KEEP/$SUITE/images" --port "$PORT" --quiet > "$KEEP/$SUITE/console.out" 2>&1 &
  PORT=$((PORT + 1))
done
# shellcheck disable=SC2046
"$PY" "$CHECKOUT/rust/board/tools/sdcard.py" make "$KEEP/seed.img" --size 8 || { echo "REFUSED: the seed image was not made"; exit 1; }
sleep 2
PORT=$FIRST_PORT
for SUITE in $SUITES; do
  # shellcheck disable=SC2046
  ( under 6G "$PY" tools/run_stories.py --target serial --console "socket://127.0.0.1:$PORT" $(how "$SUITE") --spec $SPEC --wipe --out "$KEEP/$SUITE/out" > "$KEEP/$SUITE/run.log" 2>&1; echo "exit $?" >> "$KEEP/$SUITE/run.log" ) &
  RUNS+=($!)
  PORT=$((PORT + 1))
done
FAILED=0
i=0
for SUITE in $SUITES; do
  wait "${RUNS[$i]}"
  RC=$?
  [ "$RC" = 0 ] || FAILED=1
  # a run that could not have its ceiling leaves it in its log (`under` says so)
  [ "$RC" != 97 ] || echo "REFUSED: the run of $SUITE was not under a ceiling: no evidence" | tee -a "$KEEP/$SUITE/run.log"
  "$PY" - "$KEEP/$SUITE/run.log" "$SUITE" <<'PY'
import json, sys
lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().splitlines()
summary = next((json.loads(line) for line in reversed(lines) if line.startswith("{") and '"stories"' in line), None)
if summary is None:
    print(f"{sys.argv[2]}: NO SUMMARY ({lines[-1][:120] if lines else 'an empty log'})")
else:
    stories = summary["stories"]
    ok = lambda v: v.get("ok") if isinstance(v, dict) else v  # noqa: E731
    counts = {"pass": sum(ok(v) is True for v in stories.values()), "skip": sum(ok(v) == "skip" for v in stories.values()),
              "fail": sum(ok(v) is False for v in stories.values())}
    print(f"{sys.argv[2]}: {len(stories)} stories, {counts['pass']} pass, {counts['skip']} skipped, {counts['fail']} fail; "
          f"board: {summary.get('board')}; {sys.argv[1].split('/')[-2]}/run.log")
PY
  i=$((i + 1))
done
stop_consoles
trap - EXIT INT TERM HUP
LEFT=""
port=$FIRST_PORT
for SUITE in $SUITES; do
  [ -z "$(listener_of "$port")" ] || LEFT="$LEFT $port"
  port=$((port + 1))
done
echo "done $LABEL (some run ended otherwise than well: $FAILED; a console left on a port:${LEFT:- none})"
ceiling_kept && [ "$FAILED" = 0 ] && [ -z "$LEFT" ]
