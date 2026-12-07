#!/usr/bin/env python3.12
"""Step 0 of the specte-rs hardware spike: LISTEN-ONLY read of the F469 console.

Order of exclusion (same as the ccid lane's bench.py):
  bench flock /tmp/amperstrand-bench.lock -> labgrid place acquire -> open -> read -> close
  -> place release -> flock release.

The serial port is opened as labgrid's own SerialDriver opens it (rfc2217 with
ign_set_control: no SET_MODEM_STATE / purge commands are sent). Nothing is ever
written to the board; Ctrl-C (0x03) in particular is never sent.

The console endpoint is identified strictly as the ser2net process the exporter
spawns AFTER the acquire (process diff + its generated config). small also runs a
standing ser2net for the host's own ttyS0/ttyS1 on ports 2000-3001, which is never
a candidate.

usage: listen_console.py [seconds] [transcript-path]
"""
import fcntl
import os
import re
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import serial

PLACE = os.environ.get("SPIKE_PLACE", "f469-specter-film")
# SPIKE_TEMP=1: the registered seat place cannot be acquired (stale match, see report), so a
# temporary place is created, matched to the two specte-rs bench targets, and DELETED in finally.
TEMP = os.environ.get("SPIKE_TEMP") == "1"
TEMP_MATCHES = ["ai-legion-small-nfc/f469-specter-vcp/NetworkSerialPort",
                "ai-legion-small-nfc/s20-camera/AndroidADDDevice"]
TEMP_COMMENT = ("TEMPORARY - specte-rs hardware spike step 0 (specte-hil-spike): listen-only console "
                "read of the F469 + read-only S20 props; created and deleted in the same run. "
                "The registered seat f469-specter-film is unacquirable (stale s20-camera/USBDevice match).")
COORD = "127.0.0.1:20408"
STLINK_BY_ID = "usb-STMicroelectronics_STM32_STLink_066FFF505567494867224125-if02"
S20_SERIAL = "RF8NB01ZYAH"
SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/tmp/opencode/hil-spike/console-listen.txt")

transcript = open(OUT, "w", encoding="utf-8")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def say(msg):
    line = f"{now()} {msg}"
    print(line, flush=True)
    transcript.write(line + "\n")
    transcript.flush()


def lg(*args, timeout=40, place=PLACE):
    cmd = ["labgrid-client", "-x", COORD]
    if place is not None:
        cmd += ["-p", place]
    r = subprocess.run([*cmd, *args], capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def ssh_small(cmd, timeout=30):
    r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "ai-legion-small", cmd],
                       capture_output=True, text=True, timeout=timeout)
    return (r.stdout or "").strip(), (r.stderr or "").strip()


def ser2net_procs():
    """{pid: argv} of the ser2net processes on small."""
    out, err = ssh_small("pgrep -a -x ser2net")
    procs = {}
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].isdigit():
            procs[int(parts[0])] = parts[1]
    return procs


def console_port_of(new_procs):
    """Port of the spawned ser2net: from its own config if readable, else its listening socket."""
    for pid, argv in new_procs.items():
        say(f"new ser2net pid {pid}: {argv}")
        m = re.search(r"(?:^|\s)-c\s+(\S+)", argv)
        if m:
            cfg = m.group(1)
            text, err = ssh_small(f"cat {shlex.quote(cfg)} 2>&1")
            say(f"config {cfg}:\n{text}" + (f"\n[stderr] {err}" if err else ""))
            if STLINK_BY_ID in text or "ttyACM0" in text:
                pm = re.search(r"accepter:\s*tcp,[^\n]*?,(\d{2,5})\s*$", text, re.M)
                if pm:
                    return int(pm.group(1)), f"pid {pid} config {cfg}"
            else:
                say("this config does not name the ST-LINK VCP: skipped")
    # fallback: listening sockets owned only by the new pids
    out, _ = ssh_small("sudo -n ss -ltnp 2>/dev/null | grep ser2net")
    say(f"ser2net listeners (ss -ltnp):\n{out}")
    for line in out.splitlines():
        pm = re.search(r"[:.](\d{4,5})\s.*pid=(\d+)", line)
        if pm and int(pm.group(2)) in new_procs:
            return int(pm.group(1)), f"pid {pm.group(2)} listener"
    return None, None


# ---------------------------------------------------------------- exclusion
# The lock file belongs to `ubuntu`; with fs.protected_regular=2 a create-open by another
# user is refused, so an existing file is opened without O_CREAT (as bench.py does).
LOCK = "/tmp/amperstrand-bench.lock"
fd = os.open(LOCK, os.O_RDWR) if os.path.exists(LOCK) else os.open(LOCK, os.O_RDWR | os.O_CREAT, 0o666)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    say("bench flock /tmp/amperstrand-bench.lock is held by another session: not touching the bench")
    sys.exit(3)
