#!/bin/bash
# guards.txt, gen-check.txt and harness-change.diff of this directory, from the two worktrees.
# usage: bash evidence.sh     (run from anywhere; takes about a minute)
set -u
E=$(cd "$(dirname "$0")" && pwd)
R=/root/src/worktrees/specte-rs-hil-spike
W=/root/src/worktrees/specter-diy-hil-spike
T=$(mktemp -d)
cd "$R"
{
    echo "# $(date '+%Y-%m-%d %H:%M %Z'): what the harness does with a simulator binary that is not what its tree builds; one story each"
    while IFS='|' read -r name envs; do
        echo
        echo "== $name: env $envs tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite recorded crawl.006"
        env $envs SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec .venv/bin/python tools/run_stories.py \
            --target legacy_sim --suite recorded crawl.006 --out "$T/$name" > "$T/$name.log" 2>&1
        rc=$?
        grep -B1 '^RuntimeError' "$T/$name.log" | grep -v '^--$' | cut -c1-240
        grep -v '^{' "$T/$name.log" | grep '^simulator:\|^crawl\.' | cut -c1-240
        echo "rc=$rc"
        grep '^{' "$T/$name.log" | python3 -c "
import json, sys
for line in sys.stdin:
    record = json.loads(line).get('simulator')
    if record:
        binary = record['binary']
        shown = dict(code=record['code'], specter=record['specter'], commit=record['application']['commit'], tree=record['tree'],
                     binary=[binary['path'], binary['bytes'], binary['sha256'], binary['built']])
        print('   identity record:', json.dumps(shown)[:260])
        break"
    done <<CASES
old-checkout-frozen|SPECTER_LEGACY_ROOT=/root/src/specter-diy
old-checkout-source|SPECTER_LEGACY_ROOT=/root/src/specter-diy SPECTER_LEGACY_CODE=source
worktree-frozen|SPECTER_LEGACY_ROOT=$W
worktree-source-with-MICROPYPATH|SPECTER_LEGACY_ROOT=$W SPECTER_LEGACY_CODE=source MICROPYPATH=:
CASES
    echo
    echo "# the tree changed and the binary not: seen at the time the record below was taken; its log is guard-stale-binary.log"
    grep -B1 '^RuntimeError' "$E/guard-stale-binary.log" | grep -v '^--$' | cut -c1-240
    echo "rc=1"
} > "$E/guards.txt" 2>&1
rm -rf "$T" && mkdir "$T"
"$R/.venv/bin/python" tools/legacy_sim/gen_trace_board.py --out "$T" --legacy-root "$W" > "$T/gen.log" 2>&1
{
    echo "# $(date '+%Y-%m-%d %H:%M %Z'): gen_trace_board.py run on the current trace_sim.py, output compared with hil/trace_board.py of the worktree (the module of build S)"
    cat "$T/gen.log"
    diff "$T/trace_board.py" "$W/hil/trace_board.py" | head -20
    echo "diff rc=${PIPESTATUS[0]} (0 = identical, 1 = the lines shown differ)"
    cmp -s "$T/boot.py" "$W/hil/boot.py" && echo "boot.py: identical" || echo "boot.py: DIFFERS"
} > "$E/gen-check.txt" 2>&1
rm -rf "$T"
# the files of this change; serial_board.py and gen_trace_board.py carry the framebuffer work of the lane
git -C "$R" diff -- README.md python/specter_harness/legacy_sim.py python/specter_harness/device.py tools/legacy_sim/trace_sim.py tools/run_stories.py > "$E/harness-change.diff"
wc -l "$E/harness-change.diff"
