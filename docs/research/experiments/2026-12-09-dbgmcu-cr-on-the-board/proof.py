#!/usr/bin/env python3
"""#86 on the board, the smallest proof: the batch of the debugger that the worker runs after a
write of OpenOCD (`read_demcr_and_restore_dbgmcu_cr`), taken from the worker as it is on `main`,
on the board as it is. The seat is taken before and given back after.

    proof.py '<signed name of the hold>'

The board is asked `!identity` and `!status` before the batch and after it. Nothing is written
to the flash, and the board is not reset: the register is read, its reset value is written into
it, and it is read again.
"""

import json
import signal
import sys
import time
from pathlib import Path

# the worker as the checkout has it: four levels up from this file is the root of the checkout
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "rust" / "board" / "tools"))
import hw_worker  # noqa: E402
from console import SerialPort, event_of  # noqa: E402


class OutOfTime(Exception):
    pass


def asks(url: str, wanted: tuple[str, ...]) -> dict:
    """The events the board answers to the lines, as it answers them (each within a few seconds)."""
    port = SerialPort(url, 115200)
    found: dict = {}
    try:
        for line in wanted:
            port.send(line)
            end = time.monotonic() + 5
            while line not in found and time.monotonic() < end:
                got = port.readline()
                event = event_of(got) if got else None
                if event and event.get("event") == line.lstrip("!"):
                    found[line] = event
    finally:
        port.close()
    return found


def picked(event: dict, keys: tuple[str, ...]) -> dict:
    return {key: event[key] for key in keys if key in event}


def main() -> int:
    identity = sys.argv[1]
    began = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    report: dict = {"began": began, "place": hw_worker.PLACE, "identity_of_the_hold": identity}

    def out_of_time(signum, frame):
        raise OutOfTime(f"signal {signum}: the hold lasted too long")

    signal.signal(signal.SIGALRM, out_of_time)
    signal.alarm(150)
    hw_worker.labgrid("acquire", identity=identity)
    print(f"- seat {hw_worker.PLACE} taken as {identity}", flush=True)
    code = 1
    try:
        report["console"] = url = hw_worker.console_url()
        before = asks(url, ("!identity", "!status"))
        report["before"] = {
            line: picked(event, ("image", "screen", "seq", "draws", "rx_errors", "tx_errors", "uptime_ms"))
            for line, event in before.items()
        }
        print(f"- before: {json.dumps(report['before'], separators=(',', ':'))}", flush=True)
        demcr, read = hw_worker.read_demcr_and_restore_dbgmcu_cr()
        report["demcr"], report["dbgmcu_cr"] = demcr, read
        after = asks(url, ("!identity", "!status"))
        report["after"] = {
            line: picked(event, ("image", "screen", "seq", "draws", "rx_errors", "tx_errors", "uptime_ms"))
            for line, event in after.items()
        }
        print(f"- after: {json.dumps(report['after'], separators=(',', ':'))}", flush=True)
        code = 0 if read and read.get("restored") else 1
    except (RuntimeError, OSError, OutOfTime) as error:
        print(f"!! {type(error).__name__}: {error}", flush=True)
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        signal.alarm(0)
        try:
            hw_worker.labgrid("release", identity=identity)
            print(f"- seat {hw_worker.PLACE} released", flush=True)
            report["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        finally:
            print(json.dumps(report, indent=2), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
