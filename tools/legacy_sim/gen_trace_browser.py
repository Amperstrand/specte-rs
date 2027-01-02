#!/usr/bin/env python3
"""Generate the browser build's trace console from tools/legacy_sim/trace_sim.py.

The sibling of gen_trace_board.py: the snapshot, registry and dispatch logic of
trace_sim.py is copied VERBATIM (the same two extractions), so the browser build emits
what the unix simulator and the board emit; only the transport differs (two files under
/bridge that the worker of the web simulator polls, instead of a TCP socket) and the base
class (SpecterGUI, which is what main.py instantiates where platform.simulator is false:
sys.platform is "webassembly" there). Three substitutions are made in the copied text, each
asserted to match:
  1. os.getenv("SPECTER_TRACE_DEBUG")  ->  TRACE_DEBUG   (the flag is a constant here)
  2. the "quit" branch: print + sys.exit(1) -> a refusal (the browser build has no reset)
  3. the bad-command acknowledgement, with the line said (as on the board)

The identity command is answered as trace_sim.py answers it (after the methods it copies):
what the application says of itself, and "bridge": "browser". A wipe (`!wipe`, and the
reboot a wipe through the UI ends in: platform.reboot -> pyb.hard_reset) is not the
browser build's to do: the runtime has no hard_reset, and the refusal says so.

Usage:
  gen_trace_browser.py --out <web-simulator checkout>/web/browser/runtime
Writes browser_trace.py and trace-boot.py there. The worker of the web simulator selects
trace-boot.py as the entry of MicroPython when its start message says `trace`; the harness
reaches it through web/tools/trace-bridge.mjs of the web simulator (the `browser` target,
python/specter_harness/browser.py).
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
from gen_trace_board import TRACE_SIM, extract_core, extract_methods, substitute, substitute_once  # noqa: E402

HEADER = '''"""GENERATED from the Specter DIY harness's trace launcher (tools/legacy_sim/trace_sim.py,
sha256 @DIGEST@) by gen_trace_browser.py: the trace console of the web simulator's browser
build. The instrumentation, the registries, the snapshot and the dispatch are the unix
simulator's, copied verbatim; only the transport differs (two files under /bridge that the
worker polls) and the base class (SpecterGUI: what main.py instantiates where
platform.simulator is false). The protocol is the harness's: the JSON lines of the
simulator's GUI channel. Not generated: the imports, the /bridge transport (the class
header up to _emit), the identity answer and run(). Regenerate, never edit by hand.
"""

import asyncio
import gc
import json
import os
import sys
import time

import lvgl as lv

import gui.specter
from gui.core import update as _gui_update
from gui.specter import SpecterGUI

TRACE_DEBUG = False
'''

TRANSPORT = r'''
# /bridge transport (the web simulator's worker polls the files): generated file's own code
# ---------------------------------------------------------------------------- #
TRACE_IN = "/bridge/trace-in.bin"    # what the worker writes: the lines the harness sent
TRACE_OUT = "/bridge/trace-out.bin"  # what the worker reads and posts: the lines the device says
NETWORK = "regtest"


def _read_in():
    """The bytes the worker wrote since the last look; b"" when there are none."""
    try:
        with open(TRACE_IN, "rb") as stream:
            data = stream.read()
    except OSError:
        return b""
    try:
        os.remove(TRACE_IN)
    except OSError:
        pass
    return data


def _append(path, data):
    with open(path, "ab") as stream:
        stream.write(data)


def _fatal(where, e):
    import io
    import sys
    tb = io.StringIO()
    sys.print_exception(e, tb)
    try:
        _append(TRACE_OUT, (json.dumps({"event": "error", "where": where, "error": str(e),
                                        "trace": tb.getvalue()}) + "\n").encode())
    except Exception:
        pass


class TraceGUI(SpecterGUI):
    """The simulator's TraceGUI on the worker's bridge: same protocol, same commands."""

    def __init__(self, *args, **kwargs):
        self.seq = 0
        super().__init__(*args, **kwargs)

    def _write(self, obj):
        try:
            _append(TRACE_OUT, (json.dumps(obj) + "\n").encode())
        except Exception:
            pass

    async def bridge_loop(self):
        res = b""
        while True:
            await asyncio.sleep_ms(30)
            try:
                chunk = _read_in()
                if not chunk:
                    continue
                res += chunk
                if len(res) > 16384:
                    res = b""
                    continue
                while b"\n" in res:
                    line, res = res.split(b"\n", 1)
                    line = line.strip(b"\x00 \t\r\n")
                    if not line:
                        continue
                    if line.startswith(b"!"):
                        await self._spike(line)
                    else:
                        await self._handle(line)
            except Exception as e:
                self._write({"event": "error", "where": "bridge_loop", "error": str(e)})
                res = b""

    async def _spike(self, line):
        # spike-only control lines, not part of the harness protocol
        if line == b"!status":
            import platform
            self._write({"event": "status", "seq": self.seq,
                         "screen": type(self.scr).__name__ if self.scr else None,
                         "gc_mem_free": gc.mem_free(), "waiting": self.waiting,
                         "sd": platform.sdcard.is_present})
        elif line == b"!wipe":
            self._write({"event": "ack", "cmd": "wipe", "ok": False,
                         "error": "the browser build has no wipe: its runtime has no hard_reset"})

    def start(self, *args, **kwargs):
        super().start(*args, **kwargs)
        asyncio.create_task(self.bridge_loop())

    async def update_loop(self, dt):
        # LVGL callbacks raise through display.update(); without this the task
        # would die silently and the GUI would freeze with no trace
        while True:
            try:
                _gui_update(dt)
            except BaseException as e:
                _fatal("update_loop", e)
                return
            await asyncio.sleep_ms(dt)
'''

TAIL = '''

# main.py binds `from gui.specter import SpecterGUI` when it is imported: the
# class is swapped here, before run() imports main.
gui.specter.SpecterGUI = TraceGUI

_trace_dispatch = TraceGUI._dispatch


async def _dispatch_with_identity(self, name, cmd):
    """The identity of the application, as trace_sim.py answers it, then the trace's dispatch."""
    if name == "identity":
        self._write(_code_identity())
        return None
    return await _trace_dispatch(self, name, cmd)


