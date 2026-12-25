#!/usr/bin/env bash
# Deploys the virtual Satochip as a labgrid resource on this host, the host of the cards of the
# bench (the coordinator, the exporter of the Java Card and the lane pcscd instances are here).
#
#   tools/labgrid/vcard-satochip/deploy.sh [checkout of specte-rs]
#
# Twice is once: safe to run again. Needs root, labgrid-client, javac, python3 and the network
# (the inputs come from their sources, pinned by sha256; the applet's classes are AGPL-3.0 and
# are built here, never in git). Does not start the card: it runs only under the lease of its
# place. The driver of the reader is a copy of its own, put on the host by hand (README.md): a
# build with IFDVPCD_LISTEN, without which the slot would listen on every interface (#505).
# MANAGED BY: specte-rs tools/labgrid/vcard-satochip/; teardown in README.md.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${1:-$(cd "$HERE/../../.." && pwd)}
INPUTS="$SRC/rust/board/tools/vsatochip/vsatochip_inputs.sh"
PREFIX=/opt/bench/vcard-satochip
LANE=vsatochip
[ -x "$INPUTS" ] || { echo "no vsatochip_inputs.sh under $SRC (a checkout of specte-rs)" >&2; exit 2; }
for tool in labgrid-client labgrid-exporter javac python3 systemctl install strings sha256sum; do
  command -v "$tool" > /dev/null || { echo "$tool is needed" >&2; exit 2; }
done
DRIVER=/usr/local/lib/pcsc/drivers/serial/libifdvpcd-amperstrand-vsatochip.so
[ -f "$DRIVER" ] || { echo "no driver of its own for the place: $DRIVER (a build of ccid-firmware-rs with IFDVPCD_LISTEN, put there by hand: README.md)" >&2; exit 2; }
strings "$DRIVER" | grep -q IFDVPCD_LISTEN || { echo "$DRIVER is a build without IFDVPCD_LISTEN: the slot would listen on every interface (#505)" >&2; exit 2; }
# the ports of the place are nobody else's before anything is touched: free, or the place's own
lane_pid_unit="pcscd-lane@$LANE.service"
for port in 36183 36184 36185 36186 36187; do
  for pid in $(ss -ltnpH "sport = :$port" 2> /dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    holder=$(ps -o unit= -p "$pid" 2> /dev/null | tr -d ' ')
    case "$holder" in "$lane_pid_unit" | vcard-satochip.service) ;; *)
      echo "port $port is held by $holder (pid $pid: $(ps -o comm= -p "$pid" 2> /dev/null)):" \
        "the place keeps its block, nothing is deployed" >&2; exit 2 ;;
    esac
  done
done
umask 022
# 1. the inputs of the card, and the script that runs them
"$INPUTS" "$PREFIX"
install -m 0755 "$HERE/card.sh" "$PREFIX/card.sh"
# the driver of the reader is not among the inputs, and is not built here: it is named, by hash
echo "$(sha256sum "$DRIVER" | cut -d' ' -f1)  $(basename "$DRIVER")  (the driver of the reader SatochipSim: a build of ccid-firmware-rs with IFDVPCD_LISTEN; its listeners on the loopback, #505)" >> "$PREFIX/PROVENANCE"
echo "deployed by: specte-rs tools/labgrid/vcard-satochip/deploy.sh, $(date -u +%Y-%m-%dT%H:%M:%SZ), from $SRC at $(git -C "$SRC" rev-parse HEAD 2> /dev/null || echo unknown)"
echo "the lane pcscd instance: pcscd-lane@$LANE, config /etc/reader.conf.d.lanes/$LANE/, socket /run/pcscd-lane-$LANE.comm; the place: vcard-satochip (127.0.0.1:36183)"
# 2. the lane pcscd instance of the place: its reader, and no USB reader of the bench in it
install -d -m 0755 "/etc/reader.conf.d.lanes/$LANE"
install -m 0644 "$HERE/vsatochip" "/etc/reader.conf.d.lanes/$LANE/vsatochip"
mkdir -p "/etc/systemd/system/pcscd-lane@$LANE.service.d"
install -m 0644 "$HERE/pcscd-lane-$LANE.override.conf" "/etc/systemd/system/pcscd-lane@$LANE.service.d/override.conf"
# 3. the units: the exporter (its own: the exporter of the Java Card is not touched), the
#    place kept across starts of the coordinator, and the card on demand
install -m 0644 "$HERE/exporter-vcard-satochip.yaml" /etc/labgrid/exporter-vcard-satochip.yaml
install -m 0644 "$HERE/vcard-satochip.service" "$HERE/labgrid-exporter-vcard-satochip.service" \
  "$HERE/labgrid-vcard-satochip-place-ensure.service" "$HERE/labgrid-vcard-satochip-place-ensure.timer" \
  /etc/systemd/system/
install -m 0755 "$HERE/labgrid-vcard-satochip-place-ensure.sh" /usr/local/sbin/labgrid-vcard-satochip-place-ensure.sh
install -m 0644 "$HERE/labgrid-vcard-satochip-reap.service" "$HERE/labgrid-vcard-satochip-reap.timer" /etc/systemd/system/
install -m 0755 "$HERE/labgrid-vcard-satochip-reap.sh" /usr/local/sbin/labgrid-vcard-satochip-reap.sh
systemctl daemon-reload
systemctl enable --now "pcscd-lane@$LANE.socket" > /dev/null 2>&1
if systemctl is-active --quiet "pcscd-lane@$LANE.service"; then
  if labgrid-client -p vcard-satochip show 2> /dev/null | grep -q 'acquired: None'; then
    systemctl restart "pcscd-lane@$LANE.service"   # its new reader config applies
  else
    echo "the lane pcscd instance is in use (the place is leased): its new config applies at its next start"
  fi
else
  systemctl start "pcscd-lane@$LANE.service"
fi
if systemctl is-active --quiet vcard-satochip.service; then
  echo "the card is running (a lease holds it): its new inputs apply at its next start"
fi
systemctl enable --now labgrid-exporter-vcard-satochip.service > /dev/null 2>&1
systemctl enable --now labgrid-vcard-satochip-place-ensure.timer > /dev/null 2>&1
systemctl enable --now labgrid-vcard-satochip-reap.timer > /dev/null 2>&1
/usr/local/sbin/labgrid-vcard-satochip-place-ensure.sh
labgrid-client -p vcard-satochip show > /dev/null
echo "deployed: the place vcard-satochip, the reader SatochipSim of pcscd-lane@$LANE, the card on demand (vcard-satochip.service)"
