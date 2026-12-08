#!/bin/sh
set -eu
[ $# -ge 2 ] || { echo "usage: ordered_dict_frozen_probe.sh <mpy-cross> <micropython_unix>..." >&2; exit 2; }
mpycross=$1
shift
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/src" "$work/mpy" "$work/mpy-nocache"
cp "$here/od_probe.py" "$work/src/"
cp "$here/od_probe.py" "$work/od_probe.py"
cd "$work"
"$mpycross" -o "$work/mpy/od_probe.mpy" -s od_probe.py -mcache-lookup-bc od_probe.py
"$mpycross" -o "$work/mpy-nocache/od_probe.mpy" -s od_probe.py od_probe.py
echo "mpy-cross: $mpycross"
echo "feature byte of the .mpy made with -mcache-lookup-bc: $(od -An -tx1 -j2 -N1 "$work/mpy/od_probe.mpy" | tr -d ' ')"
echo "feature byte of the .mpy made without it:               $(od -An -tx1 -j2 -N1 "$work/mpy-nocache/od_probe.mpy" | tr -d ' ')"
for binary in "$@"; do
    for kind in src mpy mpy-nocache; do
        echo
        case $kind in
            src) echo "== $binary: od_probe compiled by this interpreter at run time" ;;
            mpy) echo "== $binary: od_probe as .mpy made by mpy-cross with -mcache-lookup-bc" ;;
            mpy-nocache) echo "== $binary: od_probe as .mpy made by mpy-cross without the flag" ;;
        esac
        status=0
        SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy "$binary" "$here/od_probe_run.py" "$work/$kind" || status=$?
        if [ "$kind" = mpy-nocache ] && [ "$status" -eq 0 ]; then
            echo "the interpreter took the .mpy without the flag" >&2
            exit 1
        fi
    done
done
