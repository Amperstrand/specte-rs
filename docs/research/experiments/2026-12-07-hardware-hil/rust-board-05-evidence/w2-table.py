"""The table of the profiles of one tree from the images and ELFs that exist: sizes by section, the
image's bytes, what is left of the flash, and the image's CRC. Usage: w2-table.py (from /tmp/opencode/mission)"""
import re, subprocess, sys
from pathlib import Path
sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import firmware
P = Path("w2-profile"); B = "/root/.cargo-target-specte-mission-board-s/thumbv7em-none-eabihf/release/specte-board"
rows = [
    ("the recorded answers (default), `opt-level = 3`", P / "specte-board-wallet-main-d3.elf", P / "specte-board-wallet-main-d3.bin"),
    ("the recorded answers (default), `opt-level = \"s\"`", P / "specte-board-wallet-main-ds.elf", P / "specte-board-wallet-main-ds.bin"),
    ("the real wallet, small tables (`wallet`), `opt-level = \"z\"`", P / "specte-board-wallet-main-z.elf", P / "specte-board-wallet-main-z.bin"),
    ("the same, `opt-level = \"s\"`", Path(B), Path("specte-board-wallet-main.bin")),
    ("the same, `\"s\"` and the five crypto crates at `3`", P / "specte-board-wallet-main-sc.elf", P / "specte-board-wallet-main-sc.bin"),
    ("the same, `opt-level = 2`", P / "specte-board-wallet-main-o2.elf", P / "specte-board-wallet-main-o2.bin"),
]
print("| firmware, release | text | data | bss | image | left of the 2,097,152 | crc32 |")
print("|---|---|---|---|---|---|---|")
for label, elf, bin_ in rows:
    size = subprocess.run(["arm-none-eabi-size", "-A", str(elf)], capture_output=True, text=True, check=True).stdout
    sec = {n: int(b) for n, b in re.findall(r"^(\.\w+)\s+(\d+)", size, re.M)}
    ident = firmware.image_identity(bin_)
    text = sec[".text"] + sec[".rodata"] + sec[".vector_table"]
    print(f"| {label} | {text:,} | {sec['.data']} | {sec['.bss']:,} | {ident['bytes']:,} | {2097152 - ident['bytes']:,} | `{ident['crc32']}` |")
print("| the same, `opt-level = 3` | does not link | | | | 5,900 over | |")
