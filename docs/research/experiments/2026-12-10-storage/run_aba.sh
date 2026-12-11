#!/bin/bash
# A/B/A on the five stories that save (#136). A: the base commit in a plain copy under
# <work>/main (git archive: no worktree of the repository is touched), with its loopback
# changed in the copy alone to answer "sd": true: it has no card, so nothing is written. B:
# the loopback built from the checkout, the head of the lane. Each run keeps its log, the
# card of every story, and what the DOS tools read in each card (cards.log).
#
#     run_aba.sh <checkout> <where to work> <base commit> <label>
#
# SPECTER_LEGACY_ROOT names the tree of the legacy, CARGO_TARGET_DIR the build directory of
# the checkout (the loopback of B is built there first, with the card of the head:
# run_suites.sh builds it), and A_TARGET the build directory of A ($WORK/target). A_TARGET
# must be another directory than the one of the checkout: an example has one path in a
# build directory, and the loopback of A built there took the place of the one of the head
# on 2026-12-10 (the run said "files in the cards: 0" for B). The binary of the head is
# kept under $WORK before A is built. The console is started on port $PORT (7103) and ended
# with each run, at a signal too. Every build and every run is under a memory ceiling
# (ceiling.sh): without one the script refuses.
set -u
CHECKOUT=$(readlink -f "$1"); WORK=$2; BASE=$3; LABEL=$4
. "$(dirname "$0")/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
A_TARGET=${A_TARGET:-$WORK/target}
PORT=${ABA_PORT:-7103}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4} PYTHONDONTWRITEBYTECODE=1
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage}
: "${SPECTER_LEGACY_ROOT:?set SPECTER_LEGACY_ROOT (legacy_root.sh makes a root)}"
ceiling_needed
command -v ss > /dev/null || { echo "REFUSED: ss is needed to end a console by its port" >&2; exit 2; }
LOOPBACK_OF_RUN=$WORK/
if [ "$(readlink -f "$A_TARGET")" = "$(readlink -f "$CARGO_TARGET_DIR")" ]; then
  echo "REFUSED: A_TARGET ($A_TARGET) is the build directory of the checkout: the loopback of A would take the place of the one of the head" >&2
  exit 2
fi
HEAD_BIN=$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback
[ -x "$HEAD_BIN" ] || { echo "REFUSED: no loopback of the head at $HEAD_BIN (run_suites.sh builds it)" >&2; exit 2; }
if ss -ltn 2>/dev/null | awk '{ print $4 }' | grep -q -E "[:.]($PORT)\$"; then
  echo "REFUSED: port $PORT is taken on this host (ABA_PORT= chooses another)"; exit 2
fi
mkdir -p "$WORK/main" "$A_TARGET"
# the binary of the head is kept before anything else is built
cp "$HEAD_BIN" "$WORK/loopback-head-$LABEL"
cd "$WORK" || exit 1
if [ ! -d main/rust ]; then
  git -C "$CHECKOUT" archive "$BASE" | tar -x -C main
  # in the copy alone: the loopback of main says a card is present, and has nothing behind it
  grep -c '"sd": false,' main/rust/board/device/examples/loopback.rs
  sed -i 's/"sd": false,/"sd": true,/' main/rust/board/device/examples/loopback.rs
  grep -c '"sd": true,' main/rust/board/device/examples/loopback.rs
fi
# the whole tree of A is built in a directory of its own: two jobs at a time, under the ceiling
(cd "$WORK/main/rust/board" && CARGO_TARGET_DIR="$A_TARGET" under 6G env CARGO_BUILD_JOBS=${A_JOBS:-2} cargo build -q --offline -p specte-device --example loopback --target x86_64-unknown-linux-gnu) || { echo "REFUSED: the loopback of A was not built"; exit 1; }
MAIN_BIN=$A_TARGET/x86_64-unknown-linux-gnu/debug/examples/loopback
HEAD_BIN=$WORK/loopback-head-$LABEL
PY=$CHECKOUT/.venv/bin/python
cd "$CHECKOUT" || exit 1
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
stop_console() { stop_port "$PORT"; }
trap 'stop_console; exit 130' INT TERM HUP
trap stop_console EXIT
run() {  # name binary
  local NAME=$1 BIN=$2 OUT=$WORK/$1 RC=0
  mkdir -p "$OUT/images"
  "$PY" rust/board/tools/sdcard.py make "$OUT/seed.img" --size 8 || exit 1
  under 6G "$PY" rust/board/tools/loopback_console.py --loopback "$BIN" --real --sd "$OUT/seed.img" --sd-keep "$OUT/images" --port "$PORT" --quiet > "$OUT/console.out" 2>&1 &
  sleep 2
  under 6G "$PY" tools/run_stories.py --target serial --console "socket://127.0.0.1:$PORT" --spec 8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf --wipe --suite recorded crawl.013 crawl.019 crawl.020 --out "$OUT/out" > "$OUT/recorded.log" 2>&1 || RC=$?
  under 6G "$PY" tools/run_stories.py --target serial --console "socket://127.0.0.1:$PORT" --spec 8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf --wipe --suite edges edge.007 edge.036 --out "$OUT/out" > "$OUT/edges.log" 2>&1 || RC=$?
  stop_console
  { for image in "$OUT"/images/*.img; do echo "== $(basename "$image")"; mdir -i "$image" ::/ | sed -n '/Directory for/,$p'; done; } > "$OUT/cards.log" 2>&1
  echo "$NAME: $(grep -c ' PASS ' "$OUT/recorded.log" "$OUT/edges.log" | tr '\n' ' ') | files in the cards: $(grep -c ' bytes$' "$OUT/cards.log") | exit $RC"
  [ -z "$(listener_of "$PORT")" ] || { echo "REFUSED: the console of $NAME is still on the port $PORT"; FAILED=1; }
  [ "$RC" = 0 ] || { echo "REFUSED: a run of $NAME ended with $RC (97: it was not under a ceiling): no evidence"; FAILED=1; }
}
FAILED=0
run A1-main-"$LABEL" "$MAIN_BIN"
run B-head-"$LABEL" "$HEAD_BIN"
run A2-main-"$LABEL" "$MAIN_BIN"
sha256sum "$MAIN_BIN" "$HEAD_BIN" > "$WORK/binaries-$LABEL.txt"
cat "$WORK/binaries-$LABEL.txt"
trap - EXIT INT TERM HUP
ceiling_kept && [ "$FAILED" = 0 ]
