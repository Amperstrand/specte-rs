#!/bin/bash
# The card knob of the legacy simulator (SPECTER_LEGACY_SD): a story that saves to the card,
# with a card, without one, and with a value the knob does not accept; a story that does not
# touch the card, without one. One block per run.
# usage: smoke_card.sh
set -u
E=$(cd "$(dirname "$0")" && pwd)
R=$(cd "$E/../../../../.." && pwd)
W=${SPECTER_LEGACY_ROOT:-/root/src/worktrees/specter-diy-hil-spike}
cd "$R" || exit 1

run() {
  echo
  echo "# $(date "+%Y-%m-%d %H:%M:%S %Z") SPECTER_LEGACY_SD=$1: run_stories.py --target legacy_sim --suite $2 $3"
  env SPECTER_LEGACY_SD="$1" SPECTER_LEGACY_ROOT="$W" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
    .venv/bin/python tools/run_stories.py --target legacy_sim --suite "$2" $3 2>&1 | grep -v '^{'
  echo "# exit status: ${PIPESTATUS[0]}"
}

run present recorded crawl.013
run absent recorded crawl.013
run absent recorded crawl.006
run none recorded crawl.006
