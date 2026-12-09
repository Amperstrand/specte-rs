#!/usr/bin/env python3
"""Read-only probe of the halt problem: why `st-flash read` said "Failed to halt the core" on a
board that is up, with DBGMCU_CR at its reset value. The seat is taken for the probe and given
back on every exit path. Nothing is written to the board: the flash is only read, the debugger
only halted the core to read two registers and detached.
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

IDENTITY = sys.argv[1]
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)


def log(text: str) -> None:
    print(text, flush=True)
    with open(OUT / "probe.log", "a") as handle:
        handle.write(text + "\n")


def stflash_read(tag: str) -> dict:
    """The whole flash read by st-flash to a file of the bench host's /tmp, and the file removed."""
    name = f"/tmp/halt-probe-{tag}.bin"
    command = f"sudo -n st-flash --serial {hw_worker.STLINK} read {name} {hw_worker.FLASH} {hw_worker.FLASH_BYTES} 2>&1"
    started = time.time()
    out = subprocess.run(
        ["ssh", "-o", "ConnectTimeout=15", hw_worker.BENCH, command], capture_output=True, text=True, timeout=180
    )
    size = hw_worker.on_bench(f"sudo -n stat -c %s {name} 2>/dev/null").stdout.strip()
    hw_worker.on_bench(f"sudo -n rm -f {name}")
    result = {
        "tag": tag,
        "rc": out.returncode,
        "seconds": round(time.time() - started, 1),
        "bytes": size,
        "said": [line.strip() for line in out.stdout.strip().splitlines() if not line.startswith("20")],
    }
    said = " | ".join(result["said"][-3:])
    log(f"- st-flash read [{tag}]: rc={result['rc']} in {result['seconds']} s, file {size or 'not made'} bytes: {said}")
    return result


def status() -> dict:
    """What the board answers to `!status`, as it answers it (within a few seconds), or {}."""
    port = SerialPort(hw_worker.console_url(), 115200)
    try:
        port.send("!status")
        end = time.monotonic() + 6
        while time.monotonic() < end:
            got = port.readline()
            event = event_of(got) if got else None
            if event and event.get("event") == "status":
                return event
    finally:
        port.close()
    return {}


def main() -> int:
    result = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    log(f"- seat {hw_worker.PLACE} taken as {IDENTITY}")
    hw_worker.labgrid("acquire", identity=IDENTITY)
    try:
        before = status()
        result["status_before"] = before
        log(f"- the board: {before or 'did not answer !status'}")
        result["st_flash_idle"] = [stflash_read(f"idle-{i}") for i in (1, 2, 3)]
        found, said = hw_worker.with_debugger(f" -ex 'p/x *(unsigned int*){hw_worker.DBGMCU_CR}'")
        result["gdb"] = {"found": found, "said": said.strip().splitlines()[-6:]}
        log(f"- the debugger (st-util and gdb-multiarch) read DEMCR, the program counter, DBGMCU_CR: {found}")
        for line in result["gdb"]["said"]:
            log(f"    {line.strip()}")
        result["st_flash_after_gdb"] = stflash_read("after-gdb")
        after = status()
        result["status_after"] = after
        log(f"- the board after: {after or 'did not answer !status'}")
    finally:
        hw_worker.labgrid("release", identity=IDENTITY)
        log(f"- seat released {time.strftime('%H:%M:%SZ', time.gmtime())}")
        result["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (OUT / "probe.json").write_text(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
