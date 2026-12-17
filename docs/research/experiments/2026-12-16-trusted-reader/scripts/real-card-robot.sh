#!/bin/bash
# real-card-robot.sh — the Robot suite of the trusted reader on the card in the Gemalto PC Twin.
# Run under the bench flock:  exec 9</tmp/amperstrand-bench.lock; flock 9; bash real-card-robot.sh
# The place is leased (labgrid, reader-gempc-twin) and released whatever happens. The suite gets
# the socket of a relay that is served here, so it provisions nothing (CARD_SOCKET set): its
# journeys are the ones that change nothing on the card.
set -u
B="$(cd "$(dirname "$0")" && pwd)"
W="$(cd "$B/../.." && pwd)"
T=/root/.cargo-target-specte-reader/x86_64-unknown-linux-gnu/debug
TOOL="$T/satochip-tool"
RUN="$B/run/real-card-robot"; rm -rf "$RUN"; mkdir -p "$RUN"; SOCK="$RUN/satochip.sock"
export LG_USERNAME="${LG_USERNAME:-opencode-trusted-reader}"
LG="labgrid-client -x 127.0.0.1:20408 -p reader-gempc-twin"
relay=""
cleanup() {
  [ -n "$relay" ] && kill "$relay" 2>/dev/null
  rel=$($LG release 2>&1); echo "release reader-gempc-twin: rc=$? $(echo "$rel" | tail -1 | cut -c1-120)" | tee -a "$RUN/lease.txt"
}
acq=$($LG acquire 2>&1); held=$?
echo "acquire reader-gempc-twin: rc=$held $(echo "$acq" | tail -1 | cut -c1-120)" | tee "$RUN/lease.txt"
if [ "$held" -ne 0 ]; then
  echo "the place is not to be had: stopping, nothing touched"
  exit 3
fi
trap cleanup EXIT
NAME="$(grep -i -m1 'pc twin' <("$TOOL" readers 2>/dev/null) || true)"
[ -n "$NAME" ] || { echo "no Gemalto PC Twin among the readers"; exit 4; }
echo "reader: $NAME" | tee -a "$RUN/lease.txt"
"$TOOL" serve --reader "$NAME" --socket "$SOCK" > "$RUN/relay.log" 2>&1 &
relay=$!
for _ in $(seq 1 40); do grep -q "serving" "$RUN/relay.log" 2>/dev/null && break; sleep 0.25; done
cd "$W"
PYTHONDONTWRITEBYTECODE=1 SPECTE_LOOPBACK="$T/examples/loopback" SPECTE_WINDOW="$T/examples/window" \
  SATOCHIP_TOOL="$TOOL" timeout 420 "$W/.venv/bin/robot" --pythonpath rust/board/tools \
  --outputdir "$RUN/robot" --variable "CARD_SOCKET:$SOCK" --loglevel INFO:INFO \
  tests/robot/trusted_reader > "$RUN/robot.out" 2>&1 < /dev/null
rc=$?
kill "$relay" 2>/dev/null; wait "$relay" 2>/dev/null; relay=""
tail -22 "$RUN/robot.out"
echo "robot rc=$rc" | tee "$RUN/rc.txt"
exit "$rc"
