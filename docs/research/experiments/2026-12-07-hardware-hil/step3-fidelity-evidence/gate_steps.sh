#!/bin/bash
# The steps of tools/gate.sh that a change to the spec, the model or the stories touches, run by
# hand from the worktree (the gate itself belongs to the coordinator). One file per step, next to
# this script. The Rust simulator is built in a cargo target directory of this lane, so that the
# shared one keeps the binaries other lanes test with.
# usage: gate_steps.sh
set -u
E=$(cd "$(dirname "$0")" && pwd)
R=$(cd "$E/../../../../.." && pwd)
W=${SPECTER_LEGACY_ROOT:-/root/src/worktrees/specter-diy-hil-spike}
T=/root/.cargo-target-specte-hil-spike
cd "$R" || exit 1

step() {
  name=$1
  shift
  { echo "# $*"
    echo "# $(date "+%Y-%m-%d %H:%M:%S %Z")"
    "$@"
    echo "# exit status: $?"
  } > "$E/gate-$name.txt" 2>&1
  echo "gate-$name.txt: $(tail -1 "$E/gate-$name.txt")"
}

rm -rf build/robot-spec build/robot-rust build/robot-legacy
step compile_spec .venv/bin/python tools/compile_spec.py --check
step gen_robot .venv/bin/python tools/gen_robot.py --check
step port_map .venv/bin/python tools/port_map.py --check
step coverage .venv/bin/python tools/coverage.py
step validate_spec .venv/bin/python tools/validate_spec.py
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
