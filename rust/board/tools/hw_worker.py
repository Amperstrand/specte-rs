#!/usr/bin/env python3
"""Take the board's seat, put an image on the board if it is not there, and drive it.

One command from an image file to the evidence of what the board did with it, and the seat
given back on every exit path:

1. The place is acquired under a signed name (`--as`), and the console is found in the
   place's resources: the ST-LINK's virtual COM port as the exporter serves it.
2. The console is opened first (the boot report comes once), then the board is asked what it
   runs (`!identity`). A board that does not answer is reset by the debugger first
   (`reset_by_debugger` below) and asked again. A board that runs the image is reset over the
   console and read as it boots. Any other board is read whole first (the 2 MiB of the flash
   to a dated file under `/opt/bench/backups/` on the bench host; the three low-power bits of
   `DBGMCU_CR` are set through the debugger before `st-flash` reads, `keep_the_clocks_on`
   below: it cannot halt a core that sleeps with its clocks off), then flashed. After a
   write that was verified the board is reset by the debugger too: `st-flash` leaves the
   vector catches of DEMCR set and what ran before running at an address of the new image,
   and that board is silent. The image is written a second time only when the board does not
   come up then, and twice is the most; two writes that do not bring it up leave the board
   alone, with what it ran before written back if that can be done, and the run says so.
   Every boot report is held against the image: a report of the image that was on the board
    before the write does not count. Last, the board is reset over the console once more and
    must come up on its own: so it is left.
    The write is made by `st-flash`, or by OpenOCD (`--writer openocd`: `program <file>
    0x08000000 verify reset exit`), which verifies what it wrote and resets the board itself.
    Once the board is up after it, the debugger reads DEMCR (saying what it reads, and writing
    nothing there) and puts `DBGMCU_CR` back to its reset value: the target's configuration
    sets its three low-power bits at every connect. A write that OpenOCD does not make is made
    by `st-flash` in its place.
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
BOOT_AFTER_WRITE = 20.0  # a board that boots says so within seconds of the write
BOOT_ON_OWN_RESET = 60.0
DEMCR = "0xE000EDFC"  # the debug exception and monitor control register
VECTOR_CATCHES = "0xf31"  # its bits 0, 4, 5 and 8 to 11: while they are set, a reset or a fault halts the core
AIRCR = "0xE000ED0C"  # the application interrupt and reset control register
SYSRESETREQ = "0x05fa0004"  # its key and the request of a system reset
DBGMCU_CR = "0xE0042004"  # the debug MCU configuration register: its low three bits keep the clocks on in low power
DBGMCU_CR_RESET = "0x0"  # its reset value: what a power cycle leaves, and what a device runs with
DBGMCU_CR_LOW_POWER = "0x7"  # its three low bits (DBG_SLEEP, DBG_STOP, DBG_STANDBY): the clocks stay on in sleep
GDB_PORT = 42424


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
    bench host, next to the other backups (the directory is root's there, as they are). The
    three low-power bits of `DBGMCU_CR` are set first (`keep_the_clocks_on`): `st-flash` does
    not reach a core that sleeps with its clocks off."""
    keep_the_clocks_on()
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


def write_with_openocd(path_on_bench: str) -> bool:
    """The file written to the flash, verified, and the board reset by OpenOCD at the end of
    it (`program <file> 0x08000000 verify reset exit`), with nothing of the debugger's left
    set as far as this window has measured. False when OpenOCD did not write (its last words
    are said)."""
    out = on_bench(
        "openocd -f interface/stlink.cfg -c 'transport select hla_swd' -f target/stm32f4x.cfg"
        f" -c 'program {path_on_bench} {FLASH} verify reset exit' 2>&1"
    )
    said = out.stdout.strip().splitlines()
    if out.returncode or not any("erified" in line for line in said):
        say(f"- OpenOCD did not write: {' | '.join(said[-3:])}")
        return False
    shown = [line.strip() for line in said if re.search(r"wrote|erased|erified|Programming Finished|Resetting", line)]
    say(f"- OpenOCD wrote, verified and reset: {' | '.join(shown[-5:])}")
    return True


