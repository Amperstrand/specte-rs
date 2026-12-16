#!/bin/bash
# builds of the lane for the bench: the tests of the device crate, then the two images
set -o pipefail
cd /root/src/worktrees/specte-rs-satochip/rust/board
L=/tmp/opencode/satochip-f3
heavy cargo host-test -q --offline -p specte-device > $L/relay-device-test.log 2>&1; echo "device host-test exit $?" >> $L/relay-build.log
CARGO_TARGET_DIR=/root/.cargo-target heavy cargo build --release --offline -p specte-board --features satochip,card-relay,bench-console > $L/relay-build-relay.log 2>&1; echo "relay image exit $?" >> $L/relay-build.log
[ -x /root/.cargo-target/thumbv7em-none-eabihf/release/specte-board ] && arm-none-eabi-objcopy -O binary /root/.cargo-target/thumbv7em-none-eabihf/release/specte-board $L/specte-board-relay1.bin; echo "relay objcopy exit $?" >> $L/relay-build.log
CARGO_TARGET_DIR=/root/.cargo-target heavy cargo build --release --offline -p specte-board --features satochip,bench-console > $L/relay-build-keeper.log 2>&1; echo "keeper image exit $?" >> $L/relay-build.log
[ -x /root/.cargo-target/thumbv7em-none-eabihf/release/specte-board ] && arm-none-eabi-objcopy -O binary /root/.cargo-target/thumbv7em-none-eabihf/release/specte-board $L/specte-board-keeper1.bin; echo "keeper objcopy exit $?" >> $L/relay-build.log
echo "done $(date '+%T')" >> $L/relay-build.log
