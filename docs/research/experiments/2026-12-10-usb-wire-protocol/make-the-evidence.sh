#!/bin/bash
# The evidence of the wire: the oracle recorded, the port replayed, both proved. The oracle runs in namespaces of their own.
set -u
W=$HOME/specte-virt/worktrees/specte-rs-vusb
EV=$W/docs/research/experiments/2026-12-10-usb-wire-protocol
PY=$W/.venv/bin/python
T=$W/rust/board/tools/usb_wire.py
mkdir -p "$EV/oracle" "$EV/port" "$EV/proof"
cd "$W"
export PYTHONDONTWRITEBYTECODE=1
echo "began $(date -u +%FT%TZ)"
~/specte-virt/bin/netns-exec env TMPDIR=$HOME/specte-virt/lanes/vusb-scratch/tmp HOME=$HOME PATH=$PATH SPECTER_LEGACY_ROOT=$HOME/specte-virt/ref/simulator-root $PY $T record --out "$EV/oracle" > "$EV/oracle/transcript.txt" 2>&1; echo "record: exit $?"
$PY $T replay --out "$EV/port" > "$EV/port/transcript.txt" 2>&1; echo "replay: exit $?"
~/specte-virt/bin/netns-exec env TMPDIR=$HOME/specte-virt/lanes/vusb-scratch/tmp HOME=$HOME PATH=$PATH SPECTER_LEGACY_ROOT=$HOME/specte-virt/ref/simulator-root $PY $T prove --out "$EV/proof" > "$EV/proof/transcript.txt" 2>&1; echo "prove: exit $?"
echo "ended $(date -u +%FT%TZ)"
