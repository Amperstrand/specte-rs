"""What the disassembly of an image shows of its use of the CRC unit (the registers at 0x40023000,
loaded as `movw rX, #12288` and `movt rX, #16386`), with the long symbol names of Rust cut out.

Usage: python3 w2-crc-shown.py <disassembly> moves [count]   the count-th sequence (1 = the first)
       python3 w2-crc-shown.py <disassembly> gaps             the functions of the second experiment
"""

import re
import sys

text = open(sys.argv[1], errors="replace").read().splitlines()
clean = lambda line: re.sub(r"<[^>]*>", "", line, count=1) if ">:" not in line else line
mode = sys.argv[2] if len(sys.argv) > 2 else "moves"

if mode == "moves":
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    hits = [i for i, line in enumerate(text) if re.search(r"movw\tr\d+, #12288", line)]
    i = hits[n - 1]
    for line in text[i:i + 44]:
        print(clean(line.rstrip()))
elif mode == "gaps":
    fn = None
    cr = None
    rows = {}
    for line in text:
        m = re.match(r"^([0-9a-f]+) <.*gaps\d+(one|two)_(\d+)>:$", line)
        if m:
            fn = (m.group(2), int(m.group(3)), int(m.group(1), 16))
            cr = None
            continue
        if line[:1] not in " \t":
            fn = None
        if fn is None:
            continue
        if "str.w\tip, [r9, #8]" in line and cr is None:
            cr = int(line.split(":")[0], 16)
        elif "\tstr.w\tr1, [r9]" in line and cr is not None:
            dr = int(line.split(":")[0], 16)
            kind, k, start = fn
            # 16-bit instructions between the two writes: each `nop` is two bytes, so k + 1
            rows[(kind, k)] = (start, cr, dr)
            fn = None
    print("function  first word at  reset write at (mod 4)  the word write at (mod 4)")
    for (kind, k) in sorted(rows):
        start, cr, dr = rows[(kind, k)]
        print(f"{kind}_{k:<2}   {start:#010x}    {cr:#010x} ({cr % 4})        {dr:#010x} ({dr % 4})")
else:
    sys.exit(__doc__)
