#!/bin/bash
# checks.sh: every check of the lane on the tree it is run on, each under a memory ceiling,
# and what they say in host-checks.txt.
#
#     docs/research/experiments/2026-12-10-storage/checks.sh > docs/research/.../host-checks.txt
#
# Needs on the host: SPECTER_LEGACY_ROOT (a root with `src` of the oracle and the embit of
# f469-disco: legacy_root.sh makes one), mkfs.vfat, the mtools and fsck.fat (the tests of
# the card), and $HOME/specte-virt/lanes/bounded.sh (or $BOUNDED). Without a ceiling it refuses:
# on 2026-12-10 a test of this lane grew to 19.9 GB and thrashed its host (growth/README.md).
# Every command runs from the root of the checkout, with its output kept under $KEEP
# (~/.specte-virt/lanes/storage-scratch by default) and summed up here; the last 60 lines
# are printed for a check that fails.
set -u
. "$(dirname "$0")/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
KEEP=${KEEP:-$HOME/specte-virt/lanes/storage-scratch}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage}
ceiling_needed
[ -n "${SPECTER_LEGACY_ROOT:-}" ] || { echo "REFUSED: SPECTER_LEGACY_ROOT is not set (legacy_root.sh makes a root): the tools and validate_spec read the tree of the legacy" >&2; exit 2; }
ROOT=$(git rev-parse --show-toplevel)
cd "$ROOT" || exit 1
mkdir -p "$KEEP"
N=0
FAILED=""
# run <ceiling> <command...>: under the ceiling, the output kept, the exit status said
run() {
  local mem=$1 t0 rc log
  shift
  t0=$(date +%s)
  N=$((N + 1))
  log="$KEEP/check-$N.log"
  under "$mem" "$@" > "$log" 2>&1
  rc=$?
  echo "   (exit $rc, $(( $(date +%s) - t0 )) s, $(grep -c "" "$log") lines in $log)"
  [ "$rc" = 0 ] || { FAILED="$FAILED [$N]"; tail -60 "$log" | cut -c1-220; }
  return $rc
}
# said <pattern>: the lines of the last log that say how it went
said() { grep -E "$1" "$KEEP/check-$N.log" | cut -c1-220; }
LB=$CARGO_TARGET_DIR/x86_64-unknown-linux-gnu/debug/examples/loopback
export SPECTER_LOOPBACK=$LB
echo "== head $(git rev-parse --short HEAD) ($(git status --porcelain | wc -l) paths not committed); $(date -u +%FT%TZ)"
echo "== ceiling: BOUNDED_MEM=6G for what is built and tested, CARGO_BUILD_JOBS=$CARGO_BUILD_JOBS, target $CARGO_TARGET_DIR"
echo "== SPECTER_LEGACY_ROOT=${SPECTER_LEGACY_ROOT:-not set}"

echo "== rust: cargo test --workspace"
run 6G bash -c "cd rust && cargo test --workspace" && said "^test .* FAILED|^error|^warning|test result|panicked"

echo "== rust/board: cargo host-test"
run 6G bash -c "cd rust/board && cargo host-test" && said "^test .* FAILED|^error|^warning|test result|panicked"

echo "== rust/board: cargo build (the firmware, thumbv7em-none-eabihf)"
run 6G bash -c "cd rust/board && cargo build" && said "Finished|^error"

echo "== rust/board: the example of the device for the host (what the suites drive)"
run 6G bash -c "cd rust/board && cargo build --target x86_64-unknown-linux-gnu -p specte-device --example loopback" && said "Finished|^error"

echo "== the firmware, release, the profile of the board (size: text data bss; the chip has 2,097,152 bytes of flash)"
for features in "" "--features wallet"; do
  run 6G bash -c "cd rust/board && cargo build --release -q $features" && said "^error"
  ELF=$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/specte-board
  if [ -f "$ELF" ]; then
    read -r text data bss _ _ _ < <(size "$ELF" | sed -n 2p)
    echo "   ${features:-recorded answers}: text $text data $data bss $bss left $(( 2097152 - text - data ))"
  fi
done

echo "== .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_*.py'"
run 6G .venv/bin/python -m unittest discover -s rust/board/tools -p 'test_*.py' && tail -8 "$KEEP/check-$N.log" | cut -c1-220

echo "== .venv/bin/python tools/validate_spec.py"
run 6G .venv/bin/python tools/validate_spec.py && grep -v ": ok$" "$KEEP/check-$N.log" | tail -6 | cut -c1-220

echo "== what is generated is what the tools write"
run 6G .venv/bin/python tools/compile_spec.py --check && tail -1 "$KEEP/check-$N.log"
run 6G .venv/bin/python tools/gen_robot.py --check && tail -1 "$KEEP/check-$N.log"
run 6G .venv/bin/python tools/legacy_map.py --check && tail -2 "$KEEP/check-$N.log"
# the port map is made from the outputs of the gate and checked where the gate runs: on a
# lane without them the tool says so and exits 2, which is not a failure of the tree
run 6G .venv/bin/python tools/gen_port_map.py --check
if grep -q "cannot check the port map" "$KEEP/check-$N.log"; then
  echo "   not checkable here (the outputs of the gate are not under build/): checked where the gate runs"
  FAILED=${FAILED%" [$N]"}
fi
tail -2 "$KEEP/check-$N.log" | cut -c1-200

# the brackets keep the pattern from matching this script's own command line
echo "== nothing left running of the lane: $(pgrep -f "[t]arget/storage/.*loopback" | wc -l) loopback(s), $(pgrep -f "[b]in/micropython_unix" | wc -l) legacy simulator(s)"
echo "== $(date -u +%FT%TZ) failed checks:${FAILED:- none}"
ceiling_kept && [ -z "$FAILED" ]
