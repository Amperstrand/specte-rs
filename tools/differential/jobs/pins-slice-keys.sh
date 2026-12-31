#!/usr/bin/env bash
# pins-slice-keys.sh — cargo-mutants on the lines after `enter`: the tail of `key_taken`, the
# keypad and `start_pipeline` (rust/model/src/screen_entry.rs: kill-plan rows #25–#40, lines
# 157, 159, 163, 164, 167, 170, 173, 190, 194, 227), the unit tests of specte-model as the
# judge, and nothing else of pins.sh: a job of a few minutes on the v2 image (SPECTER-DIFF-FUZZ,
# ops #761, leg 3). The environment is set here because the launcher passes none into the
# guest; this file is the record of what ran.
set -u
export PINS_ONLY=mutants
export PINS_JOB=${PINS_JOB:-pins-11}
export PINS_SCOPE="key_taken's tail, the keypad and start_pipeline: kill-plan rows #25-#40 (lines 157, 159, 163, 164, 167, 170, 173, 190, 194, 227), the unit tests as the judge, nothing else of pins.sh"
export PINS_SLICE='screen_entry\.rs:(157|159|163|164|167|170|173|190|194|227):'
export PINS_FILE='**/screen_entry.rs'
exec bash "$(dirname "$0")/pins.sh"
