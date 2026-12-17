#!/bin/bash
# run-sim.sh <v0.16-0.1|v0.14-0.2> <tag> [satochip_journey.py flags...]
# One Satochip simulator run, with nothing of the bench: a factory-fresh applet in jCardSim
# (own JVM, own ports), the relay of specte-rs on a unix socket of this run, the card set up
# through the relay (PIN 1234 / a dummy PUK: test material, the simulator is thrown away),
# then satochip_journey.py with the flags given. The loopback is the binary already built
# (SPECTE_LOOPBACK), so nothing is compiled here. Processes started here are stopped here.
set -euo pipefail
v="${1:?applet version}"; tag="${2:?run tag}"; shift 2
B="$(cd "$(dirname "$0")" && pwd)"
W="$(cd "$B/../.." && pwd)"
T=/root/.cargo-target-specte-reader/x86_64-unknown-linux-gnu/debug
RUN="$B/run/$tag"; rm -rf "$RUN"; mkdir -p "$RUN"
SOCK="$RUN/satochip.sock"
PORT=""
relay=""
cleanup() {
  [ -n "$relay" ] && kill "$relay" 2>/dev/null || true
  if [ -n "$PORT" ] && [ -f "$B/logs/sim-$PORT.pid" ]; then
    kill "$(cat "$B/logs/sim-$PORT.pid")" 2>/dev/null || true
  fi
}
trap cleanup EXIT
free_port() { python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])'; }
PORT="$(free_port)"
"$B/sim-up.sh" "$v" "$PORT" | tee "$RUN/sim.txt"
"$T/satochip-tool" serve --sim "127.0.0.1:$PORT" --socket "$SOCK" > "$RUN/relay.log" 2>&1 &
relay=$!
for _ in $(seq 1 40); do grep -q "serving" "$RUN/relay.log" 2>/dev/null && break; sleep 0.25; done
cd "$W/rust/board/tools"
TOOL="$T/satochip-tool"
"$TOOL" --socket "$SOCK" status | tee "$RUN/status-fresh.txt"
"$TOOL" --socket "$SOCK" setup --pin 1234 --puk 1234567890123456 | tee "$RUN/setup.txt"
"$TOOL" --socket "$SOCK" status | tee "$RUN/status-set-up.txt"
set +e
# SPECTE_READER_PROG: the program that is the device's console (the loopback binary by default;
# window.sh for the same device drawn into a desktop window, which needs a DISPLAY)
PYTHONDONTWRITEBYTECODE=1 SPECTE_LOOPBACK="${SPECTE_READER_PROG:-$T/examples/loopback}" \
  "$W/.venv/bin/python" satochip_journey.py --socket "$SOCK" --out "$RUN" "$@" 2>&1 | tee "$RUN/journey.out"
rc=${PIPESTATUS[0]}
set -e
echo "journey rc=$rc" | tee "$RUN/rc.txt"
"$TOOL" --socket "$SOCK" status | tee "$RUN/status-end.txt" || true
exit "$rc"
