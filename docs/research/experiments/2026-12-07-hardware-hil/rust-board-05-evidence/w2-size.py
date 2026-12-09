"""What takes the room in a firmware image, by crate and by symbol: `arm-none-eabi-nm` over the
ELF of a build, the sizes of the symbols in .text summed by the crate their path names.
Usage: w2-size.py <elf> [rows]"""

import collections
import re
import subprocess
import sys

elf, rows = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 24
nm = subprocess.run(["arm-none-eabi-nm", "--size-sort", "-S", "-C", elf], capture_output=True, text=True, check=True).stdout
size = subprocess.run(["arm-none-eabi-size", "-A", elf], capture_output=True, text=True, check=True).stdout
by_crate: dict[str, int] = collections.Counter()
by_symbol: list[tuple[int, str]] = []
for line in nm.splitlines():
    found = re.match(r"([0-9a-f]+) ([0-9a-f]+) ([tTrRdD]) (.*)", line)
    if not found:
        continue
    length = int(found.group(2), 16)
    if length == 0:
        continue
    name = found.group(4)
    path = re.sub(r"^<.*>$", "", name).strip()
    if path.startswith('"') or "::" not in path and " " in path:
        crate = "(C, asm, thunks, vectors)"
    else:
        crate = path.split("::")[0]
        crate = re.sub(r"^<(.*) as .*>$", r"\1", crate)
    crate = re.split(r"[ (::<\[]", crate)[0] or "(other)"
    if crate.startswith("core") or crate in ("alloc", "std", "compiler_builtins", "panic_handler", "rust_begin"):
        crate = "rust: " + crate
    by_crate[crate] += length
    by_symbol.append((length, name))

sections = [parts for parts in (line.split() for line in size.splitlines()) if len(parts) == 3 and parts[1].isdigit()]
print("sections: " + ", ".join(f"{name} {int(num)}" for name, num, *_ in sections if int(num)))
print(f"symbols: {len(by_symbol)}, {sum(by_crate.values())} bytes in all")
print("--- by crate:")
for crate, total in by_crate.most_common(rows):
    print(f"{total:>9} {100 * total / sum(by_crate.values()):5.1f} % {crate}")
by_section: dict[str, int] = collections.Counter()
rodata: list[tuple[int, str]] = []
for line in nm.splitlines():
    found = re.match(r"([0-9a-f]+) ([0-9a-f]+) ([a-zA-Z]) (.*)", line)
    if found and int(found.group(2), 16):
        kind, length, name = found.group(3).lower(), int(found.group(2), 16), found.group(4)
        by_section[kind] += length
        if kind == "r" and not name.startswith(".Lanon"):
            rodata.append((length, name))
print("--- by section, over symbols: " + ", ".join(f"{kind} {total}" for kind, total in by_section.most_common()))
print("--- largest read-only data:")
for length, name in sorted(rodata, reverse=True)[:12]:
    print(f"{length:>9} {name[:150]}")
print("--- largest symbols:")
for length, name in sorted(by_symbol, reverse=True)[:rows]:
    print(f"{length:>9} {name[:150]}")
