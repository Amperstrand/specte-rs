"""What takes the room in a firmware image, by crate, from the DWARF of a build: every function
symbol of the ELF (`arm-none-eabi-nm`) is attributed to the crate its code was compiled from
(`arm-none-eabi-addr2line`, the chain of the inlined frames included); the anonymous groups the
linker merges code into are sampled every `stride` bytes and each sample weighs its share.
Frames of `core` and `alloc` are passed over: code is attributed to the nearest frame that is
not theirs, so to the crate that asked for it.
Usage: w2-size2.py <elf> [rows] [stride]"""

import collections
import re
import subprocess
import sys

elf = sys.argv[1]
rows = int(sys.argv[2]) if len(sys.argv) > 2 else 24
stride = int(sys.argv[3]) if len(sys.argv) > 3 else 16


def tool(name, *args):
    return subprocess.run([f"arm-none-eabi-{name}", *args, elf], capture_output=True, text=True, check=True).stdout


size = tool("size", "-A")
print("sections:", ", ".join(f"{n}={b}" for n, b in re.findall(r"^(\.\w+)\s+(\d+)", size, re.M) if not n.startswith(".debug")))


def crate_of(path):
    m = re.search(r"/registry/src/[^/]+/([^-]+-[^/]+?)/", path + "/")
    if m:
        return m.group(1) + " (crates.io)"
    m = re.search(r"/git/checkouts/([^/]+)/", path)
    if m:
        return m.group(1).rsplit("-", 1)[0] + " (git)"
    m = re.search(r"/library/(\w+)/", path)
    if m:
        return "rust: " + m.group(1)
    m = re.search(r"/rust/(board/)?(\w+)/src/", path)
    if m:
        return f"{m.group(2)} (this tree)"
    return "?"


samples: dict[int, float] = collections.defaultdict(float)  # address -> bytes it stands for
symbols: list[tuple[str, int, int, str]] = []
for line in tool("nm", "--size-sort", "-S", "-C").splitlines():
    found = re.match(r"([0-9a-f]+) ([0-9a-f]+) ([tTrRdD]) (.*)", line)
    if not found:
        continue
    addr, length, kind, name = int(found.group(1), 16), int(found.group(2), 16), found.group(3), found.group(4)
    symbols.append((name, addr, length, kind))
    if kind not in "tT" or length == 0:
        continue
    if name.startswith(".Lanon") and length > stride:
        points = range(addr, addr + length, stride)
    elif length > 64:
        points = range(addr, addr + length, max(stride, length // 4))
    else:
        points = [addr]
    points = list(points)
    for a in points:
        samples[a] += length / len(points)

addrs = sorted(samples)
out = subprocess.run(
    ["arm-none-eabi-addr2line", "-e", elf, "-a", "-i", "-f", "-C"], input="\n".join(f"{a:x}" for a in addrs) + "\n",
    capture_output=True, text=True, check=True,
).stdout.splitlines()
frames: dict[int, list[tuple[str, str]]] = {}
i = 0
while i < len(out) and out[i].startswith("0x"):
    a = int(out[i], 16)
    i += 1
    while i + 1 < len(out) and not out[i].startswith("0x"):
        frames.setdefault(a, []).append((out[i], out[i + 1]))
        i += 2

by_crate = collections.Counter()
by_leaf = collections.Counter()
where = collections.defaultdict(collections.Counter)  # crate -> {symbol name: bytes}
unresolved = 0.0
unresolved_by = collections.Counter()
for a in addrs:
    chain = frames.get(a) or []
    owner = None
    for func, loc in reversed(chain):  # the frame that owns the code first, the inlined ones after
        path = loc.rsplit(":", 1)[0]
        c = crate_of(path) if path not in ("", "??") and not path.endswith(":?") else None
        if c is None or c == "?":
            if func.startswith("rustsecp256k1"):
                c = "secp256k1-sys (C)"
            else:
                m = re.match(r"^<?((?:\w+::)*)", func)
                c = (m.group(1) if m else "").split("::")[0] if m else "?"
        if c not in ("rust: core", "rust: alloc", "rust: compiler_builtins", ""):
            owner = (c, func, path)
            break
    if owner is None:
        unresolved += samples[a]
        outer = chain[-1][0] if chain else "(no line for it)"
        unresolved_by[re.sub(r"<.*", "", outer) if outer.startswith("core") else re.sub(r"::<.*", "", outer)] += samples[a]
        continue
    by_crate[owner[0]] += samples[a]
    by_leaf[owner[1]] += samples[a]
    for name, saddr, length, kind in symbols:
        if kind in "tT" and saddr <= a < saddr + length:
            where[owner[0]][name if not name.startswith(".Lanon") else "(a merged group)"] += samples[a]
            break

total = sum(by_crate.values()) + unresolved
print(f"text attributed: {int(total)} bytes ({len(addrs)} samples, {len(symbols)} symbols); not attributed: {int(unresolved)}")
print("--- text by crate:")
for c, b in by_crate.most_common(rows):
    print(f"{int(b):9d} {100 * b / total:5.1f} %  {c}")
print(f"--- the generic code of core and alloc whose caller is not named ({int(unresolved)}), by function:")
for c, b in unresolved_by.most_common(18):
    print(f"{int(b):9d}  {c[:150]}")
print("--- text by function (nearest frame that is not core's):")
for c, b in by_leaf.most_common(rows):
    print(f"{int(b):9d}  {c[:150]}")
print("--- read-only data by crate of the symbol:")
ro = collections.Counter()
for name, addr, length, kind in symbols:
    if kind == "R" and length:
        m = re.match(r"^<?([A-Za-z_][A-Za-z0-9_]*)", name)
        ro[(m.group(1) if m else name[:30]).split("::")[0]] += length
for c, b in ro.most_common(rows):
    print(f"{b:9d}  {c}")
