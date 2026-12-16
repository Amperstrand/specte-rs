#!/bin/bash
# Three questions put to the card in the CardMan on ai-legion-small, the way the bench wants it:
# the bench flock first, then the place, and both let go after. No write to anything: signs, a read.
set -u
exec 3<&0
export LG_USERNAME="${LG_USERNAME:-opencode-satochip}"
LG="labgrid-client -x 127.0.0.1:20408 -p ref-cardman"
held=1
acq=$($LG acquire 2>&1); held=$?
echo "acquire ref-cardman: rc=$held $(echo "$acq" | tail -1 | cut -c1-120)"
if [ "$held" -ne 0 ]; then
    echo "the place is not to be had: stopping, nothing touched"
    exit 3
fi
ssh -o ConnectTimeout=10 ai-legion-small \
    'PCSCLITE_CSOCK_NAME=/run/pcscd/pcscd.comm bash /tmp/opencode/satochip-cardman-sign.sh' <&3
read_rc=$?
echo "sign rc=$read_rc"
rel=$($LG release 2>&1); echo "release ref-cardman: rc=$? $(echo "$rel" | tail -1 | cut -c1-120)"
exit "$read_rc"
