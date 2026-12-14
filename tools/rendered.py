#!/usr/bin/env python3
"""Write or check port/rendered.json: what the panel draws of every template of the spec.

The reading is taken by the test `rendered` of specte-render
(rust/board/render/tests/rendered.rs) from the code that draws: the arms of the builder of
the widgets in specte-model and the pixels of specte_render::draw. The tools read the file
(tools/status.py, tools/gen_port_map.py, tools/legacy_map.py, tools/supervisor.py); none keeps
a list of widget types of its own. tools/regen.py runs this link after `spec`.

Usage:
  .venv/bin/python tools/rendered.py --write   the test writes the file
  .venv/bin/python tools/rendered.py --check   the committed file says what the panel draws now

This runs cargo on the host target, as `cargo host-test` does in rust/board. cargo builds where
the gate builds (rust/board/target, or CARGO_TARGET_DIR when the environment sets it). On a
shared build host, wrap the command with `heavy`, as for any call of cargo.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "rust" / "board"
CARGO = ("cargo", "test", "-q", "--target", "x86_64-unknown-linux-gnu", "-p", "specte-render", "--test", "rendered")
WRITE = ("--", "--ignored", "write_the_file")


def command(write: bool) -> list[str]:
    """The command of a mode: the test compares the file with the panel, or the one ignored
    test that writes it."""
    return [*CARGO, *(WRITE if write else [])]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write or check port/rendered.json with the test `rendered` of specte-render.")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fail when port/rendered.json is not what the panel draws now (default)")
    mode.add_argument("--write", action="store_true", help="rewrite port/rendered.json from what the panel draws now")
    args = ap.parse_args(argv)
    try:
        done = subprocess.run(command(args.write), cwd=BOARD)
    except FileNotFoundError:
        print("rendered: cargo is not on the PATH", file=sys.stderr)
        return 2
    if done.returncode != 0:
        print(f"rendered: FAILED ({'the file was not written' if args.write else 'port/rendered.json is not what the panel draws now'})",
              file=sys.stderr)
    return done.returncode


if __name__ == "__main__":
    sys.exit(main())
