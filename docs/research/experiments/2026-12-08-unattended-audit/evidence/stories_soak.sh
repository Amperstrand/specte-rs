#!/usr/bin/env bash
# The story tool on the legacy simulator, three passes per suite, each compared with the first.
set -u
W=/root/src/worktrees/specte-rs-audit-soak; S=/tmp/opencode/audit-soak/stories
mkdir -p "$S"; cd "$W" || exit 2
for suite in recorded edges; do
  for p in A B C; do
    prev=""; [ "$p" != "A" ] && prev="--against $S/$suite/A"
    mkdir -p "$S/$suite/$p"; t0=$(date +%s)
    timeout 2400 nice -n 15 tools/netns-exec .venv/bin/python tools/run_stories.py --suite "$suite" --out "$S/$suite/$p" $prev > "$S/$suite/$p.log" 2>&1
    rc=$?
    echo "$suite $p rc=$rc secs=$(( $(date +%s) - t0 )) pass=$(grep -c '^S*[a-z]*\.[0-9]* *PASS ' "$S/$suite/$p.log") fail=$(grep -c ' FAIL ' "$S/$suite/$p.log") skip=$(grep -c ' SKIP ' "$S/$suite/$p.log") equal=$(grep -c 'trace = legacy_sim' "$S/$suite/$p.log") differing=$(grep -c 'trace vs legacy_sim: [1-9]' "$S/$suite/$p.log")"
  done
done
echo "stories soak end $(date -u +%FT%TZ)"
