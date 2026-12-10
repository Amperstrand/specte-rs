#!/bin/sh
## Deploy the virtual Java Card as a labgrid resource on the bench host. Idempotent.
##
##   tools/labgrid/vcard/deploy.sh [<ccid-firmware-rs checkout>]
##
## Builds the bridge (VpcdBridge with its echo applet) from the checkout given (default
## /root/src/ccid-firmware-rs), installs the two jars under /opt/bench/vcard with a
## PROVENANCE file, writes the units and the exporter config, enables the pcscd lane
## socket, and creates the place. Run as root on the bench host.
##
## It never touches the system pcscd: the card is reached through the lane instance
## pcscd-lane@vjavacard, whose config (reader.conf.d.lanes/vjavacard) is the one the
## PCSD-LANE-INSTANCES design of ccid-firmware-rs verified.
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${1:-/root/src/ccid-firmware-rs}
BRIDGE="$SRC/tests/hardware/host/vjavacard"
PREFIX=/opt/bench/vcard

[ -d "$BRIDGE/src" ] || { echo "no vjavacard bridge under $SRC" >&2; exit 2; }
[ -f /etc/reader.conf.d.lanes/vjavacard/vjavacard ] || {
  echo "no lane pcscd config /etc/reader.conf.d.lanes/vjavacard/vjavacard (ccid-firmware-rs, PCSD-LANE-INSTANCES-DESIGN)" >&2
  exit 2
}
command -v zip >/dev/null || { echo "zip is needed to strip the signatures of the simulator jar" >&2; exit 2; }

umask 022
(cd "$BRIDGE" && mvn -o -q package -DskipTests)
VERSION=$(grep -A1 '<artifactId>jcardsim</artifactId>' "$BRIDGE/pom.xml" | grep -o '<version>[^<]*' | sed 's/<version>//')
JAR="$HOME/.m2/repository/com/licel/jcardsim/$VERSION/jcardsim-$VERSION.jar"
[ -f "$JAR" ] || { echo "jcardsim $VERSION is not in the Maven cache: $JAR" >&2; exit 2; }

mkdir -p "$PREFIX"
cp "$BRIDGE"/target/vjavacard-*.jar "$PREFIX/vjavacard.jar"
cp "$JAR" "$PREFIX/jcardsim-unsigned.jar"
# the shipped jar is signed and rejects the shadow javacard.security classes of the bridge
zip -q -d "$PREFIX/jcardsim-unsigned.jar" 'META-INF/*.SF' 'META-INF/*.RSA' 'META-INF/*.DSA' 2>/dev/null || true
(cd "$PREFIX" && sha256sum vjavacard.jar jcardsim-unsigned.jar > SHA256SUMS)
{
  echo "vjavacard.jar: built $(date -u +%Y-%m-%dT%H:%M:%SZ) from $SRC at $(git -C "$SRC" rev-parse HEAD)"
  echo "jcardsim-unsigned.jar: com.licel:jcardsim $VERSION from the local Maven cache, signatures stripped"
  echo "deployed by: specte-rs tools/labgrid/vcard/deploy.sh"
} > "$PREFIX/PROVENANCE"

install -m 0644 "$HERE/exporter-vcard.yaml" /etc/labgrid/exporter-vcard.yaml
install -m 0644 "$HERE/vcard-javacard.service" "$HERE/labgrid-exporter-vcard.service" \
  "$HERE/labgrid-vcard-place-ensure.service" "$HERE/labgrid-vcard-place-ensure.timer" /etc/systemd/system/
install -m 0755 "$HERE/labgrid-vcard-place-ensure.sh" /usr/local/sbin/labgrid-vcard-place-ensure.sh
# the lane pcscd instance never opens USB readers: the system pcscd owns them
mkdir -p /etc/systemd/system/pcscd-lane@vjavacard.service.d
install -m 0644 "$HERE/pcscd-lane-vjavacard.override.conf" \
  /etc/systemd/system/pcscd-lane@vjavacard.service.d/override.conf

systemctl daemon-reload
if systemctl is-active --quiet pcscd-lane@vjavacard.service; then
  flock -n /run/lock/bench-pcscd-vjavacard.lock systemctl restart pcscd-lane@vjavacard.service || \
    echo "the lane pcscd instance is in use: its filter applies at its next start"
fi
systemctl enable --now pcscd-lane@vjavacard.socket
systemctl enable --now vcard-javacard.service
systemctl enable --now labgrid-exporter-vcard.service
systemctl restart vcard-javacard.service labgrid-exporter-vcard.service
systemctl enable --now labgrid-vcard-place-ensure.timer
/usr/local/sbin/labgrid-vcard-place-ensure.sh

if ! grep -q "^exporter: ai-legion-vcard" /etc/labgrid/MANAGED_BY; then
  cat >> /etc/labgrid/MANAGED_BY <<'NOTE'
exporter: ai-legion-vcard (/etc/labgrid/exporter-vcard.yaml, systemd unit labgrid-exporter-vcard)
source_of_truth: specte-rs tools/labgrid/vcard/ (repo)
places: vcard-javacard (the virtual card), reader-gempc-twin (the reader of 2026-12-10)
project: the virtual Java Card, shared by every project (first: specte-rs)
note: >-
  A software smartcard on this host: jCardSim 2.2.2 behind the Amperstrand VpcdBridge
  (unit vcard-javacard.service; /opt/bench/vcard, PROVENANCE there), reached through the
  lane pcscd instance pcscd-lane@vjavacard, never the system pcscd. The lease of the
  place is the exclusivity. Runbook: specte-rs tools/labgrid/vcard/README.md.
NOTE
fi

grep -q "reader-gempc-twin" /etc/labgrid/MANAGED_BY || sed -i \
  's/^places: vcard-javacard$/places: vcard-javacard (the virtual card), reader-gempc-twin (the reader of 2026-12-10)/' \
  /etc/labgrid/MANAGED_BY

systemctl --no-pager --lines 0 list-units vcard-javacard.service labgrid-exporter-vcard.service \
  pcscd-lane@vjavacard.socket labgrid-vcard-place-ensure.timer | grep -E "vcard"
labgrid-client -p vcard-javacard show
