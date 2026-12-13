#!/usr/bin/env bash
# The directory of a moment of a test of the steps of the gate, or the test stops (#233).
#
# Sourced by the twelve tools/test_gate_*_step*.sh (and test_gate_end_to_end.sh), after cd to the repo root:
#
#   . tools/gate_test_tmp.sh || exit 1
#
# `mktemp -d` says nothing on its standard output when it cannot make the directory, as
# with a TMPDIR that is not there. Taken unchecked, $tmp is then empty: "$tmp/bin" is the
# /bin of the host, and a test that writes its fake tool there overwrites the real one. On
# 2026-12-10 that was /usr/bin/cargo, for a day.
#
# tools/test_gate_tmp_dir.sh holds this: the twelve scripts source this file, and with a
# TMPDIR that is not there each stops here, before it writes anything.

tmp=$(mktemp -d)
if [ -z "$tmp" ] || [ ! -d "$tmp" ]; then
  echo "$(basename "$0"): no directory for the test: mktemp -d gave nothing (TMPDIR='${TMPDIR:-unset}')" >&2
  exit 1
fi
