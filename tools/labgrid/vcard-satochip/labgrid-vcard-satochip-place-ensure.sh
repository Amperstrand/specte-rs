#!/usr/bin/env bash
# Ensures the labgrid place vcard-satochip exists, with its match: the coordinator forgets its
# places when it starts again, and a place nobody recreated is a card nobody can lease.
# Installed as /usr/local/sbin/labgrid-vcard-satochip-place-ensure.sh, run by its timer.
# MANAGED BY: specte-rs tools/labgrid/vcard-satochip/ (deploy.sh); teardown in README.md.
set -eu
PLACE=vcard-satochip
if ! labgrid-client -p "$PLACE" show >/dev/null 2>&1; then
  labgrid-client -p "$PLACE" create || exit 1
  labgrid-client -p "$PLACE" add-match "*/$PLACE/*" || exit 1
  labgrid-client -p "$PLACE" set-comment "Virtual Satochip (the Satochip applet in jCardSim behind the bridge of specte-rs), a software smartcard: lease it to use it. PC/SC through the lane pcscd instance pcscd-lane@vsatochip (reader SatochipSim), never the system pcscd. The card runs only under its lease. MANAGED BY: specte-rs tools/labgrid/vcard-satochip/" || exit 1
  echo "$PLACE place recreated"
fi
