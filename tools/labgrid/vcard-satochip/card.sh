#!/usr/bin/env bash
# The card of the labgrid place vcard-satochip (vcard-satochip.service): the Satochip applet in
# jCardSim behind the bridge of specte-rs (vicc.py, MIT), in the foreground. The bridge connects
# to the port of the lane pcscd instance of the place (pcscd-lane@vsatochip), where it is the
# card of the reader SatochipSim; a holder of the lease relays it from there
# (rust/board/tools/vsatochip/vsatochip.sh with VCARD_BENCH=1). Its control port (the hands of
# the user: unplug, replug, fresh) is on the loopback only, and so are the two ports of the JVM.
# Installed as /opt/bench/vcard-satochip/card.sh by deploy.sh; run only under a lease.
# MANAGED BY: specte-rs tools/labgrid/vcard-satochip/; teardown in README.md.
set -euo pipefail
SIM="${VCARD_SIM:-/opt/bench/vcard-satochip}"
VERSION="${VCARD_VERSION:-0.14-0.2}"
classes="$SIM/Farm-sato-v$VERSION"
applet=org.satochip.applet.CardEdge
[ -f "$classes/org/satochip/applet/Satochip.class" ] && applet=org.satochip.applet.Satochip
[ -d "$classes/org/satochip/applet" ] || { echo "no applet of version $VERSION in $SIM (vsatochip_inputs.sh)" >&2; exit 2; }
[ -f "$SIM/out/satochip/sim/PowerSimCli.class" ] || javac -cp "$SIM/simulator.jar" -d "$SIM/out" "$SIM/src/PowerSimCli.java"
exec python3 "$SIM/vicc.py" --vpcd-host 127.0.0.1 --vpcd-port "${VCARD_VPCD_PORT:-36183}" \
  --sim-port "${VCARD_SIM_PORT:-36186}" --aid 5361746F43686970 --applet "$applet" \
  --classdir "$classes/" \
  --java-cmd "java -cp $SIM/out:$SIM/simulator.jar satochip.sim.PowerSimCli" \
  --sim-control-port "${VCARD_SIM_CONTROL_PORT:-36187}" --control-port "${VCARD_CONTROL_PORT:-36185}"
