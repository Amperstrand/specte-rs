#!/usr/bin/env python3
"""Read-only probe, second part: is the board's sleep what st-flash cannot get through? With
`DBGMCU_CR` at `0x0` the clocks go off when the core sleeps (DBG_SLEEP = 0), and what the debug
port reaches of the core it reaches only while the core is awake. Here the board is kept busy
by a dump of its panel (`!fb`, about half a minute of sending) while st-flash reads the whole
flash. Nothing is written to the board: the flash is read to a file of the bench host's /tmp
and the file is removed; the panel's dump is drained to its end so that no byte is left for the
next console. The seat is taken for the probe and given back on every exit path.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, "/root/src/worktrees/specte-rs-mission-hw/rust/board/tools")
import fb  # noqa: E402
import hw_worker  # noqa: E402
from console import SerialPort, event_of  # noqa: E402

IDENTITY = sys.argv[1]
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)


def log(text: str) -> None:
    print(text, flush=True)
    with open(OUT / "probe2.log", "a") as handle:
        handle.write(text + "\n")


def stflash_read(tag: str) -> dict:
    name = f"/tmp/halt-probe-{tag}.bin"
    command = f"sudo -n st-flash --serial {hw_worker.STLINK} read {name} {hw_worker.FLASH} {hw_worker.FLASH_BYTES} 2>&1"
    started = time.time()
    out = subprocess.run(
        ["ssh", "-o", "ConnectTimeout=15", hw_worker.BENCH, command], capture_output=True, text=True, timeout=180
    )
    size = hw_worker.on_bench(f"sudo -n stat -c %s {name} 2>/dev/null").stdout.strip()
    said = hw_worker.on_bench(f"sudo -n sha256sum {name} 2>/dev/null").stdout.split()
    hw_worker.on_bench(f"sudo -n rm -f {name}")
    result = {
        "tag": tag,
        "rc": out.returncode,
        "seconds": round(time.time() - started, 1),
        "bytes": size,
        "sha256": said[0] if said else None,
        "said": [line.strip() for line in out.stdout.strip().splitlines() if not line.startswith("20")],
    }
    lines = " | ".join(result["said"][-3:])
    log(f"- st-flash read [{tag}]: rc={result['rc']} in {result['seconds']} s, file {size or 'not made'} bytes: {lines}")
    return result


def main() -> int:
    result = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    log(f"- seat {hw_worker.PLACE} taken as {IDENTITY}")
    hw_worker.labgrid("acquire", identity=IDENTITY)
    dump = {}
    try:
        url = hw_worker.console_url()
        port = SerialPort(url, 115200)
        port.send("!status")
        end = time.monotonic() + 6
        while time.monotonic() < end:
            got = port.readline()
            event = event_of(got) if got else None
            if event and event.get("event") == "status":
                result["status_before"] = event
                break
        log(f"- the board answered !status: {'yes' if result.get('status_before') else 'no'}")

        def the_dump() -> None:
            started = time.time()
            try:
                header, parts, ack = fb.framebuffer(port)
                dump.update(ok=True, seconds=round(time.time() - started, 1), parts=len(parts), ack=ack)
            except Exception as error:  # noqa: BLE001
                dump.update(ok=False, seconds=round(time.time() - started, 1), error=str(error)[:200])

        thread = threading.Thread(target=the_dump)
        thread.start()
        time.sleep(3)
        result["st_flash_while_sending"] = stflash_read("sending")
        thread.join(120)
        result["dump"] = dump
        log(f"- the panel's dump: {'to its end' if dump.get('ok') else 'not to its end'} in {dump.get('seconds')} s")
        if not thread.is_alive():
            result["st_flash_idle_after"] = stflash_read("idle-after")
        port.close()
    finally:
        hw_worker.labgrid("release", identity=IDENTITY)
        log(f"- seat released {time.strftime('%H:%M:%SZ', time.gmtime())}")
        result["ended"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        (OUT / "probe2.json").write_text(json.dumps(result, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
