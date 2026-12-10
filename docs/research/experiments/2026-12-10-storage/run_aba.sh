#!/bin/bash
# A/B/A on the five stories that save (#136). A: main at 2a6c24c in a plain copy under
# <work>/main (git archive: no worktree of the repository is touched), with its loopback
# changed in the copy alone to answer "sd": true: it has no card, so nothing is written. B: the
# loopback built from the checkout, the head of the lane. Each run keeps its log, the card of
# every story, and what the DOS tools read in each card (cards.log).
#
#     run_aba.sh <checkout> <where to work> <base commit> <label>
#
# SPECTER_LEGACY_ROOT names the tree of the legacy, CARGO_TARGET_DIR the build directory of
# the checkout (the loopback of B must be built there beforehand: `cargo host-test --no-run`
# or run_suites.sh). The console is started on port 7103 and ended with each run.
set -u
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-8} PYTHONDONTWRITEBYTECODE=1 SPECTER_LEGACY_ROOT=${SPECTER_LEGACY_ROOT:-/root/src/specter-diy}
CHECKOUT=$1; WORK=$2; BASE=$3; LABEL=$4
mkdir -p "$WORK/main" "$WORK/target"
cd "$WORK" || exit 1
if [ ! -d main/rust ]; then
  git -C "$CHECKOUT" archive "$BASE" | tar -x -C main
  # in the copy alone: the loopback of main says a card is present, and has nothing behind it
  grep -c '"sd": false,' main/rust/board/device/examples/loopback.rs
  sed -i 's/"sd": false,/"sd": true,/' main/rust/board/device/examples/loopback.rs
  grep -c '"sd": true,' main/rust/board/device/examples/loopback.rs
fi
cd "$WORK/main/rust/board" || exit 1
CARGO_TARGET_DIR="$WORK/target" cargo build -q --offline -p specte-device --example loopback --target x86_64-unknown-linux-gnu || exit 1
MAIN_BIN=$WORK/target/x86_64-unknown-linux-gnu/debug/examples/loopback
HEAD_BIN=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage}/x86_64-unknown-linux-gnu/debug/examples/loopback
PY=$CHECKOUT/.venv/bin/python
cd "$CHECKOUT" || exit 1
run() {  # name binary
  local NAME=$1 BIN=$2 OUT=$WORK/$1
  mkdir -p "$OUT/images"
  $PY rust/board/tools/sdcard.py make "$OUT/seed.img" --size 8 || exit 1
  $PY rust/board/tools/loopback_console.py --loopback "$BIN" --real --sd "$OUT/seed.img" --sd-keep "$OUT/images" --port 7103 --quiet > "$OUT/console.out" 2>&1 &
  local CONSOLE=$!
  sleep 2
  $PY tools/run_stories.py --target serial --console socket://127.0.0.1:7103 --spec 8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf --wipe --suite recorded crawl.013 crawl.019 crawl.020 --out "$OUT/out" > "$OUT/recorded.log" 2>&1
  $PY tools/run_stories.py --target serial --console socket://127.0.0.1:7103 --spec 8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf --wipe --suite edges edge.007 edge.036 --out "$OUT/out" > "$OUT/edges.log" 2>&1
  kill $CONSOLE 2>/dev/null; wait $CONSOLE 2>/dev/null
  { for image in "$OUT"/images/*.img; do echo "== $(basename "$image")"; mdir -i "$image" ::/ | sed -n '/Directory for/,$p'; done; } > "$OUT/cards.log" 2>&1
  echo "$NAME: $(grep -c ' PASS ' "$OUT/recorded.log" "$OUT/edges.log" | tr '\n' ' ') | files in the cards: $(grep -c ' bytes$' "$OUT/cards.log")"
}
run A1-main-"$LABEL" "$MAIN_BIN"
run B-head-"$LABEL" "$HEAD_BIN"
run A2-main-"$LABEL" "$MAIN_BIN"
sha256sum "$MAIN_BIN" "$HEAD_BIN" > "$WORK/binaries-$LABEL.txt"
cat "$WORK/binaries-$LABEL.txt"
