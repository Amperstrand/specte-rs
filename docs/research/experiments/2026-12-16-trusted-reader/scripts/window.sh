#!/bin/bash
# The device example `window` where the journey looks for its loopback (SPECTE_LOOPBACK): the
# same console, drawn into a desktop window, every changed frame also written as a PNG.
exec /root/.cargo-target-specte-reader/x86_64-unknown-linux-gnu/debug/examples/window "$@" \
  --scale=1 --dump=/root/src/worktrees/specte-rs-trusted-reader/build/trusted-reader/run/window-dump
