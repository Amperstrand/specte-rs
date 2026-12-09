#!/bin/bash
# The facts of the merge of main into the lane, read from git: the main that was merged is 6586e9a,
# the lane stood at 31e926c. One file, merge.txt, next to this script; step3_report.py reads it.
# usage: merge_facts.sh   (from anywhere; the repository is found from this script's place)
set -u
D=$(cd "$(dirname "$0")" && pwd)
R=$(cd "$D/../../../../.." && pwd)
S=/tmp/opencode/hil-spike/merge3
MAIN=6586e9a
LANE=31e926c
SQUASH=e64c407
BASE=c18432a
EXP=docs/research/experiments/2026-12-07-hardware-hil
FILES="$EXP/step1-evidence/tools/clean_run.sh $EXP/step2-board-stories.md python/specter_harness/device.py \
python/specter_harness/serial_board.py tools/legacy_sim/gen_trace_board.py tools/run_stories.py"
cd "$R" || exit 1
mkdir -p "$S"
{
  echo "# the facts of the merge, read from git: the main that was merged is $MAIN, the lane stood at $LANE"
  echo "# $(date "+%Y-%m-%d %H:%M:%S %Z")"
  echo "# git rev-list --count $LANE..$MAIN      commits of main the lane did not have"
  git rev-list --count "$LANE..$MAIN"
  echo "# git rev-list --count $MAIN..$LANE      commits of the lane that main did not have"
  git rev-list --count "$MAIN..$LANE"
  echo "# git merge-base $LANE $MAIN"
  git merge-base "$LANE" "$MAIN"
  echo "# git log -1 --format='%h %ci %s' <merge-base>"
  git log -1 --format='%h %ci %s' "$(git merge-base "$LANE" "$MAIN")" | cut -c1-150
  echo "# git merge-tree --write-tree --name-only $MAIN $LANE      the conflicts git names before the merge (the tree line first)"
  git merge-tree --write-tree --name-only "$MAIN" "$LANE" 2>/dev/null | sed -n '2,8p'
  echo
  echo "# git merge-tree --write-tree $MAIN $LANE 2>&1 | grep '^Auto-merging'      the files both sides changed and git merged by itself"
  git merge-tree --write-tree "$MAIN" "$LANE" 2>&1 | grep '^Auto-merging'
  echo
  echo "# git log --format='%h %ci %s' --grep='steps 0 and 1' $MAIN      the squash of #16 on main"
  git log --format='%h %ci %s' --grep='hardware spike on the STM32F469, steps 0 and 1' "$MAIN" | cut -c1-150
  echo "# for each file: the blob of the squash $SQUASH against the blob of the lane's $BASE (SAME = one base for the three-way merge)"
  for f in $FILES; do
    a=$(git rev-parse "$SQUASH:$f")
    b=$(git rev-parse "$BASE:$f")
    echo "$f $([ "$a" = "$b" ] && echo SAME || echo DIFF)"
  done
  echo
  echo "# three-way merge with that base, git merge-file -p <lane $LANE> <base $BASE> <main $MAIN>: conflict hunks left"
  for f in $FILES; do
    n=$(echo "$f" | tr '/' '_')
    git show "$LANE:$f" > "$S/$n.mine"
    git show "$BASE:$f" > "$S/$n.base"
    git show "$MAIN:$f" > "$S/$n.theirs"
    git merge-file -p "$S/$n.mine" "$S/$n.base" "$S/$n.theirs" > "$S/$n.out" 2>/dev/null
    echo "$f $(grep -c '^<<<<<<< ' "$S/$n.out")"
  done
  echo
  echo "# git log --format='%h %ci %s' -S'nothing reads the expectation' $MAIN -- rust/model/tests/stories.rs      where the rule comes from"
  git log --format='%h %ci %s' -S'nothing reads the expectation' "$MAIN" -- rust/model/tests/stories.rs | cut -c1-150
  echo "# git log --format='%h %ci %s' -S'buttons_exact' $MAIN -- rust/model/tests/stories.rs      (nothing: the rule's file never read the key on main)"
  git log --format='%h %ci %s' -S'buttons_exact' "$MAIN" -- rust/model/tests/stories.rs | cut -c1-150
} > "$D/merge.txt" 2>&1
echo "merge.txt: $(grep -c '' "$D/merge.txt") lines"
