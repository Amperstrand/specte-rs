#!/bin/bash
# Both story suites on the loopback with the real wallet and a card: one console per suite,
# each connection (each story) with a fresh copy of the seed image, kept to be read back with
# verify_run.py afterwards.
#
#     run_suites.sh <checkout> <where to keep the run> <label of the run>
#
# SPECTER_LEGACY_ROOT names the tree of the legacy (the harness reads its bip39),
# CARGO_TARGET_DIR the build directory. The consoles are started on ports 7101 and 7102 and
# ended with the run; nothing stays running.
set -u
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-8}
export PYTHONDONTWRITEBYTECODE=1 SPECTER_LEGACY_ROOT=${SPECTER_LEGACY_ROOT:-/root/src/specter-diy}
CHECKOUT=$1; KEEP=$2; LABEL=$3
cd "$CHECKOUT/rust/board" || exit 1
cargo build -q -p specte-device --example loopback --target x86_64-unknown-linux-gnu || exit 1
BIN=$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback
mkdir -p "$KEEP/recorded" "$KEEP/edges"
cp "$BIN" "$KEEP/loopback-$LABEL"
"$CHECKOUT/.venv/bin/python" "$CHECKOUT/rust/board/tools/sdcard.py" make "$KEEP/seed.img" --size 8 || exit 1
"$CHECKOUT/.venv/bin/python" "$CHECKOUT/rust/board/tools/loopback_console.py" --loopback "$KEEP/loopback-$LABEL" --real --sd "$KEEP/seed.img" --sd-keep "$KEEP/recorded/images" --port 7101 --quiet > "$KEEP/recorded/console.out" 2>&1 &
C1=$!
"$CHECKOUT/.venv/bin/python" "$CHECKOUT/rust/board/tools/loopback_console.py" --loopback "$KEEP/loopback-$LABEL" --real --sd "$KEEP/seed.img" --sd-keep "$KEEP/edges/images" --port 7102 --quiet > "$KEEP/edges/console.out" 2>&1 &
C2=$!
sleep 2
cd "$CHECKOUT" || exit 1
SPEC=8eab8c3db924fc4e925b7c5191e8e48a9fbcebaf
( .venv/bin/python tools/run_stories.py --target serial --console socket://127.0.0.1:7101 --spec $SPEC --wipe --suite recorded --out "$KEEP/recorded/out" > "$KEEP/recorded/run.log" 2>&1; echo "exit $?" >> "$KEEP/recorded/run.log" ) &
R1=$!
( .venv/bin/python tools/run_stories.py --target serial --console socket://127.0.0.1:7102 --spec $SPEC --wipe --suite edges --out "$KEEP/edges/out" 2>&1 | tee "$KEEP/edges/run.log" > /dev/null; echo "exit ${PIPESTATUS[0]}" >> "$KEEP/edges/run.log" ) &
R2=$!
wait $R1 $R2
kill $C1 $C2 2>/dev/null
wait $C1 $C2 2>/dev/null
echo "done $LABEL: $(tail -1 "$KEEP/recorded/run.log") / $(tail -1 "$KEEP/edges/run.log")"
