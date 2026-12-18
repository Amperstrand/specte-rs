#!/usr/bin/env bash
# Says whether the place vcard-satochip is as its deploy left it. Run after deploy.sh and after a
# start of the host. Exit 0 when all is well, 1 when something is not, 3 when a check could not
# be made (it says which).
#
#   tools/labgrid/vcard-satochip/verify.sh            # the place, its units, its ports
#   tools/labgrid/vcard-satochip/verify.sh --card     # and: the card taken under a lease, asked, let go
#
# --card takes the lease of the place for a moment: not while another lane holds it. It needs the
# runner of a checkout (rust/board/tools/vcard/vcard_satochip.sh) and SATOCHIP_TOOL, the relay
# built there. MANAGED BY: specte-rs tools/labgrid/vcard-satochip/; the runbook is README.md.
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
PLACE=vcard-satochip
LANE=vsatochip
BLOCK="36183 36184 36185 36186 36187"
RUNNER="$HERE/../../../rust/board/tools/vcard/vcard_satochip.sh"
bad=0; could=0
ok() { echo "ok: $*"; }
no() { echo "NOT: $*"; bad=1; }
skip() { echo "skipped: $*"; could=3; }
unit_of() { ps -o unit= -p "$1" 2> /dev/null | tr -d ' '; }

for unit in "pcscd-lane@$LANE.socket" "pcscd-lane@$LANE.service" labgrid-exporter-vcard-satochip.service \
            labgrid-vcard-satochip-place-ensure.timer labgrid-vcard-satochip-reap.timer; do
  if systemctl is-active --quiet "$unit"; then ok "$unit is active"
  else no "$unit is $(systemctl is-active "$unit" 2> /dev/null)"; fi
done
if systemctl is-enabled --quiet vcard-satochip.service 2> /dev/null; then
  no "vcard-satochip.service is enabled at boot: the card is to run only under its lease"
else
  ok "vcard-satochip.service is not enabled at boot"
fi
failed=$(systemctl list-units --all --no-legend 2> /dev/null | grep -E "vsatochip|vcard-satochip" | awk '$3 == "failed" {print $1}' | tr '\n' ' ')
if [ -z "$failed" ]; then ok "no unit of the place failed"; else no "failed: $failed"; fi

for f in card.sh vicc.py simulator.jar out/satochip/sim/PowerSimCli.class PROVENANCE Farm-sato-v0.14-0.2; do
  if [ -e "/opt/bench/vcard-satochip/$f" ]; then ok "/opt/bench/vcard-satochip/$f"
  else no "/opt/bench/vcard-satochip/$f is not there (deploy.sh)"; fi
done

if command -v labgrid-client > /dev/null; then
  shown=$(labgrid-client -p "$PLACE" show 2>&1)
  if echo "$shown" | grep -q "^Place '$PLACE':"; then
    ok "the place $PLACE exists ($(echo "$shown" | tr -s ' ' | grep -E '^ ?acquired:' | sed 's/^ *//'))"
    if echo "$shown" | grep -q '\*/vcard-satochip/\*'; then ok "its match is there"; else no "the place has no match"; fi
    if labgrid-client -p "$PLACE" resources 2> /dev/null | grep -q "$PLACE"; then ok "its resource is at the coordinator"
    else no "no resource of $PLACE at the coordinator: the exporter, or its YAML"; fi
  else
    no "the place $PLACE does not exist (labgrid-vcard-satochip-place-ensure.sh): $(echo "$shown" | head -1)"
  fi
else
  skip "no labgrid-client"
fi

# the ports of the block: free, or the place's own (the lane pcscd instance, the card under a lease)
for port in $BLOCK; do
  for pid in $(ss -ltnpH "sport = :$port" 2> /dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    case "$(unit_of "$pid")" in
      "pcscd-lane@$LANE.service" | vcard-satochip.service) ok "port $port is the place's own ($(unit_of "$pid"))" ;;
      *) no "port $port is held by $(unit_of "$pid") (pid $pid)" ;;
    esac
  done
done
for port in 36183 36184; do
  ss -ltnH "sport = :$port" 2> /dev/null | grep -q . || no "nothing listens on $port: the lane pcscd instance has no reader of the place"
done

if [ -n "${SATOCHIP_TOOL:-}" ] && [ -x "${SATOCHIP_TOOL:-}" ]; then
  readers=$(PCSCLITE_CSOCK_NAME="/run/pcscd-lane-$LANE.comm" "$SATOCHIP_TOOL" readers 2>&1)
  if echo "$readers" | grep -q '^SatochipSim'; then ok "the lane pcscd instance lists the reader: $(echo "$readers" | head -1)"
  else no "no reader SatochipSim on the lane instance: $(echo "$readers" | head -1)"; fi
else
  skip "the reader of the lane instance (needs SATOCHIP_TOOL)"
fi

if [ "${1:-}" = --card ]; then
  if [ -x "$RUNNER" ] && [ -n "${SATOCHIP_TOOL:-}" ]; then
    work=$(mktemp -d /tmp/vcard-verify-XXXXXX)
    took=$(VCARD_WORK="$work" VCARD_BENCH=1 LG_USERNAME="verify-$$" "$RUNNER" up 0.14-0.2 2>&1)
    if [ $? = 0 ] && echo "$took" | grep -q 'protocol 0.14, applet 0.2'; then
      ok "the card taken under a lease, asked, set up: $(echo "$took" | tail -1 | cut -c1-60)"
    else
      no "the card of the bench did not come up: $(echo "$took" | grep -v '^---' | tail -2 | tr '\n' ' ' | cut -c1-200)"
    fi
    VCARD_WORK="$work" "$RUNNER" down > /dev/null 2>&1
    rm -rf "$work"
    if labgrid-client -p "$PLACE" show 2>/dev/null | grep -Eq '^ *acquired: None'; then ok "the place is free again"
    else no "the place is not free after down"; fi
  else
    skip "--card (needs SATOCHIP_TOOL and the runner of a checkout)"
  fi
fi

[ $bad = 0 ] || { echo "verify: something is not as it should be"; exit 1; }
[ $could = 0 ] || { echo "verify: all that could be checked is well; some checks were skipped"; exit 3; }
echo "verify: the place $PLACE is as its deploy left it"
