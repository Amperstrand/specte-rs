#!/usr/bin/env python3
"""Decode every .mpy under a frozen_mpy directory and report whether each one decodes to exactly its end.

usage: decode_all.py <frozen_mpy dir> [<frozen_mpy dir> ...]
"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("mpydis", str(Path(__file__).with_name("mpydis.py")))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

for root in sys.argv[1:]:
    ok, bad = 0, []
    for p in sorted(Path(root).rglob("*.mpy")):
        try:
            out, end, size = m.decode(str(p))
            if end != size:
                raise ValueError("record ends at %d of %d" % (end, size))
            ok += 1
        except Exception as e:
            bad.append((p.relative_to(root), repr(e)))
    print("%s: %d ok, %d failed, %d total" % (root, ok, len(bad), ok + len(bad)))
    for rel, e in bad:
        print("   %s: %s" % (rel, e))
