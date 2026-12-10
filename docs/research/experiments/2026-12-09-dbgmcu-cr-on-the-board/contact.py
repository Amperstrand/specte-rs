#!/usr/bin/env python3
"""The worker's first contact with a board at `0x0`, tried with the worker's own functions.

  contact.py <identity> <out dir>

In order, with the seat taken once and given back on every exit path:
1. `read_demcr_and_restore_dbgmcu_cr`: the register put back to `0x0` (the state the two runs
   of this evening found).
2. `reach_the_board`: OpenOCD under reset, the worker's first contact before `st-flash` reads.
3. `read_demcr` and a reading of `DBGMCU_CR`, by the gdb server as the worker uses it after a
   write.
4. The register put back to `0x0` again: so the board is left as it was found, for the run.
Nothing is written to the flash.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import hw_worker  # noqa: E402
from console import SerialPort, event_of  # noqa: E402

IDENTITY, OUT = sys.argv[1], Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
result = {"began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def status() -> dict:
    port = SerialPort(hw_worker.console_url(), 115200)
    try:
        port.send("!status")
        end = time.monotonic() + 10
        while time.monotonic() < end:
            got = port.readline()
            event = event_of(got) if got else None
            if event and event.get("event") == "status":
                return {key: event.get(key) for key in ("screen", "seq", "uptime_ms", "rx_errors", "tx_errors")}
    finally:
        port.close()
    return {}


hw_worker.labgrid("acquire", identity=IDENTITY)
try:
    result["status"] = status()
    hw_worker.say(f"- the board: {result['status'] or 'did not answer !status'}")
    result["put_back_1"] = hw_worker.read_demcr_and_restore_dbgmcu_cr()[1]
    result["reached"] = hw_worker.reach_the_board()
    time.sleep(4)
    result["demcr_after"] = hw_worker.read_demcr()
    result["dbgmcu_after"], said = hw_worker.with_debugger(f" -ex 'p/x *(unsigned int*){hw_worker.DBGMCU_CR}'")
    hw_worker.say(f"- the debugger read DEMCR, the program counter, DBGMCU_CR: {result['dbgmcu_after']}")
    result["status_after_reach"] = status()
    hw_worker.say(f"- the board after the reach: {result['status_after_reach'] or 'did not answer !status'}")
    result["put_back_2"] = hw_worker.read_demcr_and_restore_dbgmcu_cr()[1]
    result["status_end"] = status()
    hw_worker.say(f"- the board at the end: {result['status_end'] or 'did not answer !status'}")
finally:
    hw_worker.labgrid("release", identity=IDENTITY)
    result["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    hw_worker.say(f"- seat released {time.strftime('%H:%M:%SZ', time.gmtime())}")
    (OUT / "contact.json").write_text(json.dumps(result, indent=2) + "\n")
