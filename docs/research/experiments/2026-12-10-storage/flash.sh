#!/bin/bash
# flash.sh <commit> <label>: the firmware at a commit, built in a worktree and a build
# directory of its own with the toolchain and the profile of the tree, and the size of its
# two builds (the recorded answers; with the wallet). The figures of the head are in
# host-checks.txt (checks.sh); this is for another commit, `main`, to say what a lane costs.
#
#     docs/research/experiments/2026-12-10-storage/flash.sh origin/main main-<sha>
#
# Writes flash-<label>.txt beside itself, with the commit and the toolchain. The worktree
# and the build directory go with the run. Every build is under a memory ceiling
# (ceiling.sh); on a host that has `heavy` (AGENTS.md), run it through that.
set -u
COMMIT=${1:?commit}
LABEL=${2:?label}
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
WORK=${WORK:-$HOME/specte-virt/lanes/storage-scratch/flash-$LABEL}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
ceiling_needed
ROOT=$(git rev-parse --show-toplevel) || exit 1
git -C "$ROOT" cat-file -e "$COMMIT^{commit}" 2> /dev/null || { echo "REFUSED: $COMMIT is not a commit of this repository" >&2; exit 2; }
mkdir -p "$WORK"
[ -d "$WORK/tree" ] && git -C "$ROOT" worktree remove --force "$WORK/tree"
git -C "$ROOT" worktree add --detach -q "$WORK/tree" "$COMMIT" || { echo "REFUSED: the worktree of $COMMIT was not made" >&2; exit 1; }
# the worktree and the build directory go with the run, at a signal too
trap 'git -C "$ROOT" worktree remove --force "$WORK/tree" 2> /dev/null; git -C "$ROOT" worktree prune; rm -rf "$WORK"' EXIT INT TERM HUP
OUT=$HERE/flash-$LABEL.txt
{
  echo "commit $(git -C "$WORK/tree" rev-parse HEAD)"
  echo "built $(date -u +%FT%TZ) on $(hostname) in a worktree and a build directory of its own; rustc $(rustc --version | cut -d' ' -f2), cargo $(cargo --version | cut -d' ' -f2)"
  echo "release, the profile of the board (size: text data bss; the chip has 2,097,152 bytes of flash)"
  for features in "--features wallet" ""; do
    # shellcheck disable=SC2086
    if ! (cd "$WORK/tree/rust/board" && CARGO_TARGET_DIR="$WORK/target" under 6G env CARGO_BUILD_JOBS=${FLASH_JOBS:-2} cargo build --release -q -p specte-board $features); then
      echo "REFUSED: the firmware was not built (${features:-the recorded answers})"
      exit 1
    fi
    ELF=$WORK/target/thumbv7em-none-eabihf/release/specte-board
    if [ -n "$features" ]; then named="with the wallet"; else named="the recorded answers"; fi
    echo "$named: $(size "$ELF" | sed -n 2p | awk '{ print "text " $1 " data " $2 " bss " $3 " left " 2097152 - $1 - $2 }')"
  done
} > "$OUT" 2>&1
cat "$OUT"
ceiling_kept
