#!/bin/bash
set -u
G=/tmp/opencode/hil-spike/merge-gate
R=/root/src/worktrees/specte-rs-hil-spike
W=${SPECTER_LEGACY_ROOT:-/root/src/worktrees/specter-diy-hil-spike}
T=/root/.cargo-target-specte-hil-spike
export PYTHONDONTWRITEBYTECODE=1
cd "$R" || exit 1
step() {
  name=$1
  shift
  { echo "# $*"
    echo "# $(date "+%Y-%m-%d %H:%M:%S %Z")"
    "$@"
    echo "# exit status: $?"
  } > "$G/$name.txt" 2>&1
  echo "$(date +%H:%M:%S) $name: $(tail -1 "$G/$name.txt")" >> "$G/progress.log"
}
rm -rf build/robot-spec build/robot-rust build/robot-legacy
step robot_spec .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir build/robot-spec \
  --variable SPECTER_TARGET:spec tests/robot/generated
step cargo_test env -C "$R/rust" CARGO_TARGET_DIR="$T" heavy cargo test -q
step cargo_build env -C "$R/rust" CARGO_TARGET_DIR="$T" heavy cargo build -q -p specte-sim
step robot_rust env SPECTER_RUST_SIM="$T/debug/specte-sim" tools/netns-exec .venv/bin/robot --pythonpath python \
  --log NONE --report NONE --outputdir build/robot-rust --variable SPECTER_TARGET:rust_sim tests/robot/generated
step robot_legacy env SPECTER_LEGACY_ROOT="$W" SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy tools/netns-exec \
  .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir build/robot-legacy \
  --variable SPECTER_TARGET:legacy_sim tests/robot/generated
step gen_port_map .venv/bin/python tools/gen_port_map.py --check
echo "$(date +%H:%M:%S) all steps done" >> "$G/progress.log"
