#!/usr/bin/env bash
# pins-slice-enter.sh — cargo-mutants on the lines of `enter` (rust/model/src/screen_entry.rs:
# kill-plan rows #1–#13, lines 18, 28, 32, 35, 37, 46, 58, 60, 61, 73, 74, 75), the unit tests
# of specte-model as the judge, and nothing else of pins.sh: a job of about four minutes on the
# v2 image (SPECTER-DIFF-FUZZ, ops #761, leg 3). The environment is set here because the
# launcher passes none into the guest; this file is the record of what ran.
set -u
export PINS_ONLY=mutants
export PINS_JOB=${PINS_JOB:-pins-10}
export PINS_SCOPE="enter: kill-plan rows #1-#13 (lines 18, 28, 32, 35, 37, 46, 58, 60, 61, 73, 74, 75), the unit tests as the judge, nothing else of pins.sh"
export PINS_SLICE='screen_entry\.rs:(18|28|32|35|37|46|58|60|61|73|74|75):'
export PINS_FILE='**/screen_entry.rs'
exec bash "$(dirname "$0")/pins.sh"
