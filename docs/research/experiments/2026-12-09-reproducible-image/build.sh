#!/bin/bash
# repro/build.sh: the wallet firmware of a checkout, built as the README of the board builds it,
# and what would tell two builds apart. One build at a time.
#
#   build.sh <label> <rust/board dir> <target dir>
#
# Everything goes to /tmp/opencode/mission/repro/out/<label>/: build.log, specte-board.elf,
# specte-board.bin, size.txt, paths-bin.txt (the absolute paths the BIN carries), paths-elf.txt.
# The last line is RESULT <json>, or FAILED <label> rc=<n>.
set -u
LABEL=$1
B=$2
T=$3
OUT=/tmp/opencode/mission/repro/out/$LABEL
mkdir -p "$OUT"
cd "$B" || exit 97
{
    echo "start $(date -u +%H:%M:%SZ) label=$LABEL board=$B target=$T"
    echo "RUSTFLAGS=${RUSTFLAGS:-none} CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-default} commit=$(git rev-parse HEAD)"
    echo "RUSTC_WRAPPER=${RUSTC_WRAPPER:-none} CARGO_HOME=${CARGO_HOME:-unset}"
} > "$OUT/build.log"
# RUSTFLAGS is passed on only when it is set: an empty one would be one, and it would put
# the link arguments of rust/board/.cargo/config.toml out of use (an image with nothing in it).
VARS=(CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-4}" CARGO_TARGET_DIR="$T")
[ -n "${RUSTFLAGS:-}" ] && VARS+=("RUSTFLAGS=$RUSTFLAGS")
if [ "${HEAVY:-1}" = 1 ]; then
    heavy env "${VARS[@]}" cargo build --release -p specte-board --features wallet --locked >> "$OUT/build.log" 2>&1
else
    env "${VARS[@]}" cargo build --release -p specte-board --features wallet --locked >> "$OUT/build.log" 2>&1
fi
rc=$?
echo "cargo rc=$rc $(date -u +%H:%M:%SZ)" >> "$OUT/build.log"
if [ $rc -ne 0 ]; then
    echo "FAILED $LABEL rc=$rc"
    exit $rc
fi
ELF="$T/thumbv7em-none-eabihf/release/specte-board"
cp "$ELF" "$OUT/specte-board.elf"
arm-none-eabi-objcopy -O binary "$OUT/specte-board.elf" "$OUT/specte-board.bin"
if [ "$(stat -c %s "$OUT/specte-board.bin")" -lt 1000000 ]; then
    echo "FAILED $LABEL: the BIN is $(stat -c %s "$OUT/specte-board.bin") bytes: nothing was linked in"
    exit 3
fi
arm-none-eabi-size "$OUT/specte-board.elf" | tail -n 1 > "$OUT/size.txt"
# the strings of the BIN that name a file or a directory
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
