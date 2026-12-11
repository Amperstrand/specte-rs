#!/bin/bash
# prove-ledger.sh: what the change of #196 says, in three parts, each under a memory ceiling
# (ceiling.sh of the lane storage is not here: this is tools/obligations.py and Python alone,
# but the journal is recorded by a build of the crate, so the whole script runs under one).
#
#   BOUNDED_MEM=6G ~/specte-virt/lanes/bounded.sh docs/research/experiments/2026-12-11-ledger-and-error-alert/prove-ledger.sh
#
#   1. on this tree: the journal recorded again and the ledger checked, with the tool as it is
#      on `main` and with the tool of this tree; the sha256 of the three files before and after
#      the tool of this tree writes them (the proof that the ledger of `main` is what it was);
#   2. the tests of the tool, and its mutation check;
#   3. on another tree, made here and never pushed (`main` with `board/storage-seam` merged and
#      the four files of the change on top): what the tool of `main` says of it, then, with the
#      tool of this tree, --journal, --write --accept-additions and --check, and what the ledger
#      of that tree says of each story, before and after.
# The worktree of the third part goes with the script, at a signal too; its branch is deleted.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../../../.." && pwd)
SCRATCH=${SCRATCH:-$HOME/specte-virt/lanes/storage-scratch/infra}
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
OTHER=${OTHER:-origin/board/storage-seam}     # the branch that brings the lines of the card (#172)
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export PYTHONDONTWRITEBYTECODE=1 CARGO_BUILD_JOBS=4
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage-infra}
export SPECTER_LEGACY_ROOT=${SPECTER_LEGACY_ROOT:-$HOME/specte-virt/lanes/storage-scratch/legacy-root}
PY=$ROOT/.venv/bin/python
FILES="port/obligations.json docs/coordination/OBLIGATIONS.md docs/research/experiments/2026-12-10-obligations-ledger/journal.tsv"
CHANGE="tools/obligations.py tools/test_obligations.py port/ledger.json docs/research/experiments/2026-12-10-obligations-ledger/mutation_check.py"
[ -x "$BOUNDED" ] || { echo "REFUSED: no bounded.sh at \$BOUNDED ($BOUNDED)" >&2; exit 2; }
[ -x "$PY" ] || { echo "REFUSED: no .venv in $ROOT (the brief of the unit says how it is made)" >&2; exit 2; }
[ -d "$SPECTER_LEGACY_ROOT/f469-disco/libs/common/embit/src/embit" ] || { echo "REFUSED: SPECTER_LEGACY_ROOT does not name the tree of the legacy" >&2; exit 2; }
cd "$ROOT" || exit 1
mkdir -p "$SCRATCH"
BEFORE=$ROOT/tools/_obligations_of_main.py
WT=$SCRATCH/wt-throwaway
clean() {
  rm -f "$BEFORE"
  [ ! -d "$WT" ] || git worktree remove --force "$WT" 2> /dev/null
  git worktree prune 2> /dev/null
  git branch -D -q throwaway/ledger-with-storage 2> /dev/null
}
trap 'clean' EXIT INT TERM HUP

echo "== 1. this tree, $(git rev-parse --short HEAD) ($(git status --porcelain -- $CHANGE | wc -l) of the files of the change not committed): is the ledger of main what it was?"
echo "commit of the tool of main here: origin/main $(git rev-parse --short origin/main)"
sha256sum $FILES | cut -c1-64,66-135
git status --porcelain -- $FILES | sed 's/^/   not as committed before the run: /'
git show origin/main:tools/obligations.py > "$BEFORE"
echo "--- the tool of main: --journal --check"
"$PY" "$BEFORE" --journal --check 2>&1 | cut -c1-200
sha256sum $FILES | cut -c1-64,66-135 | sed 's/^/   after the tool of main: /'
rm -f "$BEFORE"
echo "--- the tool of this tree: --journal --check, then --write"
"$PY" tools/obligations.py --journal --check 2>&1 | cut -c1-200
"$PY" tools/obligations.py --write 2>&1 | head -1 | cut -c1-200
sha256sum $FILES | cut -c1-64,66-135 | sed 's/^/   after the tool of this tree: /'
LEFT=$(git status --porcelain -- $FILES | wc -l)
echo "the three files as the tree holds them, after the tool of this tree wrote them: $LEFT differ"
[ "$LEFT" = 0 ] || echo "THE LEDGER OF MAIN IS NOT WHAT IT WAS"

