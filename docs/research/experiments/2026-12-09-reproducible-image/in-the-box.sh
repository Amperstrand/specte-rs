#!/bin/bash
# repro/in-the-box.sh: the wallet firmware built at fixed paths, in a mount namespace of its own
# (bubblewrap): the checkout at /src, the home of cargo at /cargo, the build directory at
# /target, the toolchain at /rustc. No flag is given to the compiler and no wrapper stands
# before it: every path the compiler is told, and every path cargo hashes, is the same on any
# machine. Nothing of the machine's own comes in: the environment is empty but for what is set
# here, the network is away, and cargo reads no config but the checkout's.
#
#   in-the-box.sh <label> <checkout root> <real target dir> [the real home of cargo, default /root/.cargo]
#
# The last line is RESULT <json> (as repro/build.sh prints it), or FAILED <label>.
set -u
LABEL=$1
ROOT=$2
REALTARGET=$3
CARGOBASE=${4:-/root/.cargo}
OUT=/tmp/opencode/mission/repro/out/$LABEL
BOX=/tmp/opencode/mission/repro/box
mkdir -p "$OUT" "$REALTARGET" "$BOX/cargo" "$BOX/rustc"
SYSROOT=$(rustc --print sysroot)
ln -sfn "$CARGOBASE/registry" "$BOX/cargo/registry"
ln -sfn "$CARGOBASE/git" "$BOX/cargo/git"
ln -sfn "$SYSROOT/bin" "$BOX/rustc/bin"
ln -sfn "$SYSROOT/lib" "$BOX/rustc/lib"
{
    echo "start $(date -u +%H:%M:%SZ) label=$LABEL checkout=$ROOT real target=$REALTARGET"
    echo "toolchain $SYSROOT rustc $("/rustc/bin/rustc" --version 2>/dev/null || rustc --version)"
    echo "in the box: /src=/src, CARGO_HOME=/cargo, CARGO_TARGET_DIR=/target, sysroot=/rustc; PATH=/rustc/bin:/usr/bin:/bin"
} > "$OUT/build.log"
heavy bwrap --bind / / --dev /dev --proc /proc --die-with-parent --new-session --unshare-net --clearenv \
    --bind "$ROOT" /src --bind "$BOX/cargo" /cargo --bind "$REALTARGET" /target --bind "$SYSROOT" /rustc \
    --setenv PATH /rustc/bin:/usr/bin:/bin --setenv CARGO_HOME /cargo --setenv CARGO_TARGET_DIR /target \
    --setenv HOME /tmp --setenv TMPDIR /tmp --setenv CARGO_BUILD_JOBS "${CARGO_BUILD_JOBS:-4}" \
    --chdir /src/rust/board \
    -- /rustc/bin/cargo build --release -p specte-board --features wallet --locked --offline >> "$OUT/build.log" 2>&1
rc=$?
echo "cargo rc=$rc $(date -u +%H:%M:%SZ)" >> "$OUT/build.log"
if [ $rc -ne 0 ]; then
    echo "FAILED $LABEL rc=$rc"
    tail -n 5 "$OUT/build.log"
    exit $rc
fi
ELF="$REALTARGET/thumbv7em-none-eabihf/release/specte-board"
cp "$ELF" "$OUT/specte-board.elf"
arm-none-eabi-objcopy -O binary "$OUT/specte-board.elf" "$OUT/specte-board.bin"
if [ "$(stat -c %s "$OUT/specte-board.bin")" -lt 1000000 ]; then
    echo "FAILED $LABEL: the BIN is $(stat -c %s "$OUT/specte-board.bin") bytes: nothing was linked in"
    exit 3
fi
arm-none-eabi-size "$OUT/specte-board.elf" | tail -n 1 > "$OUT/size.txt"
strings -n 5 "$OUT/specte-board.bin" | grep -E '\.rs$|\.rs[: ]|\.x$|/src/|^/[A-Za-z]' | sort | uniq -c > "$OUT/paths-bin.txt"
strings -n 5 "$OUT/specte-board.elf" | grep -E '^/[A-Za-z]' | sort | uniq -c > "$OUT/paths-elf.txt"
python3 - "$OUT" "$LABEL" <<'EOF'
import hashlib, json, sys
from pathlib import Path

sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
from firmware import crc32_of_flash  # noqa: E402

out, label = Path(sys.argv[1]), sys.argv[2]
elf, bin_ = (out / "specte-board.elf").read_bytes(), (out / "specte-board.bin").read_bytes()
result = {
    "label": label,
    "elf_bytes": len(elf),
    "elf_sha256": hashlib.sha256(elf).hexdigest(),
    "bin_bytes": len(bin_),
    "bin_sha256": hashlib.sha256(bin_).hexdigest(),
    "bin_crc32": f"0x{crc32_of_flash(bin_):08x}",
    "paths_in_bin": sum(int(line.split()[0]) for line in (out / "paths-bin.txt").read_text().splitlines()),
}
(out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
print("RESULT " + json.dumps(result))
EOF
