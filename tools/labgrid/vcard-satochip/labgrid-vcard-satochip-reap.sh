#!/usr/bin/env bash
# Stops the card of the labgrid place vcard-satochip when no lane holds its lease. The card runs
# only under its lease (vcard-satochip.service is not enabled at boot), and a holder that died
# must not leave its JVM on the host. Twice sure: the lease is asked for twice, three seconds
# apart, so that a lane taking the place in between keeps its card; and when the coordinator does
# not answer, nothing is stopped.
# Installed as /usr/local/sbin/labgrid-vcard-satochip-reap.sh, run by its timer.
# MANAGED BY: specte-rs tools/labgrid/vcard-satochip/ (deploy.sh); teardown in README.md.
set -eu
PLACE=vcard-satochip
UNIT=vcard-satochip.service
unleased() { labgrid-client -p "$PLACE" show 2> /dev/null | grep -Eq '^ *acquired: None *$'; }
systemctl is-active --quiet "$UNIT" || exit 0
unleased || exit 0
sleep 3
unleased || exit 0
systemctl stop "$UNIT"
echo "stopped $UNIT: no lane holds the lease of $PLACE"
