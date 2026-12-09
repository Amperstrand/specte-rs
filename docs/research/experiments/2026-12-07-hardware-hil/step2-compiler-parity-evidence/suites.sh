#!/bin/bash
# usage: suites.sh <out-name> <against-dir|-> [extra run_stories args...]
# runs the recorded and the edge suite of the simulator on the frozen application, one after the other
set -u
cd /root/src/worktrees/specte-rs-hil-spike
name=$1; against=$2; shift 2
for suite in recorded edges; do
  args=()
  [ "$against" != "-" ] && args+=(--against "$against")
  echo "$(date +%T) $suite start"
  env SPECTER_LEGACY_ROOT=${SPECTER_LEGACY_ROOT:-/root/src/worktrees/specter-diy-hil-spike} SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
    tools/netns-exec .venv/bin/python tools/run_stories.py --target legacy_sim --suite $suite --out build/$name "${args[@]}" "$@"
  echo "$(date +%T) $suite rc=$?"
done
