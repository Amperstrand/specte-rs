#!/usr/bin/env bash
# Tier B on the image of main (obligations ledger, #145): both Robot suites against the
# simulator built with the feature `wallet`, SPECTER_WALLET=real. One binary, set once.
set -u
cd "$(dirname "$0")/../.."
export SPECTER_RUST_SIM="$PWD/build/obligations/specte-sim-wallet" SPECTER_WALLET=real
for suite in generated nightly; do
  rm -rf "build/obligations/robot-tier-b-$suite"
  echo "== suite $suite: $(date -Is)"
  timeout 1500 tools/netns-exec .venv/bin/robot --pythonpath python --log NONE --report NONE \
    --outputdir "build/obligations/robot-tier-b-$suite" --variable SPECTER_TARGET:rust_sim \
    "tests/robot/$suite" > "build/obligations/robot-tier-b-$suite.log" 2>&1
  echo "exit $? : $(grep -E '^[0-9]+ tests, [0-9]+ passed' build/obligations/robot-tier-b-$suite.log | tail -1)"
done
echo "== done: $(date -Is)"