say(f"bench flock taken (place: {PLACE}{' , temporary' if TEMP else ''})")

created = False
held = False
try:
    if TEMP:
        rc, out, err = lg("-p", PLACE, "create", place=None)
        if rc != 0:
            say(f"create temporary place failed rc={rc}: {out} {err}")
            sys.exit(7)
        created = True
        lg("-p", PLACE, "set-comment", *TEMP_COMMENT.split(), place=None)
        rc, out, err = lg("-p", PLACE, "add-match", *TEMP_MATCHES, place=None)
        if rc != 0:
            say(f"add-match failed rc={rc}: {out} {err}")
            sys.exit(7)
        say(f"temporary place {PLACE} created with matches {TEMP_MATCHES}")
    rc, out, err = lg("who")
    say(f"labgrid who (rc={rc}):\n{out}" + (f"\n[stderr] {err}" if err else ""))
    if any(PLACE in l for l in out.splitlines()):
        say(f"{PLACE} is held by someone else: not touching the board")
        sys.exit(4)
    before = ser2net_procs()
    say(f"ser2net processes on small before acquire: {before}")

    rc, out, err = lg("acquire")
    if rc != 0:
        say(f"acquire failed rc={rc}: {out} {err}")
        sys.exit(5)
    held = True
    say(f"place {PLACE} acquired")

    rc, out, err = lg("show")
    say(f"show after acquire (rc={rc}):\n{out}" + (f"\n[stderr] {err}" if err else ""))

    port = how = None
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        new = {p: a for p, a in ser2net_procs().items() if p not in before}
        if new:
            port, how = console_port_of(new)
            if port:
                break
        time.sleep(2)
    if not port:
        say("no ser2net for the ST-LINK VCP appeared on small within 30 s")
        sys.exit(6)
    say(f"console endpoint on small: tcp/192.168.13.221:{port}  (identified by: {how})")

    url = f"rfc2217://192.168.13.221:{port}?ign_set_control"
    say(f"opening {url} at 115200 (ign_set_control: no modem-line commands), listen only")
    ser = serial.serial_for_url(url, baudrate=115200, timeout=1.0)
    try:
        try:
            say(f"opened; server-reported line states: cts={ser.cts} dsr={ser.dsr} ri={ser.ri} cd={ser.cd}")
        except Exception as e:  # line-state read is informational only
            say(f"opened; line states unavailable: {e}")
        buf = bytearray()
        t0 = time.monotonic()
        while time.monotonic() - t0 < SECONDS:
            chunk = ser.read(4096)
            if chunk:
                buf += chunk
                say(f"rx {len(chunk)} bytes: {chunk.decode('utf-8', 'replace')!r}")
        say(f"listen window over: {len(buf)} bytes total in {SECONDS}s")
        raw = OUT.with_suffix(".raw.bin")
        raw.write_bytes(bytes(buf))
        if buf:
            say(f"raw capture saved to {raw}")
    finally:
        ser.close()
        say("serial closed")

    # ------------------------------------------------ S20 (same hold), read-only props
    cmds = [
        "adb devices -l",
        f"adb -s {S20_SERIAL} shell getprop ro.product.model",
        f"adb -s {S20_SERIAL} shell getprop ro.build.version.release",
        f"adb -s {S20_SERIAL} shell getprop ro.build.version.sdk",
        f"adb -s {S20_SERIAL} shell getprop ro.build.display.id",
        f"adb -s {S20_SERIAL} shell getprop ro.lineage.version",
        f"adb -s {S20_SERIAL} shell 'df -h /sdcard | tail -1'",
        f"adb -s {S20_SERIAL} shell 'dumpsys power | grep -E \"mWakefulness=\" | head -1'",
    ]
    for c in cmds:
        try:
            out, err = ssh_small(c, timeout=30)
        except subprocess.TimeoutExpired:
            out, err = "", "(ssh timed out after 30 s)"
        say(f"s20 $ {c}\n{out}" + (f"\n[stderr] {err[:300]}" if err else ""))
finally:
    if held:
        rc, out, err = lg("release")
        say(f"place {PLACE} released (rc={rc}) {out} {err}".rstrip())
    if created:
        rc, out, err = lg("delete", place=PLACE)
        say(f"temporary place {PLACE} deleted (rc={rc}) {out} {err}".rstrip())
    rc, out, err = lg("who", place=None)
    say(f"labgrid who at the end: {PLACE} held = {any(PLACE in l for l in out.splitlines())}\n{out}")
    rc, out, err = lg("places", place=None)
    say(f"place {PLACE} still listed after the run = {any(l.split() and l.split()[0] == PLACE for l in out.splitlines())}")
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)
    say("bench flock released")
    transcript.close()
