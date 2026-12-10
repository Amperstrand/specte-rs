#!/bin/sh
## Idempotent place bootstrap, as labgrid-vlab-place-ensure.sh does for vlab-default:
## recreates the places of the virtual card and of the reader with their matches if they
## ever vanish (coordinator state loss). Source of truth: specte-rs tools/labgrid/vcard/.
if ! labgrid-client -p vcard-javacard show >/dev/null 2>&1; then
  labgrid-client -p vcard-javacard create || exit 1
  labgrid-client -p vcard-javacard add-match "*/vcard-javacard/*" || exit 1
  labgrid-client -p vcard-javacard set-comment "Virtual Java Card (jCardSim behind the Amperstrand VpcdBridge), a software smartcard: lease it to use it. PC/SC through the lane pcscd instance: PCSCLITE_CSOCK_NAME=/run/pcscd-lane-vjavacard.comm, reader 'vJavaCard sim 00 00'; a clean card: systemctl restart vcard-javacard.service. Runbook: specte-rs tools/labgrid/vcard/README.md." || exit 1
  echo "vcard-javacard place recreated"
fi
if ! labgrid-client -p reader-gempc-twin show >/dev/null 2>&1; then
  labgrid-client -p reader-gempc-twin create || exit 1
  labgrid-client -p reader-gempc-twin add-match "*/reader-gempc/*" || exit 1
  labgrid-client -p reader-gempc-twin set-comment "Gemalto PC Twin on USB (serial BCF852F0), a contact smartcard reader. Lease it to use the card in it; PC/SC through the system pcscd, reader Gemalto PC Twin Reader (BCF852F0) 00 00. Runbook: specte-rs tools/labgrid/vcard/README.md." || exit 1
  echo "reader-gempc-twin place recreated"
fi
