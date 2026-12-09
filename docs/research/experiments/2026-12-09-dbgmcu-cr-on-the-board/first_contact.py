#!/usr/bin/env python3
"""Read-only probes of the first contact with a board that sleeps with its clocks off
(`DBGMCU_CR` at `0x0`): a command is run on the bench host, and the board is asked `!status`
before and after it. Nothing is written to the flash. The command may halt the core, reset the
board or set the low-power bits of `DBGMCU_CR`: that is what is being measured.

  first_contact.py <identity> <out dir> <name> <command for the bench host>
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import hw_worker  # noqa: E402
from console import SerialPort, event_of  # noqa: E402

IDENTITY, OUT, NAME, COMMAND = sys.argv[1], Path(sys.argv[2]), sys.argv[3], sys.argv[4]
OUT.mkdir(parents=True, exist_ok=True)


def log(text: str) -> None:
    print(text, flush=True)
    with open(OUT / "probe.log", "a") as handle:
        handle.write(text + "\n")


def status() -> dict:
    port = SerialPort(hw_worker.console_url(), 115200)
    try:
        port.send("!status")
        end = time.monotonic() + 8
        while time.monotonic() < end:
            got = port.readline()
            event = event_of(got) if got else None
            if event and event.get("event") == "status":
                return {key: event.get(key) for key in ("screen", "seq", "uptime_ms", "rx_errors", "tx_errors")}
    finally:
        port.close()
    return {}


result = {"name": NAME, "command": COMMAND}
log(f"=== {NAME}")
hw_worker.labgrid("acquire", identity=IDENTITY)
try:
    result["before"] = status()
    log(f"- before: {result['before'] or 'no answer'}")
    started = time.time()
    out = subprocess.run(
        ["ssh", "-o", "ConnectTimeout=15", hw_worker.BENCH, COMMAND], capture_output=True, text=True, timeout=240
    )
    result.update(rc=out.returncode, seconds=round(time.time() - started, 1), said=out.stdout.strip().splitlines())
    log(f"- the bench host: rc={out.returncode} in {result['seconds']} s")
    for line in out.stdout.strip().splitlines():
        log(f"    {line.strip()[:200]}")
    if out.stderr.strip():
        log(f"    stderr: {out.stderr.strip()[:300]}")
    time.sleep(3)
    result["after"] = status()
    log(f"- after: {result['after'] or 'no answer'}")
finally:
    hw_worker.labgrid("release", identity=IDENTITY)
    log(f"- seat released {time.strftime('%H:%M:%SZ', time.gmtime())}")
    (OUT / f"{NAME}.json").write_text(json.dumps(result, indent=2) + "\n")