def flash(image: Path, writer: str = "st-flash") -> bool:
    """The image on the board: copied to the bench host, its SHA-256 checked there, written to
    the flash by `writer` (`st-flash`, or `openocd`). A write that OpenOCD did not make is made
    by `st-flash` in its place: the board is not left without the image for a tool's sake."""
    there = f"/tmp/specte-{image.stem}-{int(time.time())}.bin"
    subprocess.run(["scp", "-q", str(image), f"{BENCH}:{there}"], check=True)
    got = on_bench(f"sha256sum {there}").stdout.split()[0]
    if got != image_identity(image)["sha256"]:
        raise RuntimeError("the image on the bench host is not the image here")
    try:
        if writer == "openocd" and write_with_openocd(there):
            return True
        return write_flash(there)
    finally:
        on_bench(f"rm -f {there}")


def asks_identity(device: journey.Device, seconds: float = 3.0) -> dict | None:
    """What a board that is up says of itself, or None when nothing answered in time."""
    try:
        return device.control("!identity")
    except journey.JourneyError:
        return None


def debugger_opens() -> str:
    """The gdb server of the ST-LINK started on the bench host, and the batch of `gdb-multiarch`
    that reads DEMCR and the core's program counter through it, writing nothing."""
    return (
        "gdb-multiarch -batch"
        f" -ex 'target extended-remote localhost:{GDB_PORT}'"
        f" -ex 'p/x *(unsigned int*){DEMCR}' -ex 'p/x $pc'"
    )


def with_debugger(commands: str) -> tuple[list[str], str]:
    """The readings of a batch of the debugger, and what it said: `gdb-multiarch` through the
    gdb server of the ST-LINK (`st-util`, started on the bench host and stopped after), opening
    with DEMCR and the program counter, then `commands`. Nothing is written but what
    `commands` writes."""
    try:
        on_bench(f"nohup st-util --serial {STLINK} -n -p {GDB_PORT} >/dev/null 2>&1 </dev/null & sleep 2")
        out = on_bench(f"{debugger_opens()}{commands} -ex 'detach' 2>&1; pkill -f 'st-util --serial {STLINK}' || true")
    finally:
        on_bench(f"pkill -f 'st-util --serial {STLINK}' || true")
    return re.findall(r"\$\d = (0x[0-9a-f]+)", out.stdout), out.stdout


def read_demcr() -> tuple[str, str] | None:
    """What the debugger reads of DEMCR and of the program counter, through `st-util` and
    `gdb-multiarch` on the bench host, writing nothing: what a write left behind. `None` when
    the debugger could not."""
    found, said = with_debugger("")
    if len(found) != 2:
        say(f"- the debugger could not read: {said.strip()[-160:]}")
        return None
    say(f"- the debugger read DEMCR {found[0]} with the core at {found[1]}")
    return found[0], found[1]


def dbgmcu_restore_batch() -> str:
    """The commands of the debugger that read `DBGMCU_CR`, write its reset value into it and
    read it again. They follow the two readings a batch opens with (DEMCR, the program counter)."""
    return (
        f" -ex 'p/x *(unsigned int*){DBGMCU_CR}'"
        f" -ex 'set *(unsigned int*){DBGMCU_CR} = {DBGMCU_CR_RESET}'"
        f" -ex 'p/x *(unsigned int*){DBGMCU_CR}'"
    )


def read_demcr_and_restore_dbgmcu_cr() -> tuple[tuple[str, str] | None, dict | None]:
    """What `read_demcr` reads, and `DBGMCU_CR` put back to its reset value, in one batch of the
    debugger on a board that is up after a write of OpenOCD: its target configuration sets the
    three low-power bits of the register at every connect (`0x7`), which keep the clocks on in
    the low-power modes for a debugger, and they stay over a reset. The register is read, its
    reset value is written into it and it is read again; the two readings are the dict. `None`
    is what the debugger could not read; what it read is said."""
    found, said = with_debugger(dbgmcu_restore_batch())
    if len(found) < 2:
        say(f"- the debugger could not read: {said.strip()[-160:]}")
        return None, None
    say(f"- the debugger read DEMCR {found[0]} with the core at {found[1]}")
    if len(found) != 4:
        say(f"- the debugger could not read DBGMCU_CR before and after: {said.strip()[-160:]}")
        return (found[0], found[1]), None
    read = {"before": found[2], "written": DBGMCU_CR_RESET, "after": found[3]}
    read["restored"] = int(found[3], 16) == int(DBGMCU_CR_RESET, 16)
    said = "its reset value" if read["restored"] else "NOT its reset value"
    say(f"- DBGMCU_CR read {found[2]}; it now reads {found[3]}: {said}")
    return (found[0], found[1]), read


