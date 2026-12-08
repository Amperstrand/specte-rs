#!/usr/bin/env python3
"""Compare the frozen modules of two MicroPython builds module by module (decoded, normalised).

usage: frozen_cmp.py <frozen_mpy dir A> <frozen_mpy dir B> [--diff]

Every .mpy of both directories is decoded with mpydis.py; string references are reduced to their
names, jump distances and targets are dropped.  A module is "identical" when the normalised code is
equal, "jump-only" when only jump instructions differ, otherwise "different" (printed with a diff
when --diff is given).
"""
import difflib
import importlib.util
import re
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("mpydis", str(Path(__file__).with_name("mpydis.py")))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

JUMP = re.compile(r"^(JUMP|POP_JUMP_IF_\w+|JUMP_IF_\w+|SETUP_\w+|POP_EXCEPT_JUMP|FOR_ITER|UNWIND_JUMP) ")
JUMPS = set(m.OPS[o] for o in (0x42, 0x43, 0x44, 0x45, 0x46, 0x40, 0x47, 0x48, 0x49, 0x4A, 0x4B))


def decode(path):
    out, end, size = m.decode(str(path))
    if end != size:
        raise ValueError("record ends at %d of %d" % (end, size))
    lines = []
    for line in out:
        s = line.strip()
        s = re.sub(r"  \[cache \d+\]", "", s)
        s = re.sub(r"<static \d+ ([^>]*)>", r"<\1>", s)
        if s.startswith("=="):
            lines.append(s.split("  (")[0])
        elif re.match(r"\d+: ", s):
            s = re.sub(r"^\d+: ", "", s)
            lines.append(JUMP.match(s).group(1) if JUMP.match(s) else s)
        elif s.startswith("args "):
            lines.append(s.split(", children")[0])
    return lines


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    a_root, b_root = Path(args[0]), Path(args[1])
    a = {p.relative_to(a_root): p for p in a_root.rglob("*.mpy")}
    b = {p.relative_to(b_root): p for p in b_root.rglob("*.mpy")}
    same, jump_only, real, missing = [], [], [], []
    for rel in sorted(set(a) | set(b)):
        if rel not in a or rel not in b:
            missing.append(rel)
            continue
        la, lb = decode(a[rel]), decode(b[rel])
        if la == lb:
            same.append(rel)
        elif len(la) == len(lb) and all(x == y or (x in JUMPS and y in JUMPS) for x, y in zip(la, lb)):
            jump_only.append((rel, sum(1 for x, y in zip(la, lb) if x != y)))
        else:
            real.append((rel, la, lb))
    print("modules: %d in A, %d in B, %d common" % (len(a), len(b), len(set(a) & set(b))))
    print("identical (decoded): %d" % len(same))
    print("jump distances only: %d (%s)" % (len(jump_only), ", ".join("%s %d" % r for r in jump_only)))
    print("different code: %d" % len(real))
    for rel, la, lb in real:
        print("   %s  (%d vs %d lines)" % (rel, len(la), len(lb)))
        if "--diff" in sys.argv:
            for line in list(difflib.unified_diff(la, lb, "A", "B", lineterm="", n=1))[:60]:
                print("       " + line)
    print("only in one build: %d" % len(missing))
    for rel in missing:
        print("   %s%s" % (rel, "  (A)" if rel in a else "  (B)"))


main()