echo "== 2. the tests of the tool, and its mutation check"
"$PY" -W error tools/test_obligations.py 2>&1 | tail -3
"$PY" docs/research/experiments/2026-12-10-obligations-ledger/mutation_check.py > "$SCRATCH/mutation-check.txt" 2>&1
echo "mutation check: $(tail -1 "$SCRATCH/mutation-check.txt") | killed $(grep -c '^kills ' "$SCRATCH/mutation-check.txt"), survived $(grep -c '^SURVIVES \|^?? ' "$SCRATCH/mutation-check.txt")"
grep "^SURVIVES \|^?? " "$SCRATCH/mutation-check.txt" | cut -c1-200
grep "#196" "$SCRATCH/mutation-check.txt" | cut -c1-120

echo "== 3. another tree, never pushed: main with $OTHER ($(git rev-parse --short "$OTHER")) and the change on top"
clean
git diff origin/main -- $CHANGE > "$SCRATCH/change.patch"
git worktree add -q "$WT" -b throwaway/ledger-with-storage "$OTHER" || exit 1
git -C "$WT" apply "$SCRATCH/change.patch" || { echo "REFUSED: the change does not apply on $OTHER"; exit 1; }
# main as it is now, merged into it (never pushed): the other tree is main AND the branch of the card
git -C "$WT" merge --no-edit -q origin/main || { echo "REFUSED: main does not merge cleanly on $OTHER"; exit 1; }
echo "main $(git rev-parse --short origin/main) merged: $(git -C "$WT" merge-base --is-ancestor origin/main HEAD && echo yes || echo NO); the change: $(git -C "$WT" status --porcelain -- $CHANGE | wc -l) files"
git show origin/main:tools/obligations.py > "$WT/tools/_obligations_of_main.py"
OUT="$SCRATCH/with-storage-merged"
mkdir -p "$OUT"
cd "$WT" || exit 1
{
  echo "=== before: the tool of main on this tree"
  "$PY" tools/_obligations_of_main.py --journal --check 2>&1 | cut -c1-300
  echo "exit ${PIPESTATUS[0]}"
} | tee "$OUT/before.txt"
rm -f tools/_obligations_of_main.py
git checkout -q -- docs/research/experiments/2026-12-10-obligations-ledger/journal.tsv
{
  echo "=== after: the tool of this tree on the same tree"
  echo "--- --journal"; "$PY" tools/obligations.py --journal 2>&1 | cut -c1-250; echo "exit ${PIPESTATUS[0]}"
  echo "--- --write, without --accept-additions: the tool names what the tree owes more"; "$PY" tools/obligations.py --write 2>&1 | cut -c1-250; echo "exit ${PIPESTATUS[0]}"
  echo "--- --write --accept-additions"; "$PY" tools/obligations.py --write --accept-additions 2>&1 | head -1 | cut -c1-200; echo "exit ${PIPESTATUS[0]}"
  echo "--- --check"; "$PY" tools/obligations.py --check 2>&1 | cut -c1-200; echo "exit ${PIPESTATUS[0]}"
  echo "--- --journal --check"; "$PY" tools/obligations.py --journal --check 2>&1 | cut -c1-200; echo "exit ${PIPESTATUS[0]}"
  echo "--- what that tree holds that its two parents do not"; git status --porcelain | cut -c1-100
  git diff --stat -- $FILES | tail -4 | cut -c1-110
  echo "--- the lines of the card in the journal of that tree"
  awk -F'\t' '!/^#/ && !/^story/ && ($4=="storage"||$4=="storage.write"||$4=="saved") { print $3"\t"$4 }' docs/research/experiments/2026-12-10-obligations-ledger/journal.tsv | sort | uniq -c
  echo "--- the tests of the tool on that tree, its ledger written"; (cd "$ROOT" && "$PY" -W error "$WT/tools/test_obligations.py" 2>&1 | tail -3)
} | tee "$OUT/after.txt"
cd "$ROOT" || exit 1     # the ledger of main is this tree's
"$PY" "$HERE/stories_before_after.py" "$WT" > "$OUT/stories-before-after.txt" 2>&1
sed -n '2,5p' "$OUT/stories-before-after.txt"
echo "stories whose row the ledger says otherwise: $(grep -c '^\(crawl\|edge\|ways_back\|divergence\|wallets\)\.' "$OUT/stories-before-after.txt")"
clean
trap - EXIT INT TERM HUP
echo "== ended $(date -u +%FT%TZ); the worktree of the third part: $([ -d "$WT" ] && echo 'STILL THERE' || echo gone), its branch: $(git branch --list throwaway/ledger-with-storage | wc -l)"
[ ! -d "$WT" ] && [ "$(git status --porcelain -- $FILES | wc -l)" = 0 ]