def dbgmcu_low_power_batch() -> str:
    """The commands of the debugger that set the three low-power bits of `DBGMCU_CR`: the
    register is read, the bits are OR-ed into it and it is read again. They follow the two
    readings a batch opens with (DEMCR, the program counter)."""
    return (
        f" -ex 'p/x *(unsigned int*){DBGMCU_CR}'"
        f" -ex 'set *(unsigned int*){DBGMCU_CR} = *(unsigned int*){DBGMCU_CR} | {DBGMCU_CR_LOW_POWER}'"
        f" -ex 'p/x *(unsigned int*){DBGMCU_CR}'"
    )


def keep_the_clocks_on() -> bool:
    """The three low-power bits of `DBGMCU_CR` set, through `st-util` and `gdb-multiarch`,
    before `st-flash` reads the flash of a board that is up. With the bits clear (the reset
    value, to which the worker puts the register after a write) the clocks go off when the
    core sleeps, and `st-flash` cannot halt it ("Failed to connect to target"): measured on
    the board on 2026-12-09, four readings that failed in a second each while the board
    idled, and one that read the whole flash in 21 s while the board was busy sending. The
    gdb server of the ST-LINK gets through where `st-flash` does not. What the debugger read
    is said. False when the debugger could not, and the reading is tried all the same."""
    found, said = with_debugger(dbgmcu_low_power_batch())
    if len(found) != 4:
        say(f"- the debugger could not set the low-power bits of DBGMCU_CR: {said.strip()[-160:]}")
        return False
    say(f"- the debugger read DEMCR {found[0]} with the core at {found[1]}")
    bits = int(DBGMCU_CR_LOW_POWER, 16)
    if int(found[2], 16) & bits == bits:
        say(f"- the debugger read DBGMCU_CR {found[2]}: its low-power bits were set already")
        return True
    kept = int(found[3], 16) & bits == bits
    said = "set" if kept else "NOT set"
    say(f"- DBGMCU_CR read {found[2]}; its low-power bits {said}: it now reads {found[3]}")
    return kept


def reset_by_debugger() -> bool:
    """The board reset through the ST-LINK's gdb server (`st-util` and `gdb-multiarch`, on the
    bench host), the vector catches of DEMCR cleared first: `st-flash` leaves them set, and
    the board then halts on its own next reset. What the debugger read is said. False when the
    debugger could not."""
    try:
        on_bench(f"nohup st-util --serial {STLINK} -n -p {GDB_PORT} >/dev/null 2>&1 </dev/null & sleep 2")
        out = on_bench(
            f"{debugger_opens()}"
            f" -ex 'set *(unsigned int*){DEMCR} = *(unsigned int*){DEMCR} & ~{VECTOR_CATCHES}'"
            f" -ex 'p/x *(unsigned int*){DEMCR}'"
            f" -ex 'set *(unsigned int*){AIRCR} = {SYSRESETREQ}' -ex 'detach' 2>&1"
            "; pkill -f 'st-util --serial " + STLINK + "' || true"
        )
    finally:
        on_bench(f"pkill -f 'st-util --serial {STLINK}' || true")
    found = re.findall(r"\$\d = (0x[0-9a-f]+)", out.stdout)
    if len(found) == 3:
        say(f"- the debugger read DEMCR {found[0]} with the core at {found[1]}")
        say(f"- the vector catches cleared: DEMCR {found[2]}; the core reset")
        return int(found[2], 16) & int(VECTOR_CATCHES, 16) == 0
    say(f"- the debugger could not: {out.stdout.strip()[-160:]}")
    return False


def boot_on(port, device: journey.Device, expected: dict, seconds: float) -> bool:
    """The boot report within the seconds, and the board saying it runs the image: a report
    buffered from before a write, of the image that was there, does not count."""
    if not wait_for_boot(port, seconds):
        return False
    return (asks_identity(device) or {}).get("image", {}).get("crc32") == expected["crc32"]


