#!/bin/bash
# growth.sh <checkout> <label> [<ceiling>]: the binary of the tests of the storage of the model
# (crate specte-model, test `storage`, in <checkout>/rust) is built, kept apart under its
# label, and run alone under a memory ceiling. The log says how long it ran, how it ended,
# and the most memory it held.
#
#   docs/research/experiments/2026-12-10-storage/growth.sh . at-the-fix 2G
#
# Why: on 2026-12-10 this binary grew to 19.9 GB on the host (growth/README.md). A run that
# grows is killed by the ceiling, alone: the log is then the evidence, and the host is not
# thrashed to get it. Where no ceiling can be made the binary would run unbounded, so the
# script refuses (ceiling.sh).
set -u
CHECKOUT=$(readlink -f "${1:?checkout}")
LABEL=${2:?label}
MEM=${3:-2G}
. "$(dirname "$0")/ceiling.sh"
BOUNDED=${BOUNDED:-$HOME/specte-virt/lanes/bounded.sh}
KEEP=${KEEP:-$HOME/specte-virt/lanes/storage-scratch}
export PATH=$HOME/.local/bin:$HOME/.cargo/bin:$HOME/.opencode/bin:$PATH
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$HOME/specte-virt/target/storage} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-4}
ceiling_needed
mkdir -p "$KEEP"
cd "$CHECKOUT" || exit 1
{
  echo "checkout $CHECKOUT"
  echo "commit $(git rev-parse HEAD)"
  echo "saves.rs sha256 $(sha256sum rust/model/src/saves.rs | cut -c1-64)"
  echo "swallowed write (a write whose error is not answered): $(grep -c 'let _ = self.storage.write' rust/model/src/saves.rs)"
  echo "bound of the files of one save in the loop: $(grep -c 'if which >= FILES_OF_ONE_SAVE' rust/model/src/saves.rs)"
  echo "ceiling $MEM, swap 0, one thread of test"
  echo "started $(date -u +%FT%TZ)"
}
# The build is under a ceiling. What it says on stderr is kept (a command substitution would
# drop it, with the line that says the ceiling was not made) and shown if the build fails.
BIN=$(cd rust && under 6G cargo test -q -p specte-model --test storage --no-run --message-format=json 2> "$KEEP/growth-$LABEL.build" | python3 -c "
import json, sys
for line in sys.stdin:
    try:
        m = json.loads(line)
    except Exception:
        continue
    if m.get('reason') == 'compiler-artifact' and m.get('executable') and m.get('target', {}).get('name') == 'storage':
        print(m['executable'])
" | tail -1)
ceiling_kept || { echo "REFUSED: the build had no ceiling: no evidence" >&2; exit 97; }
[ -n "$BIN" ] || { echo "THE TESTS DO NOT BUILD: no evidence"; tail -20 "$KEEP/growth-$LABEL.build" | cut -c1-200; exit 1; }
rm -f "$KEEP/growth-$LABEL.build"
# two checkouts share a build directory, and cargo names a test by its package, not by its
# content: the binary is kept under its label before the next build replaces it. It is a
# test binary that may grow without end (that is what is measured): it is removed at the end,
# started by hand it would run unbounded.
cp "$BIN" "$KEEP/storage-test-$LABEL"
BIN="$KEEP/storage-test-$LABEL"
chmod +x "$BIN"
trap 'rm -f "$BIN"' EXIT INT TERM HUP
echo "binary $BIN $(stat -c %s "$BIN") bytes, sha256 $(sha256sum "$BIN" | cut -c1-64)"
# The most the binary held is read from outside the ceiling: when the ceiling kills it, the
# unit of the ceiling is stopped whole (OOMPolicy=stop), and a `time` inside it is stopped
# before it reports. Read every fifth of a second, in KiB.
BOUNDED_MEM=$MEM "$BOUNDED" timeout 600 "$BIN" --test-threads=1 > "$KEEP/growth-$LABEL.out" 2>&1 &
RUN=$!
SINCE=$(date "+%Y-%m-%d %H:%M:%S")
T0=$(date +%s)
PEAK=0
while kill -0 "$RUN" 2>/dev/null; do
  PIDS=$(pgrep -f "^$BIN" | paste -sd, -)
  RSS=${PIDS:+$(ps -o rss= -p "$PIDS" 2>/dev/null | awk '{ s += $1 } END { print s + 0 }')}
  [ "${RSS:-0}" -gt "$PEAK" ] && PEAK=$RSS
  sleep 0.2
done
wait "$RUN"
RC=$?
# 137: killed by the ceiling (SIGKILL); 143: the unit of the ceiling stopped after the kill
grep -v "^$" "$KEEP/growth-$LABEL.out" | grep -E "^test |^running|test result|panicked|assertion|left:|right:|Killed|memory" | cut -c1-200
echo "most memory the binary held: $(( PEAK / 1024 )) MiB (ceiling $MEM), read from outside every fifth of a second"
# what the kernel says of the kill, where the journal of the kernel can be read
journalctl -k --since "$SINCE" --no-pager 2>/dev/null | grep -i "out of memory" | sed 's/^.*kernel: //' | cut -c1-240
# the exit of the binary: the last line says how it ended (137: the ceiling killed it)
echo "ended $(date -u +%FT%TZ) after $(( $(date +%s) - T0 )) s, exit $RC"
# bounded.sh says on stderr when it could not make the ceiling and ran the binary unbounded:
# then the growth is no evidence, and the exit code of the script says so
if grep -q "runs UNBOUNDED" "$KEEP/growth-$LABEL.out"; then
  echo "REFUSED: the binary ran UNBOUNDED: its ceiling was not made, and its growth is no evidence" >&2
  exit 97
fi
# the exit of the script is the verdict on the ceiling, and nothing printed after it
ceiling_kept || exit 97
exit "$RC"
