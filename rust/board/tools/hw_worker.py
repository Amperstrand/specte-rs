#!/usr/bin/env python3
"""Take the board's seat, put an image on the board if it is not there, and drive it.

One command from an image file to the evidence of what the board did with it, and the seat
given back on every exit path:

1. The place is acquired under a signed name (`--as`), and the console is found in the
   place's resources: the ST-LINK's virtual COM port as the exporter serves it.
2. The console is opened first (the boot report comes once), then the board is asked what it
   runs (`!identity`). A board that runs the image is reset over the console and read as it
   boots. Any other board is read whole first (the 2 MiB of the flash to a dated file under
   `/opt/bench/backups/` on the bench host), then flashed: once more if the first boot does
   not come, and no more. Two boots that do not come in a row leave the board alone, with
   what it ran before written back if that can be done, and the run says so.
3. The journeys of `journey.py` are driven on the console that is open, and what they saw
   is written to `--out`.
4. `--then` runs a command once the console is closed, with `{console}` standing for the
   console's URL (a run of the story suites, say).
5. The place is released.

    python3 rust/board/tools/hw_worker.py --image specte-board.bin --out evidence \\
        --as 'specte-rs#mission~est=1h~wallet-on-board'

Needs pyserial, and what `journey.py` needs. `labgrid-client` and `ssh` reach the coordinator
and the bench host from wherever this runs.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import journey  # noqa: E402
from console import SerialPort, wait_for_boot  # noqa: E402
from firmware import image_identity  # noqa: E402

PLACE = "f469-specter-film"
COORDINATOR = os.environ.get("LG_COORDINATOR", "127.0.0.1:20408")
BENCH = "ai-legion-small"  # the host the ST-LINK is on
STLINK = "066FFF505567494867224125"
FLASH = "0x08000000"
FLASH_BYTES = "0x200000"
BACKUPS = "/opt/bench/backups"


def say(text: str) -> None:
    print(text, flush=True)


def labgrid(*args: str, identity: str) -> str:
    out = subprocess.run(
        ["labgrid-client", "-x", COORDINATOR, "-p", PLACE, *args],
        capture_output=True,
        text=True,
        env={**os.environ, "LG_USERNAME": identity},
    )
    if out.returncode:
        raise RuntimeError(f"labgrid-client {' '.join(args)} failed: {out.stderr.strip() or out.stdout.strip()}")
    return out.stdout


def console_url() -> str:
    """The console of the place, as its NetworkSerialPort says it (the port is given on acquire)."""
    shown = labgrid("show", identity="anonymous")
    found = re.search(r"NetworkSerialPort[^{]*\{.*?'port': (\d+)", shown, re.S)
    if not found:
        raise RuntimeError(f"no NetworkSerialPort with a port in the place:\n{shown}")
    return f"rfc2217://{BENCH}:{found.group(1)}"


def on_bench(command: str) -> subprocess.CompletedProcess:
    return subprocess.run(["ssh", "-o", "ConnectTimeout=15", BENCH, command], capture_output=True, text=True)


def backup_flash(stamp: str) -> dict:
    """What the board runs now, read whole before anything is changed; the file stays on the
    bench host, next to the other backups (the directory is root's there, as they are)."""
    name = f"{BACKUPS}/specte-before-{stamp}.bin"
    out = on_bench(f"sudo -n st-flash --serial {STLINK} read {name} {FLASH} {FLASH_BYTES} 2>&1 | tail -3")
    # the file is root's, as the others there are: it is read as root too
    said = on_bench(f"sudo -n sha256sum {name} 2>/dev/null").stdout.split()
    size = on_bench(f"sudo -n stat -c %s {name} 2>/dev/null").stdout.strip()
    if not said or size != str(int(FLASH_BYTES, 16)):
        raise RuntimeError(f"the flash could not be read whole: {out.stdout.strip()}")
    return {"file": f"{BENCH}:{name}", "bytes": int(size), "sha256": said[0]}


def write_flash(path_on_bench: str) -> bool:
    """The file written to the flash at its first byte. The write ends with a reset, and the
    board boots. False when the write failed (its last words are said)."""
    out = on_bench(f"st-flash --connect-under-reset --serial {STLINK} write {path_on_bench} {FLASH} 2>&1")
    said = out.stdout.strip().splitlines()
    if out.returncode or not any("Flash written and verified" in line for line in said):
        say(f"- st-flash did not write: {' | '.join(said[-3:])}")
        return False
    return True


def flash(image: Path) -> bool:
    """The image on the board: copied to the bench host, its SHA-256 checked there, written to
    the flash."""
    there = f"/tmp/specte-{image.stem}-{int(time.time())}.bin"
    subprocess.run(["scp", "-q", str(image), f"{BENCH}:{there}"], check=True)
    got = on_bench(f"sha256sum {there}").stdout.split()[0]
    if got != image_identity(image)["sha256"]:
        raise RuntimeError("the image on the bench host is not the image here")
    try:
        return write_flash(there)
    finally:
        on_bench(f"rm -f {there}")


def asks_identity(device: journey.Device, seconds: float = 3.0) -> dict | None:
    """What a board that is up says of itself, or None when nothing answered in time."""
    try:
        return device.control("!identity")
    except journey.JourneyError:
        return None


def bring_up(args, expected: dict, port, device: journey.Device, report: dict) -> None:
    """The board on the image, its boot report read: reset over the console when it runs the
    image already, flashed otherwise."""
    running = asks_identity(device)
    crc = (running or {}).get("image", {}).get("crc32")
    if crc == expected["crc32"]:
        say(f"- the board runs the image ({crc}), and is reset over the console")
        report["before"] = {"identity": running}
        port.send("!reset")
    else:
        say(f"- the board runs something else: {running or 'nothing answered'}")
        if args.no_flash:
            raise RuntimeError("the board does not run the image, and --no-flash is given")
        report["before"] = backup_flash(time.strftime("%Y%m%d-%H%M%S", time.gmtime()))
        report["before"]["identity"] = running
        say(f"- the flash read whole to {report['before']['file']} ({report['before']['sha256'][:12]})")
        for attempt in (1, 2):
            written = flash(args.image)
            if written and wait_for_boot(port, 180.0):
                report["boots"] = attempt
                say(f"- booted on the {attempt}. boot")
                return
            say(f"- the {attempt}. boot did not come")
        back = report["before"]["file"].split(":", 1)[1]
        said = "written back" if write_flash(back) else "NOT written back"
        raise RuntimeError(f"two boots did not come: the board is left alone, what it ran before is {said} ({back})")
    if not wait_for_boot(port, 180.0):
        raise RuntimeError("the board did not come up in 180 s after the reset")


def main() -> int:
    parser = argparse.ArgumentParser(description="Take the board's seat, put an image on the board, and drive it.")
    parser.add_argument("--image", type=Path, required=True, help="the image the board is to run")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as", dest="identity", required=True, help="the signed name of the hold")
    parser.add_argument("--no-core", action="store_true", help="no signature is judged by Bitcoin Core")
    parser.add_argument("--no-flash", action="store_true", help="leave the board alone if it does not run the image")
    parser.add_argument("--no-journey", action="store_true", help="no journey: the board is brought up, and --then runs")
    parser.add_argument("--then", help="a command to run once the console is closed; {console} is its URL")
    parser.add_argument("--bitcoind", default="bitcoind")
    args = parser.parse_args()
    identity = args.identity
    del args.identity

    expected = image_identity(args.image)
    args.out.mkdir(parents=True, exist_ok=True)
    report = {"image": expected, "began": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    labgrid("acquire", identity=identity)
    say(f"- seat {PLACE} taken as {identity}")
    code = 1
    try:
        report["console"] = console_url()
        say(f"- console {report['console']}")
        port = SerialPort(report["console"], 115200)
        device = journey.Device(port, args.out)
        try:
            bring_up(args, expected, port, device, report)
        finally:
            device.log.close()
        # what the journey runner reads of its own command line
        args.port, args.booted, args.loopback, args.real = report["console"], False, False, False
        if args.no_journey:
            port.close()
        else:
            report["journey"] = journey.run(args, port)
            code = 0 if report["journey"]["ok"] else 1
        if args.then:
            command = shlex.split(args.then.replace("{console}", report["console"]))
            code = subprocess.run(command).returncode
    except (RuntimeError, OSError, subprocess.SubprocessError, journey.JourneyError) as error:
        say(f"!! {type(error).__name__}: {error}")
        report["error"] = f"{type(error).__name__}: {error}"
    finally:
        try:
            (args.out / "board.json").write_text(json.dumps(report, indent=2) + "\n")
        finally:
            labgrid("release", identity=identity)
            say(f"- seat {PLACE} released")
    return code


if __name__ == "__main__":
    sys.exit(main())
