#!/bin/bash
# Runs on ai-legion-small, against the card in the CardMan. Three questions, each answered by
# the card: one hash signed twice, in two sessions; a key derived without the PIN; the tries
# before and after. The PIN comes on stdin and is masked in the output. Nothing is written.
set -u
read -r PIN
export PCSCLITE_CSOCK_NAME=/run/pcscd/pcscd.comm
tool() { /tmp/opencode/satochip-tool --reader "OMNIKEY AG CardMan 3121 02 00" "$@"; }
H1=$(printf 'satochip: one hash, asked twice' | sha256sum | cut -c1-64)
H2=$(printf 'satochip: another hash' | sha256sum | cut -c1-64)
P=m/84h/0h/0h/0/0
T=/tmp/opencode/satochip-sign-tmp.txt
echo "-- 0. the card before: status"
tool status
echo "-- 1. the hash $H1 signed twice at $P, each in a session of its own"
tool sign --pin "$PIN" --path $P --hash "$H1" | tee $T.a
tool sign --pin "$PIN" --path $P --hash "$H1" | tee $T.b
if [ "$(grep signature: $T.a)" = "$(grep signature: $T.b)" ]; then echo "the two signatures: THE SAME"; else echo "the two signatures: DIFFERENT"; fi
rm -f $T.a $T.b
echo "-- 2. another hash at $P: $H2"
tool sign --pin "$PIN" --path $P --hash "$H2"
echo "-- 3. a key derived at $P without the PIN, in a session of its own (the tool without --pin)"
tool xpub --path $P; echo "rc=$?"
echo "-- 4. a hash signed at $P with a PIN that is not the card's: not asked (it would cost a try)"
echo "-- 5. the card after: status"
tool status
