#!/usr/bin/env python3
"""Size table of every ELF in elf/: sections, flash total, embedded glyph data, biggest symbols.

flash total = .vector_table + .text + .rodata + .data (the bytes that live in the 2 MiB flash).
Writes logs/03_sizes.txt and prints it.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ELF_DIR = ROOT / "elf"
OUT = ROOT / "logs" / "03_sizes.txt"
NM = "arm-none-eabi-nm"
SIZE = "arm-none-eabi-size"

ROWS = [
    ("baseline (no Slint)", "01_baseline"),
    ("toy probe (1 text, 1 button)", "02_toy_probe"),
    ("real UI as-is (app.slint verbatim)", "03_real_ui_as_is"),
    ("real UI full, app.slint minus Path", "04_real_ui_full_nopath"),
    ("real UI full + SLINT_FONT_SIZES=16,28", "05_real_ui_theme_fonts"),
    ("v1: labels + buttons", "06_real_ui_v1"),
    ("v2: v1 + text area + keypad", "07_real_ui_v2"),
    ("v3: v2 + QR + spinner + message box", "08_real_ui_v3"),
    ("sparse: full window, labels + buttons filled", "09_real_ui_sparse"),
]


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=False).stdout


def sections(elf):
    out = {}
    for line in run([SIZE, "-A", str(elf)]).splitlines():
        m = re.match(r"^\s*(\.\w+)\s+(\d+)\s+(\d+)", line)
        if m:
            out[m.group(1)] = int(m.group(2))
    return out


def glyphs(elf):
    sets = []
    for line in run([NM, "--print-size", "--size-sort", "-S", str(elf)]).splitlines():
        m = re.match(r"^([0-9a-f]+)\s+([0-9a-f]+)\s+(\w)\s+(.+)$", line)
        if not m:
            continue
        addr, size, typ, name = m.groups()
        if "SLINT_EMBEDDED_RESOURCE" in name and "GLYPHS" in name and typ in "rRdD":
            sets.append((int(size, 16), typ, addr, name))
    return sets


def biggest(elf, n=20):
    syms = []
    for line in run([NM, "--print-size", "--size-sort", "-S", "--demangle", str(elf)]).splitlines():
        m = re.match(r"^([0-9a-f]+)\s+([0-9a-f]+)\s+(\w)\s+(.+)$", line)
        if not m:
            continue
        addr, size, typ, name = m.groups()
        if typ in "tTwW" and int(size, 16) > 0:
            syms.append((int(size, 16), name[:110]))
    syms.sort(reverse=True)
    return syms[:n]


def main() -> int:
    lines = []
    flash_of = {}
    header = f"{'build':48} {'vector':>7} {'text':>8} {'rodata':>8} {'data':>6} {'bss':>6} {'flash':>8} {'sdram':>9} {'glyphs':>8} {'sets':>4}"
    lines.append(header)
    lines.append("-" * len(header))
    for label, stem in ROWS:
        elf = ELF_DIR / f"{stem}.elf"
        if not elf.exists():
            lines.append(f"{label:48} (no ELF: the build failed, see logs/{stem}.log)")
            continue
        s = sections(elf)
        g = glyphs(elf)
        flash = s.get(".vector_table", 0) + s.get(".text", 0) + s.get(".rodata", 0) + s.get(".data", 0)
        flash_of[stem] = flash
        entry = re.search(r"Entry point address:\s+([0-9a-f]+)", run(["readelf", "-h", str(elf)])).group(1)
        lines.append(
            f"{label:48} {s.get('.vector_table', 0):7d} {s.get('.text', 0):8d} {s.get('.rodata', 0):8d} {s.get('.data', 0):6d} "
            f"{s.get('.bss', 0):6d} {flash:8d} {s.get('.sdram', 0):9d} {sum(x[0] for x in g):8d} {len(g):4d}   entry 0x{entry}"
        )
        if stem in ("04_real_ui_full_nopath", "05_real_ui_theme_fonts", "02_toy_probe"):
            lines.append(f"    glyph sets of {stem}: " + ", ".join(f"{size} B ({typ} @0x{addr})" for size, typ, addr, _ in g))
    lines.append("")
    lines.append("increments against the full real-UI build (app.slint minus Path), flash bytes:")
    base = flash_of.get("04_real_ui_full_nopath")
    if base is not None:
        for label, stem in ROWS:
            if stem in flash_of and stem != "04_real_ui_full_nopath":
                lines.append(f"    {label:48} {flash_of[stem] - base:+8d}")
    for stem in ("04_real_ui_full_nopath", "05_real_ui_theme_fonts"):
        elf = ELF_DIR / f"{stem}.elf"
        if elf.exists():
            lines.append("")
            lines.append(f"biggest .text symbols of {stem}:")
            for size, name in biggest(elf):
                lines.append(f"    {size:7d}  {name}")
    text = "\n".join(lines) + "\n"
    OUT.write_text(text)
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
