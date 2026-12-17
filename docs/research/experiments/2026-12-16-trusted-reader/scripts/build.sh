#!/bin/bash
# Build what the trusted-reader lane needs from specte-rs: the relay/tool (satochip-tool) and
# the two device examples (loopback, window). Own target dir, no incremental, offline + locked.
set -u
export CARGO_TARGET_DIR=/root/.cargo-target-specte-reader
export CARGO_INCREMENTAL=0
W=/root/src/worktrees/specte-rs-trusted-reader
L=$W/build/trusted-reader/logs
mkdir -p "$L"
: > "$L/build.rc"
df -h / | tail -1 > "$L/df.before"
date -u +"start %FT%TZ" >> "$L/build.rc"
( cd "$W/rust" && heavy cargo build -q --locked --offline -p specte-satochip --features tool \
    --target x86_64-unknown-linux-gnu ) > "$L/build-satochip-tool.log" 2>&1
echo "satochip-tool rc=$?" >> "$L/build.rc"
df -h / | tail -1 >> "$L/build.rc"
( cd "$W/rust/board" && heavy cargo build -q --locked --offline -p specte-device \
    --example loopback --example window --target x86_64-unknown-linux-gnu ) > "$L/build-device-examples.log" 2>&1
echo "device-examples rc=$?" >> "$L/build.rc"
df -h / | tail -1 > "$L/df.after"
date -u +"end %FT%TZ" >> "$L/build.rc"
echo done >> "$L/build.rc"