def _code_identity():
    """Where the application was loaded from and which commit git_info names (unknown without
    it), said as the unix simulator says it, with the bridge named."""
    import specter
    try:
        import git_info
        commit = getattr(git_info, "COMMIT", None) or "unknown"
    except ImportError:
        commit = "unknown"
    try:
        import platform
        sd = "present" if platform.sdcard.is_present else "absent"
    except Exception:
        sd = "unknown"
    return {"event": "identity", "code": "frozen" if not specter.__file__.startswith("/") else "source",
            "specter": specter.__file__, "commit": commit, "boot": {}, "sd": sd,
            "bridge": "browser-trace"}


TraceGUI._dispatch = _dispatch_with_identity


def run():
    """Start the unmodified application with the trace GUI (called from trace-boot.py)."""
    _append(TRACE_OUT, b"[trace] console up\\n")
    try:
        import main
        print("SPECTER_MAIN_IMPORTED")
        main.main(network=NETWORK)
    except BaseException as e:
        _fatal("main", e)
    while True:
        time.sleep(1)
'''

# What boot.py does before the inspector: the same path, recursion limit, folders and
# leaf-first imports (the firmware has deep import chains), then the trace console.
BOOT = '''"""Browser entry point of the trace build (SPECTER-WEB-20 W2): what boot.py does, with the
trace console in place of the inspector. Specter itself is frozen unchanged into the wasm VM;
the worker of the web simulator selects this file when its start message says `trace`
(web/tools/trace-bridge.mjs). The harness's lines and the device's travel through two files
under /bridge that the worker polls; the protocol is the unix simulator's. GENERATED by
the harness's tools/legacy_sim/gen_trace_browser.py: regenerate, never edit by hand.
"""
print("SPECTER_BROWSER_TRACE_BOOT")
import sys
import os
sys.path.insert(0, "/browser")
sys.path.append("")  # MicroPython's frozen modules are resolved through this entry.
try:
    sys.setrecursionlimit(256)
