#!/bin/bash
# After the hand-run gate steps: the two fidelity knobs of the simulator one at a time, for the
# six stories of the framebuffer report, each compared with the captures of board S (pairs3/board-s).
# usage: pairs_matrix.sh
set -u
P=/tmp/opencode/hil-spike/pairs3
R=/root/src/worktrees/specte-rs-hil-spike
W=/root/src/worktrees/specter-diy-hil-spike
E=$R/docs/research/experiments/2026-12-07-hardware-hil/step3-fidelity-evidence
PC=$R/docs/research/experiments/2026-12-07-hardware-hil/step2-framebuffer-evidence/pairs_compare.py
cd "$R" || exit 1
# the runs of 2026-12-08 waited here until the hand-run gate steps had ended (an 'end ' line in the lane's gate-steps.log)
one() {
  name=$1
  shift
  echo "$(date +%T) $name start ($*)"
  rm -rf "$P/$name"
  env "$@" SPECTER_LEGACY_ROOT="$W" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec .venv/bin/python \
    "$R/docs/research/experiments/2026-12-07-hardware-hil/step2-framebuffer-evidence/pairs_run.py" legacy_sim "$P/$name" \
    crawl.001 crawl.006 crawl.009 crawl.033 edge.018 edge.008 > "$P/run-$name.log" 2>&1
  echo "$(date +%T) $name pairs rc=$? $(grep -c ' PASS ' "$P/run-$name.log") of 6 stories PASS"
  (cd "$P" && rm -rf side && "$R/.venv/bin/python" "$PC" "$P" "$name" board-s > "compare-$name-vs-board-s.txt" 2>&1)
  cp "$P/compare.json" "$E/compare-screens-$name.json"
  cp "$P/compare-$name-vs-board-s.txt" "$E/"
  echo "$(date +%T) $name compared"
}
one sim-card-absent SPECTER_LEGACY_SD=absent
one sim-boot-only SPECTER_LEGACY_BOOT=$W/boot/main/boot.py
rm -rf "$P/side"
echo "$(date +%T) done"
