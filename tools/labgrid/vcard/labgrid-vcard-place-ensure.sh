#!/bin/sh
## Idempotent vcard-javacard place bootstrap, as labgrid-vlab-place-ensure.sh does for
## vlab-default: recreates the place with its match if it ever vanishes (coordinator
## state loss). Source of truth: specte-rs tools/labgrid/vcard/.
if labgrid-client -p vcard-javacard show >/dev/null 2>&1; then
  exit 0
fi
labgrid-client -p vcard-javacard create || exit 1
labgrid-client -p vcard-javacard add-match "*/vcard-javacard/*" || exit 1
labgrid-client -p vcard-javacard set-comment "Virtual Java Card (jCardSim behind the Amperstrand VpcdBridge), a software smartcard: lease it to use it. PC/SC through the lane pcscd instance: PCSCLITE_CSOCK_NAME=/run/pcscd-lane-vjavacard.comm, reader 'vJavaCard sim 00 00'; a clean card: systemctl restart vcard-javacard.service. Runbook: specte-rs tools/labgrid/vcard/README.md." || exit 1
echo "vcard-javacard place recreated"
