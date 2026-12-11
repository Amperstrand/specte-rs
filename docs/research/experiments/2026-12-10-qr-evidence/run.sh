#!/bin/bash
# run.sh: makes the evidence of this directory again (the pictures, the three JSON files and the atlas).
# Run from the root of the checkout, on a host that has the loopback built, the legacy simulator and
# its tree, a network namespace command, and a Python with the legacy's embit (README.md, Reproduce).
#
#   LOOPBACK=<the loopback built with the real wallet> docs/research/experiments/2026-12-10-qr-evidence/run.sh
#
# Everything else has the path it has on ai-legion-small unless it is given in the environment:
# NETNS, LEGACY_ROOT, EMBIT_PYTHON, EMBIT_SRC, and PYTHON (the .venv of the checkout by default).
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
PYTHON=${PYTHON:-.venv/bin/python}
LOOPBACK=${LOOPBACK:-$HOME/specte-virt/target/qr/x86_64-unknown-linux-gnu/debug/examples/loopback}
NETNS=${NETNS:-$HOME/specte-virt/bin/netns-exec}
LEGACY_ROOT=${LEGACY_ROOT:-$HOME/specte-virt/ref/simulator-root}
EMBIT_PYTHON=${EMBIT_PYTHON:-$HOME/specte-virt/venv-qr-embit/bin/python}
EMBIT_SRC=${EMBIT_SRC:-/storage/src/specter-diy/f469-disco/libs/common/embit/src}
OUT=docs/research/experiments/2026-12-10-qr-evidence
cd rust/board/tools
exec "$ROOT/$PYTHON" qr_evidence.py all --loopback "$LOOPBACK" --netns "$NETNS" --legacy-root "$LEGACY_ROOT" \
    --embit-python "$EMBIT_PYTHON" --embit-src "$EMBIT_SRC" --out "$ROOT/$OUT"