except AttributeError:
    pass
for _path in ("/state", "/bridge"):
    try:
        os.mkdir(_path)
    except OSError:
        pass
# The current firmware has deep import chains. Its Unix simulator uses this
# same leaf-first import ordering to stay within MicroPython's import limit.
import hashlib
import microur.util.xoshiro256
import microur.util.random_sampler
import microur.util.fountain
import microur.util.ur
import microur.util.bytewords
import microur.encoder
import microur.decoder
print("SPECTER_IMPORTS_DONE")
import browser_sd
browser_sd.install()
import browser_trace
browser_trace.run()
'''


def generate() -> tuple[str, dict]:
    src = TRACE_SIM.read_text(encoding="utf-8")
    lines = src.splitlines()
    core = extract_core(lines)
    methods = extract_methods(lines)
    n_debug = "\n".join(core + methods).count('os.getenv("SPECTER_TRACE_DEBUG")')
    core = substitute(core, 'os.getenv("SPECTER_TRACE_DEBUG")', "TRACE_DEBUG", 1)
    methods = substitute(methods, 'os.getenv("SPECTER_TRACE_DEBUG")', "TRACE_DEBUG", 1)
    quit_old = '            print("QUIT!")\n            sys.exit(1)'
    methods = substitute_once(methods, quit_old,
                              '            self._write({"event": "ack", "cmd": "quit", "ok": False, '
                              '"error": "the browser build has no reset: the session goes on"})')
    methods = substitute_once(
        methods,
        'self._write({"event": "ack", "ok": False, "error": "bad command: %s" % e})',
        'self._write({"event": "ack", "ok": False, "error": "bad command: %s" % e, "line": str(line)[:80]})',
    )
    commit = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True,
                            cwd=str(TRACE_SIM.parent)).stdout.strip() or "unknown"
    assert HEADER.count("@DIGEST@") == 1  # the public fork names the source by digest, never by a private commit
    out = [HEADER.replace("@DIGEST@", hashlib.sha256(src.encode()).hexdigest()[:16])]
    out += ["# --- GENERATED FROM trace_sim.py (instrumentation, registries, snapshot, helpers) --- #\n"]
    out += core
    out += ["\n"]
    out += [TRANSPORT]
    out += ["# --- GENERATED FROM trace_sim.py (TraceGUI: _emit, load/open/close, _handle, _dispatch) --- #\n"]
    out += methods
    out += [TAIL]
    text = "\n".join(out)
    if not text.endswith("\n"):
        text += "\n"
    assert "main.main(network=NETWORK)" in text and "\nmain.main(" not in text, "app started at module level"
    compile(text, "browser_trace.py", "exec")
    compile(BOOT, "trace-boot.py", "exec")
    facts = {"commit": commit, "core": len(core), "methods": len(methods), "debug": n_debug,
             "lines": len(text.splitlines())}
    return text, facts


def main() -> None:
    ap = argparse.ArgumentParser(description="generate the browser build's trace console from trace_sim.py")
    ap.add_argument("--out", type=pathlib.Path, required=True,
                    help="the runtime directory of a web simulator checkout (web/browser/runtime)")
    args = ap.parse_args()
    text, facts = generate()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "browser_trace.py").write_text(text, encoding="utf-8")
    (args.out / "trace-boot.py").write_text(BOOT, encoding="utf-8")
    print(f"trace_sim.py {facts['commit']}: core {facts['core']} lines, methods {facts['methods']} lines, "
          f"{facts['debug']} debug-flag substitutions, 1 quit substitution")
    print(f"wrote {args.out / 'browser_trace.py'} ({facts['lines']} lines) and {args.out / 'trace-boot.py'}")


if __name__ == "__main__":
    main()
