#!/usr/bin/env bash
# Read-only status of the places this repository touches: who holds them, and what each
# matches. Acquires nothing, flashes nothing, opens no console: the labgrid command of a
# session without a window (Amperstrand/hackathon-tooling checklists/embedded-labgrid-onboarding.md,
# step 1). The board's place is f469-specter-film, taken by rust/board/tools/hw_worker.py under a
# signed name; the places of the virtual cards are this directory's.
set -euo pipefail

labgrid-client who
for place in f469-specter-film vcard-satochip vcard-javacard; do
  echo
  echo "=== $place ==="
  labgrid-client -p "$place" show || true
done
