#!/bin/bash
# real-card.sh — the journeys that change nothing on the card in the Gemalto PC Twin of the bench.
# Run under the bench flock:  flock /tmp/amperstrand-bench.lock bash real-card.sh
# Order of the doctrine: the place is leased (labgrid, reader-gempc-twin) and released at the end
# whatever happens; one zero-risk read of the card first (SELECT by AID + GET STATUS); the
# journeys only if the card says it is set up, seeded, and has tries to spare. Never here:
# setup, import-seed, change-pin, unblock, reset-seed, factory-reset, --wrong-pin, --provision.
set -u
B="$(cd "$(dirname "$0")" && pwd)"
W="$(cd "$B/../.." && pwd)"
T=/root/.cargo-target-specte-reader/x86_64-unknown-linux-gnu/debug
TOOL="$T/satochip-tool"
RUN="$B/run/real-card"; mkdir -p "$RUN"; SOCK="$RUN/satochip.sock"; rm -f "$SOCK"
export LG_USERNAME="${LG_USERNAME:-opencode-trusted-reader}"
LG="labgrid-client -x 127.0.0.1:20408 -p reader-gempc-twin"
relay=""
cleanup() {
  [ -n "$relay" ] && kill "$relay" 2>/dev/null
  rel=$($LG release 2>&1); echo "release reader-gempc-twin: rc=$? $(echo "$rel" | tail -1 | cut -c1-120)" | tee -a "$RUN/lease.txt"
}
$LG who > "$RUN/who.txt" 2>&1 || true
echo "--- before: $(tr '\n' ';' < "$RUN/who.txt" | cut -c1-300)"
acq=$($LG acquire 2>&1); held=$?
echo "acquire reader-gempc-twin: rc=$held $(echo "$acq" | tail -1 | cut -c1-120)" | tee "$RUN/lease.txt"
if [ "$held" -ne 0 ]; then
  echo "the place is not to be had: stopping, nothing touched"
  exit 3
fi
trap cleanup EXIT
"$TOOL" readers > "$RUN/readers.txt" 2>&1 || { cat "$RUN/readers.txt"; exit 4; }
cat "$RUN/readers.txt"
NAME="$(grep -i -m1 'pc twin' "$RUN/readers.txt" || head -1 "$RUN/readers.txt")"
[ -n "$NAME" ] || { echo "no reader named"; exit 4; }
echo "reader: $NAME" | tee -a "$RUN/lease.txt"
status="$("$TOOL" --reader "$NAME" status 2>&1)"; echo "$status" | tee "$RUN/status-before.txt"
case "$status" in
  *"seeded, set up"*) ;;
  *) echo "!! the card is not seeded and set up: stopping, nothing else is sent"; exit 5 ;;
esac
tries="$(echo "$status" | sed -n 's/.*PIN tries \([0-9]*\),.*/\1/p')"
[ "${tries:-0}" -ge 3 ] || { echo "!! PIN tries left: ${tries:-?}: stopping, nothing else is sent"; exit 5; }
"$TOOL" serve --reader "$NAME" --socket "$SOCK" > "$RUN/relay.log" 2>&1 &
relay=$!
for _ in $(seq 1 40); do grep -q "serving" "$RUN/relay.log" 2>/dev/null && break; sleep 0.25; done
cd "$W/rust/board/tools"
PYTHONDONTWRITEBYTECODE=1 SPECTE_LOOPBACK="$T/examples/loopback" \
  "$W/.venv/bin/python" satochip_journey.py --socket "$SOCK" --out "$RUN" > "$RUN/journey.out" 2>&1
rc=$?
grep -E '^(PASS|FAIL)|^!!' "$RUN/journey.out"
echo "journey rc=$rc" | tee "$RUN/rc.txt"
"$TOOL" --socket "$SOCK" status 2>&1 | tee "$RUN/status-after.txt" || true
exit "$rc"
