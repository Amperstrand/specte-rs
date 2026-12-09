#!/usr/bin/env python3
"""Four deliberate defects in the board-side dump code, and whether tools/legacy_sim/test_fb_dump.py catches each.

Run from the root of the specte-rs checkout with the project's virtual environment:
.venv/bin/python docs/research/experiments/2026-12-07-hardware-hil/step2-framebuffer-evidence/mutants.py
"""
import os
import sys
import unittest

sys.path.insert(0, "tools/legacy_sim")
sys.argv = ["test_fb_dump.py"]
import test_fb_dump as T  # noqa: E402

MUTANTS = {
    "a: no fallback when the heap is fragmented": ("FB_PARTS = (600, 300, 150, 75)", "FB_PARTS = (600,)"),
    "b: last byte test of a run skipped": ("            while d <= high:", "            while d < high:"),
    "e: halving search moves the wrong end": ("                    low = mid\n                else:\n                    high = mid",
                                              "                    high = mid\n                else:\n                    low = mid"),
    "g: the alpha byte left out of the pixel test":
        ("view[q + 2] == view[o + 2]\n                    and view[q + 3] == view[o + 3]):\n                break\n"
         "            d += 1\n        if d > FB_TEST:",
         "view[q + 2] == view[o + 2]):\n                break\n            d += 1\n        if d > FB_TEST:"),
}

source = T.gen_trace_board.FRAMEBUFFER
for name, (old, new) in MUTANTS.items():
    assert source.count(old) == 1, name
    T.gen_trace_board.FRAMEBUFFER = source.replace(old, new)
    result = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, "w")).run(T.load())
    print(f"mutant {name}: tests run {result.testsRun}, failures {len(result.failures)}, errors {len(result.errors)}")
