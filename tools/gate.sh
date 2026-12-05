#!/usr/bin/env bash
# Full gate chain for one unit of work. Exit code 0 only if every gate passes.
# The supervisor of the unattended phase calls this; agents never run it themselves.
#
#   tools/gate.sh            all gates
#   tools/gate.sh quick      no legacy simulator (compile check, spec model, Rust model)
#   tools/gate.sh legacy     legacy simulator only
set -uo pipefail
cd "$(dirname "$0")/.."
mode="${1:-all}"
rc=0
step() { printf '\n== %s\n' "$1"; }
fail() { echo "GATE FAILED: $1" | tee -a "$LOG"; rc=1; }
mkdir -p build; LOG="$PWD/build/gate.log"; echo "gate run mode=$mode at=$(date -Is)" > "$LOG"   # header read by tools/status.py

if [[ "$mode" == all || "$mode" == quick ]]; then
  step "compiled spec is up to date"
  .venv/bin/python tools/compile_spec.py --check || fail "compile_spec --check"
  step "generated Robot suites are up to date"
  .venv/bin/python tools/gen_robot.py --check || fail "gen_robot --check"
  step "port map has no dangling references"
  .venv/bin/python tools/port_map.py --check | tee -a "$LOG" || fail "port_map --check"
  step "coverage of the spec by the stories (informational)"
  .venv/bin/python tools/coverage.py | tee -a "$LOG"
  step "spec integrity + story replay in the spec model"
  .venv/bin/python tools/validate_spec.py | tee -a "$LOG" | tail -1
  grep -q "integrity errors: 0, stories failed: 0/" "$LOG" || fail "validate_spec"
  step "Robot: target=spec"
  rm -rf build/robot-spec
  .venv/bin/robot --pythonpath python --log NONE --report NONE --outputdir build/robot-spec tests/robot/generated 2>&1 | grep -E "tests," | tail -1 | tee -a "$LOG"
  grep -qE "^[0-9]+ tests, [0-9]+ passed, 0 failed" "$LOG" || fail "robot spec"
  step "Rust model replays the stories"
  (cd rust && cargo test -q 2>&1 | grep -E "test result|FAILED|  - " | tee -a "$LOG")
  grep -q "test result: ok. 1 passed" "$LOG" || fail "cargo test"
  step "Robot: target=rust_sim (Rust core over the harness protocol, private netns)"
  (cd rust && cargo build -q 2>&1 | grep -E "^error" -A 6 | tee -a "$LOG")
  grep -q "^error" "$LOG" && fail "cargo build specte-sim"
  rm -rf build/robot-rust
  timeout 400 tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE \
    --outputdir build/robot-rust --variable SPECTER_TARGET:rust_sim tests/robot/generated 2>&1 \
    | grep -E "FAIL \||tests," | tail -20 | tee -a "$LOG"
  grep -qE "^[0-9]+ tests, [0-9]+ passed, 0 failed" "$LOG" || fail "robot rust_sim"
fi

if [[ "$mode" == all || "$mode" == legacy ]]; then
  step "Robot: target=legacy_sim (real MicroPython firmware, private netns)"
  rm -rf build/robot-legacy
  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy timeout 580 tools/netns-exec .venv/bin/robot \
    --pythonpath python --log NONE --report NONE --outputdir build/robot-legacy \
    --variable SPECTER_TARGET:legacy_sim tests/robot/generated 2>&1 | grep -E "FAIL \||tests," | tail -20 | tee -a "$LOG"
  grep -qE "^[0-9]+ tests, [0-9]+ passed, 0 failed" "$LOG" || fail "robot legacy_sim"
fi

RESULT="$([[ $rc -eq 0 ]] && echo PASS || echo FAIL)"
printf '\n== gate result: %s\n' "$RESULT"
echo "== gate result: $RESULT" >> "$LOG"   # read by tools/status.py
exit $rc
