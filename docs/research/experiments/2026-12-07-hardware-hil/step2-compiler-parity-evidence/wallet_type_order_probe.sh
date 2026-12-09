#!/bin/sh
set -eu
[ $# -ge 2 ] || { echo "usage: wallet_type_order_probe.sh <mpy-cross> <micropython_unix>..." >&2; exit 2; }
mpycross=$1
shift
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/src" "$work/mpy"
cp "$here/wallet_type_order_probe.py" "$work/src/"
"$mpycross" -o "$work/mpy/wallet_type_order_probe.mpy" -s wallet_type_order_probe.py -mcache-lookup-bc wallet_type_order_probe.py
echo "mpy-cross: $mpycross"
echo "feature byte of the .mpy: $(od -An -tx1 -j2 -N1 "$work/mpy/wallet_type_order_probe.mpy" | tr -d ' ')"
for binary in "$@"; do
    for kind in src mpy; do
        echo
        case $kind in
            src) echo "== $binary: the probe compiled by this interpreter at run time" ;;
            mpy) echo "== $binary: the probe as .mpy made by mpy-cross with -mcache-lookup-bc" ;;
        esac
        SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$binary" "$here/wallet_type_order_probe_run.py" "$work/$kind"
    done
done