def come_up_on_its_own(port, device: journey.Device, expected: dict) -> bool:
    """The board reset over the console, and up on the image again: so a board is left. When
    the reset does not bring it (the vector catches that `st-flash` leaves set), the board is
    reset by the debugger with them cleared."""
    port.send("!reset")
    if boot_on(port, device, expected, BOOT_ON_OWN_RESET):
        say("- and it comes up on its own reset")
        return True
    say(f"- the reset over the console did not bring it in {BOOT_ON_OWN_RESET:.0f} s")
    if reset_by_debugger() and boot_on(port, device, expected, BOOT_ON_OWN_RESET):
        say("- reset by the debugger, and the board comes up on the image")
        return True
    return False


def demcr_clean_for_the_measurement(port) -> None:
    """DEMCR read before a write of OpenOCD, and the vector catches cleared by the debugger's
    reset when a lane before this one left them set (`st-flash` does): what the write leaves
    behind is measured from a register that was clean."""
    read = read_demcr()
    if read and int(read[0], 16) & int(VECTOR_CATCHES, 16):
        say("- the vector catches were set before this run: cleared by the debugger's reset")
        reset_by_debugger()
        wait_for_boot(port, BOOT_AFTER_WRITE)


def up_after_the_write(writer: str, port, device: journey.Device, expected: dict, report: dict) -> bool:
    """The board up on the image after a write. `st-flash` leaves the vector catches set, so
    its write is followed by the debugger's reset, as before. OpenOCD verifies what it wrote
    and resets the board itself (`reset exit`): the boot report is waited for; what the write
    left in DEMCR is then read, said and put on the report, on a board that is up and idle,
    and `DBGMCU_CR` is put back to its reset value in the same batch (`dbgmcu_cr` on the
    report). A board that did not come up is reset by the debugger, whatever wrote it."""
    if writer == "openocd" and boot_on(port, device, expected, BOOT_AFTER_WRITE):
        report["demcr_after_write"], report["dbgmcu_cr"] = read_demcr_and_restore_dbgmcu_cr()
        return True
    return bool(reset_by_debugger() and boot_on(port, device, expected, BOOT_ON_OWN_RESET))


def bring_up(args, expected: dict, port, device: journey.Device, report: dict) -> None:
    """The board on the image, its boot report read, and seen to come up on its own reset:
    reset over the console when it runs the image already, flashed otherwise."""
    running = asks_identity(device)
    if running is None and reset_by_debugger() and wait_for_boot(port, BOOT_AFTER_WRITE):
        running = asks_identity(device)
    crc = (running or {}).get("image", {}).get("crc32")
    if crc != expected["crc32"]:
        say(f"- the board runs something else: {running or 'nothing answered'}")
        if args.no_flash:
            raise RuntimeError("the board does not run the image, and --no-flash is given")
        report["before"] = backup_flash(time.strftime("%Y%m%d-%H%M%S", time.gmtime()))
        report["before"]["identity"] = running
        say(f"- the flash read whole to {report['before']['file']} ({report['before']['sha256'][:12]})")
        up = False
        if args.writer == "openocd":
            demcr_clean_for_the_measurement(port)
        for attempt in (1, 2):
            written = flash(args.image, args.writer)
            if written and up_after_the_write(args.writer, port, device, expected, report):
                report["boots"] = attempt
                say(f"- booted after the {attempt}. write")
                up = True
                break
            say(f"- the board did not come up after the {attempt}. write")
        if not up:
            back = report["before"]["file"].split(":", 1)[1]
            said = "written back" if write_flash(back) else "NOT written back"
            raise RuntimeError(
                f"two writes did not bring the board up: it is left alone, what it ran before is {said} ({back})"
            )
    else:
        say(f"- the board runs the image ({crc}), and is reset over the console")
        report["before"] = {"identity": running}
    if not come_up_on_its_own(port, device, expected):
        raise RuntimeError("the board does not come up on its own reset, with the image on it")


def main() -> int:
    parser = argparse.ArgumentParser(description="Take the board's seat, put an image on the board, and drive it.")
    parser.add_argument("--image", type=Path, required=True, help="the image the board is to run")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--as", dest="identity", required=True, help="the signed name of the hold")
    parser.add_argument("--no-core", action="store_true", help="no signature is judged by Bitcoin Core")
    parser.add_argument("--no-flash", action="store_true", help="leave the board alone if it does not run the image")
    parser.add_argument(
        "--writer", default="st-flash", choices=("st-flash", "openocd"), help="what writes the flash: st-flash, or OpenOCD"
    )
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
        args.probe = None
        if args.no_journey:
            port.close()
            # brought up, which is all that was asked: a run that succeeded says so
            code = 0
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
