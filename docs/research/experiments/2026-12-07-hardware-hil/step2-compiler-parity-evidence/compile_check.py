#!/usr/bin/env python3
"""What `python3 -m compileall ../src ../test` does in the project's CI, without writing bytecode:
every file compiled in memory. Exit status 1 when one fails.

usage: compile_check.py <root>...
"""

from __future__ import annotations

import sys
from pathlib import Path

failed = 0
for root in sys.argv[1:]:
    files = sorted(p for part in ("src", "test") for p in (Path(root) / part).rglob("*.py"))
    for p in files:
        try:
            compile(p.read_text(), str(p), "exec")
        except SyntaxError as e:
            failed += 1
            print(f"{p}: {e}")
    print(f"{root}: {len(files)} files under src and test, {failed} failed")
sys.exit(1 if failed else 0)
