#!/bin/bash
# sim-up.sh <v0.16-0.1|v0.14-0.2> <apdu-port> — a factory-fresh Satochip applet in jCardSim, on
# 127.0.0.1 of this host, as a process of this lane (PID in logs/sim-<port>.pid).
# It serves ONE client connection and ends when that client goes: a new JVM is a new card.
# Nothing here touches the reader in the Gemalto PC Twin or any other simulator on the host.
set -euo pipefail
v="${1:?version}"; port="${2:?port}"
S="$(cd "$(dirname "$0")" && pwd)/sim"
L="$(dirname "$S")/logs"
mkdir -p "$L"
case "$v" in
  0.16-0.1|v0.16-0.1) d="Farm-sato-v0.16-0.1" ;;
  0.14-0.2|v0.14-0.2) d="Farm-sato-v0.14-0.2" ;;
  *) echo "unknown applet version $v" >&2; exit 2 ;;
esac
if ss -tlnH | awk '{print $4}' | grep -Eq ":$port\$"; then
  echo "port $port is taken" >&2; exit 1
fi
[ -f "$S/out/satochip/sim/PowerSimCli.class" ] || javac -cp "$S/simulator.jar" -d "$S/out" "$S/src/PowerSimCli.java"
# the applet class of the version: `Satochip` where the directory has it, else `CardEdge` (the
# older applets), as scripts/satochip_sim.sh of electrum-satochip resolves it
if [ -f "$S/$d/org/satochip/applet/Satochip.class" ]; then cls=org.satochip.applet.Satochip; else cls=org.satochip.applet.CardEdge; fi
setsid nohup java -cp "$S/out:$S/simulator.jar" satochip.sim.PowerSimCli \
  -p "$port" -a 5361746F43686970 -c "$cls" \
  -u "file://$S/$d/" > "$L/sim-$port.log" 2>&1 < /dev/null &
echo $! > "$L/sim-$port.pid"
for _ in $(seq 1 60); do
  ss -tlnH | awk '{print $4}' | grep -Eq ":$port\$" && { echo "sim $d up on 127.0.0.1:$port (pid $(cat "$L/sim-$port.pid"))"; exit 0; }
  kill -0 "$(cat "$L/sim-$port.pid")" 2>/dev/null || { tail -5 "$L/sim-$port.log"; exit 1; }
  sleep 0.5
done
tail -5 "$L/sim-$port.log"; exit 1
